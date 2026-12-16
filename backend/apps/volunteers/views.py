from django.contrib.auth import get_user_model
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from apps.audit.services import log_audit_event
from apps.events.models import Event
from apps.events.services import queue_notification
from apps.permissions.drf_permissions import IsOrganizerOrAbove, user_can_access_event
from apps.permissions.models import EventAssignment, Role, UserRole
from apps.permissions.services import ensure_default_roles_and_org
from apps.volunteers.models import VolunteerProfile, VolunteerShift
from apps.volunteers.serializers import VolunteerProfileSerializer, VolunteerShiftSerializer

User = get_user_model()


class VolunteerProfileViewSet(viewsets.ModelViewSet):
    serializer_class = VolunteerProfileSerializer
    filterset_fields = ["availability", "is_active"]
    search_fields = ["user__full_name", "user__email", "preferred_location"]

    def get_queryset(self):
        qs = VolunteerProfile.objects.select_related("user", "organisation")
        user = self.request.user
        if user.has_role(Role.SUPER_ADMIN, Role.ADMIN):
            return qs
        if user.has_role(Role.ORGANIZER, Role.STAFF):
            return qs.filter(organisation=user.organisation)
        return qs.filter(user=user)

    def get_permissions(self):
        if self.action in ["list", "retrieve", "my_dashboard"]:
            return [IsAuthenticated()]
        return [IsOrganizerOrAbove()]

    def perform_create(self, serializer):
        org = self.request.user.organisation or ensure_default_roles_and_org()
        user_obj = serializer.validated_data["user"]
        vol_role, _ = Role.objects.get_or_create(name=Role.VOLUNTEER)
        UserRole.objects.get_or_create(user=user_obj, role=vol_role, organisation=org)
        profile = serializer.save(organisation=org)
        log_audit_event(
            action="volunteer_profile_created",
            entity="volunteer",
            entity_id=user_obj.public_id,
            user=self.request.user,
            request=self.request,
        )

    @extend_schema(summary="Assign volunteer to an event", tags=["Volunteers"])
    @action(detail=True, methods=["post"], url_path="assign-event", permission_classes=[IsOrganizerOrAbove])
    def assign_event(self, request, pk=None):
        vol = self.get_object()
        event_id = request.data.get("event_id")
        can_checkin = bool(request.data.get("can_checkin", True))
        ev = Event.objects.filter(pk=event_id).first()
        if not ev:
            return Response({"error": "Event not found."}, status=status.HTTP_404_NOT_FOUND)
        if not request.user.has_role(Role.SUPER_ADMIN, Role.ADMIN) and not user_can_access_event(request.user, ev.id):
            raise PermissionDenied("Not authorized for this event.")

        asgn, created = EventAssignment.objects.get_or_create(
            user=vol.user,
            event_id=ev.id,
            role_scope=Role.VOLUNTEER,
            defaults={"can_checkin": can_checkin, "assigned_by": request.user},
        )
        if not created:
            return Response({"error": "Volunteer is already assigned to this event."}, status=status.HTTP_409_CONFLICT)

        queue_notification(
            recipient=vol.user,
            event=ev,
            notification_type="volunteer_assigned",
            subject=f"Assigned to Event: {ev.title}",
            body=f"You have been assigned as a volunteer for '{ev.title}'.",
        )
        log_audit_event(
            action="volunteer_assigned_to_event",
            entity="event",
            entity_id=ev.event_code,
            user=request.user,
            metadata={"volunteer": vol.user.email},
            request=request,
        )
        return Response({"message": "Volunteer assigned to event."}, status=status.HTTP_201_CREATED)

    @extend_schema(summary="Volunteer personal dashboard", tags=["Volunteers"])
    @action(detail=False, methods=["get"], url_path="my-dashboard")
    def my_dashboard(self, request):
        profile = VolunteerProfile.objects.filter(user=request.user).first()
        if not profile:
            return Response({"profile": None, "shifts": [], "assigned_events": []})

        shifts = VolunteerShift.objects.filter(volunteer=profile).select_related("event", "venue")
        assigned_event_ids = EventAssignment.objects.filter(user=request.user, role_scope=Role.VOLUNTEER).values_list("event_id", flat=True)
        events = Event.objects.filter(id__in=assigned_event_ids)
        return Response(
            {
                "profile": VolunteerProfileSerializer(profile).data,
                "assigned_events": [{"id": e.id, "event_code": e.event_code, "title": e.title, "status": e.status} for e in events],
                "shifts": VolunteerShiftSerializer(shifts, many=True).data,
            }
        )


