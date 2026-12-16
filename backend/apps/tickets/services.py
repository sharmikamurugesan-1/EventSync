import base64
import hashlib
import io
import secrets
from cryptography.fernet import Fernet
from django.conf import settings
from django.db import transaction
from django.utils import timezone
import qrcode
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas
from rest_framework.exceptions import ValidationError
from apps.audit.models import AuditLog
from apps.audit.services import log_audit_event
from apps.core.timezone_utils import format_ist
from apps.events.services import queue_notification
from apps.registrations.models import Registration
from apps.tickets.models import QRToken, Ticket


def _get_fernet() -> Fernet:
    digest = hashlib.sha256(settings.SECRET_KEY.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def hash_qr_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.strip().encode("utf-8")).hexdigest()


def generate_raw_qr_token() -> str:
    # Cryptographically random opaque token; contains zero personal data or DB IDs
    return f"EVS-QR-{secrets.token_urlsafe(24)}"


def decrypt_qr_token(qr_token: QRToken) -> str:
    return _get_fernet().decrypt(qr_token.encrypted_token.encode("utf-8")).decode("utf-8")


def _create_qr_for_ticket(ticket: Ticket) -> tuple[QRToken, str]:
    raw_token = generate_raw_qr_token()
    encrypted = _get_fernet().encrypt(raw_token.encode("utf-8")).decode("utf-8")
    qr_obj = QRToken.objects.create(
        ticket=ticket,
        registration=ticket.registration,
        token_hash=hash_qr_token(raw_token),
        token_prefix=raw_token[:12],
        encrypted_token=encrypted,
        status=QRToken.STATUS_ACTIVE,
        expires_at=ticket.expires_at,
    )
    return qr_obj, raw_token


@transaction.atomic
def issue_ticket_for_registration(
    registration: Registration,
    *,
    actor=None,
    ticket_type: str = Ticket.TYPE_STANDARD,
    request=None,
) -> Ticket:
    if registration.status != Registration.STATUS_APPROVED:
        raise ValidationError({"registration": "Tickets can only be issued for approved registrations."})
    if registration.event.status == "cancelled":
        raise ValidationError({"event": "Cannot issue tickets for a cancelled event."})

    existing = Ticket.objects.filter(
        registration=registration,
        status__in=[Ticket.STATUS_PENDING, Ticket.STATUS_ISSUED, Ticket.STATUS_ACTIVE],
    ).first()
    if existing:
        return existing

    ticket = Ticket.objects.create(
        registration=registration,
        event=registration.event,
        participant=registration.participant,
        organisation=registration.organisation,
        ticket_type=ticket_type,
        status=Ticket.STATUS_ACTIVE,
        version=1,
        expires_at=registration.event.end_datetime,
        reissue_history=[{"version": 1, "action": "issued", "at": timezone.now().isoformat()}],
    )
    _create_qr_for_ticket(ticket)

    log_audit_event(
        action="ticket_issued",
        entity="ticket",
        entity_id=ticket.ticket_code,
        user=actor or registration.participant,
        metadata={"registration_code": registration.registration_code, "event_code": registration.event.event_code},
        request=request,
    )
    queue_notification(
        recipient=registration.participant,
        event=registration.event,
        notification_type="ticket_generated",
        subject=f"Your Ticket for {registration.event.title}",
        body=f"Ticket {ticket.ticket_code} has been issued for '{registration.event.title}'.",
    )
    return ticket


@transaction.atomic
def reissue_ticket(ticket: Ticket, *, actor, reason: str = "Participant/Staff requested reissue", request=None) -> Ticket:
    if ticket.status in {Ticket.STATUS_USED, Ticket.STATUS_CANCELLED}:
        raise ValidationError({"ticket": f"Cannot reissue a ticket with status '{ticket.status}'."})
    if ticket.event.status == "cancelled":
        raise ValidationError({"event": "Cannot reissue tickets for a cancelled event."})

    now = timezone.now()
    # Immediately revoke all active QR tokens for this ticket
    QRToken.objects.filter(ticket=ticket, status=QRToken.STATUS_ACTIVE).update(
        status=QRToken.STATUS_REVOKED,
        revoked_at=now,
        updated_at=now,
    )

    ticket.version += 1
    ticket.status = Ticket.STATUS_ACTIVE
    history = list(ticket.reissue_history or [])
    history.append(
        {
            "version": ticket.version,
            "action": "reissued",
            "reason": reason,
            "actor": actor.email if actor else "system",
            "at": now.isoformat(),
        }
    )
    ticket.reissue_history = history
    ticket.save(update_fields=["version", "status", "reissue_history", "updated_at"])

    _create_qr_for_ticket(ticket)

    log_audit_event(
        action="ticket_reissued",
        entity="ticket",
        entity_id=ticket.ticket_code,
        user=actor,
        reason=reason,
        metadata={"new_version": ticket.version},
        request=request,
    )
    queue_notification(
        recipient=ticket.participant,
        event=ticket.event,
        notification_type="ticket_reissued",
        subject=f"Ticket Reissued: {ticket.event.title}",
        body=f"Your ticket {ticket.ticket_code} was reissued (v{ticket.version}). Previous QR codes are now invalid.",
    )
    return ticket


