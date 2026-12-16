import os
from django.http import HttpResponse
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from apps.audit.services import log_audit_event
from apps.permissions.drf_permissions import IsOrganizerOrAbove
from apps.permissions.services import ensure_default_roles_and_org
from apps.reports.models import GeneratedReport
from apps.reports.services import build_report_file


class GeneratedReportSerializer(serializers.ModelSerializer):
    generated_by_name = serializers.CharField(source="generated_by.full_name", read_only=True, default="System")

    class Meta:
        model = GeneratedReport
        fields = [
            "id",
            "report_code",
            "report_type",
            "export_format",
            "event",
            "status",
            "total_records",
            "generated_by_name",
            "created_at",
        ]
        read_only_fields = ["id", "report_code", "status", "total_records", "generated_by_name", "created_at"]


class GeneratedReportViewSet(viewsets.ModelViewSet):
    serializer_class = GeneratedReportSerializer
    permission_classes = [IsOrganizerOrAbove]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        qs = GeneratedReport.objects.select_related("generated_by", "event")
        if self.request.user.organisation_id:
            qs = qs.filter(organisation_id=self.request.user.organisation_id)
        return qs

    def perform_create(self, serializer):
        org = self.request.user.organisation or ensure_default_roles_and_org()
        report = serializer.save(organisation=org, generated_by=self.request.user)
        build_report_file(report)
        log_audit_event(
            action="report_generated",
            entity="report",
            entity_id=report.report_code,
            user=self.request.user,
            metadata={"type": report.report_type, "format": report.export_format, "total": report.total_records},
            request=self.request,
        )

    @extend_schema(summary="Download completed report file (CSV/XLSX/PDF)", tags=["Reports"])
    @action(detail=True, methods=["get"])
    def download(self, request, pk=None):
        report = self.get_object()
        if report.status != GeneratedReport.STATUS_COMPLETED or not report.file_path or not os.path.exists(report.file_path):
            return Response({"error": "Report file is not ready."}, status=status.HTTP_404_NOT_FOUND)

        mime_map = {
            "csv": "text/csv",
            "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "pdf": "application/pdf",
        }
        with open(report.file_path, "rb") as f:
            data = f.read()
        resp = HttpResponse(data, content_type=mime_map.get(report.export_format, "application/octet-stream"))
        resp["Content-Disposition"] = f'attachment; filename="{report.report_code}.{report.export_format}"'
        return resp
