from django.conf import settings
from django.db import models
from django.db.models import Q
from apps.core.models import TimeStampedModel, generate_code


def default_reg_code() -> str:
    return generate_code("REG")


def default_import_code() -> str:
    return generate_code("IMP")


class RegistrationQuestion(TimeStampedModel):
    TYPE_SHORT_TEXT = "short_text"
    TYPE_LONG_TEXT = "long_text"
    TYPE_EMAIL = "email"
    TYPE_PHONE = "phone"
    TYPE_NUMBER = "number"
    TYPE_DROPDOWN = "dropdown"
    TYPE_SINGLE_CHOICE = "single_choice"
    TYPE_MULTIPLE_CHOICE = "multiple_choice"

    TYPE_CHOICES = [
        (TYPE_SHORT_TEXT, "Short Text"),
        (TYPE_LONG_TEXT, "Long Text"),
        (TYPE_EMAIL, "Email"),
        (TYPE_PHONE, "Phone"),
        (TYPE_NUMBER, "Number"),
        (TYPE_DROPDOWN, "Dropdown"),
        (TYPE_SINGLE_CHOICE, "Single Choice"),
        (TYPE_MULTIPLE_CHOICE, "Multiple Choice"),
    ]

    event = models.ForeignKey("events.Event", on_delete=models.CASCADE, related_name="registration_questions")
    label = models.CharField(max_length=200)
    field_type = models.CharField(max_length=24, choices=TYPE_CHOICES, default=TYPE_SHORT_TEXT)
    is_required = models.BooleanField(default=False)
    options = models.JSONField(default=list, blank=True)
    validation_rules = models.JSONField(default=dict, blank=True)
    display_order = models.PositiveIntegerField(default=1)

    class Meta:
        ordering = ["display_order", "id"]

    def __str__(self) -> str:
        return f"{self.event.event_code} - {self.label}"


class Registration(TimeStampedModel):
    STATUS_PENDING_VERIFICATION = "pending_verification"
    STATUS_PENDING_APPROVAL = "pending_approval"
    STATUS_APPROVED = "approved"
    STATUS_REJECTED = "rejected"
    STATUS_WAITLISTED = "waitlisted"
    STATUS_CANCELLED = "cancelled"
    STATUS_EXPIRED = "expired"

    STATUS_CHOICES = [
        (STATUS_PENDING_VERIFICATION, "Pending Verification"),
        (STATUS_PENDING_APPROVAL, "Pending Approval"),
        (STATUS_APPROVED, "Approved"),
        (STATUS_REJECTED, "Rejected"),
        (STATUS_WAITLISTED, "Waitlisted"),
        (STATUS_CANCELLED, "Cancelled"),
        (STATUS_EXPIRED, "Expired"),
    ]

    ACTIVE_STATUSES = [
        STATUS_PENDING_VERIFICATION,
        STATUS_PENDING_APPROVAL,
        STATUS_APPROVED,
        STATUS_WAITLISTED,
    ]

    SOURCE_PUBLIC = "public"
    SOURCE_MANUAL = "manual"
    SOURCE_CSV_IMPORT = "csv_import"
    SOURCE_CHOICES = [
        (SOURCE_PUBLIC, "Public Registration"),
        (SOURCE_MANUAL, "Manual Staff Registration"),
        (SOURCE_CSV_IMPORT, "Bulk CSV/Excel Import"),
    ]

    registration_code = models.CharField(max_length=24, unique=True, default=default_reg_code, db_index=True)
    participant = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="event_registrations"
    )
    event = models.ForeignKey("events.Event", on_delete=models.CASCADE, related_name="registrations")
    organisation = models.ForeignKey(
        "organisations.Organisation", on_delete=models.CASCADE, related_name="registrations"
    )
    status = models.CharField(max_length=32, choices=STATUS_CHOICES, default=STATUS_PENDING_APPROVAL, db_index=True)
    source = models.CharField(max_length=24, choices=SOURCE_CHOICES, default=SOURCE_PUBLIC)

    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="approved_registrations"
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True, default="")

    cancelled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="cancelled_registrations"
    )
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancellation_reason = models.TextField(blank=True, default="")

    registered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="manual_registrations_created"
    )

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["participant", "event"],
                condition=Q(
                    status__in=[
                        "pending_verification",
                        "pending_approval",
                        "approved",
                        "waitlisted",
                    ]
                ),
                name="uq_active_registration_per_event",
            ),
        ]
        indexes = [
            models.Index(fields=["event", "status"]),
        ]

    def __str__(self) -> str:
        return f"{self.registration_code} ({self.status})"


class RegistrationAnswer(TimeStampedModel):
    registration = models.ForeignKey(Registration, on_delete=models.CASCADE, related_name="answers")
    question = models.ForeignKey(RegistrationQuestion, on_delete=models.CASCADE, related_name="answers")
    answer_value = models.JSONField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["registration", "question"], name="uq_answer_per_question"),
        ]


class WaitlistEntry(TimeStampedModel):
    STATUS_WAITING = "waiting"
    STATUS_OFFERED = "offered"
    STATUS_CONFIRMED = "confirmed"
    STATUS_EXPIRED = "expired"
    STATUS_CANCELLED = "cancelled"

    STATUS_CHOICES = [
        (STATUS_WAITING, "Waiting"),
        (STATUS_OFFERED, "Offered (12h Window)"),
        (STATUS_CONFIRMED, "Confirmed"),
        (STATUS_EXPIRED, "Expired"),
        (STATUS_CANCELLED, "Cancelled"),
    ]

    WAITLIST_CONFIRMATION_HOURS = 12

    event = models.ForeignKey("events.Event", on_delete=models.CASCADE, related_name="waitlist_entries")
    registration = models.OneToOneField(Registration, on_delete=models.CASCADE, related_name="waitlist_entry")
    participant = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="waitlist_entries"
    )
    position = models.PositiveIntegerField(db_index=True)
    entry_at = models.DateTimeField(auto_now_add=True, db_index=True)
    status = models.CharField(max_length=24, choices=STATUS_CHOICES, default=STATUS_WAITING, db_index=True)

    promoted_at = models.DateTimeField(null=True, blank=True)
    offer_expires_at = models.DateTimeField(null=True, blank=True, db_index=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)
    expiration_reason = models.CharField(max_length=255, blank=True, default="")
    promotion_history = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ["position", "entry_at"]
        indexes = [
            models.Index(fields=["event", "status", "position"]),
        ]

    def __str__(self) -> str:
        return f"WL #{self.position} - {self.event.event_code} ({self.status})"


class ImportJob(TimeStampedModel):
    STATUS_PENDING = "pending"
    STATUS_PROCESSING = "processing"
    STATUS_COMPLETED = "completed"
    STATUS_FAILED = "failed"

    job_code = models.CharField(max_length=24, unique=True, default=default_import_code, db_index=True)
    event = models.ForeignKey("events.Event", on_delete=models.CASCADE, related_name="import_jobs")
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="import_jobs"
    )
    file_name = models.CharField(max_length=255)
    status = models.CharField(max_length=24, default=STATUS_COMPLETED)
    total_rows = models.PositiveIntegerField(default=0)
    successful_rows = models.PositiveIntegerField(default=0)
    failed_rows = models.PositiveIntegerField(default=0)
    duplicate_rows = models.PositiveIntegerField(default=0)
    invalid_rows = models.PositiveIntegerField(default=0)
    error_report = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ["-created_at"]
