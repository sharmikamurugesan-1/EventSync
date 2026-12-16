from app.extensions import db
from app.models.user import generate_code, utcnow


class AttendanceRecord(db.Model):
    __tablename__ = "attendance_records"
    __table_args__ = (
        db.UniqueConstraint("participant_id", "session_id", name="uq_attendance_participant_session"),
    )

    STATUS_CHECKED_IN = "checked_in"
    STATUS_CORRECTED = "corrected"

    id = db.Column(db.Integer, primary_key=True)
    attendance_code = db.Column(
        db.String(20), unique=True, nullable=False, index=True, default=lambda: generate_code("ATT")
    )
    registration_id = db.Column(
        db.Integer, db.ForeignKey("registrations.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    participant_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    session_id = db.Column(
        db.Integer, db.ForeignKey("workshop_sessions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    token_id = db.Column(db.Integer, db.ForeignKey("checkin_tokens.id"), nullable=True)
    volunteer_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True, index=True)
    status = db.Column(db.String(24), nullable=False, default=STATUS_CHECKED_IN)
    checked_in_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    correction_reason = db.Column(db.String(255), nullable=True)
    corrected_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    registration = db.relationship("Registration", back_populates="attendance_record")
    participant = db.relationship("User", foreign_keys=[participant_id])
    session = db.relationship("WorkshopSession", back_populates="attendance_records")
    token = db.relationship("CheckInToken", foreign_keys=[token_id])
    volunteer = db.relationship("User", foreign_keys=[volunteer_id])
    corrected_by = db.relationship("User", foreign_keys=[corrected_by_id])

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "attendance_code": self.attendance_code,
            "participant_id": self.participant_id,
            "participant_public_id": self.participant.public_id if self.participant else None,
            "participant_name": self.participant.full_name if self.participant else None,
            "session_id": self.session_id,
            "session_title": self.session.title if self.session else None,
            "event_title": self.session.event.title if self.session and self.session.event else None,
            "volunteer_name": self.volunteer.full_name if self.volunteer else "System",
            "status": self.status,
            "checked_in_at": self.checked_in_at.isoformat() if self.checked_in_at else None,
        }

    def __repr__(self) -> str:
        return f"<AttendanceRecord {self.attendance_code}>"
