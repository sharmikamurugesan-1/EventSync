import io
import qrcode
import qrcode.image.svg
from flask import Blueprint, Response, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from app.auth.decorators import participant_required
from app.extensions import db
from app.models.attendance import AttendanceRecord
from app.models.audit import AuditLog
from app.models.event import Event
from app.models.notification import Notification
from app.models.registration import Registration
from app.models.session import WorkshopSession
from app.models.token import CheckInToken
from app.services.audit_service import log_action
from app.services.registration_service import (
    RegistrationError,
    cancel_registration,
    register_participant_for_session,
)

participant_bp = Blueprint("participant", __name__, url_prefix="/participant")


@participant_bp.route("/dashboard")
@login_required
@participant_required
def dashboard():
    regs = (
        Registration.query.filter_by(participant_id=current_user.id)
        .order_by(Registration.registered_at.desc())
        .all()
    )
    confirmed_regs = [r for r in regs if r.status == Registration.STATUS_CONFIRMED]
    upcoming_regs = [
        r for r in confirmed_regs
        if r.session and r.session.status not in {WorkshopSession.STATUS_COMPLETED, WorkshopSession.STATUS_CANCELLED}
    ]
    completed_regs = [
        r for r in confirmed_regs
        if r.session and r.session.status == WorkshopSession.STATUS_COMPLETED
    ]
    attendance_count = AttendanceRecord.query.filter_by(participant_id=current_user.id).count()
    notifications = (
        Notification.query.filter_by(user_id=current_user.id)
        .order_by(Notification.created_at.desc())
        .limit(5)
        .all()
    )

    stats = {
        "total_registrations": len(confirmed_regs),
        "upcoming_sessions": len(upcoming_regs),
        "completed_sessions": len(completed_regs),
        "attendance_count": attendance_count,
    }
    return render_template(
        "participant/dashboard.html",
        stats=stats,
        upcoming_regs=upcoming_regs[:6],
        all_regs=regs[:6],
        notifications=notifications,
    )


@participant_bp.route("/events")
@login_required
@participant_required
def events():
    q = request.args.get("q", "").strip()
    query = Event.query.filter(
        Event.status.in_([Event.STATUS_PUBLISHED, Event.STATUS_REG_OPEN, Event.STATUS_REG_CLOSED])
    )
    if q:
        like = f"%{q}%"
        query = query.filter(db.or_(Event.title.ilike(like), Event.location.ilike(like)))
    events_list = query.order_by(Event.start_date.asc()).all()
    return render_template("participant/events.html", events=events_list, q=q)


@participant_bp.route("/register/<int:session_id>", methods=["GET", "POST"])
@login_required
@participant_required
def register_session(session_id: int):
    session_obj = db.get_or_404(WorkshopSession, session_id)
    if request.method == "POST":
        confirmed_terms = request.form.get("confirmed_terms") == "on"
        try:
            reg = register_participant_for_session(
                participant=current_user,
                session_id=session_obj.id,
                confirmed_terms=confirmed_terms,
            )
            flash(
                f"Registration confirmed ({reg.registration_code}). Your check-in token is ready!",
                "success",
            )
            return redirect(url_for("participant.tokens"))
        except RegistrationError as exc:
            flash(exc.message, "error")
            return redirect(url_for("participant.register_session", session_id=session_obj.id))

    existing = Registration.query.filter_by(
        participant_id=current_user.id,
        session_id=session_obj.id,
        status=Registration.STATUS_CONFIRMED,
    ).first()
    return render_template(
        "participant/register_form.html",
        session_obj=session_obj,
        existing=existing,
    )


@participant_bp.route("/registrations")
@login_required
@participant_required
def registrations():
    regs = (
        Registration.query.filter_by(participant_id=current_user.id)
        .order_by(Registration.registered_at.desc())
        .all()
    )
    return render_template("participant/registrations.html", registrations=regs)


@participant_bp.route("/registrations/<int:reg_id>/cancel", methods=["POST"])
@login_required
@participant_required
def cancel(reg_id: int):
    reg = db.get_or_404(Registration, reg_id)
    try:
        cancel_registration(reg, current_user)
        flash("Registration cancelled successfully.", "info")
    except RegistrationError as exc:
        flash(exc.message, "error")
    return redirect(url_for("participant.registrations"))


@participant_bp.route("/sessions")
@login_required
@participant_required
def sessions():
    regs = (
        Registration.query.filter_by(
            participant_id=current_user.id, status=Registration.STATUS_CONFIRMED
        )
        .order_by(Registration.registered_at.desc())
        .all()
    )
    return render_template("participant/sessions.html", registrations=regs)


@participant_bp.route("/tokens")
@login_required
@participant_required
def tokens():
    tokens_list = (
        CheckInToken.query.filter_by(participant_id=current_user.id)
        .order_by(CheckInToken.issued_at.desc())
        .all()
    )
    return render_template("participant/tokens.html", tokens=tokens_list)


@participant_bp.route("/tokens/<string:token_value>/qr.svg")
@login_required
def token_qr_svg(token_value: str):
    tok = CheckInToken.query.filter_by(token_value=token_value).first()
    if not tok:
        abort(404)
    if tok.participant_id != current_user.id and not current_user.is_organizer():
        abort(403)

    img = qrcode.make(tok.token_value, image_factory=qrcode.image.svg.SvgPathImage, box_size=10, border=2)
    buf = io.BytesIO()
    img.save(buf)
    return Response(buf.getvalue(), mimetype="image/svg+xml")


@participant_bp.route("/attendance")
@login_required
@participant_required
def attendance():
    records = (
        AttendanceRecord.query.filter_by(participant_id=current_user.id)
        .order_by(AttendanceRecord.checked_in_at.desc())
        .all()
    )
    return render_template("participant/attendance.html", records=records)


@participant_bp.route("/notifications")
@login_required
@participant_required
def notifications():
    items = (
        Notification.query.filter_by(user_id=current_user.id)
        .order_by(Notification.created_at.desc())
        .all()
    )
    return render_template("participant/notifications.html", notifications=items)


@participant_bp.route("/profile", methods=["GET", "POST"])
@login_required
@participant_required
def profile():
    if request.method == "POST":
        form_type = request.form.get("form_type", "profile")
        if form_type == "profile":
            full_name = (request.form.get("full_name") or "").strip()
            phone = (request.form.get("phone") or "").strip() or None
            if len(full_name) < 2:
                flash("Full name must be at least 2 characters.", "error")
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
                flash("Password updated successfully.", "success")
        return redirect(url_for("participant.profile"))
    return render_template("participant/profile.html")
