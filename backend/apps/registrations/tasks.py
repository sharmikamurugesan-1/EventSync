from celery import shared_task
from apps.registrations.services import expire_stale_waitlist_offers


@shared_task(name="registrations.expire_stale_waitlist_offers")
def expire_stale_waitlist_offers_task() -> int:
    return expire_stale_waitlist_offers()
