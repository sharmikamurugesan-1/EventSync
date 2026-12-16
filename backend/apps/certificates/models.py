import secrets
from django.conf import settings
from django.db import models
from django.db.models import Q
from apps.core.models import TimeStampedModel, generate_code


def default_cert_number() -> str:
    return generate_code("CERT")


def default_verification_code() -> str:
    return f"EVS-CERT-{secrets.token_hex(6).upper()}"


class CertificateTemplate(TimeStampedModel):
    TYPE_PARTICIPATION = "participation"
    TYPE_VOLUNTEER = "volunteer"
    TYPE_SPEAKER = "speaker"
    TYPE_ORGANISER = "organiser"
    TYPE_CHOICES = [
        (TYPE_PARTICIPATION, "Participation Certificate"),
        (TYPE_VOLUNTEER, "Volunteer Certificate"),
        (TYPE_SPEAKER, "Speaker Certificate"),
        (TYPE_ORGANISER, "Organiser Certificate"),
    ]

    event = models.ForeignKey("events.Event", on_delete=models.CASCADE, related_name="certificate_templates")
    name = models.CharField(max_length=160)
    certificate_type = models.CharField(max_length=24, choices=TYPE_CHOICES, default=TYPE_PARTICIPATION)
    title = models.CharField(max_length=200, default="Certificate of Participation")
    organiser_name = models.CharField(max_length=140, blank=True, default="")
    signatory_name = models.CharField(max_length=140)
    signatory_designation = models.CharField(max_length=140, default="Event Organizer")
    custom_text = models.TextField(blank=True, default="")

    # Eligibility rules
    require_approved_registration = models.BooleanField(default=True)
    require_event_attendance = models.BooleanField(default=True)
    min_attendance_percentage = models.PositiveIntegerField(default=0)
    require_shift_completion = models.BooleanField(default=False)
    require_organiser_approval = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    def __str__(self) -> str:
        return f"{self.title} ({self.event.event_code})"


class Certificate(TimeStampedModel):
    STATUS_ELIGIBLE = "eligible"
    STATUS_NOT_ELIGIBLE = "not_eligible"
    STATUS_PENDING_APPROVAL = "pending_approval"
    STATUS_ISSUED = "issued"
    STATUS_REVOKED = "revoked"
    STATUS_CHOICES = [
        (STATUS_ELIGIBLE, "Eligible"),
        (STATUS_NOT_ELIGIBLE, "Not Eligible"),
        (STATUS_PENDING_APPROVAL, "Pending Approval"),
        (STATUS_ISSUED, "Issued"),
        (STATUS_REVOKED, "Revoked"),
    ]

    certificate_number = models.CharField(max_length=32, unique=True, default=default_cert_number, db_index=True)
    verification_code = models.CharField(max_length=32, unique=True, default=default_verification_code, db_index=True)
    template = models.ForeignKey(CertificateTemplate, on_delete=models.CASCADE, related_name="certificates")
    event = models.ForeignKey("events.Event", on_delete=models.CASCADE, related_name="certificates")
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="certificates"
    )
    status = models.CharField(max_length=24, choices=STATUS_CHOICES, default=STATUS_ISSUED, db_index=True)
    version = models.PositiveIntegerField(default=1)
    issued_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    revocation_reason = models.CharField(max_length=255, blank=True, default="")
    reissue_history = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["template", "recipient"],
                condition=Q(status__in=["issued", "pending_approval"]),
                name="uq_active_certificate_per_template_recipient",
            ),
        ]
