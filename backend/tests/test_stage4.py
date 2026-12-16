from datetime import timedelta
import pytest
from rest_framework.test import APIClient
from apps.attendance.models import EventAttendance
from apps.certificates.models import Certificate, CertificateTemplate
from apps.events.models import NotificationOutbox
from apps.notifications.models import InAppNotification
from apps.notifications.services import dispatch_outbox_item
from apps.venues.models import Venue
from apps.volunteers.models import VolunteerProfile, VolunteerShift
from tests.test_stage2 import _create_event, _setup_roles_users


@pytest.mark.django_db
def test_volunteer_assignment_shifts_and_overlap_prevention():
    users = _setup_roles_users()
    venue = Venue.objects.create(organisation=users["org"], name="Vol Hall", address="1", city="BLR", capacity=100)
    ev = _create_event(users, venue, max_capacity=50)

    client = APIClient()
    client.force_authenticate(user=users["organizer"])

    # Create volunteer profile linked to existing volunteer user
    vp_res = client.post(
        "/api/v1/volunteers/",
        {"user": users["volunteer"].id, "skills": ["qr_checkin"], "availability": "flexible"},
        format="json",
    )
    assert vp_res.status_code == 201
    vp_id = vp_res.json()["id"]

    # Assign volunteer to event; duplicate assignment rejected
    asgn1 = client.post(f"/api/v1/volunteers/{vp_id}/assign-event/", {"event_id": ev.id}, format="json")
    assert asgn1.status_code == 201
    asgn2 = client.post(f"/api/v1/volunteers/{vp_id}/assign-event/", {"event_id": ev.id}, format="json")
    assert asgn2.status_code == 409

    # Create shift
    s1 = client.post(
        "/api/v1/volunteers/shifts/",
        {
            "event": ev.id,
            "volunteer": vp_id,
            "title": "Morning Gate",
            "start_time": (ev.start_datetime + timedelta(minutes=15)).isoformat(),
            "end_time": (ev.start_datetime + timedelta(hours=2)).isoformat(),
        },
        format="json",
    )
    assert s1.status_code == 201
    shift_id = s1.json()["id"]

    # Overlapping shift rejected
    s2 = client.post(
        "/api/v1/volunteers/shifts/",
        {
            "event": ev.id,
            "volunteer": vp_id,
            "title": "Overlapping Gate",
            "start_time": (ev.start_datetime + timedelta(hours=1)).isoformat(),
            "end_time": (ev.start_datetime + timedelta(hours=3)).isoformat(),
        },
        format="json",
    )
    assert s2.status_code == 400

    # Volunteer accepts shift; organizer marks completed
    client.force_authenticate(user=users["volunteer"])
    acc = client.post(f"/api/v1/volunteers/shifts/{shift_id}/accept/")
    assert acc.status_code == 200
    assert acc.json()["status"] == VolunteerShift.STATUS_ACCEPTED

    client.force_authenticate(user=users["organizer"])
    comp = client.post(f"/api/v1/volunteers/shifts/{shift_id}/mark-attendance/", {"attendance_status": "present"}, format="json")
    assert comp.status_code == 200
    assert comp.json()["status"] == VolunteerShift.STATUS_COMPLETED


@pytest.mark.django_db
def test_notifications_outbox_demo_mode_and_preferences():
    users = _setup_roles_users()
    outbox = NotificationOutbox.objects.create(
        recipient=users["p1"],
        notification_type="registration_approved",
        subject="Welcome",
        body="Confirmed!",
        channel="email",
    )
    attempt = dispatch_outbox_item(outbox.id)
    assert attempt.status == "queued_demo"
    assert InAppNotification.objects.filter(user=users["p1"], is_read=False).count() == 1

    client = APIClient()
    client.force_authenticate(user=users["p1"])
    assert client.get("/api/v1/notifications/unread-count/").json()["unread_count"] == 1
    client.post("/api/v1/notifications/mark-all-read/")
    assert client.get("/api/v1/notifications/unread-count/").json()["unread_count"] == 0

    pref_res = client.patch("/api/v1/notifications/preferences/", {"sms_enabled": True}, format="json")
    assert pref_res.status_code == 200
    assert pref_res.json()["sms_enabled"] is True


