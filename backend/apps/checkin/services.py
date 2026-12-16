import math
import secrets
from datetime import timedelta
from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.db import IntegrityError, connection, transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError
from apps.attendance.models import EventAttendance
from apps.audit.models import AuditLog
from apps.audit.services import log_audit_event
from apps.checkin.models import CheckInAttempt, CheckInOTP
from apps.events.models import Event
from apps.events.services import queue_notification
from apps.permissions.drf_permissions import user_can_access_event
from apps.permissions.models import EventAssignment, Role
from apps.registrations.models import Registration
from apps.tickets.models import QRToken, Ticket
from apps.tickets.services import hash_qr_token


def calculate_distance_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Haversine formula returning distance in meters between two WGS84 coordinates."""
    r = 6371000.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    return round(2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a)), 2)


def _broadcast_checkin_update(event_id: int, payload: dict) -> None:
    try:
        channel_layer = get_channel_layer()
        if channel_layer:
            async_to_sync(channel_layer.group_send)(
                f"event_checkin_{event_id}",
                {"type": "checkin_update", "payload": payload},
            )
    except Exception:
        # Never fail a check-in transaction if WebSocket broadcast layer is unavailable
        pass


def _validate_geolocation(
    *,
    event: Event,
    lat: float | None,
    lon: float | None,
    accuracy_m: float | None,
    approve_exception: bool,
    exception_reason: str,
    staff,
) -> tuple[str, float | None, str]:
    if not event.geolocation_required or not event.venue or event.venue.latitude is None or event.venue.longitude is None:
        return EventAttendance.VER_VERIFIED, None, ""

    if lat is None or lon is None:
        if approve_exception:
            return _approve_geo_exception(event, staff, exception_reason, None)
        raise ValidationError({"geolocation": "Device coordinates are required for this in-person event."})

    dist = calculate_distance_meters(
        float(lat), float(lon), float(event.venue.latitude), float(event.venue.longitude)
    )
    if dist <= event.geolocation_radius_m:
        return EventAttendance.VER_VERIFIED, dist, ""

    if approve_exception:
        return _approve_geo_exception(event, staff, exception_reason, dist)

    raise ValidationError(
        {
            "geolocation": f"Location is {dist}m away from venue (permitted radius: {event.geolocation_radius_m}m).",
            "distance_m": dist,
        }
    )


def _approve_geo_exception(event: Event, staff, reason: str, dist: float | None) -> tuple[str, float | None, str]:
    if not staff or not staff.has_role(Role.SUPER_ADMIN, Role.ADMIN, Role.ORGANIZER, Role.STAFF):
        raise PermissionDenied("Only authorized staff or above can approve geolocation exceptions.")
    if not reason or len(reason.strip()) < 5:
        raise ValidationError({"exception_reason": "A reason (min 5 chars) is required to approve a geolocation exception."})
    return EventAttendance.VER_GEO_EXCEPTION, dist, reason.strip()


def _check_staff_event_scope(staff, event: Event) -> None:
    if staff.has_role(Role.SUPER_ADMIN, Role.ADMIN):
        return
    if not user_can_access_event(staff, event.id):
        raise PermissionDenied("You are not assigned to check in participants for this event.")
    if staff.has_role(Role.VOLUNTEER) and not staff.has_role(Role.STAFF, Role.ORGANIZER):
        asgn = EventAssignment.objects.filter(user=staff, event_id=event.id, can_checkin=True).first()
        if not asgn:
            raise PermissionDenied("Your volunteer assignment does not permit check-in operations.")


def _record_attendance_atomic(
    *,
    registration: Registration,
    ticket: Ticket | None,
    qr_token: QRToken | None,
    staff,
    method: str,
    ver_status: str,
    lat: float | None,
    lon: float | None,
    accuracy_m: float | None,
    dist: float | None,
    exception_reason: str,
    request=None,
) -> EventAttendance:
    now = timezone.now()
    existing = EventAttendance.objects.filter(registration=registration).first()
    if existing:
        CheckInAttempt.objects.create(
            event=registration.event,
            ticket=ticket,
            participant=registration.participant,
            staff=staff,
            method=method,
            result=CheckInAttempt.RES_DUPLICATE,
            reason="Already checked in",
            latitude=lat,
            longitude=lon,
            accuracy_m=accuracy_m,
            distance_m=dist,
        )
        log_audit_event(
            action="checkin_duplicate_rejected",
            entity="attendance",
            entity_id=existing.attendance_code,
            result=AuditLog.RESULT_REJECTED,
            user=staff,
            metadata={"registration_code": registration.registration_code},
            request=request,
        )
        raise ValidationError({"duplicate": "Participant is already checked in for this event."})

    try:
        att = EventAttendance.objects.create(
            registration=registration,
            participant=registration.participant,
            event=registration.event,
            ticket=ticket,
            status=EventAttendance.STATUS_PRESENT,
            check_in_method=method,
            verification_status=ver_status,
            checked_in_at=now,
            checked_in_by=staff,
            latitude=lat,
            longitude=lon,
            accuracy_m=accuracy_m,
            distance_m=dist,
            exception_reason=exception_reason,
            exception_approved_by=(staff if ver_status == EventAttendance.VER_GEO_EXCEPTION else None),
        )
    except IntegrityError:
        raise ValidationError({"duplicate": "Participant is already checked in for this event."})

    if qr_token:
        qr_token.status = QRToken.STATUS_USED
        qr_token.used_at = now
        qr_token.save(update_fields=["status", "used_at", "updated_at"])
    if ticket:
        ticket.status = Ticket.STATUS_USED
        ticket.save(update_fields=["status", "updated_at"])

    CheckInAttempt.objects.create(
        event=registration.event,
        ticket=ticket,
        participant=registration.participant,
        staff=staff,
        method=method,
        result=CheckInAttempt.RES_SUCCESS,
        latitude=lat,
        longitude=lon,
        accuracy_m=accuracy_m,
        distance_m=dist,
    )
    log_audit_event(
        action="checkin_succeeded",
        entity="attendance",
        entity_id=att.attendance_code,
        user=staff,
        metadata={"method": method, "verification_status": ver_status},
        request=request,
    )
    if ver_status == EventAttendance.VER_GEO_EXCEPTION:
        log_audit_event(
            action="geolocation_exception_approved",
            entity="attendance",
            entity_id=att.attendance_code,
            user=staff,
            reason=exception_reason,
            metadata={"distance_m": dist},
            request=request,
        )

    queue_notification(
        recipient=registration.participant,
        event=registration.event,
        notification_type="checkin_confirmed",
        subject=f"Checked In: {registration.event.title}",
        body=f"Your check-in ({att.attendance_code}) for '{registration.event.title}' is confirmed.",
    )
    _broadcast_checkin_update(
        registration.event_id,
        {
            "type": "checkin",
            "attendance_code": att.attendance_code,
            "participant_name": registration.participant.full_name,
            "method": method,
            "checked_in_at": now.isoformat(),
        },
    )
    return att


def perform_qr_checkin(
    *,
    raw_token: str,
    event_id: int,
    staff,
    latitude: float | None = None,
    longitude: float | None = None,
    accuracy_m: float | None = None,
    approve_geo_exception: bool = False,
    exception_reason: str = "",
    request=None,
) -> EventAttendance:
    event = Event.objects.select_related("venue").filter(pk=event_id).first()
    if not event:
        raise ValidationError({"event": "Event not found."})

    _check_staff_event_scope(staff, event)

    if event.status == Event.STATUS_CANCELLED:
        CheckInAttempt.objects.create(event=event, staff=staff, method="qr", result=CheckInAttempt.RES_CANCELLED_EVENT)
        raise ValidationError({"event": "Cannot check in: event has been cancelled."})

    token_hash = hash_qr_token(raw_token)
    qs = QRToken.objects.select_related("ticket", "registration", "registration__participant").filter(token_hash=token_hash)
    if connection.vendor != "sqlite":
        qs = qs.select_for_update()
    qr = qs.first()

    if not qr:
        CheckInAttempt.objects.create(event=event, staff=staff, method="qr", result=CheckInAttempt.RES_INVALID_QR, reason="Unknown token")
        log_audit_event(action="checkin_invalid_qr", entity="checkin", entity_id=event.event_code, result=AuditLog.RESULT_REJECTED, user=staff, request=request)
        raise ValidationError({"token": "Invalid or unrecognized QR token."})

    if qr.ticket.event_id != event.id:
        CheckInAttempt.objects.create(event=event, ticket=qr.ticket, participant=qr.ticket.participant, staff=staff, method="qr", result=CheckInAttempt.RES_INVALID_QR, reason="Wrong event")
        raise ValidationError({"token": "This QR ticket does not belong to the selected event."})

    if qr.status == QRToken.STATUS_USED or qr.ticket.status == Ticket.STATUS_USED:
        CheckInAttempt.objects.create(event=event, ticket=qr.ticket, participant=qr.ticket.participant, staff=staff, method="qr", result=CheckInAttempt.RES_DUPLICATE, reason="QR already used")
        log_audit_event(action="checkin_duplicate_rejected", entity="ticket", entity_id=qr.ticket.ticket_code, result=AuditLog.RESULT_REJECTED, user=staff, request=request)
        raise ValidationError({"duplicate": "This ticket has already been used for check-in."})

    if qr.status == QRToken.STATUS_REVOKED or qr.ticket.status in {Ticket.STATUS_REVOKED, Ticket.STATUS_CANCELLED}:
        CheckInAttempt.objects.create(event=event, ticket=qr.ticket, participant=qr.ticket.participant, staff=staff, method="qr", result=CheckInAttempt.RES_REVOKED_TICKET)
        raise ValidationError({"token": "This ticket or QR token has been revoked."})

    if qr.status == QRToken.STATUS_EXPIRED or (qr.expires_at and timezone.now() > qr.expires_at):
        CheckInAttempt.objects.create(event=event, ticket=qr.ticket, participant=qr.ticket.participant, staff=staff, method="qr", result=CheckInAttempt.RES_EXPIRED_TICKET)
        raise ValidationError({"token": "This QR ticket has expired."})

    reg = qr.registration
    if reg.status != Registration.STATUS_APPROVED:
        CheckInAttempt.objects.create(event=event, ticket=qr.ticket, participant=reg.participant, staff=staff, method="qr", result=CheckInAttempt.RES_NOT_APPROVED)
        raise ValidationError({"registration": "Registration is not approved for check-in."})

    try:
        ver_status, dist, exc_reason = _validate_geolocation(
            event=event,
            lat=latitude,
            lon=longitude,
            accuracy_m=accuracy_m,
            approve_exception=approve_geo_exception,
            exception_reason=exception_reason,
            staff=staff,
        )
    except ValidationError as exc:
        CheckInAttempt.objects.create(
            event=event,
            ticket=qr.ticket,
            participant=reg.participant,
            staff=staff,
            method="qr",
            result=CheckInAttempt.RES_GEO_FAILED,
            reason=str(exc.detail),
            latitude=latitude,
            longitude=longitude,
            accuracy_m=accuracy_m,
        )
        raise

    with transaction.atomic():
        return _record_attendance_atomic(
            registration=reg,
            ticket=qr.ticket,
            qr_token=qr,
            staff=staff,
            method=EventAttendance.METHOD_QR,
            ver_status=ver_status,
            lat=latitude,
            lon=longitude,
            accuracy_m=accuracy_m,
            dist=dist,
            exception_reason=exc_reason,
            request=request,
        )


@transaction.atomic
def perform_manual_checkin(
    *,
    event_id: int,
    registration_id: int,
    staff,
    reason: str = "Manual desk verification",
    latitude: float | None = None,
    longitude: float | None = None,
    approve_geo_exception: bool = False,
    exception_reason: str = "",
    request=None,
) -> EventAttendance:
    reg = Registration.objects.select_related("event", "event__venue", "participant").filter(
        pk=registration_id, event_id=event_id
    ).first()
    if not reg:
        raise ValidationError({"registration": "Registration not found for this event."})

    _check_staff_event_scope(staff, reg.event)

    if reg.event.status == Event.STATUS_CANCELLED:
        raise ValidationError({"event": "Cannot check in: event has been cancelled."})
    if reg.status != Registration.STATUS_APPROVED:
        raise ValidationError({"registration": "Participant registration is not approved."})

    ver_status, dist, exc_reason = _validate_geolocation(
        event=reg.event,
        lat=latitude,
        lon=longitude,
        accuracy_m=None,
        approve_exception=approve_geo_exception,
        exception_reason=exception_reason or reason,
        staff=staff,
    )
    active_ticket = Ticket.objects.filter(registration=reg, status=Ticket.STATUS_ACTIVE).first()
    active_qr = active_ticket.qr_tokens.filter(status=QRToken.STATUS_ACTIVE).first() if active_ticket else None

    return _record_attendance_atomic(
        registration=reg,
        ticket=active_ticket,
        qr_token=active_qr,
        staff=staff,
        method=EventAttendance.METHOD_MANUAL,
        ver_status=ver_status,
        lat=latitude,
        lon=longitude,
        accuracy_m=None,
        dist=dist,
        exception_reason=exc_reason or reason,
        request=request,
    )


@transaction.atomic
def request_checkin_otp(*, participant, event_id: int, channel: str = CheckInOTP.CHANNEL_EMAIL, request=None) -> tuple[CheckInOTP, str | None]:
    event = Event.objects.filter(pk=event_id).first()
    if not event or event.status == Event.STATUS_CANCELLED:
        raise ValidationError({"event": "Event not available for OTP check-in."})

    reg = Registration.objects.filter(participant=participant, event=event, status=Registration.STATUS_APPROVED).first()
    if not reg:
        raise ValidationError({"registration": "You do not have an approved registration for this event."})

    now = timezone.now()
    latest = CheckInOTP.objects.filter(participant=participant, event=event, used_at__isnull=True).order_by("-created_at").first()
    if latest:
        if latest.locked_until and now < latest.locked_until:
            raise ValidationError({"otp": "OTP verification is temporarily locked due to repeated failed attempts."})
        elapsed = (now - latest.last_sent_at).total_seconds()
        if elapsed < CheckInOTP.RESEND_COOLDOWN_SECONDS:
            wait = int(CheckInOTP.RESEND_COOLDOWN_SECONDS - elapsed)
            raise ValidationError({"otp": f"Please wait {wait}s before requesting another OTP."})
        # Invalidate previous active OTP
        latest.used_at = now
        latest.save(update_fields=["used_at", "updated_at"])

    raw_otp = f"{secrets.randbelow(1000000):06d}"
    delivery_status = "queued_demo" if getattr(settings, "INTEGRATION_DEMO_MODE", True) else "pending_dispatch"
    otp_obj = CheckInOTP.objects.create(
        participant=participant,
        event=event,
        channel=channel,
        otp_hash=make_password(raw_otp),
        expires_at=now + timedelta(minutes=CheckInOTP.OTP_EXPIRY_MINUTES),
        last_sent_at=now,
        delivery_status=delivery_status,
    )

    # Queue notification without logging the raw OTP in AuditLog or application logs
    queue_notification(
        recipient=participant,
        event=event,
        notification_type="checkin_otp_issued",
        subject=f"Check-In OTP for {event.title}",
        body="A 6-digit check-in OTP was issued (valid for 5 minutes).",
        channel=channel,
    )
    log_audit_event(
        action="checkin_otp_requested",
        entity="checkin_otp",
        entity_id=event.event_code,
        user=participant,
        metadata={"channel": channel, "delivery_status": delivery_status},
        request=request,
    )
    # Never expose OTP in production API responses
    exposed_demo_otp = raw_otp if (settings.DEBUG and getattr(settings, "INTEGRATION_DEMO_MODE", True)) else None
    return otp_obj, exposed_demo_otp


def verify_checkin_otp(
    *,
    participant,
    event_id: int,
    raw_otp: str,
    staff=None,
    latitude: float | None = None,
    longitude: float | None = None,
    request=None,
) -> EventAttendance:
    now = timezone.now()
    otp_obj = CheckInOTP.objects.filter(participant=participant, event_id=event_id, used_at__isnull=True).order_by("-created_at").first()
    if not otp_obj:
        raise ValidationError({"otp": "No active OTP found. Please request a new OTP."})

    if otp_obj.locked_until and now < otp_obj.locked_until:
        raise ValidationError({"otp": "Account is temporarily locked due to too many failed OTP attempts."})

    if now > otp_obj.expires_at:
        raise ValidationError({"otp": "OTP has expired (5-minute limit). Please request a new one."})

    if not check_password((raw_otp or "").strip(), otp_obj.otp_hash):
        otp_obj.failed_attempts += 1
        if otp_obj.failed_attempts >= CheckInOTP.MAX_FAILED_ATTEMPTS:
            otp_obj.locked_until = now + timedelta(minutes=CheckInOTP.LOCKOUT_MINUTES)
        otp_obj.save(update_fields=["failed_attempts", "locked_until", "updated_at"])

        CheckInAttempt.objects.create(
            event_id=event_id,
            participant=participant,
            staff=staff,
            method="otp",
            result=CheckInAttempt.RES_OTP_FAILED,
            reason=f"Invalid OTP (attempt {otp_obj.failed_attempts})",
        )
        log_audit_event(
            action="checkin_otp_failed",
            entity="checkin_otp",
            entity_id=str(event_id),
            result=AuditLog.RESULT_REJECTED,
            user=participant,
            metadata={"failed_attempts": otp_obj.failed_attempts},
            request=request,
        )
        raise ValidationError({"otp": "Invalid OTP code."})

    with transaction.atomic():
        otp_obj.used_at = now
        otp_obj.save(update_fields=["used_at", "updated_at"])

        reg = Registration.objects.select_related("event", "event__venue", "participant").get(
            participant=participant, event_id=event_id, status=Registration.STATUS_APPROVED
        )
        ver_status, dist, exc_reason = _validate_geolocation(
            event=reg.event,
            lat=latitude,
            lon=longitude,
            accuracy_m=None,
            approve_exception=False,
            exception_reason="",
            staff=staff,
        )
        active_ticket = Ticket.objects.filter(registration=reg, status=Ticket.STATUS_ACTIVE).first()
        active_qr = active_ticket.qr_tokens.filter(status=QRToken.STATUS_ACTIVE).first() if active_ticket else None

        return _record_attendance_atomic(
            registration=reg,
            ticket=active_ticket,
            qr_token=active_qr,
            staff=staff or participant,
            method=EventAttendance.METHOD_OTP,
            ver_status=ver_status,
            lat=latitude,
            lon=longitude,
            accuracy_m=None,
            dist=dist,
            exception_reason=exc_reason,
            request=request,
        )
