from django.conf import settings
from django.db import models
from apps.core.models import TimeStampedModel, generate_code


def default_report_code() -> str:
    return generate_code("RPT")


class GeneratedReport(TimeStampedModel):
    TYPE_EVENT_SUMMARY = "event_summary"
    TYPE_REGISTRATIONS = "registrations"
    TYPE_ATTENDANCE = "attendance"
    TYPE_SESSION_ATTENDANCE = "session_attendance"
    TYPE_VOLUNTEERS = "volunteers"
    TYPE_SHIFTS = "shifts"
    TYPE_WAITLIST = "waitlist"
    TYPE_TICKETS = "tickets"
    TYPE_NOTIFICATIONS = "notifications"
    TYPE_EVENT_PERFORMANCE = "event_performance"

    TYPE_CHOICES = [
        (TYPE_EVENT_SUMMARY, "Event Summary"),
        (TYPE_REGISTRATIONS, "Registrations"),
        (TYPE_ATTENDANCE, "Attendance"),
        (TYPE_SESSION_ATTENDANCE, "Session Attendance"),
        (TYPE_VOLUNTEERS, "Volunteers"),
        (TYPE_SHIFTS, "Volunteer Shifts"),
        (TYPE_WAITLIST, "Waitlist"),
        (TYPE_TICKETS, "Tickets"),
        (TYPE_NOTIFICATIONS, "Notifications"),
        (TYPE_EVENT_PERFORMANCE, "Event Performance"),
    ]

    FMT_CSV = "csv"
    FMT_XLSX = "xlsx"
    FMT_PDF = "pdf"
    FMT_CHOICES = [(FMT_CSV, "CSV"), (FMT_XLSX, "Excel (XLSX)"), (FMT_PDF, "PDF")]

    STATUS_PENDING = "pending"
    STATUS_COMPLETED = "completed"
    STATUS_FAILED = "failed"

    report_code = models.CharField(max_length=24, unique=True, default=default_report_code, db_index=True)
    report_type = models.CharField(max_length=40, choices=TYPE_CHOICES)
    export_format = models.CharField(max_length=12, choices=FMT_CHOICES, default=FMT_CSV)
    event = models.ForeignKey("events.Event", on_delete=models.SET_NULL, null=True, blank=True)
    organisation = models.ForeignKey("organisations.Organisation", on_delete=models.CASCADE)
    generated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    filters_applied = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=24, default=STATUS_PENDING)
    total_records = models.PositiveIntegerField(default=0)
    file_path = models.CharField(max_length=500, blank=True, default="")
    error_message = models.TextField(blank=True, default="")

    class Meta:
        ordering = ["-created_at"]
