import io
from django.db import transaction
from django.utils import timezone
from reportlab.lib.pagesizes import landscape, A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from rest_framework.exceptions import ValidationError
from apps.attendance.models import EventAttendance, SessionAttendance
from apps.audit.services import log_audit_event
from apps.certificates.models import Certificate, CertificateTemplate, default_verification_code
from apps.core.timezone_utils import format_ist
from apps.event_sessions.models import Session
from apps.events.services import queue_notification
from apps.registrations.models import Registration
from apps.volunteers.models import VolunteerShift


def evaluate_eligibility(template: CertificateTemplate, user) -> tuple[bool, str]:
    event = template.event

    if template.certificate_type == CertificateTemplate.TYPE_VOLUNTEER or template.require_shift_completion:
        completed = VolunteerShift.objects.filter(
            event=event, volunteer__user=user, status=VolunteerShift.STATUS_COMPLETED
        ).exists()
        if not completed:
            return False, "Volunteer has not completed any shift for this event."
        return True, "Eligible (completed volunteer shift)."

    if template.require_approved_registration:
        reg = Registration.objects.filter(
            event=event, participant=user, status=Registration.STATUS_APPROVED
        ).first()
        if not reg:
            return False, "No approved registration found for this event."

    if template.require_event_attendance:
        att = EventAttendance.objects.filter(
            event=event,
            participant=user,
            status__in=[EventAttendance.STATUS_PRESENT, EventAttendance.STATUS_CHECKED_OUT, EventAttendance.STATUS_LATE],
        ).first()
        if not att:
            return False, "Participant has not checked into the event."

    if template.min_attendance_percentage > 0:
        total_sessions = Session.objects.filter(event=event).exclude(status=Session.STATUS_CANCELLED).count()
        if total_sessions > 0:
            attended_sessions = SessionAttendance.objects.filter(event=event, participant=user).count()
            pct = (attended_sessions / total_sessions) * 100
            if pct < template.min_attendance_percentage:
                return False, f"Session attendance {pct:.1f}% is below required {template.min_attendance_percentage}%."

    return True, "Eligible"


@transaction.atomic
def issue_certificate(template: CertificateTemplate, recipient, *, actor, request=None) -> Certificate:
    eligible, reason = evaluate_eligibility(template, recipient)
    if not eligible:
        raise ValidationError({"eligibility": reason})

    existing = Certificate.objects.filter(
        template=template,
        recipient=recipient,
        status__in=[Certificate.STATUS_ISSUED, Certificate.STATUS_PENDING_APPROVAL],
    ).first()
    if existing:
        raise ValidationError({"certificate": "Certificate already issued for this recipient and template."})

    status_val = Certificate.STATUS_PENDING_APPROVAL if template.require_organiser_approval else Certificate.STATUS_ISSUED
    now = timezone.now()
    cert = Certificate.objects.create(
        template=template,
        event=template.event,
        recipient=recipient,
        status=status_val,
        version=1,
        issued_at=(now if status_val == Certificate.STATUS_ISSUED else None),
        reissue_history=[{"version": 1, "action": status_val, "actor": actor.email, "at": now.isoformat()}],
    )
    log_audit_event(
        action="certificate_issued",
        entity="certificate",
        entity_id=cert.certificate_number,
        user=actor,
        metadata={"recipient": recipient.email, "status": status_val},
        request=request,
    )
    if status_val == Certificate.STATUS_ISSUED:
        queue_notification(
            recipient=recipient,
            event=template.event,
            notification_type="certificate_available",
            subject=f"Certificate Available: {template.event.title}",
            body=f"Your certificate {cert.certificate_number} is ready to download.",
        )
    return cert


