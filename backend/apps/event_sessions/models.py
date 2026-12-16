from django.db import models
from apps.core.models import TimeStampedModel, generate_code


def default_session_code() -> str:
    return generate_code("SES")


def default_speaker_code() -> str:
    return generate_code("SPK")


class Speaker(TimeStampedModel):
    code = models.CharField(max_length=24, unique=True, default=default_speaker_code, db_index=True)
    event = models.ForeignKey("events.Event", on_delete=models.CASCADE, related_name="speakers")
    name = models.CharField(max_length=140)
    biography = models.TextField(blank=True, default="")
    profile_image_url = models.URLField(max_length=500, blank=True, default="")
    designation = models.CharField(max_length=140, blank=True, default="")
    organisation_name = models.CharField(max_length=140, blank=True, default="")
    # Private contact details (restricted visibility; never exposed publicly)
    contact_email = models.EmailField(blank=True, default="")
    contact_phone = models.CharField(max_length=32, blank=True, default="")
    social_links = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return f"{self.name} ({self.event.event_code})"


class Session(TimeStampedModel):
    TYPE_KEYNOTE = "keynote"
    TYPE_WORKSHOP = "workshop"
    TYPE_PANEL = "panel"
    TYPE_LAB = "lab"
    TYPE_BREAKOUT = "breakout"
    TYPE_CHOICES = [
        (TYPE_KEYNOTE, "Keynote"),
        (TYPE_WORKSHOP, "Workshop"),
        (TYPE_PANEL, "Panel"),
        (TYPE_LAB, "Hands-on Lab"),
        (TYPE_BREAKOUT, "Breakout"),
    ]

    STATUS_SCHEDULED = "scheduled"
    STATUS_ONGOING = "ongoing"
    STATUS_COMPLETED = "completed"
    STATUS_CANCELLED = "cancelled"
    STATUS_CHOICES = [
        (STATUS_SCHEDULED, "Scheduled"),
        (STATUS_ONGOING, "Ongoing"),
        (STATUS_COMPLETED, "Completed"),
        (STATUS_CANCELLED, "Cancelled"),
    ]

    session_code = models.CharField(max_length=24, unique=True, default=default_session_code, db_index=True)
    event = models.ForeignKey("events.Event", on_delete=models.CASCADE, related_name="sessions")
    venue = models.ForeignKey(
        "venues.Venue", on_delete=models.SET_NULL, null=True, blank=True, related_name="sessions"
    )
    room_name = models.CharField(max_length=120, blank=True, default="")
    title = models.CharField(max_length=180)
    description = models.TextField(blank=True, default="")
    session_type = models.CharField(max_length=24, choices=TYPE_CHOICES, default=TYPE_WORKSHOP)
    status = models.CharField(max_length=24, choices=STATUS_CHOICES, default=STATUS_SCHEDULED, db_index=True)
    start_time = models.DateTimeField(db_index=True)
    end_time = models.DateTimeField()
    capacity = models.PositiveIntegerField(default=30)
    display_order = models.PositiveIntegerField(default=1)
    speakers = models.ManyToManyField(Speaker, related_name="sessions", blank=True)

    class Meta:
        ordering = ["display_order", "start_time"]
        indexes = [
            models.Index(fields=["event", "start_time"]),
        ]

    def __str__(self) -> str:
        return f"{self.session_code}: {self.title}"
