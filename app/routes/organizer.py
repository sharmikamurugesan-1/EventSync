from datetime import date, datetime
from flask import Blueprint, Response, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import text
from app.auth.decorators import organizer_required
from app.extensions import db
from app.models.attendance import AttendanceRecord
from app.models.audit import AuditLog
from app.models.event import Event
from app.models.notification import Notification
from app.models.registration import Registration
from app.models.session import WorkshopSession
from app.models.setting import SystemSetting
from app.models.user import Role, User, utcnow
from app.services.attendance_service import (
    export_attendance_csv,
    get_attendance_chart_data,
    get_live_attendance_snapshot,
    get_organizer_overview_stats,
)
from app.services.audit_service import log_action

organizer_bp = Blueprint("organizer", __name__, url_prefix="/organizer")


@organizer_bp.route("/dashboard")
@login_required
@organizer_required
def dashboard():
    stats = get_organizer_overview_stats()
    chart_data = get_attendance_chart_data(days=14)
    upcoming_events = (
        Event.query.filter(Event.status != Event.STATUS_CANCELLED)
        .order_by(Event.start_date.asc())
        .limit(6)
        .all()
    )
    recent_activity = AuditLog.query.order_by(AuditLog.created_at.desc()).limit(10).all()

    try:
        db.session.execute(text("SELECT 1"))
        db_status = "Connected"
    except Exception:
        db_status = "Error"

    system_status = {
        "database": db_status,
        "app_status": "Operational",
        "last_refresh": utcnow(),
        "session_user": current_user.email,
    }
    return render_template(
        "organizer/dashboard.html",
        stats=stats,
        chart_data=chart_data,
        upcoming_events=upcoming_events,
        recent_activity=recent_activity,
        system_status=system_status,
    )


# ---------------- EVENTS ----------------
@organizer_bp.route("/events")
@login_required
@organizer_required
def events():
    q = request.args.get("q", "").strip()
    category = request.args.get("category", "").strip()
    status = request.args.get("status", "").strip()
    date_filter = request.args.get("date", "").strip()
    sort = request.args.get("sort", "date_asc")
    page = request.args.get("page", 1, type=int)

    query = Event.query
    if q:
        like = f"%{q}%"
        query = query.filter(
            db.or_(Event.title.ilike(like), Event.event_code.ilike(like), Event.venue.ilike(like))
        )
    if category:
        query = query.filter(Event.category == category)
    if status:
        query = query.filter(Event.status == status)
    if date_filter:
        try:
            parsed_d = date.fromisoformat(date_filter)
            query = query.filter(Event.start_date <= parsed_d, Event.end_date >= parsed_d)
        except ValueError:
            pass

    if sort == "date_desc":
        query = query.order_by(Event.start_date.desc())
    elif sort == "title":
        query = query.order_by(Event.title.asc())
    else:
        query = query.order_by(Event.start_date.asc())

    pagination = query.paginate(page=page, per_page=10, error_out=False)
    categories = [r[0] for r in db.session.query(Event.category).distinct().all() if r[0]]
    return render_template(
        "organizer/events.html",
        pagination=pagination,
        events=pagination.items,
        categories=categories,
        q=q,
        selected_category=category,
        selected_status=status,
        date_filter=date_filter,
        sort=sort,
    )


def _parse_date(val: str | None) -> date | None:
    if not val:
        return None
    return date.fromisoformat(val.strip())


