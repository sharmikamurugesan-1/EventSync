from flask import Blueprint, jsonify, render_template, request
from sqlalchemy import text
from app.extensions import db
from app.models.event import Event
from app.models.session import WorkshopSession

public_bp = Blueprint("public", __name__)


@public_bp.route("/")
def index():
    upcoming_events = (
        Event.query.filter(
            Event.status.in_([Event.STATUS_PUBLISHED, Event.STATUS_REG_OPEN, Event.STATUS_REG_CLOSED])
        )
        .order_by(Event.start_date.asc())
        .limit(6)
        .all()
    )
    return render_template("public/index.html", upcoming_events=upcoming_events)


@public_bp.route("/events")
def events_list():
    search = request.args.get("q", "").strip()
    category = request.args.get("category", "").strip()
    status = request.args.get("status", "").strip()

    query = Event.query.filter(
        Event.status.in_([
            Event.STATUS_PUBLISHED,
            Event.STATUS_REG_OPEN,
            Event.STATUS_REG_CLOSED,
            Event.STATUS_COMPLETED,
        ])
    )
    if search:
        like = f"%{search}%"
        query = query.filter(
            db.or_(Event.title.ilike(like), Event.description.ilike(like), Event.location.ilike(like))
        )
    if category:
        query = query.filter(Event.category == category)
    if status:
        query = query.filter(Event.status == status)

    events = query.order_by(Event.start_date.asc()).all()
    categories = [
        r[0]
        for r in db.session.query(Event.category).distinct().order_by(Event.category.asc()).all()
        if r[0]
    ]
    return render_template(
        "public/events.html",
        events=events,
        categories=categories,
        search=search,
        selected_category=category,
        selected_status=status,
    )


@public_bp.route("/events/<int:event_id>")
def event_detail(event_id: int):
    event = db.get_or_404(Event, event_id)
    if not event.is_publicly_visible:
        return render_template(
            "errors/error.html",
            code=404,
            title="Event Unavailable",
            message="This event is not currently published.",
        ), 404
    sessions = event.sessions.order_by(WorkshopSession.session_date.asc(), WorkshopSession.start_time.asc()).all()
    return render_template("public/event_detail.html", event=event, sessions=sessions)


@public_bp.route("/privacy")
def privacy():
    return render_template("public/legal.html", doc_type="privacy")


@public_bp.route("/terms")
def terms():
    return render_template("public/legal.html", doc_type="terms")


@public_bp.route("/health")
def health():
    try:
        db.session.execute(text("SELECT 1"))
        return jsonify({"status": "healthy", "database": "connected"}), 200
    except Exception:
        return jsonify({"status": "unhealthy", "database": "error"}), 500
