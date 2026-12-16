from django.contrib.auth import get_user_model
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status, viewsets
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView
from apps.attendance.serializers import EventAttendanceSerializer
from apps.checkin.models import CheckInAttempt
from apps.checkin.services import (
    calculate_distance_meters,
    perform_manual_checkin,
    perform_qr_checkin,
    request_checkin_otp,
    verify_checkin_otp,
)
from apps.events.models import Event
from apps.permissions.drf_permissions import IsStaffOrAbove, IsVolunteerOrAbove
from apps.permissions.models import EventAssignment, Role

User = get_user_model()


class OTPRateThrottle(UserRateThrottle):
    scope = "auth"


class QRCheckInSerializer(serializers.Serializer):
    token = serializers.CharField()
    event_id = serializers.IntegerField()
    latitude = serializers.FloatField(required=False, allow_null=True)
    longitude = serializers.FloatField(required=False, allow_null=True)
    accuracy_m = serializers.FloatField(required=False, allow_null=True)
    approve_geo_exception = serializers.BooleanField(required=False, default=False)
    exception_reason = serializers.CharField(required=False, allow_blank=True, default="")


class ManualCheckInSerializer(serializers.Serializer):
    event_id = serializers.IntegerField()
    registration_id = serializers.IntegerField()
    reason = serializers.CharField(required=False, allow_blank=True, default="Manual desk verification")
    latitude = serializers.FloatField(required=False, allow_null=True)
    longitude = serializers.FloatField(required=False, allow_null=True)
    approve_geo_exception = serializers.BooleanField(required=False, default=False)
    exception_reason = serializers.CharField(required=False, allow_blank=True, default="")


class OTPRequestSerializer(serializers.Serializer):
    event_id = serializers.IntegerField()
    participant_id = serializers.IntegerField(required=False, allow_null=True)
    channel = serializers.ChoiceField(choices=["email", "sms"], default="email")


class OTPVerifySerializer(serializers.Serializer):
    event_id = serializers.IntegerField()
    participant_id = serializers.IntegerField(required=False, allow_null=True)
    otp = serializers.CharField(min_length=6, max_length=6)
    latitude = serializers.FloatField(required=False, allow_null=True)
    longitude = serializers.FloatField(required=False, allow_null=True)


class QRCheckInView(APIView):
    permission_classes = [IsVolunteerOrAbove]

    @extend_schema(request=QRCheckInSerializer, summary="Perform QR scan check-in", tags=["Check-In"])
    def post(self, request):
        s = QRCheckInSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        att = perform_qr_checkin(
            raw_token=d["token"],
            event_id=d["event_id"],
            staff=request.user,
            latitude=d.get("latitude"),
            longitude=d.get("longitude"),
            accuracy_m=d.get("accuracy_m"),
            approve_geo_exception=d.get("approve_geo_exception", False),
            exception_reason=d.get("exception_reason", ""),
            request=request,
        )
        return Response(
            {"message": "Check-in completed successfully.", "attendance": EventAttendanceSerializer(att).data},
            status=status.HTTP_201_CREATED,
        )


class ManualCheckInView(APIView):
    permission_classes = [IsStaffOrAbove]

    @extend_schema(request=ManualCheckInSerializer, summary="Perform manual staff check-in", tags=["Check-In"])
    def post(self, request):
        s = ManualCheckInSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        att = perform_manual_checkin(
            event_id=d["event_id"],
            registration_id=d["registration_id"],
            staff=request.user,
            reason=d.get("reason", "Manual desk verification"),
            latitude=d.get("latitude"),
            longitude=d.get("longitude"),
            approve_geo_exception=d.get("approve_geo_exception", False),
            exception_reason=d.get("exception_reason", ""),
            request=request,
        )
        return Response(
            {"message": "Manual check-in completed successfully.", "attendance": EventAttendanceSerializer(att).data},
            status=status.HTTP_201_CREATED,
        )