@organizer_bp.route("/events/new", methods=["GET", "POST"])
@login_required
@organizer_required
def create_event():
    organizers = User.query.join(Role).filter(Role.name == Role.ORGANIZER).all()
    if request.method == "POST":
        title = (request.form.get("title") or "").strip()
        description = (request.form.get("description") or "").strip()
        category = (request.form.get("category") or "Workshop").strip()
        image_url = (request.form.get("image_url") or "").strip() or None
        venue = (request.form.get("venue") or "").strip()
        location = (request.form.get("location") or "").strip()
        capacity = request.form.get("capacity", type=int) or 50
        action_btn = request.form.get("action_btn", "draft")
        requested_status = request.form.get("status", Event.STATUS_DRAFT)
        if action_btn == "publish":
            requested_status = Event.STATUS_REG_OPEN
        elif action_btn == "draft":
            requested_status = Event.STATUS_DRAFT

        try:
            start_date = _parse_date(request.form.get("start_date"))
            end_date = _parse_date(request.form.get("end_date"))
            reg_open = _parse_date(request.form.get("reg_open_date"))
            reg_close = _parse_date(request.form.get("reg_close_date"))
        except ValueError:
            flash("Invalid date format provided.", "error")
            return render_template("organizer/event_form.html", event=None, organizers=organizers), 400

        if not title or not description or not venue or not location or not start_date or not end_date:
            flash("Please fill in all required event fields.", "error")
            return render_template("organizer/event_form.html", event=None, organizers=organizers), 400

        if end_date < start_date:
            flash("End date cannot be earlier than start date.", "error")
            return render_template("organizer/event_form.html", event=None, organizers=organizers), 400

        if reg_open and reg_close and reg_close < reg_open:
            flash("Registration close date cannot be earlier than open date.", "error")
            return render_template("organizer/event_form.html", event=None, organizers=organizers), 400

        if capacity < 1:
            flash("Event capacity must be at least 1.", "error")
            return render_template("organizer/event_form.html", event=None, organizers=organizers), 400

        org_id = request.form.get("organizer_id", type=int) or current_user.id
        event = Event(
            title=title,
            description=description,
            category=category,
            image_url=image_url,
            venue=venue,
            location=location,
            start_date=start_date,
            end_date=end_date,
            reg_open_date=reg_open,
            reg_close_date=reg_close,
            capacity=capacity,
            status=requested_status if requested_status in Event.VALID_STATUSES else Event.STATUS_DRAFT,
            organizer_id=org_id,
        )
        db.session.add(event)
        db.session.flush()
        log_action(
            action="event_created",
            entity_type="event",
            entity_id=event.event_code,
            result=AuditLog.RESULT_SUCCESS,
            user=current_user,
            details={"title": event.title, "status": event.status},
        )
        db.session.commit()
        flash(f"Event '{event.title}' saved ({event.status.replace('_', ' ')}).", "success")
        return redirect(url_for("organizer.event_detail", event_id=event.id))

    return render_template("organizer/event_form.html", event=None, organizers=organizers)


@organizer_bp.route("/events/<int:event_id>")
@login_required
@organizer_required
def event_detail(event_id: int):
    event = db.get_or_404(Event, event_id)
    sessions = event.sessions.order_by(WorkshopSession.session_date.asc(), WorkshopSession.start_time.asc()).all()
    return render_template("organizer/event_detail.html", event=event, sessions=sessions)


