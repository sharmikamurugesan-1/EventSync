from django.conf import settings
from django.db import models
from apps.core.models import TimeStampedModel


class CheckInAttempt(TimeStampedModel):
    RES_SUCCESS = "success"
    RES_DUPLICATE = "duplicate"
    RES_INVALID_QR = "invalid_qr"
    RES_REVOKED_TICKET = "revoked_ticket"
    RES_EXPIRED_TICKET = "expired_ticket"
    RES_CANCELLED_EVENT = "cancelled_event"
    RES_NOT_APPROVED = "not_approved"
    RES_OUTSIDE_WINDOW = "outside_window"
    RES_GEO_FAILED = "geo_failed"
    RES_OTP_FAILED = "otp_failed"

    event = models.ForeignKey("events.Event", on_delete=models.CASCADE, null=True, blank=True, related_name="checkin_attempts")
    ticket = models.ForeignKey("tickets.Ticket", on_delete=models.SET_NULL, null=True, blank=True)
    participant = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="checkin_attempts"
    )
    staff = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="staff_checkin_attempts"
    )
    method = models.CharField(max_length=20, default="qr")
    result = models.CharField(max_length=32, db_index=True)
    reason = models.CharField(max_length=255, blank=True, default="")
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    accuracy_m = models.FloatField(null=True, blank=True)
    distance_m = models.FloatField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["event", "result"]),
        ]


class CheckInOTP(TimeStampedModel):
    CHANNEL_EMAIL = "email"
    CHANNEL_SMS = "sms"
    CHANNEL_CHOICES = [
        (CHANNEL_EMAIL, "Email OTP"),
        (CHANNEL_SMS, "SMS OTP"),
    ]

    OTP_EXPIRY_MINUTES = 5
    RESEND_COOLDOWN_SECONDS = 60
    MAX_FAILED_ATTEMPTS = 5
    LOCKOUT_MINUTES = 15

    participant = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="checkin_otps"
    )
    event = models.ForeignKey("events.Event", on_delete=models.CASCADE, related_name="checkin_otps")
    channel = models.CharField(max_length=16, choices=CHANNEL_CHOICES, default=CHANNEL_EMAIL)
    otp_hash = models.CharField(max_length=128)
    expires_at = models.DateTimeField(db_index=True)
    last_sent_at = models.DateTimeField()
    failed_attempts = models.PositiveIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)
    used_at = models.DateTimeField(null=True, blank=True)
    delivery_status = models.CharField(max_length=32, default="queued_demo")

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["participant", "event", "used_at"]),
        ]
