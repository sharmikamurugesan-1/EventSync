from datetime import datetime, timezone
import secrets
from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash
from app.extensions import db


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def generate_code(prefix: str) -> str:
    return f"{prefix}-{secrets.token_hex(3).upper()}"


class Role(db.Model):
    __tablename__ = "roles"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(32), unique=True, nullable=False, index=True)
    description = db.Column(db.String(255), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    users = db.relationship("User", back_populates="role", lazy="dynamic")

    ORGANIZER = "organizer"
    VOLUNTEER = "volunteer"
    PARTICIPANT = "participant"

    def __repr__(self) -> str:
        return f"<Role {self.name}>"


class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    public_id = db.Column(
        db.String(20), unique=True, nullable=False, index=True, default=lambda: generate_code("USR")
    )
    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(180), unique=True, nullable=False, index=True)
    phone = db.Column(db.String(30), nullable=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role_id = db.Column(db.Integer, db.ForeignKey("roles.id"), nullable=False, index=True)
    avatar_color = db.Column(db.String(16), nullable=False, default="#E53935")
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    is_demo = db.Column(db.Boolean, default=False, nullable=False)
    last_login_at = db.Column(db.DateTime(timezone=True), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    role = db.relationship("Role", back_populates="users")
    organized_events = db.relationship(
        "Event", back_populates="organizer", foreign_keys="Event.organizer_id", lazy="dynamic"
    )
    assigned_sessions = db.relationship(
        "WorkshopSession",
        back_populates="assigned_volunteer",
        foreign_keys="WorkshopSession.assigned_volunteer_id",
        lazy="dynamic",
    )
    registrations = db.relationship(
        "Registration", back_populates="participant", foreign_keys="Registration.participant_id", lazy="dynamic"
    )
    notifications = db.relationship(
        "Notification", back_populates="user", lazy="dynamic", cascade="all, delete-orphan"
    )

    @property
    def role_name(self) -> str:
        return self.role.name if self.role else Role.PARTICIPANT

    def is_organizer(self) -> bool:
        return self.role_name == Role.ORGANIZER

    def is_volunteer(self) -> bool:
        return self.role_name == Role.VOLUNTEER

    def is_participant(self) -> bool:
        return self.role_name == Role.PARTICIPANT

    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

    @property
    def initials(self) -> str:
        parts = [p[0].upper() for p in (self.full_name or "U").split() if p]
        return "".join(parts[:2]) or "U"

    def to_safe_dict(self) -> dict:
        return {
            "id": self.id,
            "public_id": self.public_id,
            "full_name": self.full_name,
            "email": self.email,
            "phone": self.phone,
            "role": self.role_name,
            "is_active": self.is_active,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }

    def __repr__(self) -> str:
        return f"<User {self.email} ({self.role_name})>"
