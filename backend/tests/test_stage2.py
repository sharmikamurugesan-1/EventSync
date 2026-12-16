from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import io
import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from rest_framework.test import APIClient
from apps.audit.models import AuditLog
from apps.event_sessions.models import Session, Speaker
from apps.events.models import Event, NotificationOutbox
from apps.permissions.models import EventAssignment, Role, UserRole
from apps.permissions.services import ensure_default_roles_and_org
from apps.registrations.models import Registration, RegistrationQuestion, WaitlistEntry
from apps.registrations.services import expire_stale_waitlist_offers
from apps.venues.models import Venue

User = get_user_model()


def _setup_roles_users():
    org = ensure_default_roles_and_org()

    def mk(email, name, role_name, verified=True):
        u = User.objects.create_user(email, name, "Pass@12345", organisation=org, is_email_verified=verified)
        UserRole.objects.create(user=u, role=Role.objects.get(name=role_name), organisation=org)
        return u

    return {
        "org": org,
        "super_admin": mk("sa@s2.test", "Super Admin", Role.SUPER_ADMIN),
        "admin": mk("adm@s2.test", "Admin", Role.ADMIN),
        "organizer": mk("org@s2.test", "Organizer", Role.ORGANIZER),
        "staff": mk("stf@s2.test", "Staff", Role.STAFF),
        "volunteer": mk("vol@s2.test", "Volunteer", Role.VOLUNTEER),
        "p1": mk("p1@s2.test", "Participant One", Role.PARTICIPANT, verified=True),
        "p2": mk("p2@s2.test", "Participant Two", Role.PARTICIPANT, verified=True),
        "p3": mk("p3@s2.test", "Participant Three", Role.PARTICIPANT, verified=True),
        "unverified": mk("unv@s2.test", "Unverified User", Role.PARTICIPANT, verified=False),
    }


def _create_venue(org, capacity=100):
    return Venue.objects.create(
        organisation=org,
        name="Main Auditorium",
        address="100 Tech Park",
        city="Bengaluru",
        capacity=capacity,
    )


def _create_event(users, venue, *, requires_approval=False, max_capacity=5, status=Event.STATUS_PUBLISHED):
    now = timezone.now()
    ev = Event.objects.create(
        title="AI Systems Workshop",
        short_description="Hands-on workshop",
        description="Full enterprise workshop.",
        organisation=users["org"],
        organiser=users["organizer"],
        venue=venue,
        max_capacity=max_capacity,
        requires_approval=requires_approval,
        waitlist_enabled=True,
        start_datetime=now + timedelta(days=2),
        end_datetime=now + timedelta(days=2, hours=6),
        registration_open_at=now - timedelta(days=1),
        registration_close_at=now + timedelta(days=1),
        status=status,
        created_by=users["organizer"],
    )
    EventAssignment.objects.get_or_create(user=users["organizer"], event_id=ev.id, role_scope=Role.ORGANIZER)
    EventAssignment.objects.get_or_create(user=users["staff"], event_id=ev.id, role_scope=Role.STAFF)
    return ev


@pytest.mark.django_db
def test_event_lifecycle_approval_rejection_and_cancellation():
    users = _setup_roles_users()
    venue = _create_venue(users["org"])
    client = APIClient()

    # Organizer creates Draft event requiring approval
    client.force_authenticate(user=users["organizer"])
    now = timezone.now()
    res = client.post(
        "/api/v1/events/",
        {
            "title": "Security Bootcamp",
            "description": "Securing APIs",
            "venue": venue.id,
            "start_datetime": (now + timedelta(days=3)).isoformat(),
            "end_datetime": (now + timedelta(days=3, hours=4)).isoformat(),
            "max_capacity": 40,
            "requires_approval": True,
        },
        format="json",
    )
    assert res.status_code == 201
    ev_id = res.json()["id"]
    assert res.json()["status"] == Event.STATUS_DRAFT

    # Organizer cannot directly publish event requiring approval
    pub_denied = client.post(f"/api/v1/events/{ev_id}/publish/")
    assert pub_denied.status_code == 403

    # Submit for approval
    sub = client.post(f"/api/v1/events/{ev_id}/submit/")
    assert sub.status_code == 200
    assert sub.json()["status"] == Event.STATUS_PENDING_APPROVAL

    # Participant cannot see pending_approval event in public discovery
    client.force_authenticate(user=users["p1"])
    pub_list = client.get("/api/v1/events/public/")
    assert all(e["id"] != ev_id for e in pub_list.json()["results"])

    # Admin rejects back to draft, then Organizer resubmits and Admin approves
    client.force_authenticate(user=users["admin"])
    rej = client.post(f"/api/v1/events/{ev_id}/reject/", {"reason": "Add venue details"}, format="json")
    assert rej.status_code == 200
    assert rej.json()["status"] == Event.STATUS_DRAFT

    client.force_authenticate(user=users["organizer"])
    client.post(f"/api/v1/events/{ev_id}/submit/")
    client.force_authenticate(user=users["admin"])
    app_res = client.post(f"/api/v1/events/{ev_id}/approve/", {"notes": "Looks good"}, format="json")
    assert app_res.status_code == 200
    assert app_res.json()["status"] == Event.STATUS_PUBLISHED

    # Participant registers, then event is cancelled -> history preserved & notification queued
    client.force_authenticate(user=users["p1"])
    reg_res = client.post("/api/v1/registrations/register/", {"event_id": ev_id}, format="json")
    assert reg_res.status_code == 201

    client.force_authenticate(user=users["organizer"])
    can_res = client.post(f"/api/v1/events/{ev_id}/cancel/", {"reason": "Speaker unavailable"}, format="json")
    assert can_res.status_code == 200
    assert can_res.json()["status"] == Event.STATUS_CANCELLED
    assert NotificationOutbox.objects.filter(event_id=ev_id, notification_type="event_cancelled").exists()
    assert AuditLog.objects.filter(action="event_cancelled").exists()


