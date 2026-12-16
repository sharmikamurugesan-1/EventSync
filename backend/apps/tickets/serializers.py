from rest_framework import serializers
from apps.tickets.models import QRToken, Ticket
from apps.tickets.services import decrypt_qr_token


class TicketSerializer(serializers.ModelSerializer):
    participant_name = serializers.CharField(source="participant.full_name", read_only=True)
    participant_email = serializers.CharField(source="participant.email", read_only=True)
    participant_public_id = serializers.CharField(source="participant.public_id", read_only=True)
    event_title = serializers.CharField(source="event.title", read_only=True)
    event_code = serializers.CharField(source="event.event_code", read_only=True)
    event_start = serializers.DateTimeField(source="event.start_datetime", read_only=True)
    venue_name = serializers.CharField(source="event.venue.name", read_only=True, default="Online")
    registration_code = serializers.CharField(source="registration.registration_code", read_only=True)
    qr_token_prefix = serializers.SerializerMethodField()
    qr_token_value = serializers.SerializerMethodField()

    class Meta:
        model = Ticket
        fields = [
            "id",
            "ticket_code",
            "registration",
            "registration_code",
            "event",
            "event_title",
            "event_code",
            "event_start",
            "venue_name",
            "participant",
            "participant_name",
            "participant_email",
            "participant_public_id",
            "ticket_type",
            "status",
            "version",
            "issued_at",
            "expires_at",
            "revoked_at",
            "revocation_reason",
            "reissue_history",
            "qr_token_prefix",
            "qr_token_value",
        ]

    def get_qr_token_prefix(self, obj: Ticket) -> str | None:
        qr = obj.qr_tokens.filter(status=QRToken.STATUS_ACTIVE).first()
        return qr.token_prefix if qr else None

    def get_qr_token_value(self, obj: Ticket) -> str | None:
        request = self.context.get("request")
        if not request or not request.user.is_authenticated:
            return None
        # Only expose raw QR token to the ticket owner while active
        if obj.participant_id == request.user.id and obj.status == Ticket.STATUS_ACTIVE:
            qr = obj.qr_tokens.filter(status=QRToken.STATUS_ACTIVE).first()
            if qr:
                return decrypt_qr_token(qr)
        return None
