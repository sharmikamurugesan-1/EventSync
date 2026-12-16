import os
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from flask import Flask, jsonify, render_template, request
from flask_login import current_user
from app.config import CONFIG_MAP
from app.extensions import csrf, db, login_manager, migrate


def create_app(config_name: str | None = None) -> Flask:
    app = Flask(__name__, instance_relative_config=True)
    env_name = config_name or os.environ.get("FLASK_ENV", "development")
    app.config.from_object(CONFIG_MAP.get(env_name, CONFIG_MAP["development"]))

    os.makedirs(app.instance_path, exist_ok=True)

    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    csrf.init_app(app)

    from app.models.user import User
    from app.models.notification import Notification

    @login_manager.user_loader
    def load_user(user_id: str):
        return db.session.get(User, int(user_id))

    @login_manager.unauthorized_handler
    def handle_unauthorized():
        if request.path.startswith("/api/") or request.accept_mimetypes.best == "application/json":
            return jsonify({"error": "Authentication required."}), 401
        from flask import redirect, url_for, flash
        flash("Please sign in to access that page.", "warning")
        return redirect(url_for("auth.login", next=request.full_path))

    @app.context_processor
    def inject_globals():
        unread_count = 0
        if current_user.is_authenticated:
            unread_count = Notification.query.filter_by(user_id=current_user.id, is_read=False).count()
        return {
            "app_name": "EventSync",
            "unread_notifications_count": unread_count,
            "current_year": datetime.now(timezone.utc).year,
            "now_display": datetime.now(timezone.utc),
        }

    @app.template_filter("local_dt")
    def local_dt_filter(dt: datetime | None, fmt: str = "%b %d, %Y %I:%M %p") -> str:
        if dt is None:
            return "—"
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        tz_name = app.config.get("APP_TIMEZONE", "Asia/Kolkata")
        try:
            return dt.astimezone(ZoneInfo(tz_name)).strftime(fmt)
        except Exception:
            return dt.strftime(fmt)

    @app.after_request
    def apply_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response

    # Register blueprints
    from app.routes.public import public_bp
    from app.auth.routes import auth_bp
    from app.routes.organizer import organizer_bp
    from app.routes.participant import participant_bp
    from app.routes.volunteer import volunteer_bp
    from app.routes.api import api_bp

    app.register_blueprint(public_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(organizer_bp)
    app.register_blueprint(participant_bp)
    app.register_blueprint(volunteer_bp)
    app.register_blueprint(api_bp)

    # Error handlers
    @app.errorhandler(403)
    def forbidden(e):
        if request.path.startswith("/api/"):
            return jsonify({"error": "Forbidden: insufficient permissions."}), 403
        return render_template("errors/error.html", code=403, title="Access Denied", message="You do not have permission to access this resource."), 403

    @app.errorhandler(404)
    def not_found(e):
        if request.path.startswith("/api/"):
            return jsonify({"error": "Resource not found."}), 404
        return render_template("errors/error.html", code=404, title="Page Not Found", message="The requested page or resource could not be found."), 404

    @app.errorhandler(500)
    def server_error(e):
        if request.path.startswith("/api/"):
            return jsonify({"error": "An unexpected internal error occurred."}), 500
        return render_template("errors/error.html", code=500, title="Internal Server Error", message="Something went wrong on our side. Please try again."), 500

    # CLI commands
    @app.cli.command("init-db")
    def init_db_command():
        from app.services.seed_service import ensure_roles_and_settings
        db.create_all()
        ensure_roles_and_settings()
        print("Database tables and baseline roles/settings initialized.")

    @app.cli.command("seed-demo")
    def seed_demo_command():
        from app.services.seed_service import seed_demo_data
        db.create_all()
        result = seed_demo_data()
        print(result)

    return app
