from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user
from app.extensions import db
from app.models.audit import AuditLog
from app.models.user import Role, User, utcnow
from app.services.audit_service import log_action

auth_bp = Blueprint("auth", __name__, url_prefix="/auth")


def _dashboard_for_user(user: User) -> str:
    if user.is_organizer():
        return url_for("organizer.dashboard")
    if user.is_volunteer():
        return url_for("volunteer.checkin")
    return url_for("participant.dashboard")


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(_dashboard_for_user(current_user))

    if request.method == "POST":
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""
        remember = request.form.get("remember") == "on"

        if not email or not password:
            flash("Please enter both your email address and password.", "error")
            return render_template("auth/login.html", email=email), 400

        user = User.query.filter_by(email=email).first()
        if not user:
            log_action(
                action="login_failed_unknown_account",
                entity_type="auth",
                entity_id=email[:64],
                result=AuditLog.RESULT_REJECTED,
                actor_role="anonymous",
                commit=True,
            )
            flash("No account was found with that email address.", "error")
            return render_template("auth/login.html", email=email), 401

        if not user.is_active:
            flash("This account has been deactivated. Contact an organizer.", "error")
            return render_template("auth/login.html", email=email), 403

        if not user.check_password(password):
            log_action(
                action="login_failed_bad_password",
                entity_type="user",
                entity_id=user.public_id,
                result=AuditLog.RESULT_REJECTED,
                user=user,
                commit=True,
            )
            flash("Incorrect password. Please try again.", "error")
            return render_template("auth/login.html", email=email), 401

        user.last_login_at = utcnow()
        login_user(user, remember=remember)
        log_action(
            action="user_logged_in",
            entity_type="user",
            entity_id=user.public_id,
            result=AuditLog.RESULT_SUCCESS,
            user=user,
            commit=True,
        )

        next_url = request.args.get("next")
        if next_url and next_url.startswith("/") and not next_url.startswith("//"):
            return redirect(next_url)
        return redirect(_dashboard_for_user(user))

    return render_template("auth/login.html")


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(_dashboard_for_user(current_user))

    if request.method == "POST":
        full_name = (request.form.get("full_name") or "").strip()
        email = (request.form.get("email") or "").strip().lower()
        phone = (request.form.get("phone") or "").strip() or None
        password = request.form.get("password") or ""
        confirm_password = request.form.get("confirm_password") or ""

        if len(full_name) < 2:
            flash("Please enter your full name (at least 2 characters).", "error")
            return render_template("auth/register.html", full_name=full_name, email=email, phone=phone), 400

        if "@" not in email or "." not in email:
            flash("Please provide a valid email address.", "error")
            return render_template("auth/register.html", full_name=full_name, email=email, phone=phone), 400

        if len(password) < 8:
            flash("Password must be at least 8 characters long.", "error")
            return render_template("auth/register.html", full_name=full_name, email=email, phone=phone), 400

        if password != confirm_password:
            flash("Passwords do not match.", "error")
            return render_template("auth/register.html", full_name=full_name, email=email, phone=phone), 400

        if User.query.filter_by(email=email).first():
            flash("An account with this email address already exists.", "error")
            return render_template("auth/register.html", full_name=full_name, email=email, phone=phone), 409

        # Always assign Participant role on public registration
        participant_role = Role.query.filter_by(name=Role.PARTICIPANT).first()
        if not participant_role:
            from app.services.seed_service import ensure_roles_and_settings
            ensure_roles_and_settings()
            participant_role = Role.query.filter_by(name=Role.PARTICIPANT).first()

        user = User(
            full_name=full_name,
            email=email,
            phone=phone,
            role_id=participant_role.id,
            avatar_color="#22C55E",
            is_demo=False,
        )
        user.set_password(password)
        db.session.add(user)
        db.session.flush()

        log_action(
            action="participant_account_created",
            entity_type="user",
            entity_id=user.public_id,
            result=AuditLog.RESULT_SUCCESS,
            user=user,
            actor_role=Role.PARTICIPANT,
        )
        db.session.commit()

        login_user(user)
        flash("Account created successfully. Welcome to EventSync!", "success")
        return redirect(url_for("participant.dashboard"))

    return render_template("auth/register.html")


@auth_bp.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    if request.method == "POST":
        email = (request.form.get("email") or "").strip().lower()
        if not email:
            flash("Please enter your registered email address.", "error")
            return render_template("auth/forgot_password.html"), 400
        # Safe generic response without leaking account existence
        flash(
            "Password reset instructions are handled by your workspace administrator in local development mode.",
            "info",
        )
        return redirect(url_for("auth.login"))
    return render_template("auth/forgot_password.html")


@auth_bp.route("/logout", methods=["POST"])
@login_required
def logout():
    log_action(
        action="user_logged_out",
        entity_type="user",
        entity_id=current_user.public_id,
        result=AuditLog.RESULT_SUCCESS,
        user=current_user,
        commit=True,
    )
    logout_user()
    flash("You have been logged out securely.", "info")
    return redirect(url_for("auth.login"))


@auth_bp.route("/dashboard")
@login_required
def dashboard_redirect():
    return redirect(_dashboard_for_user(current_user))
