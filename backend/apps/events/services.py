from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError
from apps.audit.models import AuditLog
from apps.audit.services import log_audit_event
from apps.events.models import Event, NotificationOutbox
from apps.permissions.models import EventAssignment, Role


def queue_notification(
    *,
    recipient,
    notification_type: str,
    subject: str,
    body: str,
    event: Event | None = None,
    channel: str = "in_app",
    metadata: dict | None = None,
) -> NotificationOutbox:
    status_val = (
        NotificationOutbox.STATUS_QUEUED_DEMO
        if getattr(settings, "INTEGRATION_DEMO_MODE", True)
        else NotificationOutbox.STATUS_PENDING_DISPATCH
    )
    return NotificationOutbox.objects.create(
        event=event,
        recipient=recipient,
        notification_type=notification_type,
        subject=subject,
        body=body,
        channel=channel,
        delivery_status=status_val,
        metadata=metadata or {"demo_mode": getattr(settings, "INTEGRATION_DEMO_MODE", True)},
    )


def _assert_transition(event: Event, target_status: str) -> None:
    if not event.can_transition_to(target_status):
        raise ValidationError(
            {"status": f"Invalid lifecycle transition from '{event.status}' to '{target_status}'."}
        )


def submit_event_for_approval(event: Event, actor, request=None) -> Event:
    _assert_transition(event, Event.STATUS_PENDING_APPROVAL)
    event.status = Event.STATUS_PENDING_APPROVAL
    event.updated_by = actor
    event.save(update_fields=["status", "updated_by", "updated_at"])
    log_audit_event(
        action="event_submitted_for_approval",
        entity="event",
        entity_id=event.event_code,
        user=actor,
        request=request,
    )
    return event


def approve_event(event: Event, actor, notes: str = "", request=None) -> Event:
    if not actor.has_role(Role.SUPER_ADMIN, Role.ADMIN):
        raise PermissionDenied("Only Admin or Super Admin can approve events.")
    _assert_transition(event, Event.STATUS_PUBLISHED)
    event.status = Event.STATUS_PUBLISHED
    event.approved_by = actor
    event.approved_at = timezone.now()
    event.approval_notes = notes
    event.updated_by = actor
    event.save(update_fields=["status", "approved_by", "approved_at", "approval_notes", "updated_by", "updated_at"])
    log_audit_event(
        action="event_approved",
        entity="event",
        entity_id=event.event_code,
        user=actor,
        reason=notes,
        request=request,
    )
    queue_notification(
        recipient=event.organiser,
        event=event,
        notification_type="event_approved",
        subject=f"Event Approved: {event.title}",
        body=f"Your event '{event.title}' ({event.event_code}) has been approved and published.",
    )
    return event


def reject_event(event: Event, actor, reason: str, request=None) -> Event:
    if not actor.has_role(Role.SUPER_ADMIN, Role.ADMIN):
        raise PermissionDenied("Only Admin or Super Admin can reject events.")
    if not reason or len(reason.strip()) < 3:
        raise ValidationError({"reason": "A rejection reason is required."})
    _assert_transition(event, Event.STATUS_DRAFT)
    event.status = Event.STATUS_DRAFT
    event.approval_notes = reason.strip()
    event.updated_by = actor
    event.save(update_fields=["status", "approval_notes", "updated_by", "updated_at"])
    log_audit_event(
        action="event_rejected",
        entity="event",
        entity_id=event.event_code,
        result=AuditLog.RESULT_REJECTED,
        user=actor,
        reason=reason.strip(),
        request=request,
    )
    queue_notification(
        recipient=event.organiser,
        event=event,
        notification_type="event_rejected",
        subject=f"Event Returned for Revision: {event.title}",
        body=f"Your event '{event.title}' was returned to draft. Reason: {reason.strip()}",
    )
    return event


def publish_event(event: Event, actor, request=None) -> Event:
    # Events requiring approval cannot be directly published by non-Admin
    if event.requires_approval and not actor.has_role(Role.SUPER_ADMIN, Role.ADMIN):
        raise PermissionDenied("This event requires Admin approval before publishing.")
    _assert_transition(event, Event.STATUS_PUBLISHED)
    event.status = Event.STATUS_PUBLISHED
    event.updated_by = actor
    event.save(update_fields=["status", "updated_by", "updated_at"])
    log_audit_event(
        action="event_published",
        entity="event",
        entity_id=event.event_code,
        user=actor,
        request=request,
    )
    return event


