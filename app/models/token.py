import secrets
from app.extensions import db
from app.models.user import utcnow


def generate_secure_token() -> str:
    # Cryptographically random, non-sequential, human-readable token
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    part1 = "".join(secrets.choice(alphabet) for _ in range(4))
    part2 = "".join(secrets.choice(alphabet) for _ in range(4))
    part3 = "".join(secrets.choice(alphabet) for _ in range(4))
    return f"EVS-{part1}-{part2}-{part3}"


class CheckInToken(db.Model):
    __tablename__ = "checkin_tokens"

    STATUS_ACTIVE = "active"
    STATUS_USED = "used"
    STATUS_REVOKED = "revoked"
    STATUS_EXPIRED = "expired"

    id = db.Column(db.Integer, primary_key=True)
    token_value = db.Column(
        db.String(32), unique=True, nullable=False, index=True, default=generate_secure_token
    )
    registration_id = db.Column(
        db.Integer, db.ForeignKey("registrations.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    participant_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    session_id = db.Column(
        db.Integer, db.ForeignKey("workshop_sessions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status = db.Column(db.String(20), nullable=False, default=STATUS_ACTIVE, index=True)
    issued_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    expires_at = db.Column(db.DateTime(timezone=True), nullable=True)
    used_at = db.Column(db.DateTime(timezone=True), nullable=True)

    registration = db.relationship("Registration", back_populates="token")
    participant = db.relationship("User", foreign_keys=[participant_id])
    session = db.relationship("WorkshopSession", foreign_keys=[session_id])

    def is_expired(self) -> bool:
        if not self.expires_at:
            return False
        exp = self.expires_at
        if exp.tzinfo is None:
            from datetime import timezone
            exp = exp.replace(tzinfo=timezone.utc)
        return utcnow() > exp

    def __repr__(self) -> str:
        return f"<CheckInToken {self.token_value} ({self.status})>"
