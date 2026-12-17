import json
from datetime import datetime
from sqlalchemy.orm import Session
from app.core.config import settings
from app.models.models import AppSetting

EDITOR_SETTING_KEY = "editor_settings"
ENGAGEMENT_BIN_RETENTION_DAYS_KEY = "engagement_bin_retention_days"
FIRM_PROFILE_KEY = "firm_profile"

EDITOR_PROVIDERS = {
    "builtin": "Built-in DOCX and Excel Editor",
    "onlyoffice-community": "ONLYOFFICE Docs Community",
    "onlyoffice-enterprise": "ONLYOFFICE Docs Enterprise",
    "collabora-code": "Collabora Online CODE",
    "microsoft365": "Microsoft 365 Office for the web",
    "none": "No in-app editor",
}


def default_editor_settings() -> dict:
    return {
        "provider": "onlyoffice-community" if settings.DOCUMENT_EDITOR_URL else "builtin",
        "onlyoffice_url": settings.DOCUMENT_EDITOR_URL or "",
        "collabora_url": "",
        "microsoft365_enabled": False,
    }


def get_editor_settings(db: Session) -> dict:
    data = default_editor_settings()
    row = db.query(AppSetting).filter(AppSetting.key == EDITOR_SETTING_KEY).first()
    if row and row.value:
        try:
            saved = json.loads(row.value)
            if isinstance(saved, dict):
                data.update(saved)
        except json.JSONDecodeError:
            pass
    data["provider"] = data.get("provider") if data.get("provider") in EDITOR_PROVIDERS else "none"
    return data


def save_editor_settings(db: Session, payload: dict) -> dict:
    data = default_editor_settings()
    data.update(payload)
    data["provider"] = data.get("provider") if data.get("provider") in EDITOR_PROVIDERS else "none"
    data["onlyoffice_url"] = (data.get("onlyoffice_url") or "").strip().rstrip("/")
    data["collabora_url"] = (data.get("collabora_url") or "").strip().rstrip("/")

    row = db.query(AppSetting).filter(AppSetting.key == EDITOR_SETTING_KEY).first()
    if not row:
        row = AppSetting(key=EDITOR_SETTING_KEY)
        db.add(row)
    row.value = json.dumps(data)
    db.commit()
    return data


def get_engagement_bin_retention_days(db: Session, default: int = 30) -> int:
    row = db.query(AppSetting).filter(AppSetting.key == ENGAGEMENT_BIN_RETENTION_DAYS_KEY).first()
    if not row or not row.value:
        return default
    try:
        value = int(row.value)
    except (TypeError, ValueError):
        return default
    return min(90, max(7, value))


def save_engagement_bin_retention_days(db: Session, days: int) -> int:
    value = min(90, max(7, int(days)))
    row = db.query(AppSetting).filter(AppSetting.key == ENGAGEMENT_BIN_RETENTION_DAYS_KEY).first()
    if not row:
        row = AppSetting(key=ENGAGEMENT_BIN_RETENTION_DAYS_KEY)
        db.add(row)
    row.value = str(value)
    db.commit()
    return value


def default_firm_profile() -> dict:
    return {
        "firm_name": "Specentra & Associates",
        "frn": None,
        "pan": None,
        "gstin": None,
        "contact_email": None,
        "phone": None,
        "address": None,
        "fy_start_month": 4,
        "partners": [],
        "signatories": [],
        "letterhead_note": None,
        "logo_data_url": None,
        "logo_name": None,
        "logo_mime_type": None,
        "logo_size_bytes": None,
        "last_saved_by": None,
        "last_saved_at": None,
    }


def get_firm_profile(db: Session) -> dict:
    data = default_firm_profile()
    row = db.query(AppSetting).filter(AppSetting.key == FIRM_PROFILE_KEY).first()
    if row and row.value:
        try:
            saved = json.loads(row.value)
            if isinstance(saved, dict):
                data.update(saved)
        except json.JSONDecodeError:
            pass
    return data


def save_firm_profile(db: Session, payload: dict, actor_name: str) -> dict:
    data = default_firm_profile()
    data.update(payload)
    data["last_saved_by"] = actor_name
    data["last_saved_at"] = datetime.utcnow().isoformat()
    row = db.query(AppSetting).filter(AppSetting.key == FIRM_PROFILE_KEY).first()
    if not row:
        row = AppSetting(key=FIRM_PROFILE_KEY)
        db.add(row)
    row.value = json.dumps(data)
    db.commit()
    return data
