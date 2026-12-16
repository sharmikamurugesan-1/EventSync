from datetime import date, datetime, time, timedelta, timezone
import pytest
from app.extensions import db
from app.models.attendance import AttendanceRecord
from app.models.event import Event
from app.models.session import WorkshopSession
from app.models.token import CheckInToken
from app.services.checkin_service import verify_and_checkin
from app.services.registration_service import RegistrationError, register_participant_for_session


def _create_event_and_session(org_id, vol_id, capacity=2, reg_close_offset=5):
    today = date.today()
    ev = Event(
        title="Test Workshop",
        description="Testing registration and check-in.",
        category="Tech",
        venue="Hall A",
        location="Campus",
        start_date=today + timedelta(days=1),
        end_date=today + timedelta(days=1),
        reg_open_date=today - timedelta(days=2),
        reg_close_date=today + timedelta(days=reg_close_offset),
        capacity=100,
        status=Event.STATUS_REG_OPEN,
        organizer_id=org_id,
    )
    db.session.add(ev)
    db.session.flush()

    ses = WorkshopSession(
        event_id=ev.id,
        title="Track 1",
        session_date=today + timedelta(days=1),
        start_time=time(10, 0),
        end_time=time(12, 0),
        venue="Room 1",
        max_capacity=capacity,
        registration_open=True,
        status=WorkshopSession.STATUS_CHECKIN_OPEN,
        assigned_volunteer_id=vol_id,
    )
    db.session.add(ses)
    db.session.commit()
    return ev, ses


def test_registration_rules_and_capacity(app, users):
    with app.app_context():
        ev, ses = _create_event_and_session(users["org"].id, users["vol"].id, capacity=1)

        # Successful registration
        reg = register_participant_for_session(users["p1"], ses.id, confirmed_terms=True)
        assert reg.token is not None
        assert reg.token.token_value.startswith("EVS-")

        # Duplicate registration rejected
        with pytest.raises(RegistrationError) as dup:
            register_participant_for_session(users["p1"], ses.id, confirmed_terms=True)
        assert dup.value.status_code == 409

        # Full session rejected
        with pytest.raises(RegistrationError) as full:
            register_participant_for_session(users["p2"], ses.id, confirmed_terms=True)
        assert "full" in full.value.message.lower()

        # Expired registration deadline rejected
        ev2, ses2 = _create_event_and_session(users["org"].id, users["vol"].id, capacity=5, reg_close_offset=-1)
        with pytest.raises(RegistrationError) as closed:
            register_participant_for_session(users["p2"], ses2.id, confirmed_terms=True)
        assert "deadline" in closed.value.message.lower()


def test_checkin_validation_and_duplicate_rejection(app, users):
    with app.app_context():
        _, ses1 = _create_event_and_session(users["org"].id, users["vol"].id, capacity=5)
        _, ses2 = _create_event_and_session(users["org"].id, users["vol"].id, capacity=5)

        reg = register_participant_for_session(users["p1"], ses1.id, confirmed_terms=True)
        token_val = reg.token.token_value

        # Invalid token rejected
        res_invalid = verify_and_checkin("EVS-0000-0000-0000", ses1.id, users["vol"])
        assert not res_invalid.success
        assert res_invalid.code == "INVALID_TOKEN"

        # Wrong session rejected
        res_wrong = verify_and_checkin(token_val, ses2.id, users["vol"])
        assert not res_wrong.success
        assert res_wrong.code == "WRONG_SESSION"

        # Unauthorized volunteer rejected
        res_unauth = verify_and_checkin(token_val, ses1.id, users["vol2"])
        assert not res_unauth.success
        assert res_unauth.code == "UNAUTHORIZED_SESSION"

        # Valid check-in succeeds
        res_ok = verify_and_checkin(token_val, ses1.id, users["vol"])
        assert res_ok.success
        assert res_ok.code == "CHECKIN_SUCCESS"
        assert AttendanceRecord.query.filter_by(session_id=ses1.id).count() == 1

        # Duplicate check-in rejected
        res_dup = verify_and_checkin(token_val, ses1.id, users["vol"])
        assert not res_dup.success
        assert res_dup.code == "DUPLICATE_CHECKIN"
        assert AttendanceRecord.query.filter_by(session_id=ses1.id).count() == 1

        # Expired token rejected
        reg2 = register_participant_for_session(users["p2"], ses1.id, confirmed_terms=True)
        reg2.token.expires_at = datetime.now(timezone.utc) - timedelta(hours=1)
        db.session.commit()
        res_exp = verify_and_checkin(reg2.token.token_value, ses1.id, users["vol"])
        assert not res_exp.success
        assert res_exp.code == "EXPIRED_TOKEN"
