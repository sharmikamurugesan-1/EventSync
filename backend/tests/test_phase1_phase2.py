import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from apps.accounts.models import EmailVerificationToken, PasswordResetToken
from apps.audit.models import AuditLog
from apps.permissions.models import Role, UserRole
from apps.permissions.services import ensure_default_roles_and_org

User = get_user_model()


@pytest.mark.django_db
def test_health_and_openapi_schema():
    client = APIClient()
    health = client.get("/api/v1/health/")
    assert health.status_code == 200
    assert health.json()["status"] == "healthy"
    assert health.json()["timezone"] == "Asia/Kolkata"

    schema = client.get("/api/v1/schema/")
    assert schema.status_code == 200


@pytest.mark.django_db
def test_participant_registration_email_verification_login_and_reset():
    client = APIClient()
    reg = client.post(
        "/api/v1/auth/register/",
        {
            "full_name": "Ananya Sharma",
            "email": "ananya@eventsync.test",
            "phone": "+919000000001",
            "password": "StrongPassword@123",
            "confirm_password": "StrongPassword@123",
        },
        format="json",
    )
    assert reg.status_code == 201
    data = reg.json()
    assert data["user"]["primary_role"] == Role.PARTICIPANT
    assert data["user"]["is_email_verified"] is False
    assert "demo_verification_token" not in data
    ver_token = EmailVerificationToken.objects.get(user__email="ananya@eventsync.test").token

    # Verify email
    ver = client.post("/api/v1/auth/verify-email/", {"token": ver_token}, format="json")
    assert ver.status_code == 200

    # Login
    login_res = client.post(
        "/api/v1/auth/login/",
        {"email": "ananya@eventsync.test", "password": "StrongPassword@123"},
        format="json",
    )
    assert login_res.status_code == 200
    tokens = login_res.json()
    assert tokens["user"]["is_email_verified"] is True

    # Profile access with JWT
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
    me = client.get("/api/v1/auth/me/")
    assert me.status_code == 200
    assert me.json()["user"]["email"] == "ananya@eventsync.test"

    # Forgot + Reset password
    forgot = client.post("/api/v1/auth/forgot-password/", {"email": "ananya@eventsync.test"}, format="json")
    assert forgot.status_code == 200
    assert "demo_reset_token" not in forgot.json()
    reset_tok = PasswordResetToken.objects.get(user__email="ananya@eventsync.test").token
    reset = client.post(
        "/api/v1/auth/reset-password/",
        {"token": reset_tok, "new_password": "NewStrongPassword@456"},
        format="json",
    )
    assert reset.status_code == 200

    # Login with new password succeeds
    login2 = client.post(
        "/api/v1/auth/login/",
        {"email": "ananya@eventsync.test", "password": "NewStrongPassword@456"},
        format="json",
    )
    assert login2.status_code == 200


@pytest.mark.django_db
def test_six_roles_rbac_and_escalation_protection():
    org = ensure_default_roles_and_org()

    admin_user = User.objects.create_user("admin@t.local", "Admin User", "Pass@12345", organisation=org)
    UserRole.objects.create(user=admin_user, role=Role.objects.get(name=Role.ADMIN), organisation=org)

    part_user = User.objects.create_user("part@t.local", "Part User", "Pass@12345", organisation=org)
    UserRole.objects.create(user=part_user, role=Role.objects.get(name=Role.PARTICIPANT), organisation=org)

    client = APIClient()
    # Participant cannot view roles or assign roles
    client.force_authenticate(user=part_user)
    assert client.get("/api/v1/roles/").status_code == 403
    assert client.post("/api/v1/roles/assign/", {"user_id": part_user.id, "role_name": Role.ADMIN}, format="json").status_code == 403

    # Admin can view roles and assign Organizer, but CANNOT assign Super Admin
    client.force_authenticate(user=admin_user)
    assert client.get("/api/v1/roles/").status_code == 200
    assert len(client.get("/api/v1/roles/").json()["roles"]) == 6

    esc = client.post("/api/v1/roles/assign/", {"user_id": part_user.id, "role_name": Role.SUPER_ADMIN}, format="json")
    assert esc.status_code == 403

    ok = client.post("/api/v1/roles/assign/", {"user_id": part_user.id, "role_name": Role.ORGANIZER}, format="json")
    assert ok.status_code == 200
    assert Role.ORGANIZER in ok.json()["roles"]


@pytest.mark.django_db
def test_audit_log_is_strictly_append_only():
    log = AuditLog.objects.create(action="test_action", entity="system", entity_id="1")
    with pytest.raises(PermissionError):
        log.action = "tampered"
        log.save()
    with pytest.raises(PermissionError):
        log.delete()
    with pytest.raises(PermissionError):
        AuditLog.objects.all().delete()


@pytest.mark.django_db
def test_jwt_refresh_rotation_and_logout_revocation():
    org = ensure_default_roles_and_org()
    user = User.objects.create_user("jwt@t.local", "JWT User", "StrongPass@123", organisation=org, is_email_verified=True)
    UserRole.objects.create(user=user, role=Role.objects.get(name=Role.PARTICIPANT), organisation=org)

    client = APIClient()
    login_res = client.post("/api/v1/auth/login/", {"email": "jwt@t.local", "password": "StrongPass@123"}, format="json")
    assert login_res.status_code == 200
    access1 = login_res.json()["access"]
    refresh1 = login_res.json()["refresh"]

    # Refresh rotates token and blacklists old refresh1
    ref_res = client.post("/api/v1/auth/refresh/", {"refresh": refresh1}, format="json")
    assert ref_res.status_code == 200
    access2 = ref_res.json()["access"]
    refresh2 = ref_res.json()["refresh"]
    assert refresh2 != refresh1

    # Reusing rotated refresh1 is rejected
    reuse_res = client.post("/api/v1/auth/refresh/", {"refresh": refresh1}, format="json")
    assert reuse_res.status_code == 401

    # Logout blacklists refresh2
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {access2}")
    logout_res = client.post("/api/v1/auth/logout/", {"refresh": refresh2}, format="json")
    assert logout_res.status_code == 200

    # Refreshing with revoked refresh2 is rejected
    post_logout_ref = client.post("/api/v1/auth/refresh/", {"refresh": refresh2}, format="json")
    assert post_logout_ref.status_code == 401