@organizer_bp.route("/events/<int:event_id>/edit", methods=["GET", "POST"])
@login_required
@organizer_required
def edit_event(event_id: int):
    event = db.get_or_404(Event, event_id)
    organizers = User.query.join(Role).filter(Role.name == Role.ORGANIZER).all()

    if request.method == "POST":
        title = (request.form.get("title") or "").strip()
        description = (request.form.get("description") or "").strip()
        category = (request.form.get("category") or "Workshop").strip()
        image_url = (request.form.get("image_url") or "").strip() or None
        venue = (request.form.get("venue") or "").strip()
        location = (request.form.get("location") or "").strip()
        capacity = request.form.get("capacity", type=int) or event.capacity
        new_status = request.form.get("status", event.status)

        try:
            start_date = _parse_date(request.form.get("start_date"))
            end_date = _parse_date(request.form.get("end_date"))
            reg_open = _parse_date(request.form.get("reg_open_date"))
            reg_close = _parse_date(request.form.get("reg_close_date"))
        except ValueError:
            flash("Invalid date format.", "error")
            return render_template("organizer/event_form.html", event=event, organizers=organizers), 400

        if not title or not description or not venue or not location or not start_date or not end_date:
            flash("All required fields must be filled.", "error")
            return render_template("organizer/event_form.html", event=event, organizers=organizers), 400

        if end_date < start_date:
            flash("End date cannot be earlier than start date.", "error")
            return render_template("organizer/event_form.html", event=event, organizers=organizers), 400

        if new_status not in Event.VALID_STATUSES or not event.can_transition_to(new_status):
            flash(f"Invalid status transition from {event.status} to {new_status}.", "error")
            return render_template("organizer/event_form.html", event=event, organizers=organizers), 400

        event.title = title
        event.description = description
        event.category = category
        event.image_url = image_url
        event.venue = venue
        event.location = location
        event.start_date = start_date
        event.end_date = end_date
        event.reg_open_date = reg_open
        event.reg_close_date = reg_close
        event.capacity = max(1, capacity)
        event.status = new_status

        log_action(
            action="event_updated",
            entity_type="event",
            entity_id=event.event_code,
            result=AuditLog.RESULT_SUCCESS,
            user=current_user,
            details={"title": event.title, "status": event.status},
        )
        db.session.commit()
        flash(f"Event '{event.title}' updated successfully.", "success")
        return redirect(url_for("organizer.event_detail", event_id=event.id))

    return render_template("organizer/event_form.html", event=event, organizers=organizers)


@organizer_bp.route("/events/<int:event_id>/delete", methods=["POST"])
@login_required
@organizer_required
def delete_event(event_id: int):
    event = db.get_or_404(Event, event_id)
    title = event.title
    code = event.event_code
    db.session.delete(event)
    log_action(
        action="event_deleted",
        entity_type="event",
        entity_id=code,
        result=AuditLog.RESULT_SUCCESS,
        user=current_user,
        details={"title": title},
    )
    db.session.commit()
    flash(f"Event '{title}' deleted.", "info")
    return redirect(url_for("organizer.events"))


# ---------------- SESSIONS ----------------
@organizer_bp.route("/sessions")
@login_required
@organizer_required
def sessions():
    q = request.args.get("q", "").strip()
    event_id = request.args.get("event_id", type=int)
    status = request.args.get("status", "").strip()
    page = request.args.get("page", 1, type=int)

    query = WorkshopSession.query.join(Event)
    if q:
        like = f"%{q}%"
        query = query.filter(
            db.or_(WorkshopSession.title.ilike(like), WorkshopSession.session_code.ilike(like), Event.title.ilike(like))
        )
    if event_id:
        query = query.filter(WorkshopSession.event_id == event_id)
    if status:
        query = query.filter(WorkshopSession.status == status)

    pagination = query.order_by(WorkshopSession.session_date.asc(), WorkshopSession.start_time.asc()).paginate(
        page=page, per_page=10, error_out=False
    )
    all_events = Event.query.order_by(Event.title.asc()).all()
    return render_template(
        "organizer/sessions.html",
        pagination=pagination,
        sessions=pagination.items,
        all_events=all_events,
        q=q,
        selected_event_id=event_id,
        selected_status=status,
    )


