from django.urls import include, path
from rest_framework.routers import DefaultRouter
from apps.notifications.views import (
    InAppNotificationViewSet,
    NotificationPreferencesView,
    NotificationTemplateViewSet,
    OutboxHistoryViewSet,
)

router = DefaultRouter()
router.register("templates", NotificationTemplateViewSet, basename="notification-template")
router.register("outbox", OutboxHistoryViewSet, basename="notification-outbox")
router.register("", InAppNotificationViewSet, basename="notification")

urlpatterns = [
    path("preferences/", NotificationPreferencesView.as_view(), name="notification-preferences"),
    path("", include(router.urls)),
]
