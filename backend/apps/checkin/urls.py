from django.urls import include, path
from rest_framework.routers import DefaultRouter
from apps.checkin.views import (
    CheckInAttemptViewSet,
    GeoValidateView,
    ManualCheckInView,
    OTPRequestView,
    OTPVerifyView,
    QRCheckInView,
)

router = DefaultRouter()
router.register("attempts", CheckInAttemptViewSet, basename="checkin-attempt")

urlpatterns = [
    path("qr/", QRCheckInView.as_view(), name="checkin-qr"),
    path("manual/", ManualCheckInView.as_view(), name="checkin-manual"),
    path("otp/request/", OTPRequestView.as_view(), name="checkin-otp-request"),
    path("otp/verify/", OTPVerifyView.as_view(), name="checkin-otp-verify"),
    path("validate-geo/", GeoValidateView.as_view(), name="checkin-validate-geo"),
    path("", include(router.urls)),
]
