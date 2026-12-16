from django.urls import include, path
from rest_framework.routers import DefaultRouter
from apps.attendance.views import EventAttendanceViewSet

router = DefaultRouter()
router.register("", EventAttendanceViewSet, basename="attendance")

urlpatterns = [
    path("", include(router.urls)),
]
