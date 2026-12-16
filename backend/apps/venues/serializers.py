from rest_framework import serializers
from apps.venues.models import Venue


class VenueSerializer(serializers.ModelSerializer):
    organisation_name = serializers.CharField(source="organisation.name", read_only=True)

    class Meta:
        model = Venue
        fields = [
            "id",
            "code",
            "organisation",
            "organisation_name",
            "name",
            "description",
            "address",
            "city",
            "state",
            "country",
            "postal_code",
            "latitude",
            "longitude",
            "capacity",
            "facilities",
            "contact_name",
            "contact_email",
            "contact_phone",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "code", "organisation", "created_at", "updated_at"]

    def validate_capacity(self, value: int) -> int:
        if value < 1:
            raise serializers.ValidationError("Venue capacity must be at least 1.")
        return value
