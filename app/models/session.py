from app.extensions import db
from app.models.user import generate_code, utcnow


class WorkshopSession(db.Model):
    __tablename__ = "workshop_sessions"

    STATUS_SCHEDULED = "scheduled"
    STATUS_CHECKIN_OPEN = "checkin_open"
    STATUS_IN_PROGRESS = "in_progress"
    STATUS_COMPLETED = "completed"
    STATUS_CANCELLED = "cancelled"

    VALID_STATUSES = [
        STATUS_SCHEDULED,
        STATUS_CHECKIN_OPEN,
        STATUS_IN_PROGRESS,
        STATUS_COMPLETED,
        STATUS_CANCELLED,
    ]

    id = db.Column(db.Integer, primary_key=True)
    session_code = db.Column(
        db.String(20), unique=True, nullable=False, index=True, default=lambda: generate_code("SES")
    )
    event_id = db.Column(db.Integer, db.ForeignKey("events.id", ondelete="CASCADE"), nullable=False, index=True)
    title = db.Column(db.String(160), nullable=False)
    description = db.Column(db.Text, nullable=True)
    session_date = db.Column(db.Date, nullable=False, index=True)
    start_time = db.Column(db.Time, nullable=False)
    end_time = db.Column(db.Time, nullable=False)
    venue = db.Column(db.String(160), nullable=False)
    max_capacity = db.Column(db.Integer, nullable=False, default=30)
    registration_open = db.Column(db.Boolean, default=True, nullable=False)
    checkin_open_at = db.Column(db.DateTime(timezone=True), nullable=True)
    checkin_close_at = db.Column(db.DateTime(timezone=True), nullable=True)
    status = db.Column(db.String(32), nullable=False, default=STATUS_SCHEDULED, index=True)
    assigned_volunteer_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True, index=True)
    is_demo = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    event = db.relationship("Event", back_populates="sessions")
    assigned_volunteer = db.relationship(
        "User", back_populates="assigned_sessions", foreign_keys=[assigned_volunteer_id]
    )
    registrations = db.relationship(
        "Registration", back_populates="session", lazy="dynamic", cascade="all, delete-orphan"
    )
    attendance_records = db.relationship(
        "AttendanceRecord", back_populates="session", lazy="dynamic", cascade="all, delete-orphan"
    )

    @property
    def registered_count(self) -> int:
        from app.models.registration import Registration

        return self.registrations.filter(Registration.status == Registration.STATUS_CONFIRMED).count()

    @property
    def checked_in_count(self) -> int:
        return self.attendance_records.count()

    @property
    def remaining_seats(self) -> int:
        return max(0, self.max_capacity - self.registered_count)

    @property
    def attendance_percentage(self) -> float:
        reg = self.registered_count
        if reg <= 0:
            return 0.0
        return round((self.checked_in_count / reg) * 100, 1)

    @property
    def is_full(self) -> bool:
        return self.registered_count >= self.max_capacity

    def to_dict(self) -> dict:
        reg = self.registered_count
        chk = self.checked_in_count
        return {
            "id": self.id,
            "session_code": self.session_code,
            "event_id": self.event_id,
            "event_title": self.event.title if self.event else None,
            "title": self.title,
            "description": self.description,
            "session_date": self.session_date.isoformat() if self.session_date else None,
            "start_time": self.start_time.strftime("%H:%M") if self.start_time else None,
            "end_time": self.end_time.strftime("%H:%M") if self.end_time else None,
            "venue": self.venue,
            "max_capacity": self.max_capacity,
            "registered_count": reg,
            "checked_in_count": chk,
            "remaining_seats": max(0, self.max_capacity - reg),
            "attendance_percentage": round((chk / reg) * 100, 1) if reg > 0 else 0.0,
            "registration_open": self.registration_open,
            "status": self.status,
            "assigned_volunteer_id": self.assigned_volunteer_id,
            "assigned_volunteer_name": self.assigned_volunteer.full_name if self.assigned_volunteer else None,
        }

    def __repr__(self) -> str:
        return f"<WorkshopSession {self.session_code}: {self.title}>"
