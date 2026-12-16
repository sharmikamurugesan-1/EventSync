from django.urls import include, path
from rest_framework.routers import DefaultRouter
from apps.certificates.views import (
    CertificateTemplateViewSet,
    CertificateViewSet,
    PublicCertificateVerifyView,
)

router = DefaultRouter()
router.register("templates", CertificateTemplateViewSet, basename="certificate-template")
router.register("", CertificateViewSet, basename="certificate")

urlpatterns = [
    path("verify/<str:verification_code>/", PublicCertificateVerifyView.as_view(), name="certificate-verify"),
    path("", include(router.urls)),
]