@organizer_bp.route("/sessions/new", methods=["GET", "POST"])
@login_required
@organizer_required
def create_session():
    events_list = Event.query.order_by(Event.start_date.asc()).all()
    volunteers = User.query.join(Role).filter(Role.name == Role.VOLUNTEER).all()
    preselect_event = request.args.get("event_id", type=int)

    if request.method == "POST":
        event_id = request.form.get("event_id", type=int)
        title = (request.form.get("title") or "").strip()
        description = (request.form.get("description") or "").strip()
        venue = (request.form.get("venue") or "").strip()
        max_capacity = request.form.get("max_capacity", type=int) or 30
        reg_open = request.form.get("registration_open") == "on"
        status = request.form.get("status", WorkshopSession.STATUS_SCHEDULED)
        volunteer_id = request.form.get("assigned_volunteer_id", type=int) or None

        event = db.session.get(Event, event_id) if event_id else None
        if not event:
            flash("Please select a valid parent event.", "error")
            return render_template("organizer/session_form.html", session_obj=None, events=events_list, volunteers=volunteers, preselect_event=preselect_event), 400

        try:
            s_date = date.fromisoformat(request.form.get("session_date", ""))
            st = datetime.strptime(request.form.get("start_time", ""), "%H:%M").time()
            et = datetime.strptime(request.form.get("end_time", ""), "%H:%M").time()
        except ValueError:
            flash("Please provide a valid date, start time, and end time.", "error")
            return render_template("organizer/session_form.html", session_obj=None, events=events_list, volunteers=volunteers, preselect_event=event_id), 400

        if et <= st:
            flash("End time must be after start time.", "error")
            return render_template("organizer/session_form.html", session_obj=None, events=events_list, volunteers=volunteers, preselect_event=event_id), 400

        if max_capacity < 1:
            flash("Session capacity must be at least 1.", "error")
            return render_template("organizer/session_form.html", session_obj=None, events=events_list, volunteers=volunteers, preselect_event=event_id), 400

        ses = WorkshopSession(
            event_id=event.id,
            title=title,
            description=description,
            session_date=s_date,
            start_time=st,
            end_time=et,
            venue=venue or event.venue,
            max_capacity=max_capacity,
            registration_open=reg_open,
            status=status if status in WorkshopSession.VALID_STATUSES else WorkshopSession.STATUS_SCHEDULED,
            assigned_volunteer_id=volunteer_id,
        )
        db.session.add(ses)
        db.session.flush()
        log_action(
            action="session_created",
            entity_type="session",
            entity_id=ses.session_code,
            result=AuditLog.RESULT_SUCCESS,
            user=current_user,
            details={"event_id": event.id, "title": ses.title, "max_capacity": ses.max_capacity},
        )
        db.session.commit()
        flash(f"Session '{ses.title}' created.", "success")
        return redirect(url_for("organizer.session_detail", session_id=ses.id))

    return render_template(
        "organizer/session_form.html",
        session_obj=None,
        events=events_list,
        volunteers=volunteers,
        preselect_event=preselect_event,
    )


@organizer_bp.route("/sessions/<int:session_id>")
@login_required
@organizer_required
def session_detail(session_id: int):
    ses = db.get_or_404(WorkshopSession, session_id)
    registrations = ses.registrations.order_by(Registration.registered_at.desc()).all()
    activity = (
        AuditLog.query.filter(
            db.or_(AuditLog.entity_id == ses.session_code, AuditLog.details.ilike(f'%"session_id": {ses.id}%'))
        )
        .order_by(AuditLog.created_at.desc())
        .limit(15)
        .all()
    )
    return render_template("organizer/session_detail.html", session_obj=ses, registrations=registrations, activity=activity)


