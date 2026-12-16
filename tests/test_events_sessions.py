from datetime import date, time, timedelta
from app.extensions import db
from app.models.event import Event
from app.models.session import WorkshopSession
from tests.test_auth_rbac import login


def test_event_and_session_lifecycle(client, app, users):
    login(client, "org@test.local")

    # Invalid end date before start date rejected
    bad_ev = client.post(
        "/organizer/events/new",
        data={
            "title": "Bad Date Workshop",
            "description": "Test",
            "category": "Tech",
            "venue": "Hall 1",
            "location": "Campus",
            "start_date": (date.today() + timedelta(days=5)).isoformat(),
            "end_date": (date.today() + timedelta(days=2)).isoformat(),
            "capacity": "50",
            "action_btn": "publish",
        },
    )
    assert bad_ev.status_code == 400

    # Valid event creation & publish
    good_ev = client.post(
        "/organizer/events/new",
        data={
            "title": "Cloud Security Lab",
            "description": "Deep dive into cloud security.",
            "category": "Engineering",
            "venue": "Lab 101",
            "location": "Main Campus",
            "start_date": (date.today() + timedelta(days=3)).isoformat(),
            "end_date": (date.today() + timedelta(days=3)).isoformat(),
            "capacity": "60",
            "action_btn": "publish",
        },
        follow_redirects=False,
    )
    assert good_ev.status_code == 302

    with app.app_context():
        ev = Event.query.filter_by(title="Cloud Security Lab").first()
        assert ev is not None
        assert ev.status == Event.STATUS_REG_OPEN
        ev_id = ev.id

    # Create session under event
    ses_res = client.post(
        "/organizer/sessions/new",
        data={
            "event_id": str(ev_id),
            "title": "IAM & RBAC Track",
            "description": "Hands-on RBAC",
            "session_date": (date.today() + timedelta(days=3)).isoformat(),
            "start_time": "10:00",
            "end_time": "12:00",
            "venue": "Lab 101",
            "max_capacity": "30",
            "registration_open": "on",
            "status": WorkshopSession.STATUS_CHECKIN_OPEN,
            "assigned_volunteer_id": str(users["vol"].id),
        },
        follow_redirects=False,
    )
    assert ses_res.status_code == 302

    with app.app_context():
        ses = WorkshopSession.query.filter_by(title="IAM & RBAC Track").first()
        assert ses is not None
        assert ses.max_capacity == 30
        assert ses.event_id == ev_id

    # Delete event
    del_res = client.post(f"/organizer/events/{ev_id}/delete", follow_redirects=False)
    assert del_res.status_code == 302
    with app.app_context():
        assert db.session.get(Event, ev_id) is None
