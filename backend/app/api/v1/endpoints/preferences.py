from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.models import User
from app.schemas.schemas import (
    UserPreferenceOut,
    UserPreferencePatchIn,
    UserPreferenceItemOut,
)
from app.services.user_preferences import (
    PreferenceValidationError,
    delete_user_preferences,
    get_user_preferences,
    patch_user_preferences,
)

router = APIRouter(prefix="/preferences", tags=["preferences"])


def _to_out(data: dict) -> UserPreferenceOut:
    items = []
    for key, value in data.items():
        if not isinstance(value, dict):
            continue
        if "updated_at" not in value:
            continue
        items.append(UserPreferenceItemOut(
            key=key,
            value=value.get("value"),
            updated_at=value["updated_at"],
            sync=bool(value.get("sync", True)),
        ))
    items.sort(key=lambda item: (item.key, str(item.updated_at)))
    return UserPreferenceOut(items=items)


@router.get("", response_model=UserPreferenceOut)
def list_preferences(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    data = get_user_preferences(db, current_user.user_id)
    return _to_out(data)


@router.patch("", response_model=UserPreferenceOut)
def patch_preferences(
    payload: UserPreferencePatchIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        data = patch_user_preferences(db, current_user.user_id, [item.model_dump() for item in payload.items])
    except PreferenceValidationError as exc:
        raise HTTPException(status_code=400, detail={"error": str(exc), "code": exc.code}) from exc
    return _to_out(data)


@router.delete("", response_model=UserPreferenceOut)
def clear_preferences(
    prefix: str | None = Query(default=None, max_length=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if prefix and not prefix.startswith("v1."):
        raise HTTPException(status_code=400, detail={"error": "Invalid prefix", "code": "PREF_PREFIX_INVALID"})
    data = delete_user_preferences(db, current_user.user_id, prefix=prefix)
    return _to_out(data)
