from django.urls import include, path
from rest_framework.routers import DefaultRouter
from apps.events.views import EventCategoryViewSet, EventViewSet

router = DefaultRouter()
router.register("categories", EventCategoryViewSet, basename="event-category")
router.register("", EventViewSet, basename="event")

urlpatterns = [
    path("", include(router.urls)),
]
