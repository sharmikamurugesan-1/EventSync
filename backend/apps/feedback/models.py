from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from apps.core.models import TimeStampedModel


class Feedback(TimeStampedModel):
    MOD_PENDING = "pending"
    MOD_APPROVED = "approved"
    MOD_HIDDEN = "hidden"
    MOD_CHOICES = [
        (MOD_PENDING, "Pending Moderation"),
        (MOD_APPROVED, "Approved"),
        (MOD_HIDDEN, "Hidden"),
    ]

    event = models.ForeignKey("events.Event", on_delete=models.CASCADE, related_name="feedbacks")
    session = models.ForeignKey(
        "event_sessions.Session", on_delete=models.CASCADE, null=True, blank=True, related_name="feedbacks"
    )
    participant = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="feedbacks"
    )
    rating = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    category = models.CharField(max_length=64, default="general")
    comments = models.TextField(blank=True, default="")
    answers = models.JSONField(default=dict, blank=True)
    is_anonymous = models.BooleanField(default=False)
    moderation_status = models.CharField(max_length=24, choices=MOD_CHOICES, default=MOD_APPROVED, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["event", "participant"],
                condition=Q(session__isnull=True),
                name="uq_event_feedback_per_participant",
            ),
            models.UniqueConstraint(
                fields=["event", "session", "participant"],
                condition=Q(session__isnull=False),
                name="uq_session_feedback_per_participant",
            ),
        ]
