import csv
import io
import re
import threading
from datetime import timedelta
from django.contrib.auth import get_user_model
from django.db import IntegrityError, connection, transaction
from django.db.models import Max
from django.utils import timezone
from openpyxl import load_workbook
from rest_framework.exceptions import PermissionDenied, ValidationError
from apps.audit.models import AuditLog
from apps.audit.services import log_audit_event
from apps.events.models import Event
from apps.events.services import queue_notification
from apps.permissions.models import Role, UserRole
from apps.registrations.models import (
    ImportJob,
    Registration,
    RegistrationAnswer,
    RegistrationQuestion,
    WaitlistEntry,
)

User = get_user_model()
_SQLITE_WRITE_LOCK = threading.Lock()


def _lock_event_row(event_id: int) -> Event:
    """Acquire row-level lock on PostgreSQL (`SELECT ... FOR UPDATE`),
    or immediate write lock escalation on SQLite.
    """
    if connection.vendor == "sqlite":
        # SQLite lacks SELECT FOR UPDATE; perform an immediate write touch to serialize concurrent transactions
        Event.objects.filter(pk=event_id).update(updated_at=timezone.now())
        event = Event.objects.filter(pk=event_id).first()
    else:
        event = Event.objects.select_for_update().filter(pk=event_id).first()

    if not event:
        raise ValidationError({"event": "Event not found."})
    return event


def _validate_and_save_answers(event: Event, registration: Registration, answers_payload: dict | list | None) -> None:
    questions = list(event.registration_questions.all())
    if not questions:
        return

    # Normalize payload into {question_id: value}
    answer_map: dict[int, object] = {}
    if isinstance(answers_payload, dict):
        for k, v in answers_payload.items():
            try:
                answer_map[int(k)] = v
            except (TypeError, ValueError):
                raise ValidationError({"answers": f"Invalid question identifier: {k}"})
    elif isinstance(answers_payload, list):
        for item in answers_payload:
            if isinstance(item, dict) and "question_id" in item:
                answer_map[int(item["question_id"])] = item.get("value")

    for q in questions:
        val = answer_map.get(q.id)
        is_empty = val is None or val == "" or val == []
        if q.is_required and is_empty:
            raise ValidationError({"answers": f"Question '{q.label}' is required."})
        if is_empty:
            continue

        if q.field_type == RegistrationQuestion.TYPE_NUMBER:
            try:
                float(val)
            except (TypeError, ValueError):
                raise ValidationError({"answers": f"Question '{q.label}' expects a number."})
        elif q.field_type == RegistrationQuestion.TYPE_EMAIL:
            if not isinstance(val, str) or not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", val.strip()):
                raise ValidationError({"answers": f"Question '{q.label}' expects a valid email address."})
        elif q.field_type in {RegistrationQuestion.TYPE_DROPDOWN, RegistrationQuestion.TYPE_SINGLE_CHOICE}:
            if q.options and val not in q.options:
                raise ValidationError({"answers": f"Invalid option for '{q.label}'."})
        elif q.field_type == RegistrationQuestion.TYPE_MULTIPLE_CHOICE:
            if not isinstance(val, list) or (q.options and any(v not in q.options for v in val)):
                raise ValidationError({"answers": f"Invalid selection for '{q.label}'."})

        RegistrationAnswer.objects.update_or_create(
            registration=registration,
            question=q,
            defaults={"answer_value": val},
        )


def _allocated_seat_count(event: Event) -> int:
    approved = Registration.objects.filter(event=event, status=Registration.STATUS_APPROVED).count()
    active_offers = WaitlistEntry.objects.filter(event=event, status=WaitlistEntry.STATUS_OFFERED).count()
    return approved + active_offers


def register_participant(
    *,
    participant: User,
    event_id: int,
    answers: dict | list | None = None,
    source: str = Registration.SOURCE_PUBLIC,
    actor: User | None = None,
    request=None,
) -> Registration:
    if connection.vendor == "sqlite":
        with _SQLITE_WRITE_LOCK:
            return _register_participant_tx(
                participant=participant,
                event_id=event_id,
                answers=answers,
                source=source,
                actor=actor,
                request=request,
            )
    return _register_participant_tx(
        participant=participant,
        event_id=event_id,
        answers=answers,
        source=source,
        actor=actor,
        request=request,
    )


