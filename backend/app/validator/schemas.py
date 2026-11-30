from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


class AccountType(str, Enum):
    BALANCE_SHEET = "balance_sheet"
    TRANSACTION = "transaction"


class BalanceSheetAssertion(str, Enum):
    RIGHTS_OBLIGATIONS = "Rights/Obligations"
    EXISTENCE = "Existence"
    COMPLETENESS = "Completeness"
    VALUATION = "Valuation"
    PRESENTATION = "Presentation"


class TransactionAssertion(str, Enum):
    OCCURRENCE = "Occurrence"
    ACCURACY = "Accuracy"
    COMPLETENESS = "Completeness"
    CUTOFF = "Cut-off"
    CLASSIFICATION = "Classification"
    PRESENTATION = "Presentation"


class RiskRating(str, Enum):
    LOW = "low"
    MODERATE = "moderate"
    HIGH = "high"
    SIGNIFICANT = "significant"


class RowStatus(str, Enum):
    DRAFT = "draft"
    ACCEPTED = "accepted"
    APPROVED = "approved"
    CLEARED = "cleared"


class SourceType(str, Enum):
    KB_ROW_ID = "kb_row_id"
    LLM_SUPPLEMENTED = "llm_supplemented"
    DETERMINISTIC = "deterministic"


class EvidenceSourceType(str, Enum):
    TB = "tb"
    LEAD_SCHEDULE = "lead_schedule"
    FINANCIAL_STATEMENT = "financial_statement"
    GL = "gl"
    SUBLEDGER = "subledger"
    MANUAL_UPLOAD = "manual_upload"


class MaterialityAssumptions(BaseModel):
    model_config = ConfigDict(extra="forbid")
    auditor_selected_basis: str | None = None
    turnover_basis: float | None = None
    assets_basis: float | None = None
    pbt_basis: float | None = None
    effective_figure: float | None = None
    justification: str | None = None


class Thresholds(BaseModel):
    model_config = ConfigDict(extra="forbid")
    overall_materiality: float = Field(gt=0)
    performance_materiality: float = Field(gt=0)
    ctm: float | None = Field(default=None, gt=0)


class Evidence(BaseModel):
    model_config = ConfigDict(extra="forbid")
    document: str
    page: int | None = None
    single_page_image: bool = False


class ConflictCandidate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: str
    value: float | str


class ConflictInfo(BaseModel):
    model_config = ConfigDict(extra="forbid")
    candidates: list[ConflictCandidate] = Field(min_length=2)


class RiskRow(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    account: str
    account_type: AccountType
    assertion: str
    title: str
    rationale: str = ""
    source_label: SourceType
    source_ref: str | None = None
    evidence: list[Evidence] = Field(default_factory=list)
    risk_rating: RiskRating = RiskRating.MODERATE
    kb_original_rating: RiskRating | None = None
    status: RowStatus = RowStatus.DRAFT
    response: str
    checklist_ref: str | None = None
    continuity_confirmed: bool = False
    continuity_source: str | None = None
    value: float | None = None
    conflict: ConflictInfo | None = None
    decision_text: str | None = None
    is_significant_risk: bool = False
    accepted: bool = False
    significant_confirmed: bool = False
    downgrade_reason: str | None = None

    @field_validator("assertion")
    @classmethod
    def assertion_non_empty(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("assertion must not be empty")
        return value


class McotabdCandidate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    account: str
    value: float
    source: str
    above_pm: bool


class EvidenceSource(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: EvidenceSourceType
    reference: str


class A1DraftPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    materiality_assumptions: MaterialityAssumptions
    thresholds: Thresholds
    mcotabd_candidates: list[McotabdCandidate]
    risk_register: list[RiskRow]
    evidence_sources: list[EvidenceSource]
    rule_version: str
    generated_at: str


def schema_json() -> dict[str, Any]:
    return A1DraftPayload.model_json_schema()
