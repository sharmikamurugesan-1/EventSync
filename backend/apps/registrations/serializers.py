from rest_framework import serializers
from apps.registrations.models import (
    ImportJob,
    Registration,
    RegistrationAnswer,
    RegistrationQuestion,
    WaitlistEntry,
)


class RegistrationQuestionSerializer(serializers.ModelSerializer):
    class Meta:
        model = RegistrationQuestion
        fields = [
            "id",
            "event",
            "label",
            "field_type",
            "is_required",
            "options",
            "validation_rules",
            "display_order",
        ]


class RegistrationAnswerSerializer(serializers.ModelSerializer):
    question_label = serializers.CharField(source="question.label", read_only=True)

    class Meta:
        model = RegistrationAnswer
        fields = ["id", "question", "question_label", "answer_value"]


class RegistrationSerializer(serializers.ModelSerializer):
    participant_name = serializers.CharField(source="participant.full_name", read_only=True)
    participant_email = serializers.CharField(source="participant.email", read_only=True)
    participant_public_id = serializers.CharField(source="participant.public_id", read_only=True)
    event_title = serializers.CharField(source="event.title", read_only=True)
    event_code = serializers.CharField(source="event.event_code", read_only=True)
    answers = RegistrationAnswerSerializer(many=True, read_only=True)

    class Meta:
        model = Registration
        fields = [
            "id",
            "registration_code",
            "participant",
            "participant_name",
            "participant_email",
            "participant_public_id",
            "event",
            "event_title",
            "event_code",
            "status",
            "source",
            "approved_by",
            "approved_at",
            "rejection_reason",
            "cancellation_reason",
            "cancelled_at",
            "answers",
            "created_at",
        ]
        read_only_fields = fields


class PublicRegistrationCreateSerializer(serializers.Serializer):
    event_id = serializers.IntegerField()
    answers = serializers.JSONField(required=False, default=dict)


class ManualRegistrationCreateSerializer(serializers.Serializer):
    event_id = serializers.IntegerField()
    full_name = serializers.CharField(min_length=2, max_length=140)
    email = serializers.EmailField()
    phone = serializers.CharField(max_length=32, required=False, allow_blank=True, default="")
    answers = serializers.JSONField(required=False, default=dict)


class WaitlistEntrySerializer(serializers.ModelSerializer):
    participant_name = serializers.CharField(source="participant.full_name", read_only=True)
    participant_email = serializers.CharField(source="participant.email", read_only=True)
    event_title = serializers.CharField(source="event.title", read_only=True)
    registration_code = serializers.CharField(source="registration.registration_code", read_only=True)

    class Meta:
        model = WaitlistEntry
        fields = [
            "id",
            "event",
            "event_title",
            "registration_code",
            "participant",
            "participant_name",
            "participant_email",
            "position",
            "entry_at",
            "status",
            "promoted_at",
            "offer_expires_at",
            "confirmed_at",
            "expiration_reason",
            "promotion_history",
        ]


class ImportJobSerializer(serializers.ModelSerializer):
    uploaded_by_name = serializers.CharField(source="uploaded_by.full_name", read_only=True, default=None)

    class Meta:
        model = ImportJob
        fields = [
            "id",
            "job_code",
            "event",
            "uploaded_by_name",
            "file_name",
            "status",
            "total_rows",
            "successful_rows",
            "failed_rows",
            "duplicate_rows",
            "invalid_rows",
            "error_report",
            "created_at",
        ]