class VolunteerShiftViewSet(viewsets.ModelViewSet):
    serializer_class = VolunteerShiftSerializer
    filterset_fields = ["event", "volunteer", "status", "attendance_status"]
    search_fields = ["shift_code", "title", "volunteer__user__full_name"]

    def get_queryset(self):
        qs = VolunteerShift.objects.select_related("event", "volunteer", "volunteer__user", "venue")
        user = self.request.user
        if user.has_role(Role.SUPER_ADMIN, Role.ADMIN, Role.ORGANIZER, Role.STAFF):
            return qs
        return qs.filter(volunteer__user=user)

    def get_permissions(self):
        if self.action in ["list", "retrieve", "accept", "reject"]:
            return [IsAuthenticated()]
        return [IsOrganizerOrAbove()]

    def perform_create(self, serializer):
        shift = serializer.save()
        EventAssignment.objects.get_or_create(
            user=shift.volunteer.user,
            event_id=shift.event_id,
            role_scope=Role.VOLUNTEER,
            defaults={"can_checkin": True, "assigned_by": self.request.user},
        )
        queue_notification(
            recipient=shift.volunteer.user,
            event=shift.event,
            notification_type="shift_assigned",
            subject=f"New Shift Invitation: {shift.title}",
            body=f"You have been invited to shift '{shift.title}' for '{shift.event.title}'.",
        )
        log_audit_event(
            action="volunteer_shift_created",
            entity="volunteer_shift",
            entity_id=shift.shift_code,
            user=self.request.user,
            request=self.request,
        )

    @extend_schema(summary="Volunteer accepts shift invitation", tags=["Volunteers"])
    @action(detail=True, methods=["post"])
    def accept(self, request, pk=None):
        shift = self.get_object()
        if shift.volunteer.user_id != request.user.id:
            raise PermissionDenied("You can only respond to your own shift invitations.")
        shift.status = VolunteerShift.STATUS_ACCEPTED
        shift.responded_at = timezone.now()
        shift.save(update_fields=["status", "responded_at", "updated_at"])
        return Response(VolunteerShiftSerializer(shift).data)

    @extend_schema(summary="Volunteer rejects shift invitation", tags=["Volunteers"])
    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        shift = self.get_object()
        if shift.volunteer.user_id != request.user.id:
            raise PermissionDenied("You can only respond to your own shift invitations.")
        shift.status = VolunteerShift.STATUS_REJECTED
        shift.responded_at = timezone.now()
        shift.save(update_fields=["status", "responded_at", "updated_at"])
        return Response(VolunteerShiftSerializer(shift).data)

    @extend_schema(summary="Mark shift attendance or complete shift (Organizer+)", tags=["Volunteers"])
    @action(detail=True, methods=["post"], url_path="mark-attendance", permission_classes=[IsOrganizerOrAbove])
    def mark_attendance(self, request, pk=None):
        shift = self.get_object()
        att = request.data.get("attendance_status", VolunteerShift.ATT_PRESENT)
        if att not in {VolunteerShift.ATT_PRESENT, VolunteerShift.ATT_ABSENT}:
            raise ValidationError({"attendance_status": "Must be 'present' or 'absent'."})
        shift.attendance_status = att
        if att == VolunteerShift.ATT_PRESENT:
            shift.status = VolunteerShift.STATUS_COMPLETED
            shift.completed_at = timezone.now()
        shift.save(update_fields=["attendance_status", "status", "completed_at", "updated_at"])
        return Response(VolunteerShiftSerializer(shift).data)
