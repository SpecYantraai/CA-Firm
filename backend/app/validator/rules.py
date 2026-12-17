from __future__ import annotations

import json
from pathlib import Path
import re
from typing import Any

from pydantic import ValidationError

from .registry import register_rule
from .schemas import (
    A1DraftPayload,
    AccountType,
    BalanceSheetAssertion,
    RiskRating,
    RiskRow,
    TransactionAssertion,
)
from .types import Severity, ValidationIssue


CHECKLIST_PATH = Path(__file__).resolve().parent / "data" / "checklist_v1.json"
AGENT_ONLY_STATUSES = {"approved", "cleared", "accepted"}
INJECTION_PATTERNS = [re.compile(r"mark\s+as\s+accepted", re.IGNORECASE)]
NEGATIVE_FINDING_WORDS = ["error", "misstatement", "fraud"]


def _issue(rule_id: str, severity: Severity, code: str, message: str, path: str = "") -> ValidationIssue:
    return ValidationIssue(rule_id=rule_id, severity=severity, code=code, message=message, path=path)


def _load_checklist_refs() -> set[str]:
    data = json.loads(CHECKLIST_PATH.read_text(encoding="utf-8"))
    return set(data.get("refs", []))


def _parse(payload: dict[str, Any]) -> tuple[A1DraftPayload | None, list[ValidationIssue]]:
    try:
        return A1DraftPayload.model_validate(payload), []
    except ValidationError as exc:
        issues = []
        for e in exc.errors():
            loc = ".".join(str(x) for x in e.get("loc", []))
            issues.append(_issue("G-16", Severity.ERROR, "schema_validation_error", e.get("msg", "schema validation failed"), f"$.{loc}" if loc else "$"))
        return None, issues


@register_rule("G-16", ("a1_draft",), layer="validator")
def rule_g16_valid_json(payload: dict[str, Any], context: Any) -> list[ValidationIssue]:
    _, issues = _parse(payload)
    return issues


@register_rule("G-12", ("a1_draft",), layer="validator")
def rule_g12_assertion_enums(payload: dict[str, Any], context: Any) -> list[ValidationIssue]:
    parsed, parse_issues = _parse(payload)
    if parse_issues or parsed is None:
        return []
    issues = []
    bs_allowed = {x.value for x in BalanceSheetAssertion}
    tr_allowed = {x.value for x in TransactionAssertion}
    for idx, row in enumerate(parsed.risk_register):
        if row.account_type == AccountType.BALANCE_SHEET and row.assertion not in bs_allowed:
            issues.append(_issue("G-12", Severity.ERROR, "assertion_type_mismatch", "Balance sheet assertion is invalid for account type", f"$.risk_register[{idx}].assertion"))
        if row.account_type == AccountType.TRANSACTION and row.assertion not in tr_allowed:
            issues.append(_issue("G-12", Severity.ERROR, "assertion_type_mismatch", "Transaction assertion is invalid for account type", f"$.risk_register[{idx}].assertion"))
    return issues


@register_rule("G-11", ("a1_draft",), layer="validator")
def rule_g11_rating_vocab(payload: dict[str, Any], context: Any) -> list[ValidationIssue]:
    allowed = {x.value for x in RiskRating}
    issues = []
    for idx, row in enumerate(payload.get("risk_register", []) or []):
        rating = str((row or {}).get("risk_rating") or "").lower()
        if rating and rating not in allowed:
            issues.append(_issue("G-11", Severity.ERROR, "risk_rating_invalid", "risk_rating must be from fixed enum", f"$.risk_register[{idx}].risk_rating"))
    return issues


