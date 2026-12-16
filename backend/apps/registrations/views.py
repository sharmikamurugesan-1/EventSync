import csv
import io
from django.contrib.auth import get_user_model
from django.http import HttpResponse
from drf_spectacular.utils import extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from apps.events.models import Event
from apps.permissions.drf_permissions import IsOrganizerOrAbove, IsStaffOrAbove, user_can_access_event
from apps.permissions.models import Role, UserRole
from apps.registrations.models import ImportJob, Registration, RegistrationQuestion, WaitlistEntry
from apps.registrations.serializers import (
    ImportJobSerializer,
    ManualRegistrationCreateSerializer,
    PublicRegistrationCreateSerializer,
    RegistrationQuestionSerializer,
    RegistrationSerializer,
    WaitlistEntrySerializer,
)
from apps.registrations.services import (
    approve_registration,
    cancel_registration,
    confirm_waitlist_offer,
    expire_stale_waitlist_offers,
    process_bulk_import,
    promote_next_waitlist_entry,
    register_participant,
    reject_registration,
)

User = get_user_model()


class RegistrationQuestionViewSet(viewsets.ModelViewSet):
    serializer_class = RegistrationQuestionSerializer
    filterset_fields = ["event"]

    def get_queryset(self):
        return RegistrationQuestion.objects.select_related("event")

    def get_permissions(self):
        if self.action in ["list", "retrieve"]:
            return [IsAuthenticated()]
        return [IsOrganizerOrAbove()]


class RegistrationViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = RegistrationSerializer
    filterset_fields = ["event", "status", "source"]
    search_fields = ["registration_code", "participant__full_name", "participant__email", "event__title"]

    def get_queryset(self):
        qs = Registration.objects.select_related("participant", "event", "organisation").prefetch_related("answers__question")
        user = self.request.user
        if user.has_role(Role.SUPER_ADMIN, Role.ADMIN):
            return qs
        if user.has_role(Role.ORGANIZER, Role.STAFF):
            return qs.filter(organisation=user.organisation)
        return qs.filter(participant=user)

    @extend_schema(request=PublicRegistrationCreateSerializer, summary="Public participant event registration", tags=["Registrations"])
    @action(detail=False, methods=["post"], url_path="register")
    def public_register(self, request):
        serializer = PublicRegistrationCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        reg = register_participant(
            participant=request.user,
            event_id=serializer.validated_data["event_id"],
            answers=serializer.validated_data.get("answers"),
            source=Registration.SOURCE_PUBLIC,
            actor=request.user,
            request=request,
        )
        return Response(RegistrationSerializer(reg).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=ManualRegistrationCreateSerializer, summary="Manual staff/organiser registration", tags=["Registrations"])
    @action(detail=False, methods=["post"], url_path="manual", permission_classes=[IsStaffOrAbove])
    def manual_register(self, request):
        serializer = ManualRegistrationCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        event = Event.objects.filter(pk=data["event_id"]).first()
        if not event:
            return Response({"error": "Event not found."}, status=status.HTTP_404_NOT_FOUND)
        if not request.user.has_role(Role.SUPER_ADMIN, Role.ADMIN) and not user_can_access_event(request.user, event.id):
            raise PermissionDenied("You are not assigned to this event.")

        email = data["email"].strip().lower()
        participant = User.objects.filter(email=email).first()
        if not participant:
            part_role, _ = Role.objects.get_or_create(name=Role.PARTICIPANT)
            participant = User.objects.create_user(
                email=email,
                full_name=data["full_name"].strip(),
                phone=data.get("phone", ""),
                password=None,
                organisation=event.organisation,
                is_email_verified=True,
            )
            participant.set_unusable_password()
            participant.save(update_fields=["password"])
            UserRole.objects.get_or_create(user=participant, role=part_role, organisation=event.organisation)
        elif not participant.is_email_verified:
            participant.is_email_verified = True
            participant.save(update_fields=["is_email_verified", "updated_at"])

        reg = register_participant(
            participant=participant,
            event_id=event.id,
            answers=data.get("answers"),
            source=Registration.SOURCE_MANUAL,
            actor=request.user,
            request=request,
        )
        return Response(RegistrationSerializer(reg).data, status=status.HTTP_201_CREATED)

    @extend_schema(summary="Approve a pending registration", tags=["Registrations"])
    @action(detail=True, methods=["post"], permission_classes=[IsOrganizerOrAbove])
    def approve(self, request, pk=None):
        reg = self.get_object()
        if not request.user.has_role(Role.SUPER_ADMIN, Role.ADMIN) and not user_can_access_event(request.user, reg.event_id):
            raise PermissionDenied("Not authorized for this event.")
        updated = approve_registration(reg.id, request.user, request=request)
        return Response(RegistrationSerializer(updated).data)

    @extend_schema(summary="Reject a pending registration", tags=["Registrations"])
    @action(detail=True, methods=["post"], permission_classes=[IsOrganizerOrAbove])
    def reject(self, request, pk=None):
        reg = self.get_object()
        if not request.user.has_role(Role.SUPER_ADMIN, Role.ADMIN) and not user_can_access_event(request.user, reg.event_id):
            raise PermissionDenied("Not authorized for this event.")
        reason = request.data.get("reason", "")
        updated = reject_registration(reg.id, request.user, reason=reason, request=request)
        return Response(RegistrationSerializer(updated).data)

    @extend_schema(summary="Bulk approve pending registrations", tags=["Registrations"])
    @action(detail=False, methods=["post"], url_path="bulk-approve", permission_classes=[IsOrganizerOrAbove])
    def bulk_approve(self, request):
        ids = request.data.get("registration_ids", [])
        approved_codes = []
        errors = []
        for rid in ids:
            try:
                reg = approve_registration(int(rid), request.user, request=request)
                approved_codes.append(reg.registration_code)
            except Exception as exc:
                errors.append({"id": rid, "error": str(exc)})
        return Response({"approved": approved_codes, "errors": errors})

    @extend_schema(summary="Cancel a registration (triggers FIFO waitlist promotion if approved)", tags=["Registrations"])
    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        reg = self.get_object()
        reason = request.data.get("reason", "")
        updated = cancel_registration(reg.id, request.user, reason=reason, request=request)
        return Response(RegistrationSerializer(updated).data)


class WaitlistViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = WaitlistEntrySerializer
    filterset_fields = ["event", "status"]

    def get_queryset(self):
        qs = WaitlistEntry.objects.select_related("event", "registration", "participant")
        user = self.request.user
        if user.has_role(Role.SUPER_ADMIN, Role.ADMIN, Role.ORGANIZER, Role.STAFF):
            return qs
        return qs.filter(participant=user)

    @extend_schema(summary="Confirm an active 12-hour waitlist promotion offer", tags=["Waitlist"])
    @action(detail=True, methods=["post"])
    def confirm(self, request, pk=None):
        reg = confirm_waitlist_offer(int(pk), request.user, request=request)
        return Response(RegistrationSerializer(reg).data)

    @extend_schema(summary="Manually trigger FIFO promotion for an event (Organizer+)", tags=["Waitlist"])
    @action(detail=False, methods=["post"], url_path="promote-next", permission_classes=[IsOrganizerOrAbove])
    def promote_next(self, request):
        event_id = request.data.get("event_id")
        if not event_id:
            return Response({"error": "event_id is required."}, status=status.HTTP_400_BAD_REQUEST)
        entry = promote_next_waitlist_entry(int(event_id), actor=request.user, request=request)
        if not entry:
            return Response({"message": "No eligible waitlist entry or no available seat."})
        return Response(WaitlistEntrySerializer(entry).data)

    @extend_schema(summary="Expire overdue 12-hour waitlist offers and promote next", tags=["Waitlist"])
    @action(detail=False, methods=["post"], url_path="expire-stale", permission_classes=[IsOrganizerOrAbove])
    def expire_stale(self, request):
        count = expire_stale_waitlist_offers()
        return Response({"expired_count": count})


class BulkImportViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = ImportJobSerializer
    permission_classes = [IsOrganizerOrAbove]
    filterset_fields = ["event", "status"]

    def get_queryset(self):
        return ImportJob.objects.select_related("event", "uploaded_by")

    @extend_schema(summary="Upload CSV/Excel for bulk participant registration", tags=["Registrations"])
    @action(detail=False, methods=["post"], parser_classes=[MultiPartParser, FormParser])
    def upload(self, request):
        event_id = request.data.get("event_id")
        uploaded_file = request.FILES.get("file")
        if not event_id or not uploaded_file:
            return Response({"error": "event_id and file are required."}, status=status.HTTP_400_BAD_REQUEST)
        event = Event.objects.filter(pk=event_id).first()
        if not event:
            return Response({"error": "Event not found."}, status=status.HTTP_404_NOT_FOUND)
        job = process_bulk_import(event=event, uploaded_file=uploaded_file, actor=request.user, request=request)
        return Response(ImportJobSerializer(job).data, status=status.HTTP_201_CREATED)

    @extend_schema(summary="Download CSV error report for an import job", tags=["Registrations"])
    @action(detail=True, methods=["get"], url_path="error-report")
    def error_report(self, request, pk=None):
        job = self.get_object()
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["Row", "Email", "Error"])
        for err in job.error_report:
            writer.writerow([err.get("row", ""), err.get("email", ""), err.get("error", "")])
        resp = HttpResponse(buf.getvalue(), content_type="text/csv")
        resp["Content-Disposition"] = f'attachment; filename="{job.job_code}_errors.csv"'
        return resp
