from app.extensions import db
from app.models.user import generate_code, utcnow


class Event(db.Model):
    __tablename__ = "events"

    STATUS_DRAFT = "draft"
    STATUS_PUBLISHED = "published"
    STATUS_REG_OPEN = "registration_open"
    STATUS_REG_CLOSED = "registration_closed"
    STATUS_COMPLETED = "completed"
    STATUS_CANCELLED = "cancelled"

    VALID_STATUSES = [
        STATUS_DRAFT,
        STATUS_PUBLISHED,
        STATUS_REG_OPEN,
        STATUS_REG_CLOSED,
        STATUS_COMPLETED,
        STATUS_CANCELLED,
    ]

    ALLOWED_TRANSITIONS = {
        STATUS_DRAFT: {STATUS_PUBLISHED, STATUS_REG_OPEN, STATUS_CANCELLED},
        STATUS_PUBLISHED: {STATUS_REG_OPEN, STATUS_REG_CLOSED, STATUS_CANCELLED, STATUS_DRAFT},
        STATUS_REG_OPEN: {STATUS_REG_CLOSED, STATUS_COMPLETED, STATUS_CANCELLED},
        STATUS_REG_CLOSED: {STATUS_REG_OPEN, STATUS_COMPLETED, STATUS_CANCELLED},
        STATUS_COMPLETED: set(),
        STATUS_CANCELLED: {STATUS_DRAFT},
    }

    id = db.Column(db.Integer, primary_key=True)
    event_code = db.Column(
        db.String(20), unique=True, nullable=False, index=True, default=lambda: generate_code("EVT")
    )
    title = db.Column(db.String(160), nullable=False, index=True)
    description = db.Column(db.Text, nullable=False)
    category = db.Column(db.String(64), nullable=False, default="Workshop", index=True)
    image_url = db.Column(db.String(500), nullable=True)
    venue = db.Column(db.String(160), nullable=False)
    location = db.Column(db.String(160), nullable=False)
    start_date = db.Column(db.Date, nullable=False, index=True)
    end_date = db.Column(db.Date, nullable=False)
    reg_open_date = db.Column(db.Date, nullable=True)
    reg_close_date = db.Column(db.Date, nullable=True)
    capacity = db.Column(db.Integer, nullable=False, default=50)
    status = db.Column(db.String(32), nullable=False, default=STATUS_DRAFT, index=True)
    organizer_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    is_demo = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    organizer = db.relationship("User", back_populates="organized_events", foreign_keys=[organizer_id])
    sessions = db.relationship(
        "WorkshopSession", back_populates="event", lazy="dynamic", cascade="all, delete-orphan"
    )
    registrations = db.relationship(
        "Registration", back_populates="event", lazy="dynamic", cascade="all, delete-orphan"
    )

    @property
    def is_publicly_visible(self) -> bool:
        return self.status in {
            self.STATUS_PUBLISHED,
            self.STATUS_REG_OPEN,
            self.STATUS_REG_CLOSED,
            self.STATUS_COMPLETED,
        }

    @property
    def confirmed_registrations_count(self) -> int:
        from app.models.registration import Registration

        return self.registrations.filter(Registration.status == Registration.STATUS_CONFIRMED).count()

    @property
    def session_count(self) -> int:
        return self.sessions.count()

    @property
    def remaining_capacity(self) -> int:
        return max(0, self.capacity - self.confirmed_registrations_count)

    def can_transition_to(self, new_status: str) -> bool:
        if new_status == self.status:
            return True
        return new_status in self.ALLOWED_TRANSITIONS.get(self.status, set())

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "event_code": self.event_code,
            "title": self.title,
            "description": self.description,
            "category": self.category,
            "image_url": self.image_url,
            "venue": self.venue,
            "location": self.location,
            "start_date": self.start_date.isoformat() if self.start_date else None,
            "end_date": self.end_date.isoformat() if self.end_date else None,
            "reg_open_date": self.reg_open_date.isoformat() if self.reg_open_date else None,
            "reg_close_date": self.reg_close_date.isoformat() if self.reg_close_date else None,
            "capacity": self.capacity,
            "status": self.status,
            "organizer_id": self.organizer_id,
            "organizer_name": self.organizer.full_name if self.organizer else None,
            "sessions_count": self.session_count,
            "registrations_count": self.confirmed_registrations_count,
            "remaining_capacity": self.remaining_capacity,
        }

    def __repr__(self) -> str:
        return f"<Event {self.event_code}: {self.title}>"
