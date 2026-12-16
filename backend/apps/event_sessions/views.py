from rest_framework import viewsets
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from apps.audit.services import log_audit_event
from apps.event_sessions.models import Session, Speaker
from apps.event_sessions.serializers import (
    SessionSerializer,
    SpeakerAdminSerializer,
    SpeakerPublicSerializer,
)
from apps.permissions.drf_permissions import IsOrganizerOrAbove, user_can_access_event
from apps.permissions.models import Role


class SpeakerViewSet(viewsets.ModelViewSet):
    filterset_fields = ["event"]
    search_fields = ["name", "designation", "organisation_name"]

    def get_queryset(self):
        qs = Speaker.objects.select_related("event")
        event_id = self.request.query_params.get("event")
        if event_id:
            qs = qs.filter(event_id=event_id)
        return qs

    def get_serializer_class(self):
        user = self.request.user
        if user.is_authenticated and user.has_role(Role.SUPER_ADMIN, Role.ADMIN, Role.ORGANIZER, Role.STAFF):
            return SpeakerAdminSerializer
        return SpeakerPublicSerializer

    def get_permissions(self):
        if self.action in ["list", "retrieve"]:
            return [IsAuthenticated()]
        return [IsOrganizerOrAbove()]

    def perform_create(self, serializer):
        event = serializer.validated_data["event"]
        if not self.request.user.has_role(Role.SUPER_ADMIN, Role.ADMIN) and not user_can_access_event(
            self.request.user, event.id
        ):
            raise PermissionDenied("You are not authorized to add speakers to this event.")
        speaker = serializer.save()
        log_audit_event(
            action="speaker_created",
            entity="speaker",
            entity_id=speaker.code,
            user=self.request.user,
            metadata={"event_id": event.id, "name": speaker.name},
            request=self.request,
        )


class SessionViewSet(viewsets.ModelViewSet):
    serializer_class = SessionSerializer
    filterset_fields = ["event", "venue", "status", "session_type"]
    search_fields = ["title", "session_code", "room_name"]

    def get_queryset(self):
        qs = Session.objects.select_related("event", "venue").prefetch_related("speakers")
        user = self.request.user
        if user.is_authenticated and user.has_role(Role.PARTICIPANT):
            qs = qs.filter(event__status__in=["published", "registration_closed", "ongoing", "completed"])
        return qs

    def get_permissions(self):
        if self.action in ["list", "retrieve"]:
            return [IsAuthenticated()]
        return [IsOrganizerOrAbove()]

    def perform_create(self, serializer):
        event = serializer.validated_data["event"]
        if not self.request.user.has_role(Role.SUPER_ADMIN, Role.ADMIN) and not user_can_access_event(
            self.request.user, event.id
        ):
            raise PermissionDenied("You are not authorized to create sessions for this event.")
        session = serializer.save()
        log_audit_event(
            action="session_created",
            entity="session",
            entity_id=session.session_code,
            user=self.request.user,
            metadata={"event_id": event.id, "title": session.title},
            request=self.request,
        )

    def perform_update(self, serializer):
        session = self.get_object()
        if not self.request.user.has_role(Role.SUPER_ADMIN, Role.ADMIN) and not user_can_access_event(
            self.request.user, session.event_id
        ):
            raise PermissionDenied("You are not authorized to update this session.")
        updated = serializer.save()
        log_audit_event(
            action="session_updated",
            entity="session",
            entity_id=updated.session_code,
            user=self.request.user,
            metadata={"event_id": updated.event_id, "title": updated.title},
            request=self.request,
        )
