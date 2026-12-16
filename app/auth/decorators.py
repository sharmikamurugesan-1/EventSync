from functools import wraps
from flask import abort, jsonify, redirect, request, url_for
from flask_login import current_user
from app.models.user import Role


def _is_api_request() -> bool:
    return request.path.startswith("/api/") or request.accept_mimetypes.best == "application/json"


def role_required(*allowed_roles: str):
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if not current_user.is_authenticated:
                if _is_api_request():
                    return jsonify({"error": "Authentication required."}), 401
                return redirect(url_for("auth.login", next=request.full_path))

            if not current_user.is_active:
                if _is_api_request():
                    return jsonify({"error": "Account is disabled."}), 403
                abort(403)

            if current_user.role_name not in allowed_roles:
                if _is_api_request():
                    return jsonify({"error": "You do not have permission to perform this action."}), 403
                abort(403)

            return fn(*args, **kwargs)

        return wrapper

    return decorator


organizer_required = role_required(Role.ORGANIZER)
volunteer_required = role_required(Role.VOLUNTEER, Role.ORGANIZER)
participant_required = role_required(Role.PARTICIPANT)
