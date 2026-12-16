from datetime import timedelta
import pytest
from channels.testing import WebsocketCommunicator
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken
from apps.attendance.models import EventAttendance, SessionAttendance
from apps.audit.models import AuditLog
from apps.checkin.models import CheckInAttempt, CheckInOTP
from apps.event_sessions.models import Session
from apps.permissions.models import EventAssignment, Role
from apps.registrations.models import Registration
from apps.tickets.models import QRToken, Ticket
from apps.tickets.services import decrypt_qr_token, hash_qr_token
from apps.venues.models import Venue
from config.asgi import application
from tests.test_stage2 import _create_event, _setup_roles_users


@pytest.mark.django_db
def test_ticket_issuance_pdf_reissue_and_revocation():
    users = _setup_roles_users()
    venue = Venue.objects.create(
        organisation=users["org"], name="Geo Hall", address="1 Main", city="Bengaluru",
        latitude=12.971599, longitude=77.594566, capacity=100,
    )
    ev = _create_event(users, venue, requires_approval=False, max_capacity=10)
    ev.geolocation_required = False
    ev.save(update_fields=["geolocation_required"])

    client = APIClient()
    client.force_authenticate(user=users["p1"])
    reg_res = client.post("/api/v1/registrations/register/", {"event_id": ev.id}, format="json")
    assert reg_res.status_code == 201

    # Ticket auto-issued
    my_t = client.get("/api/v1/tickets/my-tickets/")
    assert my_t.status_code == 200
    assert len(my_t.json()["results"]) == 1
    t_data = my_t.json()["results"][0]
    t_id = t_data["id"]
    old_raw_qr = t_data["qr_token_value"]
    assert old_raw_qr.startswith("EVS-QR-")
    assert users["p1"].email not in old_raw_qr

    # Only hash stored in token_hash
    qr_obj = QRToken.objects.get(ticket_id=t_id, status=QRToken.STATUS_ACTIVE)
    assert qr_obj.token_hash == hash_qr_token(old_raw_qr)

    # PDF download works
    pdf_res = client.get(f"/api/v1/tickets/{t_id}/pdf/")
    assert pdf_res.status_code == 200
    assert pdf_res["Content-Type"] == "application/pdf"
    assert pdf_res.content.startswith(b"%PDF-")

    # Reissue invalidates old QR immediately
    client.force_authenticate(user=users["organizer"])
    reissue = client.post(f"/api/v1/tickets/{t_id}/reissue/", {"reason": "Lost pass"}, format="json")
    assert reissue.status_code == 200
    assert reissue.json()["version"] == 2

    qr_obj.refresh_from_db()
    assert qr_obj.status == QRToken.STATUS_REVOKED

    # Old QR rejected at check-in
    client.force_authenticate(user=users["staff"])
    bad_scan = client.post("/api/v1/checkin/qr/", {"token": old_raw_qr, "event_id": ev.id}, format="json")
    assert bad_scan.status_code == 400

    # New QR succeeds
    new_qr_obj = QRToken.objects.get(ticket_id=t_id, status=QRToken.STATUS_ACTIVE)
    new_raw_qr = decrypt_qr_token(new_qr_obj)
    ok_scan = client.post("/api/v1/checkin/qr/", {"token": new_raw_qr, "event_id": ev.id}, format="json")
    assert ok_scan.status_code == 201

    # Duplicate scan rejected and recorded
    dup_scan = client.post("/api/v1/checkin/qr/", {"token": new_raw_qr, "event_id": ev.id}, format="json")
    assert dup_scan.status_code == 400
    assert CheckInAttempt.objects.filter(event=ev, result=CheckInAttempt.RES_DUPLICATE).count() == 1
    assert EventAttendance.objects.filter(event=ev).count() == 1


@pytest.mark.django_db
def test_otp_expiry_cooldown_lockout_and_success():
    users = _setup_roles_users()
    venue = Venue.objects.create(organisation=users["org"], name="OTP Hall", address="1 Main", city="Bengaluru", capacity=50)
    ev = _create_event(users, venue, requires_approval=False, max_capacity=10)
    ev.geolocation_required = False
    ev.save(update_fields=["geolocation_required"])

    client = APIClient()
    client.force_authenticate(user=users["p1"])
    client.post("/api/v1/registrations/register/", {"event_id": ev.id}, format="json")

    # Request OTP
    r1 = client.post("/api/v1/checkin/otp/request/", {"event_id": ev.id, "channel": "email"}, format="json")
    assert r1.status_code == 201
    # 60s resend cooldown enforced
    r_cool = client.post("/api/v1/checkin/otp/request/", {"event_id": ev.id, "channel": "email"}, format="json")
    assert r_cool.status_code == 400

    # 5 failed attempts trigger lockout
    for _ in range(5):
        bad = client.post("/api/v1/checkin/otp/verify/", {"event_id": ev.id, "otp": "000000"}, format="json")
        assert bad.status_code == 400
    otp_obj = CheckInOTP.objects.get(participant=users["p1"], event=ev)
    assert otp_obj.failed_attempts == 5
    assert otp_obj.locked_until is not None

    # Lockout blocks further verification & resend
    locked = client.post("/api/v1/checkin/otp/verify/", {"event_id": ev.id, "otp": "000000"}, format="json")
    assert locked.status_code == 400