@transaction.atomic
def _register_participant_tx(
    *,
    participant: User,
    event_id: int,
    answers: dict | list | None = None,
    source: str = Registration.SOURCE_PUBLIC,
    actor: User | None = None,
    request=None,
) -> Registration:
    event = _lock_event_row(event_id)

    if event.status != Event.STATUS_PUBLISHED:
        raise ValidationError({"event": f"Event is not open for registration (status: {event.status})."})

    now = timezone.now()
    if event.registration_open_at and now < event.registration_open_at:
        raise ValidationError({"event": "Registration has not opened yet for this event."})
    if event.registration_close_at and now > event.registration_close_at:
        raise ValidationError({"event": "The registration window for this event has closed."})

    if not participant.is_email_verified:
        raise ValidationError({"email": "Email verification is mandatory before registration confirmation."})

    # Duplicate active registration check
    existing = Registration.objects.filter(
        participant=participant,
        event=event,
        status__in=Registration.ACTIVE_STATUSES,
    ).first()
    if existing:
        log_audit_event(
            action="registration_duplicate_rejected",
            entity="registration",
            entity_id=existing.registration_code,
            result=AuditLog.RESULT_REJECTED,
            user=actor or participant,
            reason="Duplicate active registration",
            request=request,
        )
        raise ValidationError({"registration": "Participant already has an active registration for this event."})

    allocated = _allocated_seat_count(event)
    is_full = allocated >= event.max_capacity

    if is_full:
        if not event.waitlist_enabled:
            log_audit_event(
                action="registration_capacity_rejected",
                entity="event",
                entity_id=event.event_code,
                result=AuditLog.RESULT_REJECTED,
                user=actor or participant,
                reason="Event capacity full and waitlist disabled",
                request=request,
            )
            raise ValidationError({"capacity": "Event capacity is full and waitlist is disabled."})
        reg_status = Registration.STATUS_WAITLISTED
    elif event.requires_approval:
        reg_status = Registration.STATUS_PENDING_APPROVAL
    else:
        reg_status = Registration.STATUS_APPROVED

    try:
        reg = Registration.objects.create(
            participant=participant,
            event=event,
            organisation=event.organisation,
            status=reg_status,
            source=source,
            registered_by=actor,
            approved_by=(actor if reg_status == Registration.STATUS_APPROVED and actor else None),
            approved_at=(now if reg_status == Registration.STATUS_APPROVED else None),
        )
        _validate_and_save_answers(event, reg, answers)
    except IntegrityError:
        raise ValidationError({"registration": "Participant already has an active registration for this event."})

    if reg_status == Registration.STATUS_WAITLISTED:
        max_pos = WaitlistEntry.objects.filter(event=event).aggregate(m=Max("position"))["m"] or 0
        wl = WaitlistEntry.objects.create(
            event=event,
            registration=reg,
            participant=participant,
            position=max_pos + 1,
            status=WaitlistEntry.STATUS_WAITING,
            promotion_history=[{"event": "joined_waitlist", "position": max_pos + 1, "at": now.isoformat()}],
        )
        log_audit_event(
            action="waitlist_entry_created",
            entity="waitlist",
            entity_id=reg.registration_code,
            user=actor or participant,
            metadata={"position": wl.position, "event_code": event.event_code},
            request=request,
        )
        queue_notification(
            recipient=participant,
            event=event,
            notification_type="waitlist_entry",
            subject=f"Waitlisted: {event.title}",
            body=f"You are #{wl.position} on the waitlist for '{event.title}'.",
        )
    else:
        log_audit_event(
            action="registration_created",
            entity="registration",
            entity_id=reg.registration_code,
            user=actor or participant,
            metadata={"status": reg_status, "source": source, "event_code": event.event_code},
            request=request,
        )
        queue_notification(
            recipient=participant,
            event=event,
            notification_type="registration_received" if reg_status == Registration.STATUS_PENDING_APPROVAL else "registration_approved",
            subject=f"Registration {reg_status.replace('_', ' ').title()}: {event.title}",
            body=f"Your registration ({reg.registration_code}) for '{event.title}' is {reg_status.replace('_', ' ')}.",
        )
        if reg_status == Registration.STATUS_APPROVED:
            from apps.tickets.services import issue_ticket_for_registration

            issue_ticket_for_registration(reg, actor=actor, request=request)

    return reg