@organizer_bp.route("/sessions/<int:session_id>/edit", methods=["GET", "POST"])
@login_required
@organizer_required
def edit_session(session_id: int):
    ses = db.get_or_404(WorkshopSession, session_id)
    events_list = Event.query.order_by(Event.start_date.asc()).all()
    volunteers = User.query.join(Role).filter(Role.name == Role.VOLUNTEER).all()

    if request.method == "POST":
        title = (request.form.get("title") or "").strip()
        description = (request.form.get("description") or "").strip()
        venue = (request.form.get("venue") or "").strip()
        max_capacity = request.form.get("max_capacity", type=int) or ses.max_capacity
        reg_open = request.form.get("registration_open") == "on"
        status = request.form.get("status", ses.status)
        volunteer_id = request.form.get("assigned_volunteer_id", type=int) or None

        try:
            s_date = date.fromisoformat(request.form.get("session_date", ""))
            st = datetime.strptime(request.form.get("start_time", ""), "%H:%M").time()
            et = datetime.strptime(request.form.get("end_time", ""), "%H:%M").time()
        except ValueError:
            flash("Invalid date or time format.", "error")
            return render_template("organizer/session_form.html", session_obj=ses, events=events_list, volunteers=volunteers, preselect_event=ses.event_id), 400

        if et <= st:
            flash("End time must be after start time.", "error")
            return render_template("organizer/session_form.html", session_obj=ses, events=events_list, volunteers=volunteers, preselect_event=ses.event_id), 400

        if max_capacity < ses.registered_count:
            flash(f"Capacity cannot be lower than current confirmed registrations ({ses.registered_count}).", "error")
            return render_template("organizer/session_form.html", session_obj=ses, events=events_list, volunteers=volunteers, preselect_event=ses.event_id), 400

        ses.title = title
        ses.description = description
        ses.venue = venue
        ses.session_date = s_date
        ses.start_time = st
        ses.end_time = et
        ses.max_capacity = max_capacity
        ses.registration_open = reg_open
        ses.status = status if status in WorkshopSession.VALID_STATUSES else ses.status
        ses.assigned_volunteer_id = volunteer_id

        log_action(
            action="session_updated",
            entity_type="session",
            entity_id=ses.session_code,
            result=AuditLog.RESULT_SUCCESS,
            user=current_user,
            details={"session_id": ses.id, "status": ses.status, "max_capacity": ses.max_capacity},
        )
        db.session.commit()
        flash(f"Session '{ses.title}' updated.", "success")
        return redirect(url_for("organizer.session_detail", session_id=ses.id))

    return render_template(
        "organizer/session_form.html",
        session_obj=ses,
        events=events_list,
        volunteers=volunteers,
        preselect_event=ses.event_id,
    )


# ---------------- PARTICIPANTS & REGISTRATIONS ----------------
@organizer_bp.route("/participants")
@login_required
@organizer_required
def participants():
    q = request.args.get("q", "").strip()
    page = request.args.get("page", 1, type=int)

    query = User.query.join(Role).filter(Role.name == Role.PARTICIPANT)
    if q:
        like = f"%{q}%"
        query = query.filter(db.or_(User.full_name.ilike(like), User.email.ilike(like), User.public_id.ilike(like)))

    pagination = query.order_by(User.created_at.desc()).paginate(page=page, per_page=10, error_out=False)
    return render_template("organizer/participants.html", pagination=pagination, participants=pagination.items, q=q)


@organizer_bp.route("/participants/<int:user_id>")
@login_required
@organizer_required
def participant_detail(user_id: int):
    participant = db.get_or_404(User, user_id)
    registrations = participant.registrations.order_by(Registration.registered_at.desc()).all()
    attendance_records = AttendanceRecord.query.filter_by(participant_id=participant.id).order_by(
        AttendanceRecord.checked_in_at.desc()
    ).all()
    return render_template(
        "organizer/participant_detail.html",
        participant=participant,
        registrations=registrations,
        attendance_records=attendance_records,
    )


@organizer_bp.route("/attendance/<int:attendance_id>/correct", methods=["POST"])
@login_required
@organizer_required
def correct_attendance(attendance_id: int):
    record = db.get_or_404(AttendanceRecord, attendance_id)
    reason = (request.form.get("reason") or "").strip()
    if len(reason) < 5:
        flash("Please provide a valid correction reason (at least 5 characters) for the audit log.", "error")
        return redirect(url_for("organizer.participant_detail", user_id=record.participant_id))

    record.status = AttendanceRecord.STATUS_CORRECTED
    record.correction_reason = reason
    record.corrected_by_id = current_user.id
    log_action(
        action="authorized_attendance_correction",
        entity_type="attendance",
        entity_id=record.attendance_code,
        result=AuditLog.RESULT_SUCCESS,
        user=current_user,
        details={"participant_id": record.participant_id, "session_id": record.session_id, "reason": reason},
    )
    db.session.commit()
    flash("Attendance record annotated with authorized correction and logged.", "success")
    return redirect(url_for("organizer.participant_detail", user_id=record.participant_id))


