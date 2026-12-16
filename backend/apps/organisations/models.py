from django.db import models
from apps.core.models import TimeStampedModel, generate_code


def default_org_code() -> str:
    return generate_code("ORG")


class Organisation(TimeStampedModel):
    code = models.CharField(max_length=24, unique=True, default=default_org_code)
    name = models.CharField(max_length=160, unique=True)
    slug = models.SlugField(max_length=160, unique=True)
    contact_email = models.EmailField(blank=True, default="")
    timezone = models.CharField(max_length=64, default="Asia/Kolkata")
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name