@transaction.atomic
def approve_registration(reg_id: int, actor: User, request=None) -> Registration:
    reg = Registration.objects.select_related("event", "participant").filter(pk=reg_id).first()
    if not reg:
        raise ValidationError({"registration": "Registration not found."})
    event = _lock_event_row(reg.event_id)

    if reg.status == Registration.STATUS_APPROVED:
        return reg
    if reg.status != Registration.STATUS_PENDING_APPROVAL:
        raise ValidationError({"status": f"Cannot approve registration in status '{reg.status}'."})

    if _allocated_seat_count(event) >= event.max_capacity:
        raise ValidationError({"capacity": "Cannot approve: event capacity is currently full."})

    reg.status = Registration.STATUS_APPROVED
    reg.approved_by = actor
    reg.approved_at = timezone.now()
    reg.save(update_fields=["status", "approved_by", "approved_at", "updated_at"])

    log_audit_event(
        action="registration_approved",
        entity="registration",
        entity_id=reg.registration_code,
        user=actor,
        metadata={"event_code": event.event_code},
        request=request,
    )
    queue_notification(
        recipient=reg.participant,
        event=event,
        notification_type="registration_approved",
        subject=f"Registration Approved: {event.title}",
        body=f"Your registration ({reg.registration_code}) for '{event.title}' has been approved.",
    )
    from apps.tickets.services import issue_ticket_for_registration

    issue_ticket_for_registration(reg, actor=actor, request=request)
    return reg


@transaction.atomic
def reject_registration(reg_id: int, actor: User, reason: str, request=None) -> Registration:
    if not reason or len(reason.strip()) < 3:
        raise ValidationError({"reason": "A rejection reason is required."})
    reg = Registration.objects.select_related("event", "participant").filter(pk=reg_id).first()
    if not reg:
        raise ValidationError({"registration": "Registration not found."})
    if reg.status not in {Registration.STATUS_PENDING_APPROVAL, Registration.STATUS_WAITLISTED}:
        raise ValidationError({"status": f"Cannot reject registration in status '{reg.status}'."})

    reg.status = Registration.STATUS_REJECTED
    reg.rejection_reason = reason.strip()
    reg.save(update_fields=["status", "rejection_reason", "updated_at"])

    if hasattr(reg, "waitlist_entry"):
        wl = reg.waitlist_entry
        wl.status = WaitlistEntry.STATUS_CANCELLED
        wl.save(update_fields=["status", "updated_at"])

    log_audit_event(
        action="registration_rejected",
        entity="registration",
        entity_id=reg.registration_code,
        result=AuditLog.RESULT_REJECTED,
        user=actor,
        reason=reason.strip(),
        request=request,
    )
    queue_notification(
        recipient=reg.participant,
        event=reg.event,
        notification_type="registration_rejected",
        subject=f"Registration Update: {reg.event.title}",
        body=f"Your registration ({reg.registration_code}) was rejected. Reason: {reason.strip()}",
    )
    return reg


@transaction.atomic
def cancel_registration(reg_id: int, actor: User, reason: str = "", request=None) -> Registration:
    reg = Registration.objects.select_related("event", "participant").filter(pk=reg_id).first()
    if not reg:
        raise ValidationError({"registration": "Registration not found."})

    if reg.participant_id != actor.id and not actor.has_role(Role.SUPER_ADMIN, Role.ADMIN, Role.ORGANIZER):
        raise PermissionDenied("You cannot cancel another participant's registration.")

    if reg.status in {Registration.STATUS_CANCELLED, Registration.STATUS_REJECTED, Registration.STATUS_EXPIRED}:
        raise ValidationError({"status": f"Registration is already {reg.status}."})

    was_approved = reg.status == Registration.STATUS_APPROVED
    event = _lock_event_row(reg.event_id)

    reg.status = Registration.STATUS_CANCELLED
    reg.cancelled_by = actor
    reg.cancelled_at = timezone.now()
    reg.cancellation_reason = reason.strip()
    reg.save(update_fields=["status", "cancelled_by", "cancelled_at", "cancellation_reason", "updated_at"])

    if hasattr(reg, "waitlist_entry") and reg.waitlist_entry.status in {
        WaitlistEntry.STATUS_WAITING,
        WaitlistEntry.STATUS_OFFERED,
    }:
        wl = reg.waitlist_entry
        wl.status = WaitlistEntry.STATUS_CANCELLED
        wl.save(update_fields=["status", "updated_at"])

    log_audit_event(
        action="registration_cancelled",
        entity="registration",
        entity_id=reg.registration_code,
        user=actor,
        reason=reason.strip(),
        request=request,
    )

    # If an approved seat was freed, promote the next eligible FIFO waitlist entry
    if was_approved and event.waitlist_enabled and event.status == Event.STATUS_PUBLISHED:
        promote_next_waitlist_entry(event.id, actor=actor, request=request)

    return reg