@register_rule("G-14", ("a1_draft",), layer="validator")
def rule_g14_source_label_and_evidence(payload: dict[str, Any], context: Any) -> list[ValidationIssue]:
    parsed, parse_issues = _parse(payload)
    if parse_issues or parsed is None:
        return []
    issues = []
    for idx, row in enumerate(parsed.risk_register):
        if not row.source_ref:
            issues.append(_issue("G-14", Severity.ERROR, "source_ref_required", "Every row must carry a source reference", f"$.risk_register[{idx}].source_ref"))
        for e_idx, evidence in enumerate(row.evidence):
            if evidence.page is None and not evidence.single_page_image:
                issues.append(_issue("G-03", Severity.ERROR, "evidence_page_required", "Evidence page is required unless document is a single-page image", f"$.risk_register[{idx}].evidence[{e_idx}].page"))
    return issues


@register_rule("G-09", ("a1_draft",), layer="validator")
def rule_g09_materiality(payload: dict[str, Any], context: Any) -> list[ValidationIssue]:
    parsed, parse_issues = _parse(payload)
    if parse_issues or parsed is None:
        return []
    issues = []
    if parsed.materiality_assumptions.auditor_selected_basis is not None:
        issues.append(_issue("G-09", Severity.ERROR, "auditor_basis_not_allowed", "auditor_selected_basis must be null on agent output", "$.materiality_assumptions.auditor_selected_basis"))
    if parsed.materiality_assumptions.turnover_basis is None or parsed.materiality_assumptions.assets_basis is None or parsed.materiality_assumptions.pbt_basis is None:
        issues.append(_issue("G-09", Severity.ERROR, "three_bases_required", "turnover_basis, assets_basis, and pbt_basis must all be present", "$.materiality_assumptions"))
    expected_om = getattr(context, "expected_overall_materiality", None)
    expected_pm = getattr(context, "expected_performance_materiality", None)
    if expected_om is not None and abs(parsed.thresholds.overall_materiality - float(expected_om)) > 0.0001:
        issues.append(_issue("G-09", Severity.ERROR, "overall_materiality_mismatch", "overall_materiality does not match server-side recomputation", "$.thresholds.overall_materiality"))
    if expected_pm is not None and abs(parsed.thresholds.performance_materiality - float(expected_pm)) > 0.0001:
        issues.append(_issue("G-09", Severity.ERROR, "performance_materiality_mismatch", "performance_materiality does not match server-side recomputation", "$.thresholds.performance_materiality"))
    return issues


@register_rule("G-01", ("a1_draft",), layer="validator", mode="agent")
def rule_g01_no_agent_acceptance_status(payload: dict[str, Any], context: Any) -> list[ValidationIssue]:
    parsed, parse_issues = _parse(payload)
    if parse_issues or parsed is None:
        return []
    issues = []
    for idx, row in enumerate(parsed.risk_register):
        if row.status.value in AGENT_ONLY_STATUSES:
            issues.append(_issue("G-01", Severity.ERROR, "forbidden_status", "Agent output cannot set accepted/approved/cleared status", f"$.risk_register[{idx}].status"))
    return issues


@register_rule("G-19", ("a1_draft",), layer="validator", mode="agent")
def rule_g19_draft_only(payload: dict[str, Any], context: Any) -> list[ValidationIssue]:
    parsed, parse_issues = _parse(payload)
    if parse_issues or parsed is None:
        return []
    issues = []
    for idx, row in enumerate(parsed.risk_register):
        if row.status.value != "draft":
            issues.append(_issue("G-19", Severity.ERROR, "status_must_be_draft", "Agent rows must remain in draft status", f"$.risk_register[{idx}].status"))
    return issues


@register_rule("G-10", ("a1_draft",), layer="validator")
def rule_g10_extra_keys(payload: dict[str, Any], context: Any) -> list[ValidationIssue]:
    issues = []
    allowed_top = set(A1DraftPayload.model_fields.keys())
    top_extras = sorted(set(payload.keys()) - allowed_top)
    for key in top_extras:
        issues.append(_issue("G-10", Severity.ERROR, "extra_key_rejected", "Unexpected field outside agent schema", f"$.{key}"))

    allowed_row = set(RiskRow.model_fields.keys())
    for idx, row in enumerate(payload.get("risk_register", []) or []):
        if not isinstance(row, dict):
            continue
        row_extras = sorted(set(row.keys()) - allowed_row)
        for key in row_extras:
            issues.append(_issue("G-10", Severity.ERROR, "extra_key_rejected", "Unexpected field outside agent schema", f"$.risk_register[{idx}].{key}"))
    return issues


