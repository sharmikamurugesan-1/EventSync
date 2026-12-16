import json
from flask import has_request_context, request
from app.extensions import db
from app.models.audit import AuditLog


def log_action(
    action: str,
    entity_type: str,
    entity_id: str | int | None = None,
    result: str = AuditLog.RESULT_SUCCESS,
    user=None,
    actor_role: str | None = None,
    details: dict | str | None = None,
    commit: bool = False,
) -> AuditLog:
    ip_addr = None
    if has_request_context():
        ip_addr = request.headers.get("X-Forwarded-For", request.remote_addr)

    resolved_role = actor_role or (user.role_name if user is not None else "system")
    serialized_details = (
        json.dumps(details) if isinstance(details, dict) else (str(details) if details is not None else None)
    )

    entry = AuditLog(
        user_id=user.id if user is not None else None,
        actor_role=resolved_role,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id is not None else None,
        result=result,
        details=serialized_details,
        ip_address=ip_addr,
    )
    db.session.add(entry)
    if commit:
        db.session.commit()
    return entry
