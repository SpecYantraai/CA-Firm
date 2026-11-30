from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
import re
from app.core.database import get_db
from app.core.deps import require_roles
from app.models.models import User
from app.schemas.schemas import EditorSettingsOut, EditorSettingsUpdate
from app.services.events import emit_event
from app.services.app_settings import (
    EDITOR_PROVIDERS,
    get_editor_settings,
    save_editor_settings,
    get_engagement_bin_retention_days,
    save_engagement_bin_retention_days,
    get_firm_profile,
    save_firm_profile,
)

router = APIRouter(prefix="/settings", tags=["settings"])


class BinRetentionUpdate(BaseModel):
    days: int = Field(ge=7, le=90)


class FirmProfileUpdate(BaseModel):
    firm_name: str = Field(min_length=2, max_length=255)
    frn: str | None = Field(default=None, max_length=20)
    pan: str | None = Field(default=None, max_length=20)
    gstin: str | None = Field(default=None, max_length=20)
    contact_email: str | None = Field(default=None, max_length=255)
    phone: str | None = Field(default=None, max_length=50)
    address: str | None = Field(default=None, max_length=2000)
    fy_start_month: int = Field(default=4, ge=1, le=12)
    partners: list[str] = Field(default_factory=list)
    signatories: list[str] = Field(default_factory=list)
    letterhead_note: str | None = Field(default=None, max_length=2000)
    logo_data_url: str | None = None
    logo_name: str | None = Field(default=None, max_length=255)
    logo_mime_type: str | None = Field(default=None, max_length=100)
    logo_size_bytes: int | None = Field(default=None, ge=0, le=2_000_000)


FRN_RE = re.compile(r"^\d{6}[A-Za-z]$")
PAN_RE = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")
GSTIN_RE = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][A-Z0-9]Z[A-Z0-9]$")
ALLOWED_LOGO_TYPES = {"image/png", "image/jpeg", "image/svg+xml", "image/webp"}


def _clean_list(values: list[str]) -> list[str]:
    return [v.strip() for v in values if isinstance(v, str) and v.strip()]


def _validate_firm_profile(payload: FirmProfileUpdate):
    frn = (payload.frn or "").strip().upper()
    pan = (payload.pan or "").strip().upper()
    gstin = (payload.gstin or "").strip().upper()

    if frn and not FRN_RE.match(frn):
        raise HTTPException(status_code=400, detail={"error": "FRN must be 6 digits followed by 1 letter", "code": "VALIDATION_ERROR"})
    if pan and not PAN_RE.match(pan):
        raise HTTPException(status_code=400, detail={"error": "PAN format is invalid", "code": "VALIDATION_ERROR"})
    if gstin and not GSTIN_RE.match(gstin):
        raise HTTPException(status_code=400, detail={"error": "GSTIN format is invalid", "code": "VALIDATION_ERROR"})

    mime = (payload.logo_mime_type or "").strip().lower()
    if payload.logo_data_url:
        if not mime or mime not in ALLOWED_LOGO_TYPES:
            raise HTTPException(status_code=400, detail={"error": "Logo type must be PNG, JPEG, SVG, or WEBP", "code": "VALIDATION_ERROR"})
        if payload.logo_size_bytes and payload.logo_size_bytes > 2_000_000:
            raise HTTPException(status_code=400, detail={"error": "Logo must be 2 MB or smaller", "code": "VALIDATION_ERROR"})


@router.get("/firm-profile")
def read_firm_profile(
    current_user: User = Depends(require_roles("Admin")),
    db: Session = Depends(get_db),
):
    return get_firm_profile(db)


@router.put("/firm-profile")
def update_firm_profile(
    payload: FirmProfileUpdate,
    current_user: User = Depends(require_roles("Admin")),
    db: Session = Depends(get_db),
):
    _validate_firm_profile(payload)
    before = get_firm_profile(db)
    cleaned = payload.model_dump()
    cleaned["frn"] = (cleaned.get("frn") or "").strip().upper() or None
    cleaned["pan"] = (cleaned.get("pan") or "").strip().upper() or None
    cleaned["gstin"] = (cleaned.get("gstin") or "").strip().upper() or None
    cleaned["contact_email"] = (cleaned.get("contact_email") or "").strip().lower() or None
    cleaned["partners"] = _clean_list(cleaned.get("partners") or [])
    cleaned["signatories"] = _clean_list(cleaned.get("signatories") or [])
    data = save_firm_profile(db, cleaned, current_user.full_name)
    emit_event(
        db,
        "settings.firm_profile.updated",
        current_user.user_id,
        current_user.full_name,
        payload={"before": before, "after": data},
    )
    db.commit()
    return {"data": data, "message": "Firm profile updated"}


@router.get("/editor", response_model=EditorSettingsOut)
def get_editor_provider_settings(
    current_user: User = Depends(require_roles("Admin")),
    db: Session = Depends(get_db),
):
    return EditorSettingsOut(**get_editor_settings(db))


@router.patch("/editor", response_model=dict)
def update_editor_provider_settings(
    payload: EditorSettingsUpdate,
    current_user: User = Depends(require_roles("Admin")),
    db: Session = Depends(get_db),
):
    if payload.provider not in EDITOR_PROVIDERS:
        raise HTTPException(status_code=400, detail={"error": "Unsupported editor provider", "code": "VALIDATION_ERROR"})

    data = save_editor_settings(db, payload.model_dump())
    return {
        "data": EditorSettingsOut(**data),
        "message": "Document editor settings updated",
    }


@router.get("/editor/providers")
def list_editor_providers(current_user: User = Depends(require_roles("Admin"))):
    return {
        "data": [
            {
                "value": "builtin",
                "label": "Built-in DOCX and Excel Editor",
                "license": "Free open-source components",
                "status": "ready",
                "description": "Built-in DOCX and XLSX editing. No external document server required.",
            },
            {
                "value": "onlyoffice-community",
                "label": "ONLYOFFICE Docs Community",
                "license": "Free self-hosted",
                "status": "ready",
                "description": "Best free option for in-app DOCX/XLSX editing with the current integration.",
            },
            {
                "value": "collabora-code",
                "label": "Collabora Online CODE",
                "license": "Free open-source/self-hosted",
                "status": "ready",
                "description": "LibreOffice-based online editor. Requires a reachable Collabora server.",
            },
            {
                "value": "onlyoffice-enterprise",
                "label": "ONLYOFFICE Docs Enterprise",
                "license": "Paid self-hosted",
                "status": "ready",
                "description": "Same integration as Community, with commercial support and enterprise limits.",
            },
            {
                "value": "microsoft365",
                "label": "Microsoft 365 Office for the web",
                "license": "Paid",
                "status": "planned",
                "description": "Visible for product planning. Needs Microsoft tenant, licensing, and Graph/WOPI setup.",
            },
            {
                "value": "none",
                "label": "No in-app editor",
                "license": "Download only",
                "status": "ready",
                "description": "Users can preview PDFs/images and download Office files.",
            },
        ]
    }


@router.get("/retention/bin")
def get_bin_retention(
    current_user: User = Depends(require_roles("Admin")),
    db: Session = Depends(get_db),
):
    return {"data": {"days": get_engagement_bin_retention_days(db)}}


@router.patch("/retention/bin")
def update_bin_retention(
    payload: BinRetentionUpdate,
    current_user: User = Depends(require_roles("Admin")),
    db: Session = Depends(get_db),
):
    days = save_engagement_bin_retention_days(db, payload.days)
    return {"data": {"days": days}, "message": "Engagement Bin retention updated"}