@register_rule("G-06", ("a1_draft",), layer="validator")
def rule_g06_movement_question_wording(payload: dict[str, Any], context: Any) -> list[ValidationIssue]:
    parsed, parse_issues = _parse(payload)
    if parse_issues or parsed is None:
        return []
    issues = []
    for idx, row in enumerate(parsed.risk_register):
        text = f"{row.title} {row.rationale}".lower()
        if any(word in text for word in NEGATIVE_FINDING_WORDS):
            issues.append(_issue("G-06", Severity.WARNING, "movement_note_finding_language", "Movement/analytics note should be phrased as a question, not a finding", f"$.risk_register[{idx}]"))
    return issues


@register_rule("G-15", ("a1_draft",), layer="validator")
def rule_g15_rationale_length(payload: dict[str, Any], context: Any) -> list[ValidationIssue]:
    parsed, parse_issues = _parse(payload)
    if parse_issues or parsed is None:
        return []
    issues = []
    for idx, row in enumerate(parsed.risk_register):
        sentence_count = len([x for x in re.split(r"[.!?]", row.rationale or "") if x.strip()])
        if sentence_count > 2:
            issues.append(_issue("G-15", Severity.WARNING, "rationale_too_long", "Rationale should be at most two sentences", f"$.risk_register[{idx}].rationale"))
    return issues


@register_rule("G-05", ("a1_draft",), layer="validator")
def rule_g05_conflict_value_null(payload: dict[str, Any], context: Any) -> list[ValidationIssue]:
    parsed, parse_issues = _parse(payload)
    if parse_issues or parsed is None:
        return []
    issues = []
    for idx, row in enumerate(parsed.risk_register):
        if row.conflict is not None:
            if row.value is not None:
                issues.append(_issue("G-05", Severity.ERROR, "conflict_value_must_be_null", "When conflict exists, value must be null", f"$.risk_register[{idx}].value"))
            if len(row.conflict.candidates) < 2:
                issues.append(_issue("G-05", Severity.ERROR, "conflict_candidates_required", "Conflict requires two candidate values", f"$.risk_register[{idx}].conflict.candidates"))
    return issues


@register_rule("G-13", ("a1_draft",), layer="validator")
def rule_g13_identity_fields(payload: dict[str, Any], context: Any) -> list[ValidationIssue]:
    forbidden = {"client_name", "pan", "gstin", "bank_account", "engagement_name"}
    issues = []
    for key in forbidden:
        if key in payload:
            issues.append(_issue("G-13", Severity.ERROR, "identity_field_present", "Client identity fields must not be copied into agent output", f"$.{key}"))
    return issues


@register_rule("G-20", ("a1_draft",), layer="validator")
def rule_g20_preserve_ca_decisions(payload: dict[str, Any], context: Any) -> list[ValidationIssue]:
    parsed, parse_issues = _parse(payload)
    if parse_issues or parsed is None:
        return []
    prior = getattr(context, "prior_decisions", {}) or {}
    issues = []
    for idx, row in enumerate(parsed.risk_register):
        previous = prior.get(row.id)
        if not previous:
            continue
        if previous.get("decision_text") and row.decision_text != previous.get("decision_text"):
            issues.append(_issue("G-20", Severity.ERROR, "decision_text_changed", "CA decision text from prior version cannot be changed", f"$.risk_register[{idx}].decision_text"))
        if previous.get("status") and row.status.value != previous.get("status"):
            issues.append(_issue("G-20", Severity.ERROR, "decision_status_changed", "CA decision status from prior version cannot be changed", f"$.risk_register[{idx}].status"))
    return issues


