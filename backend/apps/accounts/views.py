from django.conf import settings
from django.contrib.auth import authenticate, get_user_model
from django.db import transaction
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from apps.accounts.models import EmailVerificationToken, PasswordResetToken
from apps.accounts.serializers import (
    ForgotPasswordSerializer,
    LoginSerializer,
    RegisterSerializer,
    ResetPasswordSerializer,
    UserProfileSerializer,
    VerifyEmailSerializer,
)
from apps.audit.models import AuditLog
from apps.audit.services import log_audit_event
from apps.permissions.models import Role, UserRole
from apps.permissions.services import ensure_default_roles_and_org

User = get_user_model()


class AuthRateThrottle(AnonRateThrottle):
    scope = "auth"


class RegisterView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [AuthRateThrottle]

    @extend_schema(request=RegisterSerializer, summary="Register a new Participant account", tags=["Auth"])
    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        with transaction.atomic():
            default_org = ensure_default_roles_and_org()
            participant_role = Role.objects.get(name=Role.PARTICIPANT)
            user = User.objects.create_user(
                email=data["email"],
                full_name=data["full_name"].strip(),
                phone=data.get("phone", "").strip(),
                password=data["password"],
                organisation=default_org,
                is_email_verified=False,
            )
            UserRole.objects.create(user=user, role=participant_role, organisation=default_org)
            ver_token = EmailVerificationToken.create_for_user(user)
            log_audit_event(
                action="participant_registered_account",
                entity="user",
                entity_id=user.public_id,
                result=AuditLog.RESULT_SUCCESS,
                user=user,
                actor_role=Role.PARTICIPANT,
                request=request,
            )

        payload = {
            "message": "Account created. Please verify your email address before confirming event registrations.",
            "user": UserProfileSerializer(user).data,
        }
        if settings.DEBUG and settings.INTEGRATION_DEMO_MODE:
            payload["demo_verification_token"] = ver_token.token
        return Response(payload, status=status.HTTP_201_CREATED)


class VerifyEmailView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(request=VerifyEmailSerializer, summary="Verify participant email address", tags=["Auth"])
    def post(self, request):
        serializer = VerifyEmailSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        tok = EmailVerificationToken.objects.filter(token=serializer.validated_data["token"]).select_related("user").first()
        if not tok or not tok.is_valid():
            return Response({"error": "Invalid or expired verification token."}, status=status.HTTP_400_BAD_REQUEST)

        tok.used_at = timezone.now()
        tok.save(update_fields=["used_at", "updated_at"])
        tok.user.is_email_verified = True
        tok.user.save(update_fields=["is_email_verified", "updated_at"])

        log_audit_event(
            action="email_verified",
            entity="user",
            entity_id=tok.user.public_id,
            result=AuditLog.RESULT_SUCCESS,
            user=tok.user,
            request=request,
        )
        return Response({"message": "Email verified successfully."})


class LoginView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [AuthRateThrottle]

    @extend_schema(request=LoginSerializer, summary="Authenticate and obtain JWT tokens", tags=["Auth"])
    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"].strip().lower()
        password = serializer.validated_data["password"]

        user = authenticate(request, username=email, password=password)
        if not user:
            log_audit_event(
                action="login_failed",
                entity="auth",
                entity_id=email[:64],
                result=AuditLog.RESULT_REJECTED,
                actor_role="anonymous",
                reason="Invalid credentials",
                request=request,
            )
            return Response({"error": "Invalid email or password."}, status=status.HTTP_401_UNAUTHORIZED)

        if not user.is_active:
            return Response({"error": "Account is deactivated."}, status=status.HTTP_403_FORBIDDEN)

        refresh = RefreshToken.for_user(user)
        log_audit_event(
            action="user_logged_in",
            entity="user",
            entity_id=user.public_id,
            result=AuditLog.RESULT_SUCCESS,
            user=user,
            request=request,
        )
        return Response(
            {
                "access": str(refresh.access_token),
                "refresh": str(refresh),
                "user": UserProfileSerializer(user).data,
            }
        )


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(summary="Get or update current user profile", tags=["Auth"])
    def get(self, request):
        return Response({"user": UserProfileSerializer(request.user).data})

    @extend_schema(request=UserProfileSerializer, summary="Update current user profile", tags=["Auth"])
    def patch(self, request):
        serializer = UserProfileSerializer(request.user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response({"user": serializer.data})


class ForgotPasswordView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [AuthRateThrottle]

    @extend_schema(request=ForgotPasswordSerializer, summary="Request password reset token", tags=["Auth"])
    def post(self, request):
        serializer = ForgotPasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"].strip().lower()
        user = User.objects.filter(email=email, is_active=True).first()
        payload = {"message": "If an account exists for that email, reset instructions have been issued."}
        if user:
            tok = PasswordResetToken.create_for_user(user)
            if settings.DEBUG and settings.INTEGRATION_DEMO_MODE:
                payload["demo_reset_token"] = tok.token
        return Response(payload)


class ResetPasswordView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(request=ResetPasswordSerializer, summary="Reset password with token", tags=["Auth"])
    def post(self, request):
        serializer = ResetPasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        tok = PasswordResetToken.objects.filter(token=serializer.validated_data["token"]).select_related("user").first()
        if not tok or not tok.is_valid():
            return Response({"error": "Invalid or expired reset token."}, status=status.HTTP_400_BAD_REQUEST)

        tok.used_at = timezone.now()
        tok.save(update_fields=["used_at", "updated_at"])
        tok.user.set_password(serializer.validated_data["new_password"])
        tok.user.save(update_fields=["password", "updated_at"])

        log_audit_event(
            action="password_reset_completed",
            entity="user",
            entity_id=tok.user.public_id,
            result=AuditLog.RESULT_SUCCESS,
            user=tok.user,
            request=request,
        )
        return Response({"message": "Password has been reset successfully."})


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(summary="Logout and revoke refresh token", tags=["Auth"])
    def post(self, request):
        refresh_token = request.data.get("refresh")
        if not refresh_token:
            return Response({"error": "Refresh token is required."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            token = RefreshToken(refresh_token)
            token.blacklist()
        except TokenError:
            return Response({"error": "Invalid or already revoked refresh token."}, status=status.HTTP_400_BAD_REQUEST)

        log_audit_event(
            action="user_logged_out",
            entity="user",
            entity_id=request.user.public_id,
            result=AuditLog.RESULT_SUCCESS,
            user=request.user,
            request=request,
        )
        return Response({"message": "Logged out and refresh token revoked."})
