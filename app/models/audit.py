import json
from app.extensions import db
from app.models.user import generate_code, utcnow


class AuditLog(db.Model):
    __tablename__ = "audit_logs"

    RESULT_SUCCESS = "success"
    RESULT_REJECTED = "rejected"
    RESULT_ERROR = "error"

    id = db.Column(db.Integer, primary_key=True)
    audit_code = db.Column(
        db.String(20), unique=True, nullable=False, index=True, default=lambda: generate_code("AUD")
    )
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True, index=True)
    actor_role = db.Column(db.String(32), nullable=False, default="anonymous")
    action = db.Column(db.String(80), nullable=False, index=True)
    entity_type = db.Column(db.String(64), nullable=False, index=True)
    entity_id = db.Column(db.String(64), nullable=True)
    result = db.Column(db.String(24), nullable=False, default=RESULT_SUCCESS, index=True)
    details = db.Column(db.Text, nullable=True)
    ip_address = db.Column(db.String(64), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    user = db.relationship("User", foreign_keys=[user_id])

    @property
    def parsed_details(self) -> dict:
        if not self.details:
            return {}
        try:
            return json.loads(self.details)
        except Exception:
            return {"note": self.details}

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "audit_code": self.audit_code,
            "user_id": self.user_id,
            "actor_name": self.user.full_name if self.user else "System",
            "actor_role": self.actor_role,
            "action": self.action,
            "entity_type": self.entity_type,
            "entity_id": self.entity_id,
            "result": self.result,
            "details": self.parsed_details,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }

    def __repr__(self) -> str:
        return f"<AuditLog {self.audit_code}: {self.action} ({self.result})>"
