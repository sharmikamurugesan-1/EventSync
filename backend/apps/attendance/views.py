import csv
import io
from django.http import HttpResponse
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from apps.attendance.models import EventAttendance, SessionAttendance
from apps.attendance.serializers import EventAttendanceSerializer, SessionAttendanceSerializer
from apps.audit.services import log_audit_event
from apps.event_sessions.models import Session
from apps.permissions.drf_permissions import IsOrganizerOrAbove, IsStaffOrAbove, user_can_access_event
from apps.permissions.models import EventAssignment, Role
from apps.registrations.models import Registration
from apps.tickets.models import Ticket


class EventAttendanceViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = EventAttendanceSerializer
    filterset_fields = ["event", "status", "check_in_method", "verification_status"]
    search_fields = ["attendance_code", "participant__full_name", "participant__email", "registration__registration_code"]

    def get_queryset(self):
        qs = EventAttendance.objects.select_related(
            "participant", "event", "registration", "ticket", "checked_in_by"
        )
        user = self.request.user
        if user.has_role(Role.SUPER_ADMIN, Role.ADMIN):
            return qs
        if user.has_role(Role.ORGANIZER, Role.STAFF, Role.VOLUNTEER):
            assigned_ids = EventAssignment.objects.filter(user=user).values_list("event_id", flat=True)
            return qs.filter(event_id__in=assigned_ids, event__organisation=user.organisation)
        return qs.filter(participant=user)

    @extend_schema(summary="Check out a checked-in participant", tags=["Attendance"])
    @action(detail=True, methods=["post"], permission_classes=[IsStaffOrAbove])
    def checkout(self, request, pk=None):
        att = self.get_object()
        if not request.user.has_role(Role.SUPER_ADMIN, Role.ADMIN) and not user_can_access_event(
            request.user, att.event_id
        ):
            raise PermissionDenied("Not authorized for this event.")
        att.checked_out_at = timezone.now()
        att.status = EventAttendance.STATUS_CHECKED_OUT
        att.save(update_fields=["checked_out_at", "status", "updated_at"])
        log_audit_event(
            action="participant_checked_out",
            entity="attendance",
            entity_id=att.attendance_code,
            user=request.user,
            request=request,
        )
        return Response(EventAttendanceSerializer(att).data)

    @extend_schema(summary="Permission-based attendance correction with mandatory reason", tags=["Attendance"])
    @action(detail=True, methods=["post"], permission_classes=[IsStaffOrAbove])
    def correct(self, request, pk=None):
        att = self.get_object()
        if not request.user.has_role(Role.SUPER_ADMIN, Role.ADMIN, Role.ORGANIZER):
            asgn = EventAssignment.objects.filter(
                user=request.user, event_id=att.event_id, can_correct_attendance=True
            ).first()
            if not asgn:
                raise PermissionDenied("You do not have permission to correct attendance records.")

        new_status = request.data.get("status")
        reason = (request.data.get("reason") or "").strip()
        valid_statuses = {c[0] for c in EventAttendance.STATUS_CHOICES}
        if new_status not in valid_statuses:
            raise ValidationError({"status": "Invalid attendance status."})
        if len(reason) < 5:
            raise ValidationError({"reason": "Correction reason (min 5 chars) is required."})

        old_status = att.status
        history = list(att.correction_history or [])
        history.append(
            {
                "old_status": old_status,
                "new_status": new_status,
                "reason": reason,
                "actor": request.user.email,
                "at": timezone.now().isoformat(),
            }
        )
        att.status = new_status
        att.correction_history = history
        att.save(update_fields=["status", "correction_history", "updated_at"])

        log_audit_event(
            action="attendance_corrected",
            entity="attendance",
            entity_id=att.attendance_code,
            user=request.user,
            reason=reason,
            metadata={"old_status": old_status, "new_status": new_status},
            request=request,
        )
        return Response(EventAttendanceSerializer(att).data)

    @extend_schema(summary="Record or list session-level participation (separate from EventAttendance)", tags=["Attendance"])
    @action(detail=False, methods=["get", "post"], url_path="sessions")
    def session_attendance(self, request):
        if request.method == "GET":
            qs = SessionAttendance.objects.select_related("participant", "session", "event")
            event_id = request.query_params.get("event_id")
            session_id = request.query_params.get("session_id")
            if event_id:
                qs = qs.filter(event_id=event_id)
            if session_id:
                qs = qs.filter(session_id=session_id)
            if request.user.has_role(Role.PARTICIPANT) and not request.user.has_role(
                Role.SUPER_ADMIN, Role.ADMIN, Role.ORGANIZER, Role.STAFF
            ):
                qs = qs.filter(participant=request.user)
            return Response({"results": SessionAttendanceSerializer(qs[:100], many=True).data})

        if not request.user.has_role(Role.SUPER_ADMIN, Role.ADMIN, Role.ORGANIZER, Role.STAFF):
            raise PermissionDenied("Only staff or above can record session attendance.")

        session_id = request.data.get("session_id")
        participant_id = request.data.get("participant_id")
        method = request.data.get("verification_method", EventAttendance.METHOD_QR)

        ses = Session.objects.select_related("event").filter(pk=session_id).first()
        if not ses:
            return Response({"error": "Session not found."}, status=status.HTTP_404_NOT_FOUND)

        ev_att = EventAttendance.objects.filter(event=ses.event, participant_id=participant_id).first()
        if not ev_att:
            return Response(
                {"error": "Participant must have an EventAttendance record before session check-in."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        existing = SessionAttendance.objects.filter(participant_id=participant_id, session=ses).first()
        if existing:
            return Response(
                {"error": "Participant already checked into this session."},
                status=status.HTTP_409_CONFLICT,
            )

        sa = SessionAttendance.objects.create(
            event_attendance=ev_att,
            participant_id=participant_id,
            event=ses.event,
            session=ses,
            verification_method=method,
            checked_in_by=request.user,
        )
        log_audit_event(
            action="session_attendance_recorded",
            entity="session_attendance",
            entity_id=ses.session_code,
            user=request.user,
            metadata={"participant_id": participant_id},
            request=request,
        )
        return Response(SessionAttendanceSerializer(sa).data, status=status.HTTP_201_CREATED)

    @extend_schema(summary="Live attendance statistics for an event", tags=["Attendance"])
    @action(detail=False, methods=["get"], permission_classes=[IsStaffOrAbove])
    def stats(self, request):
        event_id = request.query_params.get("event_id")
        if not event_id:
            return Response({"error": "event_id is required."}, status=status.HTTP_400_BAD_REQUEST)
        if not request.user.has_role(Role.SUPER_ADMIN, Role.ADMIN) and not user_can_access_event(
            request.user, int(event_id)
        ):
            raise PermissionDenied("Not authorized for this event.")

        total_regs = Registration.objects.filter(event_id=event_id, status=Registration.STATUS_APPROVED).count()
        tickets_issued = Ticket.objects.filter(event_id=event_id).count()
        checked_in = EventAttendance.objects.filter(
            event_id=event_id,
            status__in=[EventAttendance.STATUS_PRESENT, EventAttendance.STATUS_CHECKED_OUT, EventAttendance.STATUS_LATE],
        ).count()
        remaining = max(0, total_regs - checked_in)
        pct = round((checked_in / total_regs) * 100, 1) if total_regs > 0 else 0.0

        sessions = Session.objects.filter(event_id=event_id)
        session_stats = [
            {
                "id": s.id,
                "session_code": s.session_code,
                "title": s.title,
                "capacity": s.capacity,
                "checked_in": SessionAttendance.objects.filter(session=s).count(),
            }
            for s in sessions
        ]

        return Response(
            {
                "event_id": int(event_id),
                "total_registrations": total_regs,
                "tickets_issued": tickets_issued,
                "checked_in": checked_in,
                "remaining": remaining,
                "attendance_percentage": pct,
                "sessions": session_stats,
            }
        )

    @extend_schema(summary="Export event attendance CSV", tags=["Attendance"])
    @action(detail=False, methods=["get"], permission_classes=[IsOrganizerOrAbove])
    def export(self, request):
        event_id = request.query_params.get("event_id")
        qs = self.get_queryset()
        if event_id:
            qs = qs.filter(event_id=event_id)

        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow([
            "Attendance Code",
            "Participant ID",
            "Participant Name",
            "Event",
            "Method",
            "Status",
            "Verification",
            "Checked In At (UTC)",
        ])
        for a in qs:
            writer.writerow([
                a.attendance_code,
                a.participant.public_id,
                a.participant.full_name,
                a.event.title,
                a.check_in_method,
                a.status,
                a.verification_status,
                a.checked_in_at.isoformat() if a.checked_in_at else "",
            ])
        resp = HttpResponse(buf.getvalue(), content_type="text/csv")
        resp["Content-Disposition"] = 'attachment; filename="eventsync_attendance.csv"'
        return resp
