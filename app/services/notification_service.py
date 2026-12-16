from app.extensions import db
from app.models.notification import Notification


def create_notification(
    user_id: int,
    title: str,
    message: str,
    category: str = Notification.CAT_SYSTEM,
    commit: bool = False,
) -> Notification:
    notif = Notification(
        user_id=user_id,
        title=title,
        message=message,
        category=category,
        is_read=False,
    )
    db.session.add(notif)
    if commit:
        db.session.commit()
    return notif
