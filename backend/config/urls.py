from django.contrib import admin
from django.urls import include, path, re_path
from django.views.generic import TemplateView
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from apps.core.views import HealthCheckView
from apps.permissions.views import AssignRoleView, RoleListView

urlpatterns = [
    path("admin/", admin.site.urls),
    # Versioned API v1
    path("api/v1/health/", HealthCheckView.as_view(), name="api-health"),
    path("api/v1/schema/", SpectacularAPIView.as_view(), name="api-schema"),
    path("api/v1/docs/", SpectacularSwaggerView.as_view(url_name="api-schema"), name="api-docs"),
    path("api/v1/auth/", include("apps.accounts.urls")),
    path("api/v1/roles/", RoleListView.as_view(), name="rbac-roles"),
    path("api/v1/roles/assign/", AssignRoleView.as_view(), name="rbac-assign"),
    path("api/v1/venues/", include("apps.venues.urls")),
    path("api/v1/events/", include("apps.events.urls")),
    path("api/v1/sessions/", include("apps.event_sessions.urls")),
    path("api/v1/registrations/", include("apps.registrations.urls")),
    path("api/v1/tickets/", include("apps.tickets.urls")),
    path("api/v1/attendance/", include("apps.attendance.urls")),
    path("api/v1/checkin/", include("apps.checkin.urls")),
    path("api/v1/volunteers/", include("apps.volunteers.urls")),
    path("api/v1/notifications/", include("apps.notifications.urls")),
    path("api/v1/analytics/", include("apps.analytics.urls")),
    path("api/v1/reports/", include("apps.reports.urls")),
    path("api/v1/certificates/", include("apps.certificates.urls")),
    path("api/v1/feedback/", include("apps.feedback.urls")),
    # React SPA catch-all (serves frontend/dist via backend/spa)
    re_path(r"^(?!api/|admin/|static/|media/|ws/).*$", TemplateView.as_view(template_name="index.html"), name="spa-index"),
]
