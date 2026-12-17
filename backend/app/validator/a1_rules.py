from __future__ import annotations

from typing import Any

from .contracts import ContractError, JsonContract
from .types import Severity, ValidationIssue


A1_RULESET_VERSION = "1.0.0"

ALLOWED_A1_OUTPUT_KEYS = {
    "materiality_assumptions",
    "thresholds",
    "mcotabd_candidates",
    "risk_register",
    "evidence_sources",
    "rule_version",
    "generated_at",
}


def _mk_issue(rule_id: str, code: str, message: str, path: str = "") -> ValidationIssue:
    return ValidationIssue(
        rule_id=rule_id,
        severity=Severity.ERROR,
        code=code,
        message=message,
        path=path,
    )


def validate_a1_output(payload: Any) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []

    try:
        obj = JsonContract.require_object(payload, "$")
        JsonContract.reject_extra_keys(obj, ALLOWED_A1_OUTPUT_KEYS, "$")
        JsonContract.require_keys(
            obj,
            {
                "materiality_assumptions",
                "thresholds",
                "mcotabd_candidates",
                "risk_register",
                "evidence_sources",
                "rule_version",
                "generated_at",
            },
            "$",
        )
    except ContractError as e:
        return [_mk_issue("G-01", e.code, e.message, "$")]

    # G-05: ruleset version must match current validator version.
    if obj.get("rule_version") != A1_RULESET_VERSION:
        issues.append(
            _mk_issue(
                "G-05",
                "rule_version_mismatch",
                f"rule_version must be {A1_RULESET_VERSION}",
                "$.rule_version",
            )
        )

    # G-03/G-04: evidence_sources must be typed and non-empty references.
    try:
        evidence_sources = JsonContract.require_array(obj.get("evidence_sources"), "$.evidence_sources")
        if not evidence_sources:
            issues.append(
                _mk_issue(
                    "G-03",
                    "evidence_required",
                    "At least one evidence source is required",
                    "$.evidence_sources",
                )
            )
        for idx, source in enumerate(evidence_sources):
            try:
                JsonContract.validate_evidence_source(source, f"$.evidence_sources[{idx}]")
            except ContractError as e:
                issues.append(_mk_issue("G-03", e.code, e.message, f"$.evidence_sources[{idx}]"))
    except ContractError as e:
        issues.append(_mk_issue("G-03", e.code, e.message, "$.evidence_sources"))

    # G-08: thresholds sanity.
    try:
        thresholds = JsonContract.require_object(obj.get("thresholds"), "$.thresholds")
        JsonContract.require_keys(thresholds, {"overall_materiality", "performance_materiality"}, "$.thresholds")
        om = JsonContract.require_number(thresholds.get("overall_materiality"), "$.thresholds.overall_materiality")
        pm = JsonContract.require_number(thresholds.get("performance_materiality"), "$.thresholds.performance_materiality")
        if om <= 0 or pm <= 0:
            issues.append(
                _mk_issue(
                    "G-08",
                    "materiality_positive_required",
                    "Materiality values must be > 0",
                    "$.thresholds",
                )
            )
        if pm > om:
            issues.append(
                _mk_issue(
                    "G-08",
                    "pm_exceeds_om",
                    "performance_materiality cannot exceed overall_materiality",
                    "$.thresholds.performance_materiality",
                )
            )
    except ContractError as e:
        issues.append(_mk_issue("G-08", e.code, e.message, "$.thresholds"))

    # G-10: risk register required fields and no null severity/likelihood/response.
    try:
        risk_register = JsonContract.require_array(obj.get("risk_register"), "$.risk_register")
        for idx, item in enumerate(risk_register):
            path = f"$.risk_register[{idx}]"
            try:
                risk = JsonContract.require_object(item, path)
                JsonContract.require_keys(
                    risk,
                    {"id", "title", "severity", "likelihood", "response"},
                    path,
                )
                for key in ("id", "title", "severity", "likelihood", "response"):
                    JsonContract.require_non_empty_string(risk.get(key), f"{path}.{key}")
            except ContractError as e:
                issues.append(_mk_issue("G-10", e.code, e.message, path))
    except ContractError as e:
        issues.append(_mk_issue("G-10", e.code, e.message, "$.risk_register"))

    # G-12: MCOTABD uniqueness by account.
    try:
        candidates = JsonContract.require_array(obj.get("mcotabd_candidates"), "$.mcotabd_candidates")
        seen_accounts: set[str] = set()
        for idx, item in enumerate(candidates):
            path = f"$.mcotabd_candidates[{idx}]"
            try:
                c = JsonContract.require_object(item, path)
                JsonContract.require_keys(c, {"account", "value", "source", "above_pm"}, path)
                account = JsonContract.require_non_empty_string(c.get("account"), f"{path}.account").lower()
                if account in seen_accounts:
                    issues.append(
                        _mk_issue(
                            "G-12",
                            "duplicate_account",
                            "Duplicate MCOTABD account",
                            f"{path}.account",
                        )
                    )
                seen_accounts.add(account)
            except ContractError as e:
                issues.append(_mk_issue("G-12", e.code, e.message, path))
    except ContractError as e:
        issues.append(_mk_issue("G-12", e.code, e.message, "$.mcotabd_candidates"))

    return issues
