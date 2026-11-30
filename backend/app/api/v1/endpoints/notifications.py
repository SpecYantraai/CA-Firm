from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import can_access_engagement, get_current_user
from app.models.models import Engagement, Notification, User
from app.schemas.schemas import NotificationCounts, NotificationOut
from app.services import notifications as notification_service

router = APIRouter(tags=["notifications"])


def _visible_notification_ids(db: Session, current_user: User, rows: list[Notification]) -> set[str]:
    visible = set()
    for row in rows:
        if not row.engagement_id:
            visible.add(row.notification_id)
            continue
        eng = db.query(Engagement).filter(Engagement.engagement_id == row.engagement_id).first()
        if eng and can_access_engagement(eng, current_user, db):
            visible.add(row.notification_id)
    return visible


@router.get("/notifications")
def list_notifications(
    filter: str = Query("all", pattern="^(all|unread|needs_action)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(Notification).filter(Notification.user_id == current_user.user_id)
    if filter == "unread":
        query = query.filter(Notification.is_read == False)
    if filter == "needs_action":
        query = query.filter(Notification.needs_action == True)

    candidates = query.order_by(Notification.created_at.desc()).limit(500).all()
    visible_ids = _visible_notification_ids(db, current_user, candidates)
    rows = [row for row in candidates if row.notification_id in visible_ids]

    total = len(rows)
    start = (page - 1) * page_size
    end = start + page_size
    page_rows = rows[start:end]

    unread_count = len([row for row in rows if not row.is_read])
    needs_action_count = len([row for row in rows if row.needs_action and not row.is_read])

    return {
        "data": [NotificationOut.model_validate(row) for row in page_rows],
        "meta": {
            "page": page,
            "page_size": page_size,
            "total": total,
            "unread_count": unread_count,
            "needs_action_count": needs_action_count,
        },
    }


@router.get("/notifications/unread-count", response_model=NotificationCounts)
def notification_counts(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = db.query(Notification).filter(Notification.user_id == current_user.user_id).order_by(Notification.created_at.desc()).limit(500).all()
    visible_ids = _visible_notification_ids(db, current_user, rows)
    visible_rows = [row for row in rows if row.notification_id in visible_ids]
    unread = [row for row in visible_rows if not row.is_read]
    return NotificationCounts(
        unread_count=len(unread),
        needs_action_count=len([row for row in unread if row.needs_action]),
        review_count=len([row for row in unread if row.category == "review"]),
    )


@router.patch("/notifications/{notification_id}/read")
def mark_read(
    notification_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.query(Notification).filter(
        Notification.notification_id == notification_id,
        Notification.user_id == current_user.user_id,
    ).first()
    if not row:
        raise HTTPException(status_code=404, detail={"error": "Notification not found", "code": "NOT_FOUND"})
    notification_service.mark_notification_read(db, row)
    db.commit()
    return {"data": NotificationOut.model_validate(row), "message": "Notification marked as read"}


@router.post("/notifications/read-all")
def mark_all_read(
    only_needs_action: bool = Query(False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    count = notification_service.mark_all_read(db, current_user.user_id, only_needs_action=only_needs_action)
    db.commit()
    return {"data": {"updated": count}, "message": "Notifications updated"}
