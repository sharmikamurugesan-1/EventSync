from datetime import timezone
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from app.extensions import db
from app.models.attendance import AttendanceRecord
from app.models.audit import AuditLog
from app.models.notification import Notification
from app.models.registration import Registration
from app.models.session import WorkshopSession
from app.models.token import CheckInToken
from app.models.user import User, utcnow
from app.services.audit_service import log_action
from app.services.notification_service import create_notification


class CheckInResult:
    def __init__(
        self,
        success: bool,
        code: str,
        message: str,
        status_code: int = 200,
        attendance: AttendanceRecord | None = None,
        participant: User | None = None,
        session: WorkshopSession | None = None,
        existing_checkin: AttendanceRecord | None = None,
    ):
        self.success = success
        self.code = code
        self.message = message
        self.status_code = status_code
        self.attendance = attendance
        self.participant = participant
        self.session = session
        self.existing_checkin = existing_checkin

    def to_dict(self) -> dict:
        payload = {
            "success": self.success,
            "code": self.code,
            "message": self.message,
        }
        if self.participant:
            payload["participant"] = {
                "public_id": self.participant.public_id,
                "full_name": self.participant.full_name,
            }
        if self.session:
            payload["session"] = {
                "id": self.session.id,
                "session_code": self.session.session_code,
                "title": self.session.title,
                "event_title": self.session.event.title if self.session.event else None,
            }
        if self.attendance:
            payload["attendance"] = self.attendance.to_dict()
        if self.existing_checkin:
            payload["existing_checkin"] = {
                "attendance_code": self.existing_checkin.attendance_code,
                "checked_in_at": self.existing_checkin.checked_in_at.isoformat(),
                "volunteer_name": self.existing_checkin.volunteer.full_name
                if self.existing_checkin.volunteer
                else "Staff",
            }
        return payload


def _lock_token_or_session(session_id: int) -> None:
    dialect = db.engine.dialect.name
    if dialect == "sqlite":
        db.session.execute(
            text("UPDATE workshop_sessions SET updated_at = updated_at WHERE id = :sid"),
            {"sid": session_id},
        )
    else:
        db.session.query(WorkshopSession).filter(WorkshopSession.id == session_id).with_for_update().first()


