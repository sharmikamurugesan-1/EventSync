from apps.audit.models import AuditLog


def log_audit_event(
    *,
    action: str,
    entity: str,
    entity_id: str | int = "",
    result: str = AuditLog.RESULT_SUCCESS,
    user=None,
    actor_role: str | None = None,
    reason: str = "",
    metadata: dict | None = None,
    request=None,
) -> AuditLog:
    ip_address = None
    if request is not None:
        xff = request.META.get("HTTP_X_FORWARDED_FOR")
        ip_address = xff.split(",")[0].strip() if xff else request.META.get("REMOTE_ADDR")

    resolved_role = actor_role or (user.primary_role if user and getattr(user, "is_authenticated", False) else "system")
    return AuditLog.objects.create(
        user=user if user and getattr(user, "is_authenticated", False) else None,
        actor_role=resolved_role,
        action=action,
        entity=entity,
        entity_id=str(entity_id),
        result=result,
        reason=reason,
        metadata=metadata or {},
        ip_address=ip_address,
    )
