from django.urls import include, path
from rest_framework.routers import DefaultRouter
from apps.volunteers.views import VolunteerProfileViewSet, VolunteerShiftViewSet

router = DefaultRouter()
router.register("shifts", VolunteerShiftViewSet, basename="volunteer-shift")
router.register("", VolunteerProfileViewSet, basename="volunteer")

urlpatterns = [
    path("", include(router.urls)),
]
