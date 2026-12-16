from django.urls import include, path
from rest_framework.routers import DefaultRouter
from apps.event_sessions.views import SessionViewSet, SpeakerViewSet

router = DefaultRouter()
router.register("speakers", SpeakerViewSet, basename="speaker")
router.register("", SessionViewSet, basename="session")

urlpatterns = [
    path("", include(router.urls)),
]