@transaction.atomic
def revoke_certificate(cert: Certificate, *, actor, reason: str, request=None) -> Certificate:
    if not reason or len(reason.strip()) < 3:
        raise ValidationError({"reason": "A revocation reason is required."})
    now = timezone.now()
    cert.status = Certificate.STATUS_REVOKED
    cert.revoked_at = now
    cert.revocation_reason = reason.strip()
    hist = list(cert.reissue_history or [])
    hist.append({"version": cert.version, "action": "revoked", "reason": reason.strip(), "actor": actor.email, "at": now.isoformat()})
    cert.reissue_history = hist
    cert.save(update_fields=["status", "revoked_at", "revocation_reason", "reissue_history", "updated_at"])
    log_audit_event(
        action="certificate_revoked",
        entity="certificate",
        entity_id=cert.certificate_number,
        user=actor,
        reason=reason.strip(),
        request=request,
    )
    return cert


@transaction.atomic
def reissue_certificate(cert: Certificate, *, actor, reason: str = "Reissued", request=None) -> Certificate:
    now = timezone.now()
    cert.version += 1
    cert.status = Certificate.STATUS_ISSUED
    cert.verification_code = default_verification_code()
    cert.issued_at = now
    cert.revoked_at = None
    cert.revocation_reason = ""
    hist = list(cert.reissue_history or [])
    hist.append({"version": cert.version, "action": "reissued", "reason": reason, "actor": actor.email, "at": now.isoformat()})
    cert.reissue_history = hist
    cert.save()
    log_audit_event(
        action="certificate_reissued",
        entity="certificate",
        entity_id=cert.certificate_number,
        user=actor,
        reason=reason,
        metadata={"version": cert.version},
        request=request,
    )
    return cert


def generate_certificate_pdf_bytes(cert: Certificate) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=landscape(A4))
    width, height = landscape(A4)

    # Border & Dark Accent Frame
    c.setFillColorRGB(0.06, 0.06, 0.06)
    c.rect(0, 0, width, height, fill=1, stroke=0)
    c.setStrokeColorRGB(0.90, 0.22, 0.21)
    c.setLineWidth(3)
    c.rect(12 * mm, 12 * mm, width - 24 * mm, height - 24 * mm, fill=0, stroke=1)

    c.setFillColorRGB(1.0, 0.48, 0.09)
    c.setFont("Helvetica-Bold", 14)
    c.drawCentredString(width / 2, height - 35 * mm, "EVENTSYNC OFFICIAL CERTIFICATE")

    c.setFillColorRGB(0.96, 0.96, 0.96)
    c.setFont("Helvetica-Bold", 28)
    c.drawCentredString(width / 2, height - 55 * mm, cert.template.title)

    c.setFont("Helvetica", 13)
    c.setFillColorRGB(0.65, 0.65, 0.70)
    c.drawCentredString(width / 2, height - 75 * mm, "This is proudly presented to")

    c.setFillColorRGB(1, 1, 1)
    c.setFont("Helvetica-Bold", 26)
    c.drawCentredString(width / 2, height - 92 * mm, cert.recipient.full_name)

    c.setFont("Helvetica", 12)
    c.setFillColorRGB(0.80, 0.80, 0.85)
    c.drawCentredString(width / 2, height - 110 * mm, f"For participating in {cert.event.title} ({cert.template.get_certificate_type_display()})")
    if cert.template.custom_text:
        c.drawCentredString(width / 2, height - 122 * mm, cert.template.custom_text[:100])

    # Signatory & Verification footer
    c.setFont("Helvetica-Bold", 12)
    c.drawString(30 * mm, 38 * mm, cert.template.signatory_name)
    c.setFont("Helvetica", 10)
    c.setFillColorRGB(0.65, 0.65, 0.70)
    c.drawString(30 * mm, 32 * mm, cert.template.signatory_designation)

    c.drawRightString(width - 30 * mm, 38 * mm, f"Cert No: {cert.certificate_number}")
    c.drawRightString(width - 30 * mm, 32 * mm, f"Verify: {cert.verification_code} | {format_ist(cert.issued_at)}")
    c.showPage()
    c.save()
    return buf.getvalue()
