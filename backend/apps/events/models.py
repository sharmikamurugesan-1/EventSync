from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils.text import slugify
from apps.core.models import TimeStampedModel, generate_code


def default_event_code() -> str:
    return generate_code("EVT")


def default_cat_code() -> str:
    return generate_code("CAT")


class EventCategory(TimeStampedModel):
    code = models.CharField(max_length=24, unique=True, default=default_cat_code)
    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=110, unique=True)
    description = models.CharField(max_length=255, blank=True, default="")
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "Event categories"

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return self.name


class Event(TimeStampedModel):
    STATUS_DRAFT = "draft"
    STATUS_PENDING_APPROVAL = "pending_approval"
    STATUS_PUBLISHED = "published"
    STATUS_REG_CLOSED = "registration_closed"
    STATUS_ONGOING = "ongoing"
    STATUS_COMPLETED = "completed"
    STATUS_CANCELLED = "cancelled"

    STATUS_CHOICES = [
        (STATUS_DRAFT, "Draft"),
        (STATUS_PENDING_APPROVAL, "Pending Approval"),
        (STATUS_PUBLISHED, "Published"),
        (STATUS_REG_CLOSED, "Registration Closed"),
        (STATUS_ONGOING, "Ongoing"),
        (STATUS_COMPLETED, "Completed"),
        (STATUS_CANCELLED, "Cancelled"),
    ]

    FORMAT_IN_PERSON = "in_person"
    FORMAT_ONLINE = "online"
    FORMAT_HYBRID = "hybrid"
    FORMAT_CHOICES = [
        (FORMAT_IN_PERSON, "In-Person"),
        (FORMAT_ONLINE, "Online"),
        (FORMAT_HYBRID, "Hybrid"),
    ]

    TYPE_WORKSHOP = "workshop"
    TYPE_SEMINAR = "seminar"
    TYPE_BOOTCAMP = "bootcamp"
    TYPE_CONFERENCE = "conference"
    TYPE_COMMUNITY = "community"
    TYPE_CHOICES = [
        (TYPE_WORKSHOP, "Workshop"),
        (TYPE_SEMINAR, "Seminar"),
        (TYPE_BOOTCAMP, "Bootcamp"),
        (TYPE_CONFERENCE, "Conference"),
        (TYPE_COMMUNITY, "Community"),
    ]

    ALLOWED_TRANSITIONS = {
        STATUS_DRAFT: {STATUS_PENDING_APPROVAL, STATUS_PUBLISHED, STATUS_CANCELLED},
        STATUS_PENDING_APPROVAL: {STATUS_PUBLISHED, STATUS_DRAFT, STATUS_CANCELLED},
        STATUS_PUBLISHED: {STATUS_REG_CLOSED, STATUS_ONGOING, STATUS_CANCELLED},
        STATUS_REG_CLOSED: {STATUS_PUBLISHED, STATUS_ONGOING, STATUS_CANCELLED},
        STATUS_ONGOING: {STATUS_COMPLETED, STATUS_CANCELLED},
        STATUS_COMPLETED: set(),
        STATUS_CANCELLED: set(),
    }

    event_code = models.CharField(max_length=24, unique=True, default=default_event_code, db_index=True)
    title = models.CharField(max_length=180, db_index=True)
    slug = models.SlugField(max_length=200, unique=True, db_index=True)
    short_description = models.CharField(max_length=300, blank=True, default="")
    description = models.TextField()
    category = models.ForeignKey(
        EventCategory, on_delete=models.SET_NULL, null=True, blank=True, related_name="events"
    )
    banner_image_url = models.URLField(max_length=500, blank=True, default="")

    organisation = models.ForeignKey(
        "organisations.Organisation", on_delete=models.CASCADE, related_name="events"
    )
    organiser = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="organised_events"
    )
    venue = models.ForeignKey(
        "venues.Venue", on_delete=models.SET_NULL, null=True, blank=True, related_name="events"
    )

    event_type = models.CharField(max_length=32, choices=TYPE_CHOICES, default=TYPE_WORKSHOP)
    event_format = models.CharField(max_length=24, choices=FORMAT_CHOICES, default=FORMAT_IN_PERSON, db_index=True)

    start_datetime = models.DateTimeField(db_index=True)
    end_datetime = models.DateTimeField()
    registration_open_at = models.DateTimeField(null=True, blank=True)
    registration_close_at = models.DateTimeField(null=True, blank=True)

    max_capacity = models.PositiveIntegerField(default=50)
    rules = models.TextField(blank=True, default="")
    requires_approval = models.BooleanField(default=False)
    waitlist_enabled = models.BooleanField(default=True)

    # Geolocation & Certificate & Notification configuration
    geolocation_required = models.BooleanField(default=True)
    geolocation_radius_m = models.PositiveIntegerField(default=200)
    certificate_enabled = models.BooleanField(default=True)
    certificate_min_attendance_pct = models.PositiveIntegerField(default=80)
    notification_config = models.JSONField(default=dict, blank=True)
    ticket_config = models.JSONField(default=dict, blank=True)

    status = models.CharField(max_length=32, choices=STATUS_CHOICES, default=STATUS_DRAFT, db_index=True)

    # Approval tracking
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="approved_events"
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    approval_notes = models.TextField(blank=True, default="")

    # Cancellation tracking (permanent record)
    cancellation_reason = models.TextField(blank=True, default="")
    cancelled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="cancelled_events"
    )
    cancelled_at = models.DateTimeField(null=True, blank=True)

    is_recurring = models.BooleanField(default=False)
    recurrence_rule = models.CharField(max_length=120, blank=True, default="")

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="events_created"
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="events_updated"
    )

    class Meta:
        ordering = ["start_datetime"]
        indexes = [
            models.Index(fields=["organisation", "status"]),
            models.Index(fields=["start_datetime", "end_datetime"]),
        ]

    def clean(self):
        if self.end_datetime and self.start_datetime and self.end_datetime <= self.start_datetime:
            raise ValidationError({"end_datetime": "Event end time must be after start time."})
        if self.registration_open_at and self.registration_close_at:
            if self.registration_close_at <= self.registration_open_at:
                raise ValidationError(
                    {"registration_close_at": "Registration close time must be after registration open time."}
                )
        if self.registration_close_at and self.end_datetime and self.registration_close_at > self.end_datetime:
            raise ValidationError(
                {"registration_close_at": "Registration cannot close after the event has ended."}
            )
        if self.max_capacity < 1:
            raise ValidationError({"max_capacity": "Maximum capacity must be at least 1."})

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.title) or "event"
            self.slug = f"{base}-{self.event_code.lower()}"
        if self.event_format == self.FORMAT_ONLINE:
            self.geolocation_required = False
        super().save(*args, **kwargs)

    @property
    def is_publicly_visible(self) -> bool:
        return self.status in {
            self.STATUS_PUBLISHED,
            self.STATUS_REG_CLOSED,
            self.STATUS_ONGOING,
            self.STATUS_COMPLETED,
        }

    def can_transition_to(self, target_status: str) -> bool:
        return target_status in self.ALLOWED_TRANSITIONS.get(self.status, set())

    def __str__(self) -> str:
        return f"{self.event_code}: {self.title}"


class EventTemplate(TimeStampedModel):
    organisation = models.ForeignKey(
        "organisations.Organisation", on_delete=models.CASCADE, related_name="event_templates"
    )
    name = models.CharField(max_length=140)
    description = models.TextField(blank=True, default="")
    default_config = models.JSONField(default=dict, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )

    def __str__(self) -> str:
        return self.name


class NotificationOutbox(TimeStampedModel):
    """Integration point for Phase 7 Communication Centre.
    Stores pending/demo notification events without falsely claiming external delivery.
    """

    STATUS_QUEUED_DEMO = "queued_demo"
    STATUS_PENDING_DISPATCH = "pending_dispatch"

    event = models.ForeignKey(Event, on_delete=models.CASCADE, null=True, blank=True, related_name="notifications_outbox")
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notification_outbox"
    )
    notification_type = models.CharField(max_length=64, db_index=True)
    subject = models.CharField(max_length=200)
    body = models.TextField()
    channel = models.CharField(max_length=32, default="in_app")
    delivery_status = models.CharField(max_length=32, default=STATUS_QUEUED_DEMO)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-created_at"]