def verify_and_checkin(
    raw_token: str,
    selected_session_id: int,
    volunteer: User,
) -> CheckInResult:
    cleaned_token = (raw_token or "").strip().upper()
    if not cleaned_token:
        return CheckInResult(False, "EMPTY_TOKEN", "Please enter or scan a check-in token.", 400)

    session_obj = db.session.get(WorkshopSession, selected_session_id)
    if not session_obj:
        return CheckInResult(False, "SESSION_NOT_FOUND", "Selected session was not found.", 404)

    # Volunteer authorization check: volunteers can only check in for their assigned sessions (organizers can check in any)
    if volunteer.is_volunteer() and session_obj.assigned_volunteer_id != volunteer.id:
        log_action(
            action="unauthorized_checkin_session_attempt",
            entity_type="session",
            entity_id=session_obj.session_code,
            result=AuditLog.RESULT_REJECTED,
            user=volunteer,
            details={"selected_session_id": selected_session_id},
            commit=True,
        )
        return CheckInResult(
            False,
            "UNAUTHORIZED_SESSION",
            "You are not assigned to check in participants for this session.",
            403,
        )

    try:
        _lock_token_or_session(session_obj.id)

        token_obj = CheckInToken.query.filter_by(token_value=cleaned_token).first()
        if not token_obj:
            log_action(
                action="invalid_token_rejected",
                entity_type="checkin_token",
                entity_id=cleaned_token[:20],
                result=AuditLog.RESULT_REJECTED,
                user=volunteer,
                details={"session_id": session_obj.id, "reason": "token_not_found"},
                commit=True,
            )
            return CheckInResult(False, "INVALID_TOKEN", "Invalid or unrecognized check-in token.", 404)

        if token_obj.status == CheckInToken.STATUS_REVOKED:
            log_action(
                action="revoked_token_rejected",
                entity_type="checkin_token",
                entity_id=token_obj.token_value,
                result=AuditLog.RESULT_REJECTED,
                user=volunteer,
                details={"session_id": session_obj.id},
                commit=True,
            )
            return CheckInResult(False, "REVOKED_TOKEN", "This check-in token has been revoked.", 400)

        if token_obj.status == CheckInToken.STATUS_EXPIRED or token_obj.is_expired():
            token_obj.status = CheckInToken.STATUS_EXPIRED
            log_action(
                action="expired_token_rejected",
                entity_type="checkin_token",
                entity_id=token_obj.token_value,
                result=AuditLog.RESULT_REJECTED,
                user=volunteer,
                details={"session_id": session_obj.id},
                commit=True,
            )
            return CheckInResult(False, "EXPIRED_TOKEN", "This check-in token has expired.", 400)

        if token_obj.session_id != session_obj.id:
            log_action(
                action="wrong_session_token_rejected",
                entity_type="checkin_token",
                entity_id=token_obj.token_value,
                result=AuditLog.RESULT_REJECTED,
                user=volunteer,
                details={"expected_session_id": session_obj.id, "token_session_id": token_obj.session_id},
                commit=True,
            )
            return CheckInResult(
                False,
                "WRONG_SESSION",
                "This participant is not registered for the selected session.",
                400,
                session=session_obj,
            )

        registration = token_obj.registration
        if not registration or registration.status != Registration.STATUS_CONFIRMED:
            log_action(
                action="unregistered_checkin_rejected",
                entity_type="registration",
                entity_id=registration.registration_code if registration else "unknown",
                result=AuditLog.RESULT_REJECTED,
                user=volunteer,
                details={"session_id": session_obj.id},
                commit=True,
            )
            return CheckInResult(
                False,
                "REGISTRATION_NOT_FOUND",
                "This participant is not registered for the selected session.",
                404,
                session=session_obj,
            )

        # Check session status & check-in window
        if session_obj.status in {WorkshopSession.STATUS_CANCELLED, WorkshopSession.STATUS_COMPLETED}:
            return CheckInResult(
                False,
                "SESSION_CLOSED",
                f"Check-in is closed because this session is {session_obj.status}.",
                400,
                session=session_obj,
            )

        now = utcnow()
        if session_obj.checkin_open_at:
            open_at = (
                session_obj.checkin_open_at.replace(tzinfo=timezone.utc)
                if session_obj.checkin_open_at.tzinfo is None
                else session_obj.checkin_open_at
            )
            if now < open_at:
                return CheckInResult(
                    False,
                    "CHECKIN_NOT_OPEN",
                    "Check-in window for this session has not opened yet.",
                    400,
                    session=session_obj,
                )
        if session_obj.checkin_close_at:
            close_at = (
                session_obj.checkin_close_at.replace(tzinfo=timezone.utc)
                if session_obj.checkin_close_at.tzinfo is None
                else session_obj.checkin_close_at
            )
            if now > close_at:
                return CheckInResult(
                    False,
                    "CHECKIN_CLOSED",
                    "Check-in window for this session has closed.",
                    400,
                    session=session_obj,
                )

        # Duplicate check-in prevention
        existing = AttendanceRecord.query.filter_by(
            participant_id=registration.participant_id, session_id=session_obj.id
        ).first()
        if existing or token_obj.status == CheckInToken.STATUS_USED:
            log_action(
                action="duplicate_checkin_rejected",
                entity_type="attendance",
                entity_id=existing.attendance_code if existing else token_obj.token_value,
                result=AuditLog.RESULT_REJECTED,
                user=volunteer,
                details={
                    "participant_id": registration.participant_id,
                    "session_id": session_obj.id,
                },
                commit=True,
            )
            return CheckInResult(
                False,
                "DUPLICATE_CHECKIN",
                "This participant has already checked in for this session.",
                409,
                participant=registration.participant,
                session=session_obj,
                existing_checkin=existing,
            )

        # Capacity rule check
        checked_in_so_far = AttendanceRecord.query.filter_by(session_id=session_obj.id).count()
        if checked_in_so_far >= session_obj.max_capacity:
            log_action(
                action="checkin_capacity_exceeded_rejected",
                entity_type="session",
                entity_id=session_obj.session_code,
                result=AuditLog.RESULT_REJECTED,
                user=volunteer,
                details={"session_id": session_obj.id},
                commit=True,
            )
            return CheckInResult(
                False,
                "SESSION_CAPACITY_FULL",
                "Session check-in capacity has been reached.",
                409,
                session=session_obj,
            )

        attendance = AttendanceRecord(
            registration_id=registration.id,
            participant_id=registration.participant_id,
            session_id=session_obj.id,
            token_id=token_obj.id,
            volunteer_id=volunteer.id,
            status=AttendanceRecord.STATUS_CHECKED_IN,
            checked_in_at=now,
        )
        token_obj.status = CheckInToken.STATUS_USED
        token_obj.used_at = now

        db.session.add(attendance)
        db.session.flush()

        log_action(
            action="checkin_accepted",
            entity_type="attendance",
            entity_id=attendance.attendance_code,
            result=AuditLog.RESULT_SUCCESS,
            user=volunteer,
            details={
                "participant_id": registration.participant_id,
                "session_id": session_obj.id,
                "token_id": token_obj.id,
            },
        )
        create_notification(
            user_id=registration.participant_id,
            title="Check-In Confirmed",
            message=f"You have been checked in to '{session_obj.title}' by {volunteer.full_name}.",
            category=Notification.CAT_CHECKIN,
        )
        db.session.commit()

        return CheckInResult(
            True,
            "CHECKIN_SUCCESS",
            "Check-in completed successfully.",
            200,
            attendance=attendance,
            participant=registration.participant,
            session=session_obj,
        )

    except IntegrityError:
        db.session.rollback()
        existing = AttendanceRecord.query.filter_by(
            participant_id=registration.participant_id, session_id=session_obj.id
        ).first() if "registration" in locals() and registration else None
        return CheckInResult(
            False,
            "DUPLICATE_CHECKIN",
            "This participant has already checked in for this session.",
            409,
            participant=registration.participant if "registration" in locals() and registration else None,
            session=session_obj,
            existing_checkin=existing,
        )
