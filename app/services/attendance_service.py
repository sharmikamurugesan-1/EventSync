import csv
import io
from datetime import datetime, timedelta, timezone
from sqlalchemy import func
from app.extensions import db
from app.models.attendance import AttendanceRecord
from app.models.audit import AuditLog
from app.models.event import Event
from app.models.registration import Registration
from app.models.session import WorkshopSession
from app.models.user import utcnow


def get_organizer_overview_stats() -> dict:
    total_events = Event.query.count()
    total_registrations = Registration.query.filter_by(status=Registration.STATUS_CONFIRMED).count()
    checked_in = AttendanceRecord.query.count()
    pending_checkins = max(0, total_registrations - checked_in)

    total_capacity = db.session.query(func.coalesce(func.sum(WorkshopSession.max_capacity), 0)).scalar() or 0
    available_seats = max(0, int(total_capacity) - total_registrations)
    active_sessions = WorkshopSession.query.filter(
        WorkshopSession.status.in_([
            WorkshopSession.STATUS_SCHEDULED,
            WorkshopSession.STATUS_CHECKIN_OPEN,
            WorkshopSession.STATUS_IN_PROGRESS,
        ])
    ).count()

    attendance_rate = round((checked_in / total_registrations) * 100, 1) if total_registrations > 0 else 0.0

    return {
        "total_events": total_events,
        "total_registrations": total_registrations,
        "checked_in": checked_in,
        "pending_checkins": pending_checkins,
        "available_seats": available_seats,
        "active_sessions": active_sessions,
        "total_capacity": int(total_capacity),
        "attendance_rate": attendance_rate,
    }


def get_attendance_chart_data(days: int = 14) -> dict:
    end_date = utcnow().date()
    start_date = end_date - timedelta(days=days - 1)

    labels = [(start_date + timedelta(days=i)).strftime("%b %d") for i in range(days)]
    date_keys = [(start_date + timedelta(days=i)) for i in range(days)]

    reg_counts = {d: 0 for d in date_keys}
    att_counts = {d: 0 for d in date_keys}

    regs = Registration.query.filter(
        Registration.status == Registration.STATUS_CONFIRMED,
        Registration.registered_at >= datetime.combine(start_date, datetime.min.time(), tzinfo=timezone.utc),
    ).all()
    for r in regs:
        if r.registered_at:
            d = r.registered_at.date()
            if d in reg_counts:
                reg_counts[d] += 1

    atts = AttendanceRecord.query.filter(
        AttendanceRecord.checked_in_at >= datetime.combine(start_date, datetime.min.time(), tzinfo=timezone.utc)
    ).all()
    for a in atts:
        if a.checked_in_at:
            d = a.checked_in_at.date()
            if d in att_counts:
                att_counts[d] += 1

    sessions = WorkshopSession.query.order_by(WorkshopSession.session_date.asc()).limit(8).all()
    session_labels = [s.title[:22] + ("..." if len(s.title) > 22 else "") for s in sessions]
    session_registered = [s.registered_count for s in sessions]
    session_checked_in = [s.checked_in_count for s in sessions]

    return {
        "labels": labels,
        "registrations": [reg_counts[d] for d in date_keys],
        "attendance": [att_counts[d] for d in date_keys],
        "session_labels": session_labels,
        "session_registered": session_registered,
        "session_checked_in": session_checked_in,
    }


def get_live_attendance_snapshot(event_id: int | None = None) -> dict:
    session_query = WorkshopSession.query.join(Event)
    if event_id:
        session_query = session_query.filter(WorkshopSession.event_id == event_id)
    sessions = session_query.order_by(WorkshopSession.session_date.asc(), WorkshopSession.start_time.asc()).all()

    total_registered = sum(s.registered_count for s in sessions)
    total_checked_in = sum(s.checked_in_count for s in sessions)
    total_capacity = sum(s.max_capacity for s in sessions)
    pending = max(0, total_registered - total_checked_in)
    remaining_seats = max(0, total_capacity - total_registered)
    percentage = round((total_checked_in / total_registered) * 100, 1) if total_registered > 0 else 0.0

    recent_records = (
        AttendanceRecord.query.order_by(AttendanceRecord.checked_in_at.desc()).limit(15).all()
    )
    recent_attempts = (
        AuditLog.query.filter(
            AuditLog.action.in_([
                "checkin_accepted",
                "duplicate_checkin_rejected",
                "invalid_token_rejected",
                "wrong_session_token_rejected",
                "expired_token_rejected",
            ])
        )
        .order_by(AuditLog.created_at.desc())
        .limit(15)
        .all()
    )

    return {
        "summary": {
            "total_registered": total_registered,
            "total_checked_in": total_checked_in,
            "pending": pending,
            "attendance_percentage": percentage,
            "total_capacity": total_capacity,
            "remaining_seats": remaining_seats,
            "last_updated": utcnow().isoformat(),
        },
        "sessions": [s.to_dict() for s in sessions],
        "recent_checkins": [r.to_dict() for r in recent_records],
        "recent_attempts": [a.to_dict() for a in recent_attempts],
    }


def export_attendance_csv(event_id: int | None = None, session_id: int | None = None) -> str:
    query = AttendanceRecord.query.join(WorkshopSession).join(Event)
    if event_id:
        query = query.filter(WorkshopSession.event_id == event_id)
    if session_id:
        query = query.filter(AttendanceRecord.session_id == session_id)
    records = query.order_by(AttendanceRecord.checked_in_at.desc()).all()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "Attendance Code",
        "Participant ID",
        "Participant Name",
        "Event",
        "Session",
        "Session Date",
        "Checked-In By",
        "Status",
        "Checked-In At (UTC)",
    ])
    for r in records:
        writer.writerow([
            r.attendance_code,
            r.participant.public_id if r.participant else "",
            r.participant.full_name if r.participant else "",
            r.session.event.title if r.session and r.session.event else "",
            r.session.title if r.session else "",
            r.session.session_date.isoformat() if r.session and r.session.session_date else "",
            r.volunteer.full_name if r.volunteer else "System",
            r.status,
            r.checked_in_at.isoformat() if r.checked_in_at else "",
        ])
    return output.getvalue()
