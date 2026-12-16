from rest_framework import viewsets
from rest_framework.permissions import IsAuthenticated
from apps.audit.models import AuditLog
from apps.audit.services import log_audit_event
from apps.permissions.drf_permissions import IsOrganizerOrAbove
from apps.permissions.services import ensure_default_roles_and_org
from apps.venues.models import Venue
from apps.venues.serializers import VenueSerializer


class VenueViewSet(viewsets.ModelViewSet):
    serializer_class = VenueSerializer
    filterset_fields = ["city", "is_active"]
    search_fields = ["name", "code", "city", "address"]
    ordering_fields = ["name", "capacity", "created_at"]

    def get_queryset(self):
        qs = Venue.objects.select_related("organisation")
        user = self.request.user
        if user.is_authenticated and user.organisation_id:
            qs = qs.filter(organisation_id=user.organisation_id)
        return qs

    def get_permissions(self):
        if self.action in ["list", "retrieve"]:
            return [IsAuthenticated()]
        return [IsOrganizerOrAbove()]

    def perform_create(self, serializer):
        org = self.request.user.organisation or ensure_default_roles_and_org()
        venue = serializer.save(organisation=org)
        log_audit_event(
            action="venue_created",
            entity="venue",
            entity_id=venue.code,
            result=AuditLog.RESULT_SUCCESS,
            user=self.request.user,
            metadata={"name": venue.name, "capacity": venue.capacity},
            request=self.request,
        )

    def perform_update(self, serializer):
        venue = serializer.save()
        log_audit_event(
            action="venue_updated",
            entity="venue",
            entity_id=venue.code,
            result=AuditLog.RESULT_SUCCESS,
            user=self.request.user,
            metadata={"name": venue.name, "capacity": venue.capacity},
            request=self.request,
        )

    def perform_destroy(self, instance):
        code = instance.code
        name = instance.name
        super().perform_destroy(instance)
        log_audit_event(
            action="venue_deleted",
            entity="venue",
            entity_id=code,
            result=AuditLog.RESULT_SUCCESS,
            user=self.request.user,
            metadata={"name": name},
            request=self.request,
        )