@transaction.atomic
def revoke_ticket(ticket: Ticket, *, actor, reason: str, request=None) -> Ticket:
    if not reason or len(reason.strip()) < 3:
        raise ValidationError({"reason": "A revocation reason is required."})
    if ticket.status == Ticket.STATUS_REVOKED:
        return ticket

    now = timezone.now()
    ticket.status = Ticket.STATUS_REVOKED
    ticket.revoked_at = now
    ticket.revocation_reason = reason.strip()
    history = list(ticket.reissue_history or [])
    history.append(
        {
            "version": ticket.version,
            "action": "revoked",
            "reason": reason.strip(),
            "actor": actor.email if actor else "system",
            "at": now.isoformat(),
        }
    )
    ticket.reissue_history = history
    ticket.save(update_fields=["status", "revoked_at", "revocation_reason", "reissue_history", "updated_at"])

    QRToken.objects.filter(ticket=ticket, status=QRToken.STATUS_ACTIVE).update(
        status=QRToken.STATUS_REVOKED,
        revoked_at=now,
        updated_at=now,
    )

    log_audit_event(
        action="ticket_revoked",
        entity="ticket",
        entity_id=ticket.ticket_code,
        result=AuditLog.RESULT_SUCCESS,
        user=actor,
        reason=reason.strip(),
        request=request,
    )
    return ticket


def cancel_tickets_for_event(event) -> int:
    now = timezone.now()
    tickets = Ticket.objects.filter(
        event=event, status__in=[Ticket.STATUS_PENDING, Ticket.STATUS_ISSUED, Ticket.STATUS_ACTIVE]
    )
    count = tickets.update(status=Ticket.STATUS_CANCELLED, revoked_at=now, updated_at=now)
    QRToken.objects.filter(ticket__event=event, status=QRToken.STATUS_ACTIVE).update(
        status=QRToken.STATUS_REVOKED, revoked_at=now, updated_at=now
    )
    return count


def generate_ticket_pdf_bytes(ticket: Ticket) -> bytes:
    active_qr = ticket.qr_tokens.filter(status=QRToken.STATUS_ACTIVE).first() or ticket.qr_tokens.first()
    raw_token = decrypt_qr_token(active_qr) if active_qr else ticket.ticket_code

    qr_img = qrcode.make(raw_token, box_size=8, border=2)
    qr_buf = io.BytesIO()
    qr_img.save(qr_buf, format="PNG")
    qr_buf.seek(0)

    pdf_buf = io.BytesIO()
    c = canvas.Canvas(pdf_buf, pagesize=A4)
    width, height = A4

    # Dark header band
    c.setFillColorRGB(0.06, 0.06, 0.06)
    c.rect(0, height - 42 * mm, width, 42 * mm, fill=1, stroke=0)
    c.setFillColorRGB(0.90, 0.22, 0.21)
    c.rect(0, height - 44 * mm, width, 2 * mm, fill=1, stroke=0)

    c.setFillColorRGB(1, 1, 1)
    c.setFont("Helvetica-Bold", 20)
    c.drawString(20 * mm, height - 20 * mm, "EventSync Official E-Ticket")
    c.setFont("Helvetica", 10)
    c.drawString(20 * mm, height - 29 * mm, f"Ticket Reference: {ticket.ticket_code}  |  Version {ticket.version}")

    # Ticket body
    c.setFillColorRGB(0.1, 0.1, 0.1)
    y = height - 62 * mm
    c.setFont("Helvetica-Bold", 16)
    c.drawString(20 * mm, y, ticket.event.title)

    y -= 10 * mm
    c.setFont("Helvetica", 11)
    c.drawString(20 * mm, y, f"Participant: {ticket.participant.full_name} ({ticket.participant.public_id})")
    y -= 7 * mm
    c.drawString(20 * mm, y, f"Registration: {ticket.registration.registration_code}")
    y -= 7 * mm
    c.drawString(20 * mm, y, f"Schedule (IST): {format_ist(ticket.event.start_datetime)} - {format_ist(ticket.event.end_datetime)}")
    y -= 7 * mm
    venue_label = ticket.event.venue.name if ticket.event.venue else "Online Event"
    c.drawString(20 * mm, y, f"Venue: {venue_label}")
    y -= 7 * mm
    c.drawString(20 * mm, y, f"Ticket Status: {ticket.status.upper()}  |  Type: {ticket.ticket_type.upper()}")

    # QR Code
    c.drawImage(ImageReader(qr_buf), width - 70 * mm, height - 125 * mm, width=50 * mm, height=50 * mm)
    c.setFont("Helvetica", 8)
    c.drawString(width - 70 * mm, height - 130 * mm, f"Token Prefix: {active_qr.token_prefix if active_qr else 'N/A'}")

    c.setFont("Helvetica-Oblique", 8)
    c.drawString(20 * mm, 20 * mm, "Present this QR code at the EventSync check-in desk. Reissued or revoked tickets are invalid.")
    c.showPage()
    c.save()
    return pdf_buf.getvalue()
