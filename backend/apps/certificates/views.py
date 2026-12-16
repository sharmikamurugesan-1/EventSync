from django.http import HttpResponse
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from apps.certificates.models import Certificate, CertificateTemplate
from apps.certificates.services import (
    evaluate_eligibility,
    generate_certificate_pdf_bytes,
    issue_certificate,
    reissue_certificate,
    revoke_certificate,
)
from apps.permissions.drf_permissions import IsOrganizerOrAbove
from apps.permissions.models import Role
from apps.registrations.models import Registration


class CertificateTemplateSerializer(serializers.ModelSerializer):
    event_title = serializers.CharField(source="event.title", read_only=True)

    class Meta:
        model = CertificateTemplate
        fields = [
            "id",
            "event",
            "event_title",
            "name",
            "certificate_type",
            "title",
            "organiser_name",
            "signatory_name",
            "signatory_designation",
            "custom_text",
            "require_approved_registration",
            "require_event_attendance",
            "min_attendance_percentage",
            "require_shift_completion",
            "require_organiser_approval",
            "is_active",
        ]


class CertificateSerializer(serializers.ModelSerializer):
    recipient_name = serializers.CharField(source="recipient.full_name", read_only=True)
    recipient_email = serializers.CharField(source="recipient.email", read_only=True)
    event_title = serializers.CharField(source="event.title", read_only=True)
    certificate_type = serializers.CharField(source="template.certificate_type", read_only=True)

    class Meta:
        model = Certificate
        fields = [
            "id",
            "certificate_number",
            "verification_code",
            "template",
            "event",
            "event_title",
            "certificate_type",
            "recipient",
            "recipient_name",
            "recipient_email",
            "status",
            "version",
            "issued_at",
            "revocation_reason",
            "reissue_history",
        ]


class CertificateTemplateViewSet(viewsets.ModelViewSet):
    queryset = CertificateTemplate.objects.select_related("event")
    serializer_class = CertificateTemplateSerializer
    permission_classes = [IsOrganizerOrAbove]
    filterset_fields = ["event", "certificate_type"]


class CertificateViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = CertificateSerializer
    filterset_fields = ["event", "status"]

    def get_queryset(self):
        qs = Certificate.objects.select_related("template", "event", "recipient")
        user = self.request.user
        if user.has_role(Role.SUPER_ADMIN, Role.ADMIN, Role.ORGANIZER):
            return qs
        return qs.filter(recipient=user)

    @extend_schema(summary="List my issued certificates", tags=["Certificates"])
    @action(detail=False, methods=["get"], url_path="my-certificates")
    def my_certificates(self, request):
        qs = Certificate.objects.filter(recipient=request.user).select_related("template", "event")
        return Response({"results": CertificateSerializer(qs, many=True).data})

    @extend_schema(summary="Check eligibility and issue certificates for a template", tags=["Certificates"])
    @action(detail=False, methods=["post"], url_path="bulk-issue", permission_classes=[IsOrganizerOrAbove])
    def bulk_issue(self, request):
        template_id = request.data.get("template_id")
        template = CertificateTemplate.objects.select_related("event").filter(pk=template_id).first()
        if not template:
            return Response({"error": "Template not found."}, status=status.HTTP_404_NOT_FOUND)

        regs = Registration.objects.filter(event=template.event, status=Registration.STATUS_APPROVED).select_related("participant")
        issued, ineligible = [], []
        for r in regs:
            ok, reason = evaluate_eligibility(template, r.participant)
            if not ok:
                ineligible.append({"email": r.participant.email, "reason": reason})
                continue
            try:
                cert = issue_certificate(template, r.participant, actor=request.user, request=request)
                issued.append(cert.certificate_number)
            except Exception as exc:
                ineligible.append({"email": r.participant.email, "reason": str(exc)})
        return Response({"issued": issued, "ineligible": ineligible})

    @extend_schema(summary="Download PDF certificate", tags=["Certificates"])
    @action(detail=True, methods=["get"])
    def pdf(self, request, pk=None):
        cert = self.get_object()
        if cert.recipient_id != request.user.id and not request.user.has_role(Role.SUPER_ADMIN, Role.ADMIN, Role.ORGANIZER):
            raise PermissionDenied("Not authorized to download this certificate.")
        if cert.status != Certificate.STATUS_ISSUED:
            return Response({"error": f"Certificate cannot be downloaded (status: {cert.status})."}, status=status.HTTP_400_BAD_REQUEST)
        pdf_bytes = generate_certificate_pdf_bytes(cert)
        resp = HttpResponse(pdf_bytes, content_type="application/pdf")
        resp["Content-Disposition"] = f'attachment; filename="{cert.certificate_number}.pdf"'
        return resp

    @extend_schema(summary="Revoke certificate with reason", tags=["Certificates"])
    @action(detail=True, methods=["post"], permission_classes=[IsOrganizerOrAbove])
    def revoke(self, request, pk=None):
        cert = self.get_object()
        updated = revoke_certificate(cert, actor=request.user, reason=request.data.get("reason", ""), request=request)
        return Response(CertificateSerializer(updated).data)

    @extend_schema(summary="Reissue certificate", tags=["Certificates"])
    @action(detail=True, methods=["post"], permission_classes=[IsOrganizerOrAbove])
    def reissue(self, request, pk=None):
        cert = self.get_object()
        updated = reissue_certificate(cert, actor=request.user, reason=request.data.get("reason", "Reissued"), request=request)
        return Response(CertificateSerializer(updated).data)


class PublicCertificateVerifyView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(summary="Publicly verify certificate authenticity (minimal disclosure)", tags=["Certificates"])
    def get(self, request, verification_code: str):
        cert = Certificate.objects.select_related("event", "recipient", "template").filter(
            verification_code=verification_code.strip()
        ).first()
        if not cert:
            return Response({"valid": False, "reason": "Certificate not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(
            {
                "valid": cert.status == Certificate.STATUS_ISSUED,
                "certificate_number": cert.certificate_number,
                "recipient_name": cert.recipient.full_name,
                "event_title": cert.event.title,
                "certificate_type": cert.template.certificate_type,
                "status": cert.status,
                "issued_at": cert.issued_at,
            }
        )
