from rest_framework import serializers
from apps.volunteers.models import VolunteerProfile, VolunteerShift


class VolunteerProfileSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(source="user.full_name", read_only=True)
    email = serializers.CharField(source="user.email", read_only=True)
    phone = serializers.CharField(source="user.phone", read_only=True)
    public_id = serializers.CharField(source="user.public_id", read_only=True)

    class Meta:
        model = VolunteerProfile
        fields = [
            "id",
            "user",
            "public_id",
            "full_name",
            "email",
            "phone",
            "organisation",
            "skills",
            "interests",
            "availability",
            "preferred_location",
            "bio",
            "is_active",
            "created_at",
        ]
        read_only_fields = ["id", "organisation", "created_at"]


class VolunteerShiftSerializer(serializers.ModelSerializer):
    volunteer_name = serializers.CharField(source="volunteer.user.full_name", read_only=True)
    volunteer_email = serializers.CharField(source="volunteer.user.email", read_only=True)
    event_title = serializers.CharField(source="event.title", read_only=True)
    event_code = serializers.CharField(source="event.event_code", read_only=True)
    venue_name = serializers.CharField(source="venue.name", read_only=True, default="TBD")

    class Meta:
        model = VolunteerShift
        fields = [
            "id",
            "shift_code",
            "event",
            "event_title",
            "event_code",
            "volunteer",
            "volunteer_name",
            "volunteer_email",
            "venue",
            "venue_name",
            "title",
            "description",
            "instructions",
            "assigned_role",
            "start_time",
            "end_time",
            "status",
            "attendance_status",
            "responded_at",
            "completed_at",
            "created_at",
        ]
        read_only_fields = ["id", "shift_code", "status", "attendance_status", "responded_at", "completed_at", "created_at"]

    def validate(self, attrs):
        event = attrs.get("event", getattr(self.instance, "event", None))
        volunteer = attrs.get("volunteer", getattr(self.instance, "volunteer", None))
        start = attrs.get("start_time", getattr(self.instance, "start_time", None))
        end = attrs.get("end_time", getattr(self.instance, "end_time", None))

        if start and end and end <= start:
            raise serializers.ValidationError({"end_time": "Shift end time must be after start time."})

        if event and start and end:
            if start < event.start_datetime or end > event.end_datetime:
                raise serializers.ValidationError(
                    {"start_time": "Shift timing must fall within the parent event schedule."}
                )

        if volunteer and start and end:
            overlapping = VolunteerShift.objects.filter(
                volunteer=volunteer,
                start_time__lt=end,
                end_time__gt=start,
            ).exclude(status__in=[VolunteerShift.STATUS_REJECTED, VolunteerShift.STATUS_CANCELLED])
            if self.instance:
                overlapping = overlapping.exclude(pk=self.instance.pk)
            if overlapping.exists():
                raise serializers.ValidationError(
                    {"volunteer": "This volunteer already has an overlapping shift in that time window."}
                )
        return attrs
