from django.conf import settings
from django.db import models
from apps.core.models import generate_code


class AppendOnlyQuerySet(models.QuerySet):
    def delete(self):
        raise PermissionError("Audit logs are append-only and cannot be deleted.")

    def update(self, **kwargs):
        raise PermissionError("Audit logs are append-only and cannot be modified.")


class AppendOnlyManager(models.Manager):
    def get_queryset(self):
        return AppendOnlyQuerySet(self.model, using=self._db)


def default_audit_code() -> str:
    return generate_code("AUD")


class AuditLog(models.Model):
    RESULT_SUCCESS = "success"
    RESULT_REJECTED = "rejected"
    RESULT_ERROR = "error"

    audit_code = models.CharField(max_length=24, unique=True, default=default_audit_code, db_index=True)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="audit_logs"
    )
    actor_role = models.CharField(max_length=32, default="anonymous")
    action = models.CharField(max_length=100, db_index=True)
    entity = models.CharField(max_length=80, db_index=True)
    entity_id = models.CharField(max_length=80, blank=True, default="")
    result = models.CharField(max_length=20, default=RESULT_SUCCESS, db_index=True)
    reason = models.CharField(max_length=255, blank=True, default="")
    metadata = models.JSONField(default=dict, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    objects = AppendOnlyManager()

    class Meta:
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise PermissionError("Audit logs are append-only and cannot be modified.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionError("Audit logs are append-only and cannot be deleted.")

    def __str__(self) -> str:
        return f"{self.audit_code}: {self.action} ({self.result})"