@pytest.mark.django_db
def test_venues_sessions_overlap_and_speaker_privacy():
    users = _setup_roles_users()
    venue = _create_venue(users["org"], capacity=50)
    ev = _create_event(users, venue, max_capacity=50)
    client = APIClient()

    client.force_authenticate(user=users["organizer"])
    s1 = client.post(
        "/api/v1/sessions/",
        {
            "event": ev.id,
            "venue": venue.id,
            "title": "Opening Keynote",
            "start_time": (ev.start_datetime + timedelta(minutes=10)).isoformat(),
            "end_time": (ev.start_datetime + timedelta(hours=1)).isoformat(),
            "capacity": 40,
        },
        format="json",
    )
    assert s1.status_code == 201

    # Overlapping session at same venue rejected
    s2 = client.post(
        "/api/v1/sessions/",
        {
            "event": ev.id,
            "venue": venue.id,
            "title": "Conflicting Track",
            "start_time": (ev.start_datetime + timedelta(minutes=30)).isoformat(),
            "end_time": (ev.start_datetime + timedelta(hours=2)).isoformat(),
            "capacity": 20,
        },
        format="json",
    )
    assert s2.status_code == 400

    # Speaker private contact hidden from participant
    spk = Speaker.objects.create(
        event=ev,
        name="Dr. Meera",
        designation="Principal Architect",
        contact_email="private@meera.test",
        contact_phone="+919999999999",
    )
    client.force_authenticate(user=users["p1"])
    spk_pub = client.get(f"/api/v1/sessions/speakers/{spk.id}/")
    assert spk_pub.status_code == 200
    assert "contact_email" not in spk_pub.json()
    assert "contact_phone" not in spk_pub.json()


@pytest.mark.django_db
def test_registration_email_gate_questions_approval_and_manual():
    users = _setup_roles_users()
    venue = _create_venue(users["org"])
    ev = _create_event(users, venue, requires_approval=True, max_capacity=5)
    q = RegistrationQuestion.objects.create(event=ev, label="T-Shirt Size", field_type="dropdown", is_required=True, options=["S", "M", "L"])

    client = APIClient()
    # Unverified user blocked
    client.force_authenticate(user=users["unverified"])
    r_unv = client.post("/api/v1/registrations/register/", {"event_id": ev.id, "answers": {str(q.id): "M"}}, format="json")
    assert r_unv.status_code == 400

    # Verified participant registers -> pending_approval
    client.force_authenticate(user=users["p1"])
    r_ok = client.post("/api/v1/registrations/register/", {"event_id": ev.id, "answers": {str(q.id): "M"}}, format="json")
    assert r_ok.status_code == 201
    reg_id = r_ok.json()["id"]
    assert r_ok.json()["status"] == Registration.STATUS_PENDING_APPROVAL

    # Duplicate registration rejected
    r_dup = client.post("/api/v1/registrations/register/", {"event_id": ev.id, "answers": {str(q.id): "L"}}, format="json")
    assert r_dup.status_code == 400

    # Participant cannot approve own registration
    assert client.post(f"/api/v1/registrations/{reg_id}/approve/").status_code == 403

    # Organizer approves
    client.force_authenticate(user=users["organizer"])
    app = client.post(f"/api/v1/registrations/{reg_id}/approve/")
    assert app.status_code == 200
    assert app.json()["status"] == Registration.STATUS_APPROVED

    # Staff manual registration
    client.force_authenticate(user=users["staff"])
    man = client.post(
        "/api/v1/registrations/manual/",
        {"event_id": ev.id, "full_name": "Walkin Guest", "email": "walkin@s2.test", "answers": {str(q.id): "S"}},
        format="json",
    )
    assert man.status_code == 201


