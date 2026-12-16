from django.conf import settings
from django.utils import timezone
from apps.events.models import NotificationOutbox
from apps.notifications.models import (
    InAppNotification,
    NotificationDeliveryAttempt,
    NotificationPreference,
)


def get_or_create_preferences(user) -> NotificationPreference:
    prefs, _ = NotificationPreference.objects.get_or_create(user=user)
    return prefs


def dispatch_outbox_item(outbox_id: int, attempt_number: int = 1) -> NotificationDeliveryAttempt:
    outbox = NotificationOutbox.objects.select_related("recipient", "event").get(pk=outbox_id)
    prefs = get_or_create_preferences(outbox.recipient)

    # Always create in-app notification if enabled
    if prefs.in_app_enabled and attempt_number == 1:
        InAppNotification.objects.create(
            user=outbox.recipient,
            event=outbox.event,
            title=outbox.subject,
            message=outbox.body,
            category=outbox.notification_type,
        )

    demo_mode = getattr(settings, "INTEGRATION_DEMO_MODE", True)
    if demo_mode:
        # Never claim real external delivery in demo mode
        outbox.delivery_status = NotificationOutbox.STATUS_QUEUED_DEMO
        outbox.save(update_fields=["delivery_status", "updated_at"])
        return NotificationDeliveryAttempt.objects.create(
            outbox=outbox,
            attempt_number=attempt_number,
            status=NotificationDeliveryAttempt.STATUS_QUEUED_DEMO,
            provider_reference="DEMO-OUTBOX-NO-EXTERNAL-SEND",
        )

    # Production provider abstraction hook (Email/SMS/WhatsApp)
    outbox.delivery_status = NotificationOutbox.STATUS_PENDING_DISPATCH
    outbox.save(update_fields=["delivery_status", "updated_at"])
    return NotificationDeliveryAttempt.objects.create(
        outbox=outbox,
        attempt_number=attempt_number,
        status=NotificationDeliveryAttempt.STATUS_FAILED,
        error_detail="External provider credentials not configured.",
    )
