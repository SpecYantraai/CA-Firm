from __future__ import annotations

from datetime import datetime
from typing import Iterable

from sqlalchemy.orm import Session

from app.models.models import EngagementUser, Notification, User


PRIVILEGED_ROLES = {"Partner", "Audit Manager", "EQCR Reviewer", "Admin"}


def engagement_recipient_ids(
    db: Session,
    engagement_id: str,
    *,
    include_privileged: bool = True,
    exclude_user_ids: Iterable[str] | None = None,
) -> list[str]:
    excluded = set(exclude_user_ids or [])
    recipients = {
        row.user_id
        for row in db.query(EngagementUser).filter(EngagementUser.engagement_id == engagement_id).all()
        if row.user_id not in excluded
    }
    if include_privileged:
        for user in db.query(User).filter(User.is_active == True).all():
            if user.role in PRIVILEGED_ROLES and user.user_id not in excluded:
                recipients.add(user.user_id)
    return sorted(recipients)


def create_notification(
    db: Session,
    *,
    user_id: str,
    event_type: str,
    category: str,
    title: str,
    message: str | None = None,
    engagement_id: str | None = None,
    action_url: str | None = None,
    needs_action: bool = False,
    payload: dict | None = None,
) -> Notification:
    row = Notification(
        user_id=user_id,
        event_type=event_type,
        category=category,
        title=title,
        message=message,
        engagement_id=engagement_id,
        action_url=action_url,
        needs_action=needs_action,
        payload=payload or {},
    )
    db.add(row)
    db.flush()
    return row


def mark_notification_read(db: Session, notification: Notification) -> None:
    if notification.is_read:
        return
    notification.is_read = True
    notification.read_at = datetime.utcnow()


def mark_all_read(db: Session, user_id: str, *, only_needs_action: bool = False) -> int:
    query = db.query(Notification).filter(
        Notification.user_id == user_id,
        Notification.is_read == False,
    )
    if only_needs_action:
        query = query.filter(Notification.needs_action == True)
    rows = query.all()
    for row in rows:
        mark_notification_read(db, row)
    return len(rows)