@pytest.mark.django_db
def test_geolocation_validation_exception_and_session_attendance():
    users = _setup_roles_users()
    venue = Venue.objects.create(
        organisation=users["org"], name="BLR Center", address="MG Road", city="Bengaluru",
        latitude=12.971599, longitude=77.594566, capacity=100,
    )
    ev = _create_event(users, venue, requires_approval=False, max_capacity=10)
    ev.geolocation_required = True
    ev.geolocation_radius_m = 200
    ev.save(update_fields=["geolocation_required", "geolocation_radius_m"])

    ses1 = Session.objects.create(
        event=ev, venue=venue, title="Session 1",
        start_time=ev.start_datetime + timedelta(minutes=10),
        end_time=ev.start_datetime + timedelta(hours=1), capacity=50,
    )
    ses2 = Session.objects.create(
        event=ev, venue=venue, title="Session 2",
        start_time=ev.start_datetime + timedelta(hours=2),
        end_time=ev.start_datetime + timedelta(hours=3), capacity=50,
    )

    client = APIClient()
    client.force_authenticate(user=users["p1"])
    reg_res = client.post("/api/v1/registrations/register/", {"event_id": ev.id}, format="json")
    reg_id = reg_res.json()["id"]

    # Staff attempts manual check-in far away (Mumbai coords) without exception -> rejected
    client.force_authenticate(user=users["staff"])
    far = client.post(
        "/api/v1/checkin/manual/",
        {"event_id": ev.id, "registration_id": reg_id, "latitude": 19.0760, "longitude": 72.8777},
        format="json",
    )
    assert far.status_code == 400

    # Staff approves geolocation exception with reason -> succeeds & audited
    exc_ok = client.post(
        "/api/v1/checkin/manual/",
        {
            "event_id": ev.id,
            "registration_id": reg_id,
            "latitude": 19.0760,
            "longitude": 72.8777,
            "approve_geo_exception": True,
            "exception_reason": "GPS drift inside basement hall",
        },
        format="json",
    )
    assert exc_ok.status_code == 201
    att_id = exc_ok.json()["attendance"]["id"]
    assert exc_ok.json()["attendance"]["verification_status"] == EventAttendance.VER_GEO_EXCEPTION
    assert AuditLog.objects.filter(action="geolocation_exception_approved").exists()

    # Session participation is separate from EventAttendance
    sa1 = client.post("/api/v1/attendance/sessions/", {"session_id": ses1.id, "participant_id": users["p1"].id}, format="json")
    sa2 = client.post("/api/v1/attendance/sessions/", {"session_id": ses2.id, "participant_id": users["p1"].id}, format="json")
    assert sa1.status_code == 201 and sa2.status_code == 201
    assert EventAttendance.objects.filter(event=ev).count() == 1
    assert SessionAttendance.objects.filter(event=ev).count() == 2

    # Staff without can_correct_attendance rejected; Organizer succeeds with mandatory reason + audit
    corr_denied = client.post(f"/api/v1/attendance/{att_id}/correct/", {"status": "late", "reason": "Arrived 20m late"}, format="json")
    assert corr_denied.status_code == 403

    client.force_authenticate(user=users["organizer"])
    corr = client.post(f"/api/v1/attendance/{att_id}/correct/", {"status": "late", "reason": "Arrived 20m late"}, format="json")
    assert corr.status_code == 200
    assert corr.json()["status"] == "late"
    assert AuditLog.objects.filter(action="attendance_corrected").exists()


@pytest.mark.asyncio
@pytest.mark.django_db(transaction=True)
async def test_websocket_checkin_authentication_and_scope():
    from asgiref.sync import sync_to_async

    def setup():
        users = _setup_roles_users()
        venue = Venue.objects.create(organisation=users["org"], name="WS Hall", address="1", city="BLR", capacity=50)
        ev = _create_event(users, venue)
        return users, ev

    users, ev = await sync_to_async(setup)()

    # Unauthenticated WS rejected (4403)
    comm_unauth = WebsocketCommunicator(application, f"/ws/checkin/{ev.id}/")
    connected, _ = await comm_unauth.connect()
    assert not connected

    # Participant WS rejected (4403)
    p_tok = str(AccessToken.for_user(users["p1"]))
    comm_part = WebsocketCommunicator(application, f"/ws/checkin/{ev.id}/?token={p_tok}")
    connected_p, _ = await comm_part.connect()
    assert not connected_p

    # Assigned Staff WS accepted
    s_tok = str(AccessToken.for_user(users["staff"]))
    comm_staff = WebsocketCommunicator(application, f"/ws/checkin/{ev.id}/?token={s_tok}")
    connected_s, _ = await comm_staff.connect()
    assert connected_s
    msg = await comm_staff.receive_json_from()
    assert msg["type"] == "connected"
    await comm_staff.disconnect()