@pytest.mark.django_db
def test_waitlist_fifo_12h_promotion_and_expiration():
    users = _setup_roles_users()
    venue = _create_venue(users["org"])
    ev = _create_event(users, venue, requires_approval=False, max_capacity=1)

    client = APIClient()
    # p1 takes the 1 available seat
    client.force_authenticate(user=users["p1"])
    r1 = client.post("/api/v1/registrations/register/", {"event_id": ev.id}, format="json")
    assert r1.status_code == 201
    assert r1.json()["status"] == Registration.STATUS_APPROVED
    r1_id = r1.json()["id"]

    # p2 & p3 enter waitlist FIFO (#1 and #2)
    client.force_authenticate(user=users["p2"])
    r2 = client.post("/api/v1/registrations/register/", {"event_id": ev.id}, format="json")
    assert r2.json()["status"] == Registration.STATUS_WAITLISTED

    client.force_authenticate(user=users["p3"])
    r3 = client.post("/api/v1/registrations/register/", {"event_id": ev.id}, format="json")
    assert r3.json()["status"] == Registration.STATUS_WAITLISTED

    wl2 = WaitlistEntry.objects.get(participant=users["p2"], event=ev)
    wl3 = WaitlistEntry.objects.get(participant=users["p3"], event=ev)
    assert wl2.position == 1
    assert wl3.position == 2

    # p1 cancels -> p2 automatically promoted with 12-hour deadline
    client.force_authenticate(user=users["p1"])
    client.post(f"/api/v1/registrations/{r1_id}/cancel/", {"reason": "Cannot attend"}, format="json")

    wl2.refresh_from_db()
    assert wl2.status == WaitlistEntry.STATUS_OFFERED
    delta_hours = (wl2.offer_expires_at - wl2.promoted_at).total_seconds() / 3600
    assert abs(delta_hours - 12.0) < 0.05

    # Simulate 12h deadline expiry -> wl2 expires and wl3 is promoted!
    wl2.offer_expires_at = timezone.now() - timedelta(minutes=5)
    wl2.save(update_fields=["offer_expires_at"])
    expired_count = expire_stale_waitlist_offers()
    assert expired_count == 1

    wl2.refresh_from_db()
    wl3.refresh_from_db()
    assert wl2.status == WaitlistEntry.STATUS_EXPIRED
    assert wl3.status == WaitlistEntry.STATUS_OFFERED

    # p3 confirms within 12h -> approved
    client.force_authenticate(user=users["p3"])
    conf = client.post(f"/api/v1/registrations/waitlist/{wl3.id}/confirm/")
    assert conf.status_code == 200
    assert conf.json()["status"] == Registration.STATUS_APPROVED


@pytest.mark.django_db
def test_bulk_csv_import_and_error_report():
    users = _setup_roles_users()
    venue = _create_venue(users["org"])
    ev = _create_event(users, venue, requires_approval=False, max_capacity=1)
    ev.waitlist_enabled = False
    ev.save(update_fields=["waitlist_enabled"])

    csv_content = (
        "full_name,email,phone\n"
        "Alice Valid,alice@csv.test,+919000000010\n"
        "Alice Duplicate,alice@csv.test,+919000000010\n"
        "Bad Row,not-an-email,\n"
        "Bob Overcap,bob@csv.test,+919000000011\n"
    ).encode("utf-8")

    client = APIClient()
    client.force_authenticate(user=users["organizer"])
    upload_file = SimpleUploadedFile("participants.csv", csv_content, content_type="text/csv")
    res = client.post(
        "/api/v1/registrations/imports/upload/",
        {"event_id": ev.id, "file": upload_file},
        format="multipart",
    )
    assert res.status_code == 201
    job = res.json()
    assert job["total_rows"] == 4
    assert job["successful_rows"] == 1
    assert job["failed_rows"] == 3
    assert job["duplicate_rows"] == 1
    assert job["invalid_rows"] == 1

    err_csv = client.get(f"/api/v1/registrations/imports/{job['id']}/error-report/")
    assert err_csv.status_code == 200
    assert b"alice@csv.test" in err_csv.content


@pytest.mark.django_db(transaction=True)
def test_concurrent_last_seat_registration_protection():
    """Tests atomic last-seat allocation across two concurrent threads."""
    users = _setup_roles_users()
    venue = _create_venue(users["org"])
    ev = _create_event(users, venue, requires_approval=False, max_capacity=1)
    ev.waitlist_enabled = False
    ev.save(update_fields=["waitlist_enabled"])

    def attempt(user_obj):
        from django.db import close_old_connections
        close_old_connections()
        c = APIClient()
        c.force_authenticate(user=user_obj)
        try:
            resp = c.post("/api/v1/registrations/register/", {"event_id": ev.id}, format="json")
            return resp.status_code
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(pool.map(attempt, [users["p1"], users["p2"]]))

    assert statuses.count(201) == 1
    assert Registration.objects.filter(event=ev, status=Registration.STATUS_APPROVED).count() == 1