class OTPRequestView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [OTPRateThrottle]

    @extend_schema(request=OTPRequestSerializer, summary="Request or resend 6-digit check-in OTP", tags=["Check-In"])
    def post(self, request):
        s = OTPRequestSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        target = request.user
        if d.get("participant_id") and request.user.has_role(Role.SUPER_ADMIN, Role.ADMIN, Role.ORGANIZER, Role.STAFF):
            target = User.objects.filter(pk=d["participant_id"]).first() or request.user

        otp_obj, demo_otp = request_checkin_otp(
            participant=target, event_id=d["event_id"], channel=d["channel"], request=request
        )
        payload = {
            "message": f"OTP queued via {otp_obj.channel}. Valid for 5 minutes.",
            "delivery_status": otp_obj.delivery_status,
            "expires_at": otp_obj.expires_at,
        }
        if demo_otp:
            payload["demo_otp"] = demo_otp
        return Response(payload, status=status.HTTP_201_CREATED)


class OTPVerifyView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [OTPRateThrottle]

    @extend_schema(request=OTPVerifySerializer, summary="Verify 6-digit OTP and record check-in", tags=["Check-In"])
    def post(self, request):
        s = OTPVerifySerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        target = request.user
        staff = None
        if d.get("participant_id") and request.user.has_role(Role.SUPER_ADMIN, Role.ADMIN, Role.ORGANIZER, Role.STAFF):
            target = User.objects.filter(pk=d["participant_id"]).first() or request.user
            staff = request.user

        att = verify_checkin_otp(
            participant=target,
            event_id=d["event_id"],
            raw_otp=d["otp"],
            staff=staff,
            latitude=d.get("latitude"),
            longitude=d.get("longitude"),
            request=request,
        )
        return Response(
            {"message": "OTP verified and check-in completed.", "attendance": EventAttendanceSerializer(att).data},
            status=status.HTTP_201_CREATED,
        )


class GeoValidateView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(summary="Validate device coordinates against event venue radius", tags=["Check-In"])
    def post(self, request):
        event_id = request.data.get("event_id")
        lat = request.data.get("latitude")
        lon = request.data.get("longitude")
        event = Event.objects.select_related("venue").filter(pk=event_id).first()
        if not event:
            return Response({"error": "Event not found."}, status=status.HTTP_404_NOT_FOUND)
        if not event.geolocation_required or not event.venue or event.venue.latitude is None or event.venue.longitude is None:
            return Response({"within_radius": True, "distance_m": 0, "geolocation_required": False})
        if lat is None or lon is None:
            return Response({"within_radius": False, "error": "Coordinates required."}, status=status.HTTP_400_BAD_REQUEST)

        dist = calculate_distance_meters(float(lat), float(lon), float(event.venue.latitude), float(event.venue.longitude))
        return Response(
            {
                "within_radius": dist <= event.geolocation_radius_m,
                "distance_m": dist,
                "permitted_radius_m": event.geolocation_radius_m,
                "geolocation_required": True,
            }
        )


class CheckInAttemptSerializer(serializers.ModelSerializer):
    participant_name = serializers.CharField(source="participant.full_name", read_only=True, default=None)
    staff_name = serializers.CharField(source="staff.full_name", read_only=True, default=None)

    class Meta:
        model = CheckInAttempt
        fields = ["id", "event", "participant_name", "staff_name", "method", "result", "reason", "distance_m", "created_at"]


class CheckInAttemptViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = CheckInAttemptSerializer
    permission_classes = [IsStaffOrAbove]
    filterset_fields = ["event", "method", "result"]

    def get_queryset(self):
        qs = CheckInAttempt.objects.select_related("participant", "staff", "event")
        user = self.request.user
        if user.has_role(Role.SUPER_ADMIN, Role.ADMIN):
            return qs
        assigned_ids = EventAssignment.objects.filter(user=user).values_list("event_id", flat=True)
        return qs.filter(event_id__in=assigned_ids)
