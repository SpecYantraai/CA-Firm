from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Any

from app.models.models import UserPreference

PREF_KEY_RE = re.compile(r"^v1\.(global|page\.[a-z0-9._-]+|eng\.[a-z0-9-]+\.[a-z0-9._-]+)\.[a-z0-9._-]+$")
MAX_KEY_LEN = 200
MAX_PATCH_ITEMS = 200
MAX_TOTAL_JSON_BYTES = 128 * 1024


class PreferenceValidationError(ValueError):
    def __init__(self, message: str, code: str):
        super().__init__(message)
        self.code = code


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _normalize_ts(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _validate_key(key: str) -> None:
    if not isinstance(key, str) or not key:
        raise PreferenceValidationError("Preference key is required", "PREF_KEY_REQUIRED")
    if len(key) > MAX_KEY_LEN:
        raise PreferenceValidationError("Preference key is too long", "PREF_KEY_TOO_LONG")
    if not PREF_KEY_RE.match(key):
        raise PreferenceValidationError("Unknown or invalid preference key", "PREF_KEY_INVALID")


def _validate_items(items: list[dict[str, Any]]) -> None:
    if len(items) > MAX_PATCH_ITEMS:
        raise PreferenceValidationError("Too many preference items in one request", "PREF_PATCH_TOO_LARGE")
    for item in items:
        _validate_key(item.get("key", ""))


def _enforce_size_cap(data: dict[str, dict[str, Any]]) -> None:
    raw = json.dumps(data, default=str, ensure_ascii=False)
    if len(raw.encode("utf-8")) > MAX_TOTAL_JSON_BYTES:
        raise PreferenceValidationError("Preference payload exceeds size limit", "PREF_PAYLOAD_TOO_LARGE")


def get_user_preferences(db, user_id: str) -> dict[str, dict[str, Any]]:
    row = db.get(UserPreference, user_id)
    if not row or not isinstance(row.preferences, dict):
        return {}
    return row.preferences


def patch_user_preferences(db, user_id: str, items: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    _validate_items(items)

    row = db.get(UserPreference, user_id)
    existing: dict[str, dict[str, Any]] = {}
    if row and isinstance(row.preferences, dict):
        existing = row.preferences

    merged = dict(existing)

    for item in items:
        key = item["key"]
        incoming_ts = _normalize_ts(item["updated_at"]).isoformat()
        current = merged.get(key)
        current_ts = current.get("updated_at") if isinstance(current, dict) else None
        if current_ts and incoming_ts <= str(current_ts):
            continue
        merged[key] = {
            "value": item.get("value"),
            "updated_at": incoming_ts,
            "sync": bool(item.get("sync", True)),
        }

    _enforce_size_cap(merged)

    if not row:
        row = UserPreference(user_id=user_id, preferences=merged)
        db.add(row)
    else:
        row.preferences = merged

    db.commit()
    return merged


def delete_user_preferences(db, user_id: str, prefix: str | None = None) -> dict[str, dict[str, Any]]:
    row = db.get(UserPreference, user_id)
    if not row or not isinstance(row.preferences, dict):
        return {}

    prefs = dict(row.preferences)
    if prefix:
        for key in list(prefs.keys()):
            if key.startswith(prefix):
                del prefs[key]
    else:
        prefs = {}

    row.preferences = prefs
    db.commit()
    return prefs
