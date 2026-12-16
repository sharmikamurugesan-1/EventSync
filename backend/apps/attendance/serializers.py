from rest_framework import serializers
from apps.attendance.models import EventAttendance, SessionAttendance


class EventAttendanceSerializer(serializers.ModelSerializer):
    participant_name = serializers.CharField(source="participant.full_name", read_only=True)
    participant_email = serializers.CharField(source="participant.email", read_only=True)
    participant_public_id = serializers.CharField(source="participant.public_id", read_only=True)
    event_title = serializers.CharField(source="event.title", read_only=True)
    registration_code = serializers.CharField(source="registration.registration_code", read_only=True)
    ticket_code = serializers.CharField(source="ticket.ticket_code", read_only=True, default=None)
    checked_in_by_name = serializers.CharField(source="checked_in_by.full_name", read_only=True, default="System")

    class Meta:
        model = EventAttendance
        fields = [
            "id",
            "attendance_code",
            "registration",
            "registration_code",
            "participant",
            "participant_name",
            "participant_email",
            "participant_public_id",
            "event",
            "event_title",
            "ticket",
            "ticket_code",
            "status",
            "check_in_method",
            "verification_status",
            "checked_in_at",
            "checked_out_at",
            "checked_in_by",
            "checked_in_by_name",
            "latitude",
            "longitude",
            "accuracy_m",
            "distance_m",
            "exception_reason",
            "correction_history",
        ]


class SessionAttendanceSerializer(serializers.ModelSerializer):
    participant_name = serializers.CharField(source="participant.full_name", read_only=True)
    session_title = serializers.CharField(source="session.title", read_only=True)
    session_code = serializers.CharField(source="session.session_code", read_only=True)

    class Meta:
        model = SessionAttendance
        fields = [
            "id",
            "event_attendance",
            "participant",
            "participant_name",
            "event",
            "session",
            "session_code",
            "session_title",
            "session_check_in",
            "session_check_out",
            "verification_method",
        ]