@organizer_bp.route("/registrations")
@login_required
@organizer_required
def registrations():
    status = request.args.get("status", "").strip()
    q = request.args.get("q", "").strip()
    page = request.args.get("page", 1, type=int)

    query = Registration.query.join(User, Registration.participant_id == User.id).join(Event)
    if status:
        query = query.filter(Registration.status == status)
    if q:
        like = f"%{q}%"
        query = query.filter(
            db.or_(Registration.registration_code.ilike(like), User.full_name.ilike(like), Event.title.ilike(like))
        )

    pagination = query.order_by(Registration.registered_at.desc()).paginate(page=page, per_page=12, error_out=False)
    return render_template(
        "organizer/registrations.html",
        pagination=pagination,
        registrations=pagination.items,
        selected_status=status,
        q=q,
    )


# ---------------- LIVE ATTENDANCE & REPORTS ----------------
@organizer_bp.route("/attendance/live")
@login_required
@organizer_required
def live_attendance():
    event_id = request.args.get("event_id", type=int)
    snapshot = get_live_attendance_snapshot(event_id=event_id)
    events_list = Event.query.order_by(Event.start_date.asc()).all()
    return render_template(
        "organizer/live_attendance.html",
        snapshot=snapshot,
        events=events_list,
        selected_event_id=event_id,
    )


@organizer_bp.route("/reports")
@login_required
@organizer_required
def reports():
    event_id = request.args.get("event_id", type=int)
    session_id = request.args.get("session_id", type=int)

    events_list = Event.query.order_by(Event.title.asc()).all()
    sessions_list = WorkshopSession.query.order_by(WorkshopSession.session_date.asc()).all()

    att_query = AttendanceRecord.query.join(WorkshopSession)
    if event_id:
        att_query = att_query.filter(WorkshopSession.event_id == event_id)
    if session_id:
        att_query = att_query.filter(AttendanceRecord.session_id == session_id)

    records = att_query.order_by(AttendanceRecord.checked_in_at.desc()).limit(50).all()

    accepted_attempts = AuditLog.query.filter_by(action="checkin_accepted").count()
    rejected_attempts = AuditLog.query.filter(
        AuditLog.action.in_([
            "duplicate_checkin_rejected",
            "invalid_token_rejected",
            "wrong_session_token_rejected",
            "expired_token_rejected",
        ])
    ).count()
    total_attempts = accepted_attempts + rejected_attempts
    success_rate = round((accepted_attempts / total_attempts) * 100, 1) if total_attempts > 0 else 0.0

    return render_template(
        "organizer/reports.html",
        events=events_list,
        sessions=sessions_list,
        records=records,
        selected_event_id=event_id,
        selected_session_id=session_id,
        accepted_attempts=accepted_attempts,
        rejected_attempts=rejected_attempts,
        success_rate=success_rate,
    )


@organizer_bp.route("/reports/export")
@login_required
@organizer_required
def export_reports():
    event_id = request.args.get("event_id", type=int)
    session_id = request.args.get("session_id", type=int)
    csv_data = export_attendance_csv(event_id=event_id, session_id=session_id)
    log_action(
        action="attendance_report_exported",
        entity_type="report",
        entity_id=f"evt:{event_id or 'all'}",
        result=AuditLog.RESULT_SUCCESS,
        user=current_user,
        commit=True,
    )
    return Response(
        csv_data,
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=eventsync_attendance_report.csv"},
    )


# ---------------- AUDIT LOGS ----------------
@organizer_bp.route("/audit-logs")
@login_required
@organizer_required
def audit_logs():
    action = request.args.get("action", "").strip()
    result = request.args.get("result", "").strip()
    page = request.args.get("page", 1, type=int)

    query = AuditLog.query
    if action:
        query = query.filter(AuditLog.action.ilike(f"%{action}%"))
    if result:
        query = query.filter(AuditLog.result == result)

    pagination = query.order_by(AuditLog.created_at.desc()).paginate(page=page, per_page=15, error_out=False)
    return render_template(
        "organizer/audit_logs.html",
        pagination=pagination,
        logs=pagination.items,
        action_filter=action,
        result_filter=result,
    )


