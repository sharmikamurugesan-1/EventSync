from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from apps.events.models import NotificationOutbox
from apps.events.serializers import NotificationOutboxSerializer
from apps.notifications.models import (
    InAppNotification,
    NotificationDeliveryAttempt,
    NotificationPreference,
    NotificationTemplate,
)
from apps.notifications.services import dispatch_outbox_item, get_or_create_preferences
from apps.permissions.drf_permissions import IsOrganizerOrAbove


class NotificationTemplateSerializer(serializers.ModelSerializer):
    class Meta:
        model = NotificationTemplate
        fields = ["id", "code", "name", "channel", "subject_template", "body_template", "is_active"]


class NotificationPreferenceSerializer(serializers.ModelSerializer):
    class Meta:
        model = NotificationPreference
        fields = [
            "in_app_enabled",
            "email_enabled",
            "sms_enabled",
            "whatsapp_enabled",
            "event_reminders",
            "volunteer_reminders",
            "marketing_consent",
        ]


class InAppNotificationSerializer(serializers.ModelSerializer):
    event_title = serializers.CharField(source="event.title", read_only=True, default=None)

    class Meta:
        model = InAppNotification
        fields = ["id", "event", "event_title", "title", "message", "category", "is_read", "read_at", "created_at"]


class NotificationTemplateViewSet(viewsets.ModelViewSet):
    queryset = NotificationTemplate.objects.all()
    serializer_class = NotificationTemplateSerializer
    permission_classes = [IsOrganizerOrAbove]


class InAppNotificationViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = InAppNotificationSerializer
    filterset_fields = ["is_read", "category"]

    def get_queryset(self):
        return InAppNotification.objects.filter(user=self.request.user).select_related("event")

    @extend_schema(summary="Get unread notification count", tags=["Notifications"])
    @action(detail=False, methods=["get"], url_path="unread-count")
    def unread_count(self, request):
        cnt = InAppNotification.objects.filter(user=request.user, is_read=False).count()
        return Response({"unread_count": cnt})

    @extend_schema(summary="Mark a notification as read", tags=["Notifications"])
    @action(detail=True, methods=["post"], url_path="mark-read")
    def mark_read(self, request, pk=None):
        n = self.get_object()
        n.is_read = True
        n.read_at = timezone.now()
        n.save(update_fields=["is_read", "read_at", "updated_at"])
        return Response(InAppNotificationSerializer(n).data)

    @extend_schema(summary="Mark all notifications as read", tags=["Notifications"])
    @action(detail=False, methods=["post"], url_path="mark-all-read")
    def mark_all_read(self, request):
        InAppNotification.objects.filter(user=request.user, is_read=False).update(
            is_read=True, read_at=timezone.now()
        )
        return Response({"status": "ok"})


class NotificationPreferencesView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(summary="Get or update user notification preferences", tags=["Notifications"])
    def get(self, request):
        prefs = get_or_create_preferences(request.user)
        return Response(NotificationPreferenceSerializer(prefs).data)

    def patch(self, request):
        prefs = get_or_create_preferences(request.user)
        s = NotificationPreferenceSerializer(prefs, data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        s.save()
        return Response(s.data)


class OutboxHistoryViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = NotificationOutboxSerializer
    permission_classes = [IsOrganizerOrAbove]
    filterset_fields = ["event", "channel", "delivery_status", "notification_type"]

    def get_queryset(self):
        return NotificationOutbox.objects.select_related("recipient", "event")

    @extend_schema(summary="Process/retry an outbox notification item", tags=["Notifications"])
    @action(detail=True, methods=["post"])
    def retry(self, request, pk=None):
        outbox = self.get_object()
        attempt_num = NotificationDeliveryAttempt.objects.filter(outbox=outbox).count() + 1
        attempt = dispatch_outbox_item(outbox.id, attempt_number=attempt_num)
        return Response({"attempt_number": attempt.attempt_number, "status": attempt.status})
