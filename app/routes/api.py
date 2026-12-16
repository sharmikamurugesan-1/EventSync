import json
import time
from flask import Blueprint, Response, jsonify, request, stream_with_context
from flask_login import current_user, login_required
from sqlalchemy import text
from app.auth.decorators import organizer_required, participant_required, volunteer_required
from app.extensions import db
from app.models.event import Event
from app.models.notification import Notification
from app.models.session import WorkshopSession
from app.models.user import utcnow
from app.services.attendance_service import (
    get_attendance_chart_data,
    get_live_attendance_snapshot,
)
from app.services.checkin_service import verify_and_checkin
from app.services.registration_service import RegistrationError, register_participant_for_session

api_bp = Blueprint("api", __name__, url_prefix="/api")


@api_bp.route("/health")
def health():
    try:
        db.session.execute(text("SELECT 1"))
        return jsonify({"status": "ok", "database": "connected"}), 200
    except Exception:
        return jsonify({"status": "error", "database": "disconnected"}), 500


@api_bp.route("/me")
@login_required
def me():
    return jsonify({"user": current_user.to_safe_dict()}), 200


@api_bp.route("/events")
def list_events():
    events = Event.query.filter(
        Event.status.in_([Event.STATUS_PUBLISHED, Event.STATUS_REG_OPEN, Event.STATUS_REG_CLOSED])
    ).order_by(Event.start_date.asc()).all()
    return jsonify({"events": [e.to_dict() for e in events]}), 200


@api_bp.route("/sessions")
def list_sessions():
    event_id = request.args.get("event_id", type=int)
    query = WorkshopSession.query
    if event_id:
        query = query.filter_by(event_id=event_id)
    sessions = query.order_by(WorkshopSession.session_date.asc(), WorkshopSession.start_time.asc()).all()
    return jsonify({"sessions": [s.to_dict() for s in sessions]}), 200


@api_bp.route("/registrations", methods=["POST"])
@login_required
@participant_required
def api_register():
    data = request.get_json(silent=True) or {}
    session_id = data.get("session_id")
    confirmed_terms = bool(data.get("confirmed_terms", True))
    if not session_id:
        return jsonify({"error": "session_id is required."}), 400
    try:
        reg = register_participant_for_session(
            participant=current_user,
            session_id=int(session_id),
            confirmed_terms=confirmed_terms,
        )
        return jsonify({
            "message": "Registration confirmed.",
            "registration": reg.to_dict(),
            "token": reg.token.token_value if reg.token else None,
        }), 201
    except RegistrationError as exc:
        return jsonify({"error": exc.message}), exc.status_code


@api_bp.route("/checkin/verify", methods=["POST"])
@login_required
@volunteer_required
def api_checkin_verify():
    data = request.get_json(silent=True) or {}
    token = data.get("token", "")
    session_id = data.get("session_id")
    if not session_id:
        return jsonify({"success": False, "code": "MISSING_SESSION", "message": "Please select a session."}), 400
    try:
        session_id_int = int(session_id)
    except (TypeError, ValueError):
        return jsonify({"success": False, "code": "INVALID_SESSION", "message": "Invalid session ID."}), 400

    result = verify_and_checkin(
        raw_token=token,
        selected_session_id=session_id_int,
        volunteer=current_user,
    )
    return jsonify(result.to_dict()), result.status_code


@api_bp.route("/attendance/live")
@login_required
@organizer_required
def api_live_attendance():
    event_id = request.args.get("event_id", type=int)
    return jsonify(get_live_attendance_snapshot(event_id=event_id)), 200


@api_bp.route("/attendance/stream")
@login_required
@organizer_required
def api_attendance_stream():
    event_id = request.args.get("event_id", type=int)

    @stream_with_context
    def event_stream():
        # Emit initial snapshot then periodic updates every 3s for up to 5 minutes per connection
        for _ in range(100):
            db.session.expire_all()
            snapshot = get_live_attendance_snapshot(event_id=event_id)
            yield f"data: {json.dumps(snapshot)}\n\n"
            time.sleep(3)

    return Response(
        event_stream(),
        mimetype="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@api_bp.route("/organizer/analytics")
@login_required
@organizer_required
def api_organizer_analytics():
    days = request.args.get("days", 14, type=int)
    days = max(7, min(days, 90))
    return jsonify(get_attendance_chart_data(days=days)), 200


@api_bp.route("/notifications/<int:notif_id>/read", methods=["POST"])
@login_required
def mark_notification_read(notif_id: int):
    notif = db.get_or_404(Notification, notif_id)
    if notif.user_id != current_user.id:
        return jsonify({"error": "Forbidden"}), 403
    notif.is_read = True
    notif.read_at = utcnow()
    db.session.commit()
    return jsonify({"success": True}), 200


@api_bp.route("/notifications/read-all", methods=["POST"])
@login_required
def mark_all_notifications_read():
    Notification.query.filter_by(user_id=current_user.id, is_read=False).update(
        {"is_read": True, "read_at": utcnow()}
    )
    db.session.commit()
    return jsonify({"success": True}), 200