# ---------------- NOTIFICATIONS & SETTINGS ----------------
@organizer_bp.route("/notifications")
@login_required
@organizer_required
def notifications():
    items = Notification.query.filter_by(user_id=current_user.id).order_by(Notification.created_at.desc()).all()
    return render_template("organizer/notifications.html", notifications=items)


@organizer_bp.route("/settings", methods=["GET", "POST"])
@login_required
@organizer_required
def settings():
    if request.method == "POST":
        form_type = request.form.get("form_type", "workspace")
        if form_type == "profile":
            full_name = (request.form.get("full_name") or "").strip()
            phone = (request.form.get("phone") or "").strip() or None
            if len(full_name) < 2:
                flash("Name must be at least 2 characters.", "error")
            else:
                current_user.full_name = full_name
                current_user.phone = phone
                db.session.commit()
                flash("Profile updated.", "success")
        elif form_type == "password":
            cur_pw = request.form.get("current_password") or ""
            new_pw = request.form.get("new_password") or ""
            if not current_user.check_password(cur_pw):
                flash("Current password is incorrect.", "error")
            elif len(new_pw) < 8:
                flash("New password must be at least 8 characters.", "error")
            else:
                current_user.set_password(new_pw)
                log_action(
                    action="password_changed",
                    entity_type="user",
                    entity_id=current_user.public_id,
                    result=AuditLog.RESULT_SUCCESS,
                    user=current_user,
                )
                db.session.commit()
                flash("Password changed successfully.", "success")
        elif form_type == "workspace":
            keys = ["app_name", "timezone", "default_session_capacity", "allow_public_registration", "enforce_checkin_window"]
            for k in keys:
                val = request.form.get(k)
                if k in {"allow_public_registration", "enforce_checkin_window"}:
                    val = "true" if request.form.get(k) == "on" else "false"
                if val is not None:
                    row = SystemSetting.query.filter_by(key=k).first()
                    if row:
                        row.value = val.strip()
                        row.updated_by_id = current_user.id
                    else:
                        db.session.add(SystemSetting(key=k, value=val.strip(), updated_by_id=current_user.id))
            log_action(
                action="workspace_settings_updated",
                entity_type="system_setting",
                entity_id="workspace",
                result=AuditLog.RESULT_SUCCESS,
                user=current_user,
            )
            db.session.commit()
            flash("Workspace settings updated.", "success")
        return redirect(url_for("organizer.settings"))

    all_settings = {s.key: s.value for s in SystemSetting.query.all()}
    users_list = User.query.join(Role).order_by(User.created_at.desc()).limit(30).all()
    roles_list = Role.query.order_by(Role.name.asc()).all()
    return render_template(
        "organizer/settings.html",
        settings=all_settings,
        users_list=users_list,
        roles_list=roles_list,
    )


@organizer_bp.route("/users/<int:user_id>/role", methods=["POST"])
@login_required
@organizer_required
def assign_user_role(user_id: int):
    target_user = db.get_or_404(User, user_id)
    role_name = (request.form.get("role_name") or "").strip()
    role = Role.query.filter_by(name=role_name).first()
    if not role:
        flash("Invalid role selected.", "error")
        return redirect(url_for("organizer.settings"))

    if target_user.id == current_user.id and role.name != Role.ORGANIZER:
        flash("You cannot demote your own active organizer account.", "error")
        return redirect(url_for("organizer.settings"))

    old_role = target_user.role_name
    target_user.role_id = role.id
    log_action(
        action="user_role_assigned",
        entity_type="user",
        entity_id=target_user.public_id,
        result=AuditLog.RESULT_SUCCESS,
        user=current_user,
        details={"old_role": old_role, "new_role": role.name},
    )
    db.session.commit()
    flash(f"Updated {target_user.full_name}'s role to {role.name.title()}.", "success")
    return redirect(url_for("organizer.settings"))
