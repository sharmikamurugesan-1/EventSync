from rest_framework import serializers
from apps.events.models import Event, EventCategory, NotificationOutbox


class EventCategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = EventCategory
        fields = ["id", "code", "name", "slug", "description", "is_active"]
        read_only_fields = ["id", "code", "slug"]


class EventSerializer(serializers.ModelSerializer):
    organiser_name = serializers.CharField(source="organiser.full_name", read_only=True)
    organisation_name = serializers.CharField(source="organisation.name", read_only=True)
    category_name = serializers.CharField(source="category.name", read_only=True, default=None)
    venue_name = serializers.CharField(source="venue.name", read_only=True, default=None)
    venue_city = serializers.CharField(source="venue.city", read_only=True, default=None)
    approved_registrations_count = serializers.SerializerMethodField()
    pending_approvals_count = serializers.SerializerMethodField()
    waitlist_count = serializers.SerializerMethodField()
    remaining_seats = serializers.SerializerMethodField()

    class Meta:
        model = Event
        fields = [
            "id",
            "event_code",
            "title",
            "slug",
            "short_description",
            "description",
            "category",
            "category_name",
            "banner_image_url",
            "organisation",
            "organisation_name",
            "organiser",
            "organiser_name",
            "venue",
            "venue_name",
            "venue_city",
            "event_type",
            "event_format",
            "start_datetime",
            "end_datetime",
            "registration_open_at",
            "registration_close_at",
            "max_capacity",
            "approved_registrations_count",
            "pending_approvals_count",
            "waitlist_count",
            "remaining_seats",
            "rules",
            "requires_approval",
            "waitlist_enabled",
            "geolocation_required",
            "geolocation_radius_m",
            "certificate_enabled",
            "certificate_min_attendance_pct",
            "status",
            "approved_by",
            "approved_at",
            "approval_notes",
            "cancellation_reason",
            "cancelled_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "event_code",
            "slug",
            "organisation",
            "organiser",
            "status",
            "approved_by",
            "approved_at",
            "approval_notes",
            "cancellation_reason",
            "cancelled_at",
            "created_at",
            "updated_at",
        ]

    def get_approved_registrations_count(self, obj: Event) -> int:
        from apps.registrations.models import Registration

        return obj.registrations.filter(status=Registration.STATUS_APPROVED).count()

    def get_pending_approvals_count(self, obj: Event) -> int:
        from apps.registrations.models import Registration

        return obj.registrations.filter(status=Registration.STATUS_PENDING_APPROVAL).count()

    def get_waitlist_count(self, obj: Event) -> int:
        from apps.registrations.models import WaitlistEntry

        return obj.waitlist_entries.filter(status__in=[WaitlistEntry.STATUS_WAITING, WaitlistEntry.STATUS_OFFERED]).count()

    def get_remaining_seats(self, obj: Event) -> int:
        from apps.registrations.models import Registration, WaitlistEntry

        approved = obj.registrations.filter(status=Registration.STATUS_APPROVED).count()
        reserved_offers = obj.waitlist_entries.filter(status=WaitlistEntry.STATUS_OFFERED).count()
        return max(0, obj.max_capacity - approved - reserved_offers)

    def validate(self, attrs):
        start = attrs.get("start_datetime", getattr(self.instance, "start_datetime", None))
        end = attrs.get("end_datetime", getattr(self.instance, "end_datetime", None))
        reg_open = attrs.get("registration_open_at", getattr(self.instance, "registration_open_at", None))
        reg_close = attrs.get("registration_close_at", getattr(self.instance, "registration_close_at", None))
        cap = attrs.get("max_capacity", getattr(self.instance, "max_capacity", 50))
        venue = attrs.get("venue", getattr(self.instance, "venue", None))

        if start and end and end <= start:
            raise serializers.ValidationError({"end_datetime": "Event end time must be after start time."})
        if reg_open and reg_close and reg_close <= reg_open:
            raise serializers.ValidationError({"registration_close_at": "Registration close time must be after open time."})
        if reg_close and end and reg_close > end:
            raise serializers.ValidationError({"registration_close_at": "Registration cannot close after the event ends."})
        if cap < 1:
            raise serializers.ValidationError({"max_capacity": "Maximum capacity must be at least 1."})
        if venue and cap > venue.capacity:
            raise serializers.ValidationError(
                {"max_capacity": f"Event capacity ({cap}) cannot exceed venue capacity ({venue.capacity})."}
            )
        return attrs


class EventActionReasonSerializer(serializers.Serializer):
    reason = serializers.CharField(required=False, allow_blank=True, default="")
    notes = serializers.CharField(required=False, allow_blank=True, default="")


class NotificationOutboxSerializer(serializers.ModelSerializer):
    recipient_email = serializers.CharField(source="recipient.email", read_only=True)

    class Meta:
        model = NotificationOutbox
        fields = [
            "id",
            "event",
            "recipient",
            "recipient_email",
            "notification_type",
            "subject",
            "body",
            "channel",
            "delivery_status",
            "created_at",
        ]
