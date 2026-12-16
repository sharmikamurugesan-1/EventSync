from django.db import IntegrityError
from django.db.models import Avg, Count
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from apps.audit.services import log_audit_event
from apps.feedback.models import Feedback
from apps.permissions.drf_permissions import IsOrganizerOrAbove
from apps.permissions.models import Role


class FeedbackSerializer(serializers.ModelSerializer):
    participant_name = serializers.SerializerMethodField()
    event_title = serializers.CharField(source="event.title", read_only=True)
    session_title = serializers.CharField(source="session.title", read_only=True, default=None)

    class Meta:
        model = Feedback
        fields = [
            "id",
            "event",
            "event_title",
            "session",
            "session_title",
            "participant_name",
            "rating",
            "category",
            "comments",
            "answers",
            "is_anonymous",
            "moderation_status",
            "created_at",
        ]
        read_only_fields = ["id", "participant_name", "moderation_status", "created_at"]

    def get_participant_name(self, obj: Feedback) -> str:
        # Anonymous feedback never exposes participant identity to organiser views
        if obj.is_anonymous:
            return "Anonymous Participant"
        return obj.participant.full_name


class FeedbackViewSet(viewsets.ModelViewSet):
    serializer_class = FeedbackSerializer
    filterset_fields = ["event", "session", "moderation_status", "rating"]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        qs = Feedback.objects.select_related("event", "session", "participant")
        user = self.request.user
        if user.has_role(Role.SUPER_ADMIN, Role.ADMIN, Role.ORGANIZER):
            return qs
        return qs.filter(participant=user)

    def get_permissions(self):
        if self.action in ["moderate", "analytics"]:
            return [IsOrganizerOrAbove()]
        return [IsAuthenticated()]

    def perform_create(self, serializer):
        try:
            fb = serializer.save(participant=self.request.user)
            log_audit_event(
                action="feedback_submitted",
                entity="feedback",
                entity_id=str(fb.id),
                user=self.request.user,
                metadata={"event_id": fb.event_id, "rating": fb.rating, "anonymous": fb.is_anonymous},
                request=self.request,
            )
        except IntegrityError:
            raise ValidationError({"feedback": "You have already submitted feedback for this event/session."})

    @extend_schema(summary="Moderate feedback visibility (Organizer+)", tags=["Feedback"])
    @action(detail=True, methods=["post"])
    def moderate(self, request, pk=None):
        fb = self.get_object()
        new_status = request.data.get("moderation_status")
        if new_status not in {Feedback.MOD_APPROVED, Feedback.MOD_HIDDEN, Feedback.MOD_PENDING}:
            raise ValidationError({"moderation_status": "Invalid moderation status."})
        fb.moderation_status = new_status
        fb.save(update_fields=["moderation_status", "updated_at"])
        return Response(FeedbackSerializer(fb).data)

    @extend_schema(summary="Aggregated feedback analytics", tags=["Feedback"])
    @action(detail=False, methods=["get"])
    def analytics(self, request):
        event_id = request.query_params.get("event_id")
        qs = Feedback.objects.filter(moderation_status=Feedback.MOD_APPROVED)
        if event_id:
            qs = qs.filter(event_id=event_id)
        agg = qs.aggregate(total=Count("id"), average_rating=Avg("rating"))
        return Response(
            {
                "total_responses": agg["total"] or 0,
                "average_rating": round(float(agg["average_rating"] or 0.0), 2),
            }
        )
