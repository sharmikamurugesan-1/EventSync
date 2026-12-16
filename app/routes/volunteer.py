from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from app.auth.decorators import volunteer_required
from app.extensions import db
from app.models.attendance import AttendanceRecord
from app.models.audit import AuditLog
from app.models.notification import Notification
from app.models.session import WorkshopSession
from app.services.audit_service import log_action

volunteer_bp = Blueprint("volunteer", __name__, url_prefix="/volunteer")


def _authorized_sessions_for(user):
    if user.is_organizer():
        return WorkshopSession.query.order_by(WorkshopSession.session_date.asc(), WorkshopSession.start_time.asc()).all()
    return (
        WorkshopSession.query.filter_by(assigned_volunteer_id=user.id)
        .order_by(WorkshopSession.session_date.asc(), WorkshopSession.start_time.asc())
        .all()
    )


@volunteer_bp.route("/checkin")
@login_required
@volunteer_required
def checkin():
    sessions_list = _authorized_sessions_for(current_user)
    selected_id = request.args.get("session_id", type=int)
    if not selected_id and sessions_list:
        selected_id = sessions_list[0].id

    selected_session = db.session.get(WorkshopSession, selected_id) if selected_id else None
    if selected_session and current_user.is_volunteer() and selected_session.assigned_volunteer_id != current_user.id:
        selected_session = sessions_list[0] if sessions_list else None

    recent_attempts = (
        AuditLog.query.filter(
            AuditLog.user_id == current_user.id,
            AuditLog.action.in_([
                "checkin_accepted",
                "duplicate_checkin_rejected",
                "invalid_token_rejected",
                "wrong_session_token_rejected",
                "expired_token_rejected",
            ]),
        )
        .order_by(AuditLog.created_at.desc())
        .limit(15)
        .all()
    )
    return render_template(
        "volunteer/checkin.html",
        sessions=sessions_list,
        selected_session=selected_session,
        recent_attempts=recent_attempts,
    )


@volunteer_bp.route("/history")
@login_required
@volunteer_required
def history():
    result_filter = request.args.get("result", "").strip()
    query = AuditLog.query.filter(
        AuditLog.user_id == current_user.id,
        AuditLog.action.in_([
            "checkin_accepted",
            "duplicate_checkin_rejected",
            "invalid_token_rejected",
            "wrong_session_token_rejected",
            "expired_token_rejected",
        ]),
    )
    if result_filter in {AuditLog.RESULT_SUCCESS, AuditLog.RESULT_REJECTED}:
        query = query.filter(AuditLog.result == result_filter)

    attempts = query.order_by(AuditLog.created_at.desc()).limit(50).all()
    checked_in_records = (
        AttendanceRecord.query.filter_by(volunteer_id=current_user.id)
        .order_by(AttendanceRecord.checked_in_at.desc())
        .limit(30)
        .all()
    )
    return render_template(
        "volunteer/history.html",
        attempts=attempts,
        records=checked_in_records,
        result_filter=result_filter,
    )


@volunteer_bp.route("/notifications")
@login_required
@volunteer_required
def notifications():
    items = (
        Notification.query.filter_by(user_id=current_user.id)
        .order_by(Notification.created_at.desc())
        .all()
    )
    return render_template("volunteer/notifications.html", notifications=items)


@volunteer_bp.route("/profile", methods=["GET", "POST"])
@login_required
@volunteer_required
def profile():
    if request.method == "POST":
        form_type = request.form.get("form_type", "profile")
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
                flash("Password changed.", "success")
        return redirect(url_for("volunteer.profile"))

    assigned = _authorized_sessions_for(current_user)
    return render_template("volunteer/profile.html", assigned_sessions=assigned)
