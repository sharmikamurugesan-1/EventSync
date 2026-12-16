from django.db import models
from apps.core.models import TimeStampedModel, generate_code


def default_venue_code() -> str:
    return generate_code("VEN")


class Venue(TimeStampedModel):
    code = models.CharField(max_length=24, unique=True, default=default_venue_code, db_index=True)
    organisation = models.ForeignKey(
        "organisations.Organisation",
        on_delete=models.CASCADE,
        related_name="venues",
    )
    name = models.CharField(max_length=160, db_index=True)
    description = models.TextField(blank=True, default="")
    address = models.CharField(max_length=255)
    city = models.CharField(max_length=100, db_index=True)
    state = models.CharField(max_length=100, blank=True, default="")
    country = models.CharField(max_length=100, default="India")
    postal_code = models.CharField(max_length=24, blank=True, default="")
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    capacity = models.PositiveIntegerField(default=50)
    facilities = models.JSONField(default=list, blank=True)
    contact_name = models.CharField(max_length=120, blank=True, default="")
    contact_email = models.EmailField(blank=True, default="")
    contact_phone = models.CharField(max_length=32, blank=True, default="")
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(fields=["organisation", "name", "city"], name="uq_venue_org_name_city"),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.city})"
