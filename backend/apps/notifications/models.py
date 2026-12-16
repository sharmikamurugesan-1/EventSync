from django.conf import settings
from django.db import models
from apps.core.models import TimeStampedModel


class NotificationTemplate(TimeStampedModel):
    CHANNEL_IN_APP = "in_app"
    CHANNEL_EMAIL = "email"
    CHANNEL_SMS = "sms"
    CHANNEL_WHATSAPP = "whatsapp"
    CHANNEL_CHOICES = [
        (CHANNEL_IN_APP, "In-App"),
        (CHANNEL_EMAIL, "Email"),
        (CHANNEL_SMS, "SMS"),
        (CHANNEL_WHATSAPP, "WhatsApp"),
    ]

    code = models.CharField(max_length=64, unique=True, db_index=True)
    name = models.CharField(max_length=140)
    channel = models.CharField(max_length=24, choices=CHANNEL_CHOICES, default=CHANNEL_EMAIL)
    subject_template = models.CharField(max_length=200)
    body_template = models.TextField()
    is_active = models.BooleanField(default=True)

    def __str__(self) -> str:
        return f"{self.code} ({self.channel})"


class NotificationPreference(TimeStampedModel):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notification_preference"
    )
    in_app_enabled = models.BooleanField(default=True)
    email_enabled = models.BooleanField(default=True)
    sms_enabled = models.BooleanField(default=False)
    whatsapp_enabled = models.BooleanField(default=False)
    event_reminders = models.BooleanField(default=True)
    volunteer_reminders = models.BooleanField(default=True)
    marketing_consent = models.BooleanField(default=False)

    def __str__(self) -> str:
        return f"Prefs({self.user.email})"


class InAppNotification(TimeStampedModel):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="in_app_notifications"
    )
    event = models.ForeignKey("events.Event", on_delete=models.SET_NULL, null=True, blank=True)
    title = models.CharField(max_length=180)
    message = models.TextField()
    category = models.CharField(max_length=48, default="system", db_index=True)
    is_read = models.BooleanField(default=False, db_index=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["user", "is_read"]),
        ]


class NotificationDeliveryAttempt(TimeStampedModel):
    STATUS_QUEUED_DEMO = "queued_demo"
    STATUS_DELIVERED = "delivered"
    STATUS_FAILED = "failed"
    STATUS_RETRYING = "retrying"

    outbox = models.ForeignKey(
        "events.NotificationOutbox", on_delete=models.CASCADE, related_name="delivery_attempts"
    )
    attempt_number = models.PositiveIntegerField(default=1)
    status = models.CharField(max_length=24, default=STATUS_QUEUED_DEMO, db_index=True)
    provider_reference = models.CharField(max_length=120, blank=True, default="")
    error_detail = models.TextField(blank=True, default="")
    attempted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-attempted_at"]