@pytest.mark.django_db
def test_analytics_and_reports_csv_xlsx_pdf():
    users = _setup_roles_users()
    venue = Venue.objects.create(organisation=users["org"], name="Ana Hall", address="1", city="BLR", capacity=100)
    ev = _create_event(users, venue, max_capacity=20)
    ev.geolocation_required = False
    ev.save(update_fields=["geolocation_required"])

    client = APIClient()
    client.force_authenticate(user=users["p1"])
    reg = client.post("/api/v1/registrations/register/", {"event_id": ev.id}, format="json").json()

    client.force_authenticate(user=users["staff"])
    client.post("/api/v1/checkin/manual/", {"event_id": ev.id, "registration_id": reg["id"]}, format="json")

    client.force_authenticate(user=users["organizer"])
    ana = client.get(f"/api/v1/analytics/overview/?event_id={ev.id}")
    assert ana.status_code == 200
    assert ana.json()["registrations"]["approved"] == 1
    assert ana.json()["attendance"]["checked_in"] == 1
    assert ana.json()["attendance"]["attendance_percentage"] == 100.0

    for fmt in ["csv", "xlsx", "pdf"]:
        rpt = client.post("/api/v1/reports/", {"report_type": "attendance", "export_format": fmt, "event": ev.id}, format="json")
        assert rpt.status_code == 201
        dl = client.get(f"/api/v1/reports/{rpt.json()['id']}/download/")
        assert dl.status_code == 200
        if fmt == "pdf":
            assert dl.content.startswith(b"%PDF-")


@pytest.mark.django_db
def test_certificates_eligibility_verification_revocation_and_feedback():
    users = _setup_roles_users()
    venue = Venue.objects.create(organisation=users["org"], name="Cert Hall", address="1", city="BLR", capacity=100)
    ev = _create_event(users, venue, max_capacity=20)
    ev.geolocation_required = False
    ev.save(update_fields=["geolocation_required"])

    client = APIClient()
    # p1 registers and checks in; p2 registers but does NOT check in
    client.force_authenticate(user=users["p1"])
    r1 = client.post("/api/v1/registrations/register/", {"event_id": ev.id}, format="json").json()
    client.force_authenticate(user=users["p2"])
    client.post("/api/v1/registrations/register/", {"event_id": ev.id}, format="json")

    client.force_authenticate(user=users["staff"])
    client.post("/api/v1/checkin/manual/", {"event_id": ev.id, "registration_id": r1["id"]}, format="json")

    # Organizer creates template & bulk issues -> only p1 eligible
    client.force_authenticate(user=users["organizer"])
    tpl = client.post(
        "/api/v1/certificates/templates/",
        {"event": ev.id, "name": "Main Cert", "title": "Certificate of Completion", "signatory_name": "Director"},
        format="json",
    ).json()
    bulk = client.post("/api/v1/certificates/bulk-issue/", {"template_id": tpl["id"]}, format="json")
    assert bulk.status_code == 200
    assert len(bulk.json()["issued"]) == 1
    assert len(bulk.json()["ineligible"]) == 1

    cert = Certificate.objects.get(recipient=users["p1"])
    # Public verification succeeds
    anon = APIClient()
    ver = anon.get(f"/api/v1/certificates/verify/{cert.verification_code}/")
    assert ver.status_code == 200
    assert ver.json()["valid"] is True

    # PDF download works for recipient
    client.force_authenticate(user=users["p1"])
    assert client.get(f"/api/v1/certificates/{cert.id}/pdf/").content.startswith(b"%PDF-")

    # Revoke & verify invalid
    client.force_authenticate(user=users["organizer"])
    rev = client.post(f"/api/v1/certificates/{cert.id}/revoke/", {"reason": "Issued in error"}, format="json")
    assert rev.status_code == 200
    assert anon.get(f"/api/v1/certificates/verify/{cert.verification_code}/").json()["valid"] is False

    # Anonymous feedback hides participant identity & prevents duplicate
    client.force_authenticate(user=users["p1"])
    fb1 = client.post("/api/v1/feedback/", {"event": ev.id, "rating": 5, "comments": "Great!", "is_anonymous": True}, format="json")
    assert fb1.status_code == 201
    assert fb1.json()["participant_name"] == "Anonymous Participant"
    fb_dup = client.post("/api/v1/feedback/", {"event": ev.id, "rating": 4}, format="json")
    assert fb_dup.status_code == 400