def transition_event_status(event: Event, target_status: str, actor, action_name: str, request=None) -> Event:
    _assert_transition(event, target_status)
    event.status = target_status
    event.updated_by = actor
    event.save(update_fields=["status", "updated_by", "updated_at"])
    log_audit_event(
        action=action_name,
        entity="event",
        entity_id=event.event_code,
        user=actor,
        metadata={"new_status": target_status},
        request=request,
    )
    return event


@transaction.atomic
def cancel_event(event: Event, actor, reason: str, request=None) -> Event:
    if not reason or len(reason.strip()) < 5:
        raise ValidationError({"reason": "A cancellation reason (min 5 characters) is required."})
    _assert_transition(event, Event.STATUS_CANCELLED)

    event.status = Event.STATUS_CANCELLED
    event.cancellation_reason = reason.strip()
    event.cancelled_by = actor
    event.cancelled_at = timezone.now()
    event.updated_by = actor
    event.save(
        update_fields=[
            "status",
            "cancellation_reason",
            "cancelled_by",
            "cancelled_at",
            "updated_by",
            "updated_at",
        ]
    )

    # Invalidate active tickets and QR tokens for the cancelled event
    from apps.tickets.services import cancel_tickets_for_event

    cancelled_tickets = cancel_tickets_for_event(event)

    # Notify affected participants & assigned staff/volunteers (queued in outbox)
    from apps.registrations.models import Registration

    active_regs = Registration.objects.filter(
        event=event,
        status__in=[
            Registration.STATUS_APPROVED,
            Registration.STATUS_PENDING_APPROVAL,
            Registration.STATUS_WAITLISTED,
        ],
    ).select_related("participant")

    notified_user_ids = set()
    for reg in active_regs:
        if reg.participant_id not in notified_user_ids:
            notified_user_ids.add(reg.participant_id)
            queue_notification(
                recipient=reg.participant,
                event=event,
                notification_type="event_cancelled",
                subject=f"Event Cancelled: {event.title}",
                body=f"'{event.title}' has been cancelled. Reason: {event.cancellation_reason}",
            )

    assignments = EventAssignment.objects.filter(event_id=event.id).select_related("user")
    for asgn in assignments:
        if asgn.user_id not in notified_user_ids:
            notified_user_ids.add(asgn.user_id)
            queue_notification(
                recipient=asgn.user,
                event=event,
                notification_type="event_cancelled",
                subject=f"Assigned Event Cancelled: {event.title}",
                body=f"'{event.title}' has been cancelled by {actor.full_name}. Reason: {event.cancellation_reason}",
            )

    log_audit_event(
        action="event_cancelled",
        entity="event",
        entity_id=event.event_code,
        user=actor,
        reason=event.cancellation_reason,
        metadata={"notified_users_count": len(notified_user_ids)},
        request=request,
    )
    return event


@transaction.atomic
def clone_event(source: Event, actor, request=None) -> Event:
    cloned = Event.objects.create(
        title=f"{source.title} (Copy)",
        slug="",
        short_description=source.short_description,
        description=source.description,
        category=source.category,
        banner_image_url=source.banner_image_url,
        organisation=source.organisation,
        organiser=actor,
        venue=source.venue,
        event_type=source.event_type,
        event_format=source.event_format,
        start_datetime=source.start_datetime,
        end_datetime=source.end_datetime,
        registration_open_at=source.registration_open_at,
        registration_close_at=source.registration_close_at,
        max_capacity=source.max_capacity,
        rules=source.rules,
        requires_approval=source.requires_approval,
        waitlist_enabled=source.waitlist_enabled,
        geolocation_required=source.geolocation_required,
        geolocation_radius_m=source.geolocation_radius_m,
        certificate_enabled=source.certificate_enabled,
        certificate_min_attendance_pct=source.certificate_min_attendance_pct,
        status=Event.STATUS_DRAFT,
        created_by=actor,
        updated_by=actor,
    )
    EventAssignment.objects.get_or_create(
        user=actor, event_id=cloned.id, role_scope=Role.ORGANIZER, defaults={"assigned_by": actor}
    )
    log_audit_event(
        action="event_cloned",
        entity="event",
        entity_id=cloned.event_code,
        user=actor,
        metadata={"source_event_code": source.event_code},
        request=request,
    )
    return cloned