@transaction.atomic
def promote_next_waitlist_entry(event_id: int, actor: User | None = None, request=None) -> WaitlistEntry | None:
    """Idempotently promotes the earliest FIFO WAITING entry if a seat is available,
    assigning a fixed 12-hour confirmation deadline.
    """
    event = _lock_event_row(event_id)
    if event.status != Event.STATUS_PUBLISHED or not event.waitlist_enabled:
        return None

    if _allocated_seat_count(event) >= event.max_capacity:
        return None

    qs = WaitlistEntry.objects.filter(event=event, status=WaitlistEntry.STATUS_WAITING).order_by("position", "entry_at")
    if connection.vendor != "sqlite":
        qs = qs.select_for_update()
    next_entry = qs.first()
    if not next_entry:
        return None

    now = timezone.now()
    expires_at = now + timedelta(hours=WaitlistEntry.WAITLIST_CONFIRMATION_HOURS)

    history = list(next_entry.promotion_history or [])
    history.append({"event": "promoted_offer", "at": now.isoformat(), "expires_at": expires_at.isoformat()})

    next_entry.status = WaitlistEntry.STATUS_OFFERED
    next_entry.promoted_at = now
    next_entry.offer_expires_at = expires_at
    next_entry.promotion_history = history
    next_entry.save(update_fields=["status", "promoted_at", "offer_expires_at", "promotion_history", "updated_at"])

    log_audit_event(
        action="waitlist_promoted",
        entity="waitlist",
        entity_id=next_entry.registration.registration_code,
        user=actor,
        metadata={"position": next_entry.position, "expires_at": expires_at.isoformat()},
        request=request,
    )
    queue_notification(
        recipient=next_entry.participant,
        event=event,
        notification_type="waitlist_promotion",
        subject=f"Seat Offered (12h Deadline): {event.title}",
        body=f"A seat opened for '{event.title}'. Confirm within 12 hours before {expires_at.isoformat()}.",
    )
    return next_entry


@transaction.atomic
def confirm_waitlist_offer(waitlist_id: int, participant: User, request=None) -> Registration:
    qs = WaitlistEntry.objects.select_related("event", "registration").filter(pk=waitlist_id)
    if connection.vendor != "sqlite":
        qs = qs.select_for_update()
    entry = qs.first()
    if not entry:
        raise ValidationError({"waitlist": "Waitlist entry not found."})
    if entry.participant_id != participant.id:
        raise PermissionDenied("You cannot confirm another participant's waitlist offer.")
    if entry.status != WaitlistEntry.STATUS_OFFERED:
        raise ValidationError({"status": f"Waitlist offer is not active (status: {entry.status})."})

    now = timezone.now()
    if entry.offer_expires_at and now > entry.offer_expires_at:
        expire_waitlist_entry(entry, reason="Confirmation deadline (12 hours) passed", request=request)
        raise ValidationError({"waitlist": "Your 12-hour waitlist confirmation deadline has expired."})

    history = list(entry.promotion_history or [])
    history.append({"event": "confirmed", "at": now.isoformat()})
    entry.status = WaitlistEntry.STATUS_CONFIRMED
    entry.confirmed_at = now
    entry.promotion_history = history
    entry.save(update_fields=["status", "confirmed_at", "promotion_history", "updated_at"])

    reg = entry.registration
    reg.status = Registration.STATUS_APPROVED
    reg.approved_at = now
    reg.save(update_fields=["status", "approved_at", "updated_at"])

    log_audit_event(
        action="waitlist_offer_confirmed",
        entity="registration",
        entity_id=reg.registration_code,
        user=participant,
        request=request,
    )
    from apps.tickets.services import issue_ticket_for_registration

    issue_ticket_for_registration(reg, actor=participant, request=request)
    return reg


@transaction.atomic
def expire_waitlist_entry(entry: WaitlistEntry, reason: str = "12-hour deadline expired", request=None) -> WaitlistEntry:
    if entry.status != WaitlistEntry.STATUS_OFFERED:
        return entry
    now = timezone.now()
    history = list(entry.promotion_history or [])
    history.append({"event": "expired", "at": now.isoformat(), "reason": reason})

    entry.status = WaitlistEntry.STATUS_EXPIRED
    entry.expiration_reason = reason
    entry.promotion_history = history
    entry.save(update_fields=["status", "expiration_reason", "promotion_history", "updated_at"])

    reg = entry.registration
    reg.status = Registration.STATUS_EXPIRED
    reg.save(update_fields=["status", "updated_at"])

    log_audit_event(
        action="waitlist_offer_expired",
        entity="waitlist",
        entity_id=reg.registration_code,
        reason=reason,
    )
    queue_notification(
        recipient=entry.participant,
        event=entry.event,
        notification_type="waitlist_expiration",
        subject=f"Waitlist Offer Expired: {entry.event.title}",
        body=f"Your 12-hour seat offer for '{entry.event.title}' expired.",
    )
    promote_next_waitlist_entry(entry.event_id, request=request)
    return entry


