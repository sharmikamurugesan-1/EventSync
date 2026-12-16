import secrets
from datetime import timedelta
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models
from django.utils import timezone
from apps.core.models import TimeStampedModel, generate_code


class UserManager(BaseUserManager):
    def create_user(self, email: str, full_name: str, password: str | None = None, **extra_fields):
        if not email:
            raise ValueError("Email address is required.")
        email = self.normalize_email(email).lower()
        user = self.model(email=email, full_name=full_name, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email: str, full_name: str, password: str | None = None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_email_verified", True)
        return self.create_user(email=email, full_name=full_name, password=password, **extra_fields)


def default_user_public_id() -> str:
    return generate_code("USR")


def default_secure_token() -> str:
    return secrets.token_urlsafe(32)


class User(AbstractBaseUser, PermissionsMixin, TimeStampedModel):
    public_id = models.CharField(max_length=24, unique=True, default=default_user_public_id, db_index=True)
    email = models.EmailField(unique=True, db_index=True)
    full_name = models.CharField(max_length=140)
    phone = models.CharField(max_length=32, blank=True, default="")
    organisation = models.ForeignKey(
        "organisations.Organisation",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="users",
    )
    emergency_contact_name = models.CharField(max_length=120, blank=True, default="")
    emergency_contact_phone = models.CharField(max_length=32, blank=True, default="")

    is_email_verified = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    is_demo = models.BooleanField(default=False)
    last_login_ip = models.GenericIPAddressField(null=True, blank=True)

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["full_name"]

    class Meta:
        ordering = ["-created_at"]

    def get_role_names(self) -> list[str]:
        return list(self.user_roles.values_list("role__name", flat=True))

    @property
    def primary_role(self) -> str:
        roles = self.get_role_names()
        priority = ["super_admin", "admin", "organizer", "staff", "volunteer", "participant"]
        for r in priority:
            if r in roles:
                return r
        return "participant"

    def has_role(self, *role_names: str) -> bool:
        if self.is_superuser:
            return True
        user_roles = set(self.get_role_names())
        return bool(user_roles.intersection(role_names))

    def __str__(self) -> str:
        return f"{self.email} ({self.primary_role})"


class EmailVerificationToken(TimeStampedModel):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="verification_tokens")
    token = models.CharField(max_length=64, unique=True, default=default_secure_token, db_index=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)

    @classmethod
    def create_for_user(cls, user: User) -> "EmailVerificationToken":
        return cls.objects.create(user=user, expires_at=timezone.now() + timedelta(hours=24))

    def is_valid(self) -> bool:
        return self.used_at is None and timezone.now() <= self.expires_at


class PasswordResetToken(TimeStampedModel):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="password_reset_tokens")
    token = models.CharField(max_length=64, unique=True, default=default_secure_token, db_index=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)

    @classmethod
    def create_for_user(cls, user: User) -> "PasswordResetToken":
        return cls.objects.create(user=user, expires_at=timezone.now() + timedelta(hours=1))

    def is_valid(self) -> bool:
        return self.used_at is None and timezone.now() <= self.expires_at
