from django.urls import include, path
from rest_framework.routers import DefaultRouter
from apps.venues.views import VenueViewSet

router = DefaultRouter()
router.register("", VenueViewSet, basename="venue")

urlpatterns = [
    path("", include(router.urls)),
]
