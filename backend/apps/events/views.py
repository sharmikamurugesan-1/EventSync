from django.db.models import Q
from drf_spectacular.utils import extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from apps.audit.models import AuditLog
from apps.audit.services import log_audit_event
from apps.events.models import Event, EventCategory, NotificationOutbox
from apps.events.serializers import (
    EventActionReasonSerializer,
    EventCategorySerializer,
    EventSerializer,
    NotificationOutboxSerializer,
)
from apps.events.services import (
    approve_event,
    cancel_event,
    clone_event,
    publish_event,
    reject_event,
    submit_event_for_approval,
    transition_event_status,
)
from apps.permissions.drf_permissions import IsAdminOrAbove, IsOrganizerOrAbove, user_can_access_event
from apps.permissions.models import EventAssignment, Role
from apps.permissions.services import ensure_default_roles_and_org


class EventCategoryViewSet(viewsets.ModelViewSet):
    queryset = EventCategory.objects.all()
    serializer_class = EventCategorySerializer

    def get_permissions(self):
        if self.action in ["list", "retrieve"]:
            return [AllowAny()]
        return [IsOrganizerOrAbove()]


class EventViewSet(viewsets.ModelViewSet):
    serializer_class = EventSerializer
    filterset_fields = ["status", "event_format", "event_type", "category"]
    search_fields = ["title", "event_code", "short_description", "description"]
    ordering_fields = ["start_datetime", "created_at", "max_capacity"]

    def get_permissions(self):
        if self.action in ["public_list", "public_detail"]:
            return [AllowAny()]
        if self.action in ["list", "retrieve"]:
            return [IsAuthenticated()]
        if self.action in ["approve", "reject", "pending_approvals"]:
            return [IsAdminOrAbove()]
        return [IsOrganizerOrAbove()]

    def get_queryset(self):
        qs = Event.objects.select_related("organisation", "organiser", "venue", "category")
        user = self.request.user
        if not user or not user.is_authenticated:
            return qs.filter(status__in=[Event.STATUS_PUBLISHED, Event.STATUS_REG_CLOSED, Event.STATUS_ONGOING])

        if user.has_role(Role.SUPER_ADMIN, Role.ADMIN):
            return qs
        if user.has_role(Role.ORGANIZER, Role.STAFF, Role.VOLUNTEER):
            assigned_ids = EventAssignment.objects.filter(user=user).values_list("event_id", flat=True)
            return qs.filter(Q(organiser=user) | Q(id__in=assigned_ids) | Q(status__in=[Event.STATUS_PUBLISHED, Event.STATUS_ONGOING]))
        # Participants only see publicly visible events
        return qs.filter(status__in=[Event.STATUS_PUBLISHED, Event.STATUS_REG_CLOSED, Event.STATUS_ONGOING, Event.STATUS_COMPLETED])

    def _check_event_manage_permission(self, event: Event) -> None:
        user = self.request.user
        if user.has_role(Role.SUPER_ADMIN, Role.ADMIN):
            return
        if event.organiser_id == user.id or user_can_access_event(user, event.id):
            return
        raise PermissionDenied("You are not authorized to manage this event.")

    def perform_create(self, serializer):
        org = self.request.user.organisation or ensure_default_roles_and_org()
        event = serializer.save(
            organisation=org,
            organiser=self.request.user,
            created_by=self.request.user,
            updated_by=self.request.user,
            status=Event.STATUS_DRAFT,
        )
        EventAssignment.objects.get_or_create(
            user=self.request.user,
            event_id=event.id,
            role_scope=Role.ORGANIZER,
            defaults={"assigned_by": self.request.user},
        )
        log_audit_event(
            action="event_created",
            entity="event",
            entity_id=event.event_code,
            user=self.request.user,
            metadata={"title": event.title},
            request=self.request,
        )

    def perform_update(self, serializer):
        event = self.get_object()
        self._check_event_manage_permission(event)
        updated = serializer.save(updated_by=self.request.user)
        log_audit_event(
            action="event_updated",
            entity="event",
            entity_id=updated.event_code,
            user=self.request.user,
            metadata={"title": updated.title},
            request=self.request,
        )

    def perform_destroy(self, instance):
        self._check_event_manage_permission(instance)
        if instance.status != Event.STATUS_DRAFT:
            raise PermissionDenied("Only Draft events can be deleted. Published or active events must be cancelled.")
        code = instance.event_code
        super().perform_destroy(instance)
        log_audit_event(
            action="event_draft_deleted",
            entity="event",
            entity_id=code,
            user=self.request.user,
            request=self.request,
        )

    @extend_schema(summary="Public event discovery list", tags=["Events"])
    @action(detail=False, methods=["get"], url_path="public")
    def public_list(self, request):
        qs = Event.objects.select_related("organisation", "organiser", "venue", "category").filter(
            status__in=[Event.STATUS_PUBLISHED, Event.STATUS_REG_CLOSED, Event.STATUS_ONGOING]
        )
        q = request.query_params.get("search", "").strip()
        if q:
            qs = qs.filter(Q(title__icontains=q) | Q(description__icontains=q) | Q(venue__city__icontains=q))
        page = self.paginate_queryset(qs)
        if page is not None:
            return self.get_paginated_response(EventSerializer(page, many=True).data)
        return Response({"results": EventSerializer(qs, many=True).data})

    @extend_schema(summary="Public event detail", tags=["Events"])
    @action(detail=True, methods=["get"], url_path="public-detail")
    def public_detail(self, request, pk=None):
        event = Event.objects.select_related("organisation", "organiser", "venue", "category").filter(pk=pk).first()
        if not event or not event.is_publicly_visible:
            return Response({"error": "Event not found or not published."}, status=status.HTTP_404_NOT_FOUND)
        return Response(EventSerializer(event).data)

    @extend_schema(summary="List events pending Admin approval", tags=["Events"])
    @action(detail=False, methods=["get"], url_path="pending-approvals")
    def pending_approvals(self, request):
        qs = Event.objects.filter(status=Event.STATUS_PENDING_APPROVAL).select_related("organiser", "venue", "category")
        return Response({"results": EventSerializer(qs, many=True).data})

    @extend_schema(summary="Submit draft event for Admin approval", tags=["Events"])
    @action(detail=True, methods=["post"])
    def submit(self, request, pk=None):
        event = self.get_object()
        self._check_event_manage_permission(event)
        updated = submit_event_for_approval(event, request.user, request=request)
        return Response(EventSerializer(updated).data)

    @extend_schema(request=EventActionReasonSerializer, summary="Approve and publish event (Admin/Super Admin)", tags=["Events"])
    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        event = self.get_object()
        notes = request.data.get("notes", "")
        updated = approve_event(event, request.user, notes=notes, request=request)
        return Response(EventSerializer(updated).data)

    @extend_schema(request=EventActionReasonSerializer, summary="Reject event back to Draft (Admin/Super Admin)", tags=["Events"])
    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        event = self.get_object()
        reason = request.data.get("reason", "")
        updated = reject_event(event, request.user, reason=reason, request=request)
        return Response(EventSerializer(updated).data)

    @extend_schema(summary="Publish event directly (if approval not required or Admin)", tags=["Events"])
    @action(detail=True, methods=["post"])
    def publish(self, request, pk=None):
        event = self.get_object()
        self._check_event_manage_permission(event)
        updated = publish_event(event, request.user, request=request)
        return Response(EventSerializer(updated).data)

    @extend_schema(summary="Close registration for event", tags=["Events"])
    @action(detail=True, methods=["post"], url_path="close-registration")
    def close_registration(self, request, pk=None):
        event = self.get_object()
        self._check_event_manage_permission(event)
        updated = transition_event_status(event, Event.STATUS_REG_CLOSED, request.user, "event_registration_closed", request)
        return Response(EventSerializer(updated).data)

    @extend_schema(summary="Mark event as Ongoing", tags=["Events"])
    @action(detail=True, methods=["post"])
    def start(self, request, pk=None):
        event = self.get_object()
        self._check_event_manage_permission(event)
        updated = transition_event_status(event, Event.STATUS_ONGOING, request.user, "event_started", request)
        return Response(EventSerializer(updated).data)

    @extend_schema(summary="Mark event as Completed", tags=["Events"])
    @action(detail=True, methods=["post"])
    def complete(self, request, pk=None):
        event = self.get_object()
        self._check_event_manage_permission(event)
        updated = transition_event_status(event, Event.STATUS_COMPLETED, request.user, "event_completed", request)
        return Response(EventSerializer(updated).data)

    @extend_schema(request=EventActionReasonSerializer, summary="Cancel event permanently preserving history", tags=["Events"])
    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        event = self.get_object()
        self._check_event_manage_permission(event)
        reason = request.data.get("reason", "")
        updated = cancel_event(event, request.user, reason=reason, request=request)
        return Response(EventSerializer(updated).data)

    @extend_schema(summary="Clone an event into a new Draft", tags=["Events"])
    @action(detail=True, methods=["post"])
    def clone(self, request, pk=None):
        event = self.get_object()
        self._check_event_manage_permission(event)
        cloned = clone_event(event, request.user, request=request)
        return Response(EventSerializer(cloned).data, status=status.HTTP_201_CREATED)

    @extend_schema(summary="Event command centre statistics", tags=["Events"])
    @action(detail=True, methods=["get"])
    def stats(self, request, pk=None):
        event = self.get_object()
        self._check_event_manage_permission(event)
        from apps.registrations.models import Registration, WaitlistEntry

        regs = event.registrations
        approved = regs.filter(status=Registration.STATUS_APPROVED).count()
        pending_approval = regs.filter(status=Registration.STATUS_PENDING_APPROVAL).count()
        pending_ver = regs.filter(status=Registration.STATUS_PENDING_VERIFICATION).count()
        rejected = regs.filter(status=Registration.STATUS_REJECTED).count()
        cancelled = regs.filter(status=Registration.STATUS_CANCELLED).count()
        waitlisted = event.waitlist_entries.filter(status=WaitlistEntry.STATUS_WAITING).count()
        offered = event.waitlist_entries.filter(status=WaitlistEntry.STATUS_OFFERED).count()
        remaining = max(0, event.max_capacity - approved - offered)
        utilisation = round(((approved + offered) / event.max_capacity) * 100, 1) if event.max_capacity > 0 else 0.0

        return Response({
            "event_code": event.event_code,
            "status": event.status,
            "max_capacity": event.max_capacity,
            "approved_count": approved,
            "pending_approval_count": pending_approval,
            "pending_verification_count": pending_ver,
            "rejected_count": rejected,
            "cancelled_count": cancelled,
            "waitlist_count": waitlisted,
            "waitlist_offered_count": offered,
            "remaining_seats": remaining,
            "capacity_utilisation_pct": utilisation,
            "sessions_count": event.sessions.count(),
            "speakers_count": event.speakers.count(),
        })

    @extend_schema(summary="Event audit activity & queued notification outbox", tags=["Events"])
    @action(detail=True, methods=["get"])
    def activity(self, request, pk=None):
        event = self.get_object()
        self._check_event_manage_permission(event)
        logs = AuditLog.objects.filter(entity_id=event.event_code).order_by("-created_at")[:25]
        outbox = NotificationOutbox.objects.filter(event=event).order_by("-created_at")[:20]
        return Response({
            "audit_logs": [
                {
                    "audit_code": l.audit_code,
                    "action": l.action,
                    "actor_role": l.actor_role,
                    "result": l.result,
                    "reason": l.reason,
                    "created_at": l.created_at,
                }
                for l in logs
            ],
            "notifications_outbox": NotificationOutboxSerializer(outbox, many=True).data,
        })
