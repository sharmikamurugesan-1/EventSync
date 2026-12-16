from datetime import datetime
from zoneinfo import ZoneInfo
from django.conf import settings
from django.utils import timezone


def get_ist_zone() -> ZoneInfo:
    return ZoneInfo(getattr(settings, "APP_BUSINESS_TIMEZONE", "Asia/Kolkata"))


def now_utc() -> datetime:
    return timezone.now()


def to_ist(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if timezone.is_naive(dt):
        dt = timezone.make_aware(dt, ZoneInfo("UTC"))
    return dt.astimezone(get_ist_zone())


def format_ist(dt: datetime | None, fmt: str = "%d %b %Y, %I:%M %p IST") -> str:
    ist_dt = to_ist(dt)
    return ist_dt.strftime(fmt) if ist_dt else ""
