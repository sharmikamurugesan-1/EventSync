from rest_framework import serializers
from apps.event_sessions.models import Session, Speaker


class SpeakerPublicSerializer(serializers.ModelSerializer):
    """Public/Participant-safe speaker serializer (omits private contact_email and contact_phone)."""

    class Meta:
        model = Speaker
        fields = [
            "id",
            "code",
            "event",
            "name",
            "biography",
            "profile_image_url",
            "designation",
            "organisation_name",
            "social_links",
        ]
        read_only_fields = ["id", "code"]


class SpeakerAdminSerializer(serializers.ModelSerializer):
    """Organiser/Staff serializer including restricted contact details."""

    class Meta:
        model = Speaker
        fields = [
            "id",
            "code",
            "event",
            "name",
            "biography",
            "profile_image_url",
            "designation",
            "organisation_name",
            "contact_email",
            "contact_phone",
            "social_links",
            "created_at",
        ]
        read_only_fields = ["id", "code", "created_at"]


class SessionSerializer(serializers.ModelSerializer):
    venue_name = serializers.CharField(source="venue.name", read_only=True, default=None)
    event_title = serializers.CharField(source="event.title", read_only=True)
    speaker_details = SpeakerPublicSerializer(source="speakers", many=True, read_only=True)

    class Meta:
        model = Session
        fields = [
            "id",
            "session_code",
            "event",
            "event_title",
            "venue",
            "venue_name",
            "room_name",
            "title",
            "description",
            "session_type",
            "status",
            "start_time",
            "end_time",
            "capacity",
            "display_order",
            "speakers",
            "speaker_details",
            "created_at",
        ]
        read_only_fields = ["id", "session_code", "created_at"]

    def validate(self, attrs):
        event = attrs.get("event", getattr(self.instance, "event", None))
        venue = attrs.get("venue", getattr(self.instance, "venue", None))
        start = attrs.get("start_time", getattr(self.instance, "start_time", None))
        end = attrs.get("end_time", getattr(self.instance, "end_time", None))
        cap = attrs.get("capacity", getattr(self.instance, "capacity", 30))

        if start and end and end <= start:
            raise serializers.ValidationError({"end_time": "Session end time must be after start time."})

        if event and start and end:
            if start < event.start_datetime or end > event.end_datetime:
                raise serializers.ValidationError(
                    {"start_time": "Session schedule must fall within the parent event's start and end dates."}
                )

        if cap < 1:
            raise serializers.ValidationError({"capacity": "Session capacity must be at least 1."})

        if event and cap > event.max_capacity:
            raise serializers.ValidationError(
                {"capacity": f"Session capacity ({cap}) cannot exceed event capacity ({event.max_capacity})."}
            )

        if venue and cap > venue.capacity:
            raise serializers.ValidationError(
                {"capacity": f"Session capacity ({cap}) cannot exceed venue capacity ({venue.capacity})."}
            )

        # Venue overlap check for active sessions
        if venue and start and end:
            overlapping = Session.objects.filter(
                venue=venue,
                start_time__lt=end,
                end_time__gt=start,
            ).exclude(status=Session.STATUS_CANCELLED)
            if self.instance:
                overlapping = overlapping.exclude(pk=self.instance.pk)
            if overlapping.exists():
                raise serializers.ValidationError(
                    {"venue": "This venue already has an overlapping scheduled session in that time window."}
                )

        return attrs
