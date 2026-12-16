import secrets
from django.db import models


def generate_code(prefix: str) -> str:
    return f"{prefix}-{secrets.token_hex(4).upper()}"


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True
