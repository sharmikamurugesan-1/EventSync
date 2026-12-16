from django.urls import include, path
from rest_framework.routers import DefaultRouter
from apps.registrations.views import (
    BulkImportViewSet,
    RegistrationQuestionViewSet,
    RegistrationViewSet,
    WaitlistViewSet,
)

router = DefaultRouter()
router.register("questions", RegistrationQuestionViewSet, basename="registration-question")
router.register("waitlist", WaitlistViewSet, basename="waitlist")
router.register("imports", BulkImportViewSet, basename="bulk-import")
router.register("", RegistrationViewSet, basename="registration")

urlpatterns = [
    path("", include(router.urls)),
]
