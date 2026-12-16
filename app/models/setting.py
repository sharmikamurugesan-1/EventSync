from app.extensions import db
from app.models.user import utcnow


class SystemSetting(db.Model):
    __tablename__ = "system_settings"

    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(80), unique=True, nullable=False, index=True)
    value = db.Column(db.String(500), nullable=False)
    description = db.Column(db.String(255), nullable=True)
    updated_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    updated_at = db.Column(db.DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    updated_by = db.relationship("User", foreign_keys=[updated_by_id])

    @classmethod
    def get_value(cls, key: str, default: str = "") -> str:
        row = cls.query.filter_by(key=key).first()
        return row.value if row else default

    @classmethod
    def get_bool(cls, key: str, default: bool = False) -> bool:
        val = cls.get_value(key, "true" if default else "false")
        return val.lower() in {"1", "true", "yes", "on"}

    @classmethod
    def get_int(cls, key: str, default: int = 0) -> int:
        val = cls.get_value(key, str(default))
        try:
            return int(val)
        except ValueError:
            return default

    def __repr__(self) -> str:
        return f"<SystemSetting {self.key}={self.value}>"
