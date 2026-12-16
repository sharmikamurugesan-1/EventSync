from celery import shared_task
from apps.notifications.services import dispatch_outbox_item


@shared_task(bind=True, max_retries=3, name="notifications.deliver_outbox")
def deliver_outbox_task(self, outbox_id: int):
    attempt = self.request.retries + 1
    result = dispatch_outbox_item(outbox_id, attempt_number=attempt)
    if result.status == "failed" and self.request.retries < 3:
        countdown = 30 * (2 ** self.request.retries)
        raise self.retry(countdown=countdown)
    return result.status
