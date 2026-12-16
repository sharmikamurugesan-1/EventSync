from concurrent.futures import ThreadPoolExecutor
from app.extensions import db
from app.models.attendance import AttendanceRecord
from app.models.audit import AuditLog
from app.models.registration import Registration
from app.models.user import User
from app.services.attendance_service import export_attendance_csv, get_live_attendance_snapshot
from app.services.checkin_service import verify_and_checkin
from app.services.registration_service import RegistrationError, register_participant_for_session
from tests.test_registrations_checkin import _create_event_and_session


def test_concurrent_registration_never_exceeds_capacity(app, users):
    with app.app_context():
        _, ses = _create_event_and_session(users["org"].id, users["vol"].id, capacity=1)
        ses_id = ses.id
        p1_id = users["p1"].id
        p2_id = users["p2"].id

    def attempt_reg(uid):
        with app.app_context():
            u = db.session.get(User, uid)
            try:
                register_participant_for_session(u, ses_id, confirmed_terms=True)
                return "ok"
            except RegistrationError:
                return "rejected"

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(attempt_reg, [p1_id, p2_id]))

    assert results.count("ok") == 1
    assert results.count("rejected") == 1
    with app.app_context():
        confirmed = Registration.query.filter_by(session_id=ses_id, status=Registration.STATUS_CONFIRMED).count()
        assert confirmed == 1


def test_concurrent_checkin_prevents_duplicate_attendance(app, users):
    with app.app_context():
        _, ses = _create_event_and_session(users["org"].id, users["vol"].id, capacity=5)
        reg = register_participant_for_session(users["p1"], ses.id, confirmed_terms=True)
        token_val = reg.token.token_value
        ses_id = ses.id
        vol_id = users["vol"].id

    def attempt_checkin(_):
        with app.app_context():
            v = db.session.get(User, vol_id)
            res = verify_and_checkin(token_val, ses_id, v)
            return res.success

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(attempt_checkin, [1, 2]))

    assert results.count(True) == 1
    assert results.count(False) == 1
    with app.app_context():
        assert AttendanceRecord.query.filter_by(session_id=ses_id).count() == 1


def test_full_acceptance_demonstration_and_reports(app, users):
    with app.app_context():
        _, ses = _create_event_and_session(users["org"].id, users["vol"].id, capacity=3)

        # 3 participants register (fills capacity=3)
        r1 = register_participant_for_session(users["p1"], ses.id, True)
        r2 = register_participant_for_session(users["p2"], ses.id, True)
        r3 = register_participant_for_session(users["p3"], ses.id, True)

        # 3 participants check in successfully
        c1 = verify_and_checkin(r1.token.token_value, ses.id, users["vol"])
        c2 = verify_and_checkin(r2.token.token_value, ses.id, users["vol"])
        c3 = verify_and_checkin(r3.token.token_value, ses.id, users["vol"])
        assert c1.success and c2.success and c3.success
        assert c1.attendance.checked_in_at is not None

        # Duplicate attempt rejected
        dup = verify_and_checkin(r1.token.token_value, ses.id, users["vol"])
        assert not dup.success and dup.code == "DUPLICATE_CHECKIN"

        # Invalid token rejected
        inv = verify_and_checkin("EVS-FAKE-TOKEN-9999", ses.id, users["vol"])
        assert not inv.success and inv.code == "INVALID_TOKEN"

        # Organizer live attendance reconciles
        snap = get_live_attendance_snapshot()
        assert snap["summary"]["total_checked_in"] == 3
        assert snap["summary"]["total_registered"] == 3
        assert snap["summary"]["attendance_percentage"] == 100.0

        # CSV export & Audit logs populated
        csv_text = export_attendance_csv()
        assert "Participant One" in csv_text
        assert AuditLog.query.filter_by(action="checkin_accepted").count() == 3
        assert AuditLog.query.filter_by(action="duplicate_checkin_rejected").count() == 1
