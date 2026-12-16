from django.db.models import Count, Q
from django.db.models.functions import TruncDate
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework.response import Response
from rest_framework.views import APIView
from apps.attendance.models import EventAttendance
from apps.checkin.models import CheckInAttempt
from apps.events.models import Event, NotificationOutbox
from apps.notifications.models import NotificationDeliveryAttempt
from apps.permissions.drf_permissions import IsOrganizerOrAbove
from apps.permissions.models import Role
from apps.registrations.models import Registration, WaitlistEntry
from apps.tickets.models import Ticket
from apps.volunteers.models import VolunteerProfile, VolunteerShift


class AnalyticsOverviewView(APIView):
    permission_classes = [IsOrganizerOrAbove]

    @extend_schema(summary="Rule-based enterprise analytics overview from live database aggregations", tags=["Analytics"])
    def get(self, request):
        event_id = request.query_params.get("event_id")
        category_id = request.query_params.get("category_id")
        venue_id = request.query_params.get("venue_id")
        start_date = request.query_params.get("start_date")
        end_date = request.query_params.get("end_date")

        ev_qs = Event.objects.all()
        if not request.user.has_role(Role.SUPER_ADMIN, Role.ADMIN) and request.user.organisation_id:
            ev_qs = ev_qs.filter(organisation_id=request.user.organisation_id)
        if event_id:
            ev_qs = ev_qs.filter(id=event_id)
        if category_id:
            ev_qs = ev_qs.filter(category_id=category_id)
        if venue_id:
            ev_qs = ev_qs.filter(venue_id=venue_id)
        if start_date:
            ev_qs = ev_qs.filter(start_datetime__date__gte=start_date)
        if end_date:
            ev_qs = ev_qs.filter(start_datetime__date__lte=end_date)

        event_ids = ev_qs.values_list("id", flat=True)
        now = timezone.now()

        event_agg = ev_qs.aggregate(
            total=Count("id"),
            published=Count("id", filter=Q(status=Event.STATUS_PUBLISHED)),
            completed=Count("id", filter=Q(status=Event.STATUS_COMPLETED)),
            cancelled=Count("id", filter=Q(status=Event.STATUS_CANCELLED)),
            upcoming=Count("id", filter=Q(start_datetime__gt=now) & ~Q(status=Event.STATUS_CANCELLED)),
        )

        reg_qs = Registration.objects.filter(event_id__in=event_ids)
        reg_agg = reg_qs.aggregate(
            total=Count("id"),
            approved=Count("id", filter=Q(status=Registration.STATUS_APPROVED)),
            pending_approval=Count("id", filter=Q(status=Registration.STATUS_PENDING_APPROVAL)),
            rejected=Count("id", filter=Q(status=Registration.STATUS_REJECTED)),
            waitlisted=Count("id", filter=Q(status=Registration.STATUS_WAITLISTED)),
            cancelled=Count("id", filter=Q(status=Registration.STATUS_CANCELLED)),
        )
        cancellation_rate = round((reg_agg["cancelled"] / reg_agg["total"]) * 100, 1) if reg_agg["total"] else 0.0

        tickets_issued = Ticket.objects.filter(event_id__in=event_ids).count()
        att_qs = EventAttendance.objects.filter(event_id__in=event_ids)
        att_agg = att_qs.aggregate(
            checked_in=Count("id", filter=Q(status__in=[EventAttendance.STATUS_PRESENT, EventAttendance.STATUS_CHECKED_OUT, EventAttendance.STATUS_LATE])),
            late=Count("id", filter=Q(status=EventAttendance.STATUS_LATE)),
        )
        approved_cnt = reg_agg["approved"] or 0
        checked_in_cnt = att_agg["checked_in"] or 0
        att_pct = round((checked_in_cnt / approved_cnt) * 100, 1) if approved_cnt else 0.0
        no_show_rate = round(((approved_cnt - checked_in_cnt) / approved_cnt) * 100, 1) if approved_cnt else 0.0

        vol_qs = VolunteerProfile.objects.all()
        if request.user.organisation_id:
            vol_qs = vol_qs.filter(organisation_id=request.user.organisation_id)
        shift_qs = VolunteerShift.objects.filter(event_id__in=event_ids)
        vol_agg = {
            "total_volunteers": vol_qs.count(),
            "active_volunteers": vol_qs.filter(is_active=True).count(),
            "completed_shifts": shift_qs.filter(status=VolunteerShift.STATUS_COMPLETED).count(),
            "total_shifts": shift_qs.count(),
        }

        outbox_qs = NotificationOutbox.objects.filter(Q(event_id__in=event_ids) | Q(event__isnull=True))
        notif_agg = {
            "queued_demo": outbox_qs.filter(delivery_status=NotificationOutbox.STATUS_QUEUED_DEMO).count(),
            "total_outbox": outbox_qs.count(),
            "failed_attempts": NotificationDeliveryAttempt.objects.filter(status=NotificationDeliveryAttempt.STATUS_FAILED).count(),
        }

        attempt_qs = CheckInAttempt.objects.filter(event_id__in=event_ids)
        ops_agg = {
            "qr_failures": attempt_qs.filter(method="qr").exclude(result=CheckInAttempt.RES_SUCCESS).count(),
            "otp_failures": attempt_qs.filter(method="otp", result=CheckInAttempt.RES_OTP_FAILED).count(),
            "total_attempts": attempt_qs.count(),
        }

        reg_trend = list(
            reg_qs.annotate(day=TruncDate("created_at"))
            .values("day")
            .annotate(count=Count("id"))
            .order_by("day")[:30]
        )
        att_trend = list(
            att_qs.filter(checked_in_at__isnull=False)
            .annotate(day=TruncDate("checked_in_at"))
            .values("day")
            .annotate(count=Count("id"))
            .order_by("day")[:30]
        )

        return Response(
            {
                "events": event_agg,
                "registrations": {**reg_agg, "cancellation_rate_pct": cancellation_rate},
                "attendance": {
                    "tickets_issued": tickets_issued,
                    "checked_in": checked_in_cnt,
                    "late_arrivals": att_agg["late"],
                    "attendance_percentage": att_pct,
                    "no_show_rate_pct": max(0.0, no_show_rate),
                },
                "volunteers": vol_agg,
                "notifications": notif_agg,
                "operations": ops_agg,
                "trends": {
                    "registrations": [{"date": str(r["day"]), "count": r["count"]} for r in reg_trend],
                    "attendance": [{"date": str(a["day"]), "count": a["count"]} for a in att_trend],
                },
            }
        )
