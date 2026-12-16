from datetime import date, datetime, timedelta, timezone
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from app.extensions import db
from app.models.audit import AuditLog
from app.models.event import Event
from app.models.notification import Notification
from app.models.registration import Registration
from app.models.session import WorkshopSession
from app.models.token import CheckInToken, generate_secure_token
from app.models.user import User, utcnow
from app.services.audit_service import log_action
from app.services.notification_service import create_notification


class RegistrationError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _lock_session_row(session_id: int) -> WorkshopSession | None:
    dialect = db.engine.dialect.name
    if dialect == "sqlite":
        # Acquire SQLite write lock immediately for this transaction
        db.session.execute(
            text("UPDATE workshop_sessions SET updated_at = updated_at WHERE id = :sid"),
            {"sid": session_id},
        )
        return db.session.get(WorkshopSession, session_id)
    return (
        db.session.query(WorkshopSession)
        .filter(WorkshopSession.id == session_id)
        .with_for_update()
        .first()
    )


def register_participant_for_session(
    participant: User,
    session_id: int,
    confirmed_terms: bool = True,
) -> Registration:
    if not confirmed_terms:
        raise RegistrationError("Please confirm the registration terms before submitting.", 400)

    try:
        session_obj = _lock_session_row(session_id)
        if not session_obj:
            raise RegistrationError("Selected session was not found.", 404)

        event = session_obj.event
        if not event or not event.is_publicly_visible or event.status in {Event.STATUS_CANCELLED, Event.STATUS_COMPLETED}:
            raise RegistrationError("This event is not open for registration.", 400)

        if event.status == Event.STATUS_REG_CLOSED:
            raise RegistrationError("Registration for this event is closed.", 400)

        today = date.today()
        if event.reg_open_date and today < event.reg_open_date:
            raise RegistrationError("Registration has not opened yet for this event.", 400)
        if event.reg_close_date and today > event.reg_close_date:
            raise RegistrationError("The registration deadline for this event has passed.", 400)

        if not session_obj.registration_open or session_obj.status in {
            WorkshopSession.STATUS_CANCELLED,
            WorkshopSession.STATUS_COMPLETED,
        }:
            raise RegistrationError("Registration is closed for this session.", 400)

        existing = Registration.query.filter_by(
            participant_id=participant.id, session_id=session_obj.id
        ).first()
        if existing and existing.status == Registration.STATUS_CONFIRMED:
            log_action(
                action="registration_duplicate_rejected",
                entity_type="registration",
                entity_id=existing.registration_code,
                result=AuditLog.RESULT_REJECTED,
                user=participant,
                details={"session_id": session_obj.id, "reason": "already_registered"},
                commit=True,
            )
            raise RegistrationError("You are already registered for this session.", 409)

        current_confirmed = (
            db.session.query(Registration)
            .filter(
                Registration.session_id == session_obj.id,
                Registration.status == Registration.STATUS_CONFIRMED,
            )
            .count()
        )
        if current_confirmed >= session_obj.max_capacity:
            log_action(
                action="session_capacity_reached",
                entity_type="session",
                entity_id=session_obj.session_code,
                result=AuditLog.RESULT_REJECTED,
                user=participant,
                details={"session_id": session_obj.id, "max_capacity": session_obj.max_capacity},
                commit=True,
            )
            raise RegistrationError(
                f"Session '{session_obj.title}' is full ({session_obj.max_capacity}/{session_obj.max_capacity} seats taken).",
                409,
            )

        if existing:
            existing.status = Registration.STATUS_CONFIRMED
            existing.confirmed_terms = True
            existing.registered_at = utcnow()
            reg = existing
        else:
            reg = Registration(
                participant_id=participant.id,
                event_id=event.id,
                session_id=session_obj.id,
                status=Registration.STATUS_CONFIRMED,
                confirmed_terms=True,
            )
            db.session.add(reg)
            db.session.flush()

        # Issue or refresh CheckInToken
        token_expires = datetime.combine(
            session_obj.session_date, session_obj.end_time, tzinfo=timezone.utc
        ) + timedelta(hours=12)

        if reg.token:
            reg.token.token_value = generate_secure_token()
            reg.token.status = CheckInToken.STATUS_ACTIVE
            reg.token.issued_at = utcnow()
            reg.token.expires_at = token_expires
            reg.token.used_at = None
        else:
            token = CheckInToken(
                registration_id=reg.id,
                participant_id=participant.id,
                session_id=session_obj.id,
                status=CheckInToken.STATUS_ACTIVE,
                expires_at=token_expires,
            )
            db.session.add(token)

        log_action(
            action="participant_registered",
            entity_type="registration",
            entity_id=reg.registration_code,
            result=AuditLog.RESULT_SUCCESS,
            user=participant,
            details={"event_id": event.id, "session_id": session_obj.id},
        )
        create_notification(
            user_id=participant.id,
            title="Registration Confirmed",
            message=f"You are confirmed for '{session_obj.title}' ({event.title}) on {session_obj.session_date.strftime('%b %d, %Y')}.",
            category=Notification.CAT_REGISTRATION,
        )
        db.session.commit()
        return reg

    except RegistrationError:
        db.session.rollback()
        raise
    except IntegrityError:
        db.session.rollback()
        raise RegistrationError("You are already registered for this session.", 409)


def cancel_registration(registration: Registration, actor: User) -> Registration:
    if registration.participant_id != actor.id and not actor.is_organizer():
        raise RegistrationError("You are not authorized to cancel this registration.", 403)

    if registration.attendance_record is not None:
        raise RegistrationError("Cannot cancel a registration after check-in has been recorded.", 400)

    if registration.status == Registration.STATUS_CANCELLED:
        raise RegistrationError("This registration is already cancelled.", 400)

    registration.status = Registration.STATUS_CANCELLED
    if registration.token:
        registration.token.status = CheckInToken.STATUS_REVOKED

    log_action(
        action="registration_cancelled",
        entity_type="registration",
        entity_id=registration.registration_code,
        result=AuditLog.RESULT_SUCCESS,
        user=actor,
        details={"session_id": registration.session_id},
    )
    create_notification(
        user_id=registration.participant_id,
        title="Registration Cancelled",
        message=f"Your registration ({registration.registration_code}) for '{registration.session.title}' has been cancelled.",
        category=Notification.CAT_REGISTRATION,
    )
    db.session.commit()
    return registration
