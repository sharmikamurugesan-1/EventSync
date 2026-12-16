from app.extensions import db
from app.models.user import generate_code, utcnow


class Registration(db.Model):
    __tablename__ = "registrations"
    __table_args__ = (
        db.UniqueConstraint("participant_id", "session_id", name="uq_registration_participant_session"),
    )

    STATUS_PENDING = "pending"
    STATUS_CONFIRMED = "confirmed"
    STATUS_WAITLISTED = "waitlisted"
    STATUS_CANCELLED = "cancelled"
    STATUS_REJECTED = "rejected"

    VALID_STATUSES = [
        STATUS_PENDING,
        STATUS_CONFIRMED,
        STATUS_WAITLISTED,
        STATUS_CANCELLED,
        STATUS_REJECTED,
    ]

    id = db.Column(db.Integer, primary_key=True)
    registration_code = db.Column(
        db.String(20), unique=True, nullable=False, index=True, default=lambda: generate_code("REG")
    )
    participant_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    event_id = db.Column(db.Integer, db.ForeignKey("events.id", ondelete="CASCADE"), nullable=False, index=True)
    session_id = db.Column(
        db.Integer, db.ForeignKey("workshop_sessions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status = db.Column(db.String(24), nullable=False, default=STATUS_CONFIRMED, index=True)
    confirmed_terms = db.Column(db.Boolean, default=True, nullable=False)
    registered_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    participant = db.relationship("User", back_populates="registrations", foreign_keys=[participant_id])
    event = db.relationship("Event", back_populates="registrations")
    session = db.relationship("WorkshopSession", back_populates="registrations")
    token = db.relationship(
        "CheckInToken", back_populates="registration", uselist=False, cascade="all, delete-orphan"
    )
    attendance_record = db.relationship(
        "AttendanceRecord", back_populates="registration", uselist=False, cascade="all, delete-orphan"
    )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "registration_code": self.registration_code,
            "participant_id": self.participant_id,
            "participant_name": self.participant.full_name if self.participant else None,
            "participant_public_id": self.participant.public_id if self.participant else None,
            "event_id": self.event_id,
            "event_title": self.event.title if self.event else None,
            "session_id": self.session_id,
            "session_title": self.session.title if self.session else None,
            "status": self.status,
            "registered_at": self.registered_at.isoformat() if self.registered_at else None,
            "checked_in": self.attendance_record is not None,
        }

    def __repr__(self) -> str:
        return f"<Registration {self.registration_code} ({self.status})>"
