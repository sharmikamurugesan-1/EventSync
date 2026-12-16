from django.conf import settings
from django.db import models
from apps.core.models import TimeStampedModel, generate_code


def default_shift_code() -> str:
    return generate_code("SHF")


class VolunteerProfile(TimeStampedModel):
    AVAIL_WEEKDAYS = "weekdays"
    AVAIL_WEEKENDS = "weekends"
    AVAIL_EVENINGS = "evenings"
    AVAIL_FLEXIBLE = "flexible"
    AVAIL_UNAVAILABLE = "unavailable"
    AVAIL_CHOICES = [
        (AVAIL_WEEKDAYS, "Weekdays"),
        (AVAIL_WEEKENDS, "Weekends"),
        (AVAIL_EVENINGS, "Evenings"),
        (AVAIL_FLEXIBLE, "Flexible"),
        (AVAIL_UNAVAILABLE, "Unavailable"),
    ]

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="volunteer_profile"
    )
    organisation = models.ForeignKey(
        "organisations.Organisation", on_delete=models.CASCADE, related_name="volunteers"
    )
    skills = models.JSONField(default=list, blank=True)
    interests = models.JSONField(default=list, blank=True)
    availability = models.CharField(max_length=24, choices=AVAIL_CHOICES, default=AVAIL_FLEXIBLE, db_index=True)
    preferred_location = models.CharField(max_length=140, blank=True, default="")
    bio = models.TextField(blank=True, default="")
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.user.full_name} ({self.availability})"


class VolunteerShift(TimeStampedModel):
    STATUS_INVITED = "invited"
    STATUS_ACCEPTED = "accepted"
    STATUS_REJECTED = "rejected"
    STATUS_COMPLETED = "completed"
    STATUS_CANCELLED = "cancelled"
    STATUS_CHOICES = [
        (STATUS_INVITED, "Invited"),
        (STATUS_ACCEPTED, "Accepted"),
        (STATUS_REJECTED, "Rejected"),
        (STATUS_COMPLETED, "Completed"),
        (STATUS_CANCELLED, "Cancelled"),
    ]

    ATT_PENDING = "pending"
    ATT_PRESENT = "present"
    ATT_ABSENT = "absent"
    ATT_CHOICES = [
        (ATT_PENDING, "Pending"),
        (ATT_PRESENT, "Present"),
        (ATT_ABSENT, "Absent"),
    ]

    shift_code = models.CharField(max_length=24, unique=True, default=default_shift_code, db_index=True)
    event = models.ForeignKey("events.Event", on_delete=models.CASCADE, related_name="volunteer_shifts")
    volunteer = models.ForeignKey(VolunteerProfile, on_delete=models.CASCADE, related_name="shifts")
    venue = models.ForeignKey(
        "venues.Venue", on_delete=models.SET_NULL, null=True, blank=True, related_name="volunteer_shifts"
    )
    title = models.CharField(max_length=160)
    description = models.TextField(blank=True, default="")
    instructions = models.TextField(blank=True, default="")
    assigned_role = models.CharField(max_length=100, default="Check-In Desk")
    start_time = models.DateTimeField(db_index=True)
    end_time = models.DateTimeField()
    status = models.CharField(max_length=24, choices=STATUS_CHOICES, default=STATUS_INVITED, db_index=True)
    attendance_status = models.CharField(max_length=24, choices=ATT_CHOICES, default=ATT_PENDING)
    responded_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["start_time"]
        indexes = [
            models.Index(fields=["volunteer", "start_time", "end_time"]),
            models.Index(fields=["event", "status"]),
        ]

    def __str__(self) -> str:
        return f"{self.shift_code}: {self.title}"