def expire_stale_waitlist_offers() -> int:
    now = timezone.now()
    stale_ids = list(
        WaitlistEntry.objects.filter(
            status=WaitlistEntry.STATUS_OFFERED, offer_expires_at__lt=now
        ).values_list("id", flat=True)
    )
    count = 0
    for wid in stale_ids:
        entry = WaitlistEntry.objects.filter(pk=wid, status=WaitlistEntry.STATUS_OFFERED).first()
        if entry:
            expire_waitlist_entry(entry)
            count += 1
    return count


def process_bulk_import(*, event: Event, uploaded_file, actor: User, request=None) -> ImportJob:
    file_name = uploaded_file.name
    lower_name = file_name.lower()
    if not (lower_name.endswith(".csv") or lower_name.endswith(".xlsx")):
        raise ValidationError({"file": "Only .csv and .xlsx files are supported."})

    rows: list[dict[str, str]] = []
    headers: list[str] = []

    if lower_name.endswith(".csv"):
        raw = uploaded_file.read().decode("utf-8-sig", errors="replace")
        reader = csv.DictReader(io.StringIO(raw))
        headers = [h.strip().lower() for h in (reader.fieldnames or [])]
        for row in reader:
            rows.append({(k or "").strip().lower(): (v or "").strip() for k, v in row.items()})
    else:
        wb = load_workbook(uploaded_file, read_only=True, data_only=True)
        ws = wb.active
        all_rows = list(ws.iter_rows(values_only=True))
        if all_rows:
            headers = [str(c or "").strip().lower() for c in all_rows[0]]
            for r in all_rows[1:]:
                row_dict = {}
                for idx, h in enumerate(headers):
                    val = r[idx] if idx < len(r) else ""
                    row_dict[h] = str(val or "").strip()
                rows.append(row_dict)

    required_headers = {"full_name", "email"}
    if not required_headers.issubset(set(headers)):
        raise ValidationError(
            {"file": "Missing required headers. File must contain 'full_name' and 'email' columns."}
        )

    part_role, _ = Role.objects.get_or_create(name=Role.PARTICIPANT)
    total = len(rows)
    success = 0
    failed = 0
    duplicates = 0
    invalid = 0
    errors: list[dict] = []

    for idx, row in enumerate(rows, start=2):
        full_name = row.get("full_name", "")
        email = row.get("email", "").lower()
        phone = row.get("phone", "")

        if len(full_name) < 2 or not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
            failed += 1
            invalid += 1
            errors.append({"row": idx, "email": email, "error": "Invalid full_name or email format."})
            continue

        user = User.objects.filter(email=email).first()
        if not user:
            user = User.objects.create_user(
                email=email,
                full_name=full_name,
                phone=phone,
                password=None,
                organisation=event.organisation,
                is_email_verified=True,
            )
            user.set_unusable_password()
            user.save(update_fields=["password"])
            UserRole.objects.get_or_create(user=user, role=part_role, organisation=event.organisation)
        elif not user.is_email_verified:
            user.is_email_verified = True
            user.save(update_fields=["is_email_verified", "updated_at"])

        try:
            register_participant(
                participant=user,
                event_id=event.id,
                source=Registration.SOURCE_CSV_IMPORT,
                actor=actor,
                request=request,
            )
            success += 1
        except ValidationError as exc:
            failed += 1
            detail_str = str(exc.detail)
            if "already has an active registration" in detail_str.lower():
                duplicates += 1
            errors.append({"row": idx, "email": email, "error": detail_str})

    job = ImportJob.objects.create(
        event=event,
        uploaded_by=actor,
        file_name=file_name,
        status=ImportJob.STATUS_COMPLETED,
        total_rows=total,
        successful_rows=success,
        failed_rows=failed,
        duplicate_rows=duplicates,
        invalid_rows=invalid,
        error_report=errors,
    )
    log_audit_event(
        action="bulk_registration_import",
        entity="import_job",
        entity_id=job.job_code,
        user=actor,
        metadata={"event_code": event.event_code, "total": total, "success": success, "failed": failed},
        request=request,
    )
    return job
