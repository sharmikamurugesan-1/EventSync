from django.conf import settings
from django.db import models
from django.db.models import Q
from apps.core.models import TimeStampedModel, generate_code


def default_ticket_code() -> str:
    return generate_code("TKT")


class Ticket(TimeStampedModel):
    TYPE_STANDARD = "standard"
    TYPE_VIP = "vip"
    TYPE_SPEAKER = "speaker"
    TYPE_VOLUNTEER = "volunteer"
    TYPE_CHOICES = [
        (TYPE_STANDARD, "Standard"),
        (TYPE_VIP, "VIP"),
        (TYPE_SPEAKER, "Speaker"),
        (TYPE_VOLUNTEER, "Volunteer"),
    ]

    STATUS_PENDING = "pending"
    STATUS_ISSUED = "issued"
    STATUS_ACTIVE = "active"
    STATUS_USED = "used"
    STATUS_REVOKED = "revoked"
    STATUS_EXPIRED = "expired"
    STATUS_CANCELLED = "cancelled"
    STATUS_CHOICES = [
        (STATUS_PENDING, "Pending"),
        (STATUS_ISSUED, "Issued"),
        (STATUS_ACTIVE, "Active"),
        (STATUS_USED, "Used"),
        (STATUS_REVOKED, "Revoked"),
        (STATUS_EXPIRED, "Expired"),
        (STATUS_CANCELLED, "Cancelled"),
    ]

    ticket_code = models.CharField(max_length=24, unique=True, default=default_ticket_code, db_index=True)
    registration = models.ForeignKey(
        "registrations.Registration", on_delete=models.CASCADE, related_name="tickets"
    )
    event = models.ForeignKey("events.Event", on_delete=models.CASCADE, related_name="tickets")
    participant = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="tickets"
    )
    organisation = models.ForeignKey(
        "organisations.Organisation", on_delete=models.CASCADE, related_name="tickets"
    )
    ticket_type = models.CharField(max_length=24, choices=TYPE_CHOICES, default=TYPE_STANDARD)
    status = models.CharField(max_length=24, choices=STATUS_CHOICES, default=STATUS_ACTIVE, db_index=True)
    version = models.PositiveIntegerField(default=1)
    issued_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    revocation_reason = models.CharField(max_length=255, blank=True, default="")
    reissue_history = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["registration"],
                condition=Q(status__in=["pending", "issued", "active"]),
                name="uq_one_active_ticket_per_registration",
            ),
        ]
        indexes = [
            models.Index(fields=["event", "status"]),
            models.Index(fields=["participant", "status"]),
        ]

    def __str__(self) -> str:
        return f"{self.ticket_code} ({self.status})"


class QRToken(TimeStampedModel):
    STATUS_ACTIVE = "active"
    STATUS_USED = "used"
    STATUS_REVOKED = "revoked"
    STATUS_EXPIRED = "expired"
    STATUS_CHOICES = [
        (STATUS_ACTIVE, "Active"),
        (STATUS_USED, "Used"),
        (STATUS_REVOKED, "Revoked"),
        (STATUS_EXPIRED, "Expired"),
    ]

    ticket = models.ForeignKey(Ticket, on_delete=models.CASCADE, related_name="qr_tokens")
    registration = models.ForeignKey(
        "registrations.Registration", on_delete=models.CASCADE, related_name="qr_tokens"
    )
    token_hash = models.CharField(max_length=64, unique=True, db_index=True)
    token_prefix = models.CharField(max_length=16, db_index=True)
    # Encrypted opaque token (derived from SECRET_KEY) so owner can render QR/PDF without storing plaintext token
    encrypted_token = models.TextField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_ACTIVE, db_index=True)
    issued_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    used_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["ticket"],
                condition=Q(status="active"),
                name="uq_one_active_qr_per_ticket",
            ),
        ]

    def __str__(self) -> str:
        return f"QR-{self.token_prefix} ({self.status})"
