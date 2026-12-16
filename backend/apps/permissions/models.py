from django.conf import settings
from django.db import models
from apps.core.models import TimeStampedModel


class Role(TimeStampedModel):
    SUPER_ADMIN = "super_admin"
    ADMIN = "admin"
    ORGANIZER = "organizer"
    STAFF = "staff"
    VOLUNTEER = "volunteer"
    PARTICIPANT = "participant"

    CHOICES = [
        (SUPER_ADMIN, "Super Admin"),
        (ADMIN, "Admin"),
        (ORGANIZER, "Organizer"),
        (STAFF, "Staff"),
        (VOLUNTEER, "Volunteer"),
        (PARTICIPANT, "Participant"),
    ]

    name = models.CharField(max_length=32, unique=True, choices=CHOICES, db_index=True)
    description = models.CharField(max_length=255, blank=True, default="")

    def __str__(self) -> str:
        return self.get_name_display()


class Permission(TimeStampedModel):
    code = models.CharField(max_length=80, unique=True, db_index=True)
    description = models.CharField(max_length=255, blank=True, default="")
    roles = models.ManyToManyField(Role, related_name="permissions", blank=True)

    def __str__(self) -> str:
        return self.code


class UserRole(TimeStampedModel):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="user_roles")
    role = models.ForeignKey(Role, on_delete=models.CASCADE, related_name="user_assignments")
    organisation = models.ForeignKey(
        "organisations.Organisation",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="role_assignments",
    )
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="roles_granted",
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "role", "organisation"], name="uq_user_role_org"),
        ]

    def __str__(self) -> str:
        return f"{self.user.email} -> {self.role.name}"


class EventAssignment(TimeStampedModel):
    """Scopes Organizer, Staff, or Volunteer access to specific event IDs (preventing cross-event exposure)."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="event_assignments")
    event_id = models.PositiveBigIntegerField(db_index=True)
    role_scope = models.CharField(max_length=32, choices=Role.CHOICES, default=Role.STAFF)
    can_checkin = models.BooleanField(default=True)
    can_correct_attendance = models.BooleanField(default=False)
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="event_assignments_granted",
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "event_id", "role_scope"], name="uq_user_event_scope"),
        ]
