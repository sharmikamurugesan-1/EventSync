from django.http import HttpResponse
from drf_spectacular.utils import extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from apps.permissions.drf_permissions import IsOrganizerOrAbove, IsStaffOrAbove, user_can_access_event
from apps.permissions.models import EventAssignment, Role
from apps.registrations.models import Registration
from apps.tickets.models import QRToken, Ticket
from apps.tickets.serializers import TicketSerializer
from apps.tickets.services import (
    generate_ticket_pdf_bytes,
    hash_qr_token,
    issue_ticket_for_registration,
    reissue_ticket,
    revoke_ticket,
)


class TicketViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = TicketSerializer
    filterset_fields = ["event", "status", "ticket_type"]
    search_fields = [
        "ticket_code",
        "registration__registration_code",
        "participant__full_name",
        "participant__email",
        "event__title",
    ]

    def get_queryset(self):
        qs = Ticket.objects.select_related("event", "event__venue", "participant", "registration").prefetch_related(
            "qr_tokens"
        )
        user = self.request.user
        if user.has_role(Role.SUPER_ADMIN, Role.ADMIN):
            return qs
        if user.has_role(Role.ORGANIZER, Role.STAFF):
            assigned_ids = EventAssignment.objects.filter(user=user).values_list("event_id", flat=True)
            return qs.filter(event_id__in=assigned_ids, organisation=user.organisation)
        return qs.filter(participant=user)

    @extend_schema(summary="List current user's own tickets", tags=["Tickets"])
    @action(detail=False, methods=["get"], url_path="my-tickets")
    def my_tickets(self, request):
        qs = Ticket.objects.filter(participant=request.user).select_related(
            "event", "event__venue", "participant", "registration"
        ).prefetch_related("qr_tokens")
        return Response({"results": TicketSerializer(qs, many=True, context={"request": request}).data})

    @extend_schema(summary="Generate ticket for an approved registration", tags=["Tickets"])
    @action(detail=False, methods=["post"], permission_classes=[IsOrganizerOrAbove])
    def generate(self, request):
        reg_id = request.data.get("registration_id")
        ticket_type = request.data.get("ticket_type", Ticket.TYPE_STANDARD)
        reg = Registration.objects.select_related("event", "participant").filter(pk=reg_id).first()
        if not reg:
            return Response({"error": "Registration not found."}, status=status.HTTP_404_NOT_FOUND)
        if not request.user.has_role(Role.SUPER_ADMIN, Role.ADMIN) and not user_can_access_event(
            request.user, reg.event_id
        ):
            raise PermissionDenied("You are not authorized to issue tickets for this event.")
        ticket = issue_ticket_for_registration(reg, actor=request.user, ticket_type=ticket_type, request=request)
        return Response(TicketSerializer(ticket, context={"request": request}).data, status=status.HTTP_201_CREATED)

    @extend_schema(summary="Download branded PDF ticket", tags=["Tickets"])
    @action(detail=True, methods=["get"], url_path="pdf")
    def download_pdf(self, request, pk=None):
        ticket = self.get_object()
        if ticket.participant_id != request.user.id and not request.user.has_role(
            Role.SUPER_ADMIN, Role.ADMIN, Role.ORGANIZER, Role.STAFF
        ):
            raise PermissionDenied("Not authorized to download this ticket.")
        pdf_bytes = generate_ticket_pdf_bytes(ticket)
        resp = HttpResponse(pdf_bytes, content_type="application/pdf")
        resp["Content-Disposition"] = f'attachment; filename="{ticket.ticket_code}.pdf"'
        return resp

    @extend_schema(summary="Reissue ticket (invalidates old QR immediately)", tags=["Tickets"])
    @action(detail=True, methods=["post"], permission_classes=[IsOrganizerOrAbove])
    def reissue(self, request, pk=None):
        ticket = self.get_object()
        reason = request.data.get("reason", "Reissued by organizer")
        updated = reissue_ticket(ticket, actor=request.user, reason=reason, request=request)
        return Response(TicketSerializer(updated, context={"request": request}).data)

    @extend_schema(summary="Revoke ticket and invalidate QR", tags=["Tickets"])
    @action(detail=True, methods=["post"], permission_classes=[IsOrganizerOrAbove])
    def revoke(self, request, pk=None):
        ticket = self.get_object()
        reason = request.data.get("reason", "")
        updated = revoke_ticket(ticket, actor=request.user, reason=reason, request=request)
        return Response(TicketSerializer(updated, context={"request": request}).data)

    @extend_schema(summary="Ticket reissue & revocation history", tags=["Tickets"])
    @action(detail=True, methods=["get"])
    def history(self, request, pk=None):
        ticket = self.get_object()
        return Response({"ticket_code": ticket.ticket_code, "version": ticket.version, "history": ticket.reissue_history})

    @extend_schema(summary="Validate a QR token without recording check-in", tags=["Tickets"])
    @action(detail=False, methods=["post"], url_path="validate-qr", permission_classes=[IsStaffOrAbove])
    def validate_qr(self, request):
        raw_token = (request.data.get("token") or "").strip()
        if not raw_token:
            return Response({"valid": False, "reason": "Token is required."}, status=status.HTTP_400_BAD_REQUEST)
        qr = QRToken.objects.select_related("ticket", "ticket__event", "ticket__participant", "registration").filter(
            token_hash=hash_qr_token(raw_token)
        ).first()
        if not qr:
            return Response({"valid": False, "reason": "Invalid or unrecognized QR token."}, status=status.HTTP_404_NOT_FOUND)
        if qr.status != QRToken.STATUS_ACTIVE or qr.ticket.status != Ticket.STATUS_ACTIVE:
            return Response(
                {
                    "valid": False,
                    "reason": f"Token is {qr.status} (ticket status: {qr.ticket.status}).",
                    "ticket_code": qr.ticket.ticket_code,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(
            {
                "valid": True,
                "ticket_code": qr.ticket.ticket_code,
                "event_id": qr.ticket.event_id,
                "event_title": qr.ticket.event.title,
                "participant_name": qr.ticket.participant.full_name,
                "registration_code": qr.registration.registration_code,
            }
        )

    @extend_schema(summary="Event ticket statistics", tags=["Tickets"])
    @action(detail=False, methods=["get"], url_path="event-stats", permission_classes=[IsStaffOrAbove])
    def event_stats(self, request):
        event_id = request.query_params.get("event_id")
        if not event_id:
            return Response({"error": "event_id is required."}, status=status.HTTP_400_BAD_REQUEST)
        qs = Ticket.objects.filter(event_id=event_id)
        return Response(
            {
                "total": qs.count(),
                "active": qs.filter(status=Ticket.STATUS_ACTIVE).count(),
                "used": qs.filter(status=Ticket.STATUS_USED).count(),
                "revoked": qs.filter(status=Ticket.STATUS_REVOKED).count(),
                "cancelled": qs.filter(status=Ticket.STATUS_CANCELLED).count(),
            }
        )
