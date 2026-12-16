from django.db import connections
from django.db.utils import OperationalError
from drf_spectacular.utils import extend_schema
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from apps.core.timezone_utils import format_ist, now_utc


class HealthCheckView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(summary="System health check", tags=["System"])
    def get(self, request):
        db_ok = True
        try:
            connections["default"].cursor().execute("SELECT 1")
        except OperationalError:
            db_ok = False

        status_code = 200 if db_ok else 503
        return Response(
            {
                "status": "healthy" if db_ok else "unhealthy",
                "database": "connected" if db_ok else "error",
                "timezone": "Asia/Kolkata",
                "server_time_ist": format_ist(now_utc()),
                "api_version": "v1",
            },
            status=status_code,
        )