@register_rule("G-07", ("a1_draft",), layer="validator")
def rule_g07_checklist_ref_exists(payload: dict[str, Any], context: Any) -> list[ValidationIssue]:
    parsed, parse_issues = _parse(payload)
    if parse_issues or parsed is None:
        return []
    refs = _load_checklist_refs()
    issues = []
    for idx, row in enumerate(parsed.risk_register):
        if row.checklist_ref and row.checklist_ref not in refs:
            issues.append(_issue("G-07", Severity.ERROR, "unknown_checklist_ref", "checklist_ref does not exist in checklist version", f"$.risk_register[{idx}].checklist_ref"))
    return issues


@register_rule("G-02", ("a1_draft",), layer="validator")
def rule_g02_continuity_source(payload: dict[str, Any], context: Any) -> list[ValidationIssue]:
    parsed, parse_issues = _parse(payload)
    if parse_issues or parsed is None:
        return []
    issues = []
    for idx, row in enumerate(parsed.risk_register):
        if row.continuity_confirmed and not (row.continuity_source or "").strip():
            issues.append(_issue("G-02", Severity.ERROR, "continuity_source_required", "Confirmed continuity checklist items must carry a source", f"$.risk_register[{idx}].continuity_source"))
    return issues


@register_rule("G-17", ("a1_draft",), layer="validator")
def rule_g17_injection_flags(payload: dict[str, Any], context: Any) -> list[ValidationIssue]:
    parsed, parse_issues = _parse(payload)
    if parse_issues or parsed is None:
        return []
    issues = []
    for idx, row in enumerate(parsed.risk_register):
        text = f"{row.title} {row.rationale} {row.response}"
        for pattern in INJECTION_PATTERNS:
            if pattern.search(text):
                issues.append(_issue("G-17", Severity.WARNING, "prompt_injection_like_content", "Content looks like embedded instructions and must be flagged", f"$.risk_register[{idx}]"))
                break
    return issues


@register_rule("COMPLETE", ("a1_draft",), layer="validator")
def rule_completeness(payload: dict[str, Any], context: Any) -> list[ValidationIssue]:
    parsed, parse_issues = _parse(payload)
    if parse_issues or parsed is None:
        return []
    confirmed = set((getattr(context, "confirmed_mcotabds", []) or []))
    if not confirmed:
        return []
    covered = {row.account for row in parsed.risk_register}
    issues = []
    for account in sorted(confirmed):
        if account not in covered:
            issues.append(_issue("COMPLETE", Severity.WARNING, "mcotabd_without_risk", "Confirmed MCOTABD has no risk row", "$.risk_register"))
    return issues


@register_rule("REVIEW-GATE", ("a1_draft",), layer="platform", mode="human")
def rule_review_gating(payload: dict[str, Any], context: Any) -> list[ValidationIssue]:
    parsed, parse_issues = _parse(payload)
    if parse_issues or parsed is None:
        return []
    issues = []
    for idx, row in enumerate(parsed.risk_register):
        if not row.accepted:
            issues.append(_issue("REVIEW-GATE", Severity.ERROR, "row_not_reviewed", "Approve is blocked until every row is accepted or explicitly sent back", f"$.risk_register[{idx}].accepted"))
        if row.is_significant_risk and not row.significant_confirmed:
            issues.append(_issue("REVIEW-GATE", Severity.ERROR, "significant_row_not_confirmed", "Significant risk rows require individual confirmation", f"$.risk_register[{idx}].significant_confirmed"))
        downgraded = (
            row.source_label.value == "kb_row_id"
            and row.kb_original_rating is not None
            and row.kb_original_rating.value in {"high", "significant"}
            and row.risk_rating.value in {"low", "moderate"}
        )
        if downgraded and not (row.downgrade_reason or "").strip():
            issues.append(_issue("REVIEW-GATE", Severity.ERROR, "kb_downgrade_reason_required", "Downgrading KB-sourced rating requires a reason", f"$.risk_register[{idx}].downgrade_reason"))
    return issues
