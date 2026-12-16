from django.conf import settings
from django.db import models
from apps.core.models import TimeStampedModel, generate_code


def default_att_code() -> str:
    return generate_code("ATT")


class EventAttendance(TimeStampedModel):
    STATUS_NOT_CHECKED_IN = "not_checked_in"
    STATUS_PRESENT = "present"
    STATUS_CHECKED_OUT = "checked_out"
    STATUS_LATE = "late"
    STATUS_EXCUSED = "excused"
    STATUS_ABSENT = "absent"

    STATUS_CHOICES = [
        (STATUS_NOT_CHECKED_IN, "Not Checked In"),
        (STATUS_PRESENT, "Present"),
        (STATUS_CHECKED_OUT, "Checked Out"),
        (STATUS_LATE, "Late"),
        (STATUS_EXCUSED, "Excused"),
        (STATUS_ABSENT, "Absent"),
    ]

    METHOD_QR = "qr"
    METHOD_MANUAL = "manual"
    METHOD_OTP = "otp"
    METHOD_CHOICES = [
        (METHOD_QR, "QR Scan"),
        (METHOD_MANUAL, "Manual Lookup"),
        (METHOD_OTP, "OTP Verification"),
    ]

    VER_VERIFIED = "verified"
    VER_GEO_EXCEPTION = "geo_exception"
    VER_CHOICES = [
        (VER_VERIFIED, "Verified"),
        (VER_GEO_EXCEPTION, "Geolocation Exception Approved"),
    ]

    attendance_code = models.CharField(max_length=24, unique=True, default=default_att_code, db_index=True)
    registration = models.OneToOneField(
        "registrations.Registration", on_delete=models.CASCADE, related_name="event_attendance"
    )
    participant = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="event_attendances"
    )
    event = models.ForeignKey("events.Event", on_delete=models.CASCADE, related_name="attendances")
    ticket = models.ForeignKey(
        "tickets.Ticket", on_delete=models.SET_NULL, null=True, blank=True, related_name="attendances"
    )

    status = models.CharField(max_length=24, choices=STATUS_CHOICES, default=STATUS_PRESENT, db_index=True)
    check_in_method = models.CharField(max_length=20, choices=METHOD_CHOICES, default=METHOD_QR)
    verification_status = models.CharField(max_length=24, choices=VER_CHOICES, default=VER_VERIFIED)

    checked_in_at = models.DateTimeField(null=True, blank=True, db_index=True)
    checked_out_at = models.DateTimeField(null=True, blank=True)
    checked_in_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="checkins_performed"
    )

    # Geolocation metadata
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    accuracy_m = models.FloatField(null=True, blank=True)
    distance_m = models.FloatField(null=True, blank=True)

    exception_reason = models.CharField(max_length=255, blank=True, default="")
    exception_approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="geo_exceptions_approved"
    )
    correction_history = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ["-checked_in_at", "-created_at"]
        indexes = [
            models.Index(fields=["event", "status"]),
        ]

    def __str__(self) -> str:
        return f"{self.attendance_code} ({self.status})"


class SessionAttendance(TimeStampedModel):
    event_attendance = models.ForeignKey(
        EventAttendance, on_delete=models.CASCADE, related_name="session_attendances"
    )
    participant = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="session_attendances"
    )
    event = models.ForeignKey("events.Event", on_delete=models.CASCADE, related_name="session_attendances")
    session = models.ForeignKey(
        "event_sessions.Session", on_delete=models.CASCADE, related_name="attendances"
    )
    session_check_in = models.DateTimeField(auto_now_add=True)
    session_check_out = models.DateTimeField(null=True, blank=True)
    verification_method = models.CharField(max_length=20, default=EventAttendance.METHOD_QR)
    checked_in_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="session_checkins_performed"
    )

    class Meta:
        ordering = ["-session_check_in"]
        constraints = [
            models.UniqueConstraint(
                fields=["participant", "session"], name="uq_session_attendance_participant_session"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.participant.email} @ {self.session.session_code}"
