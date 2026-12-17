from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from . import rules  # noqa: F401
from .registry import iter_rules
from .types import Severity
from .types import ValidationIssue, ValidationResult


@dataclass(frozen=True)
class ValidationContext:
    artifact_type: str
    mode: str = "agent"
    engagement_id: str | None = None
    session_id: str | None = None
    expected_overall_materiality: float | None = None
    expected_performance_materiality: float | None = None
    confirmed_mcotabds: list[str] | None = None
    prior_decisions: dict[str, dict[str, Any]] | None = None


def validate_artifact(artifact_type: str, payload: Any, context: ValidationContext | None = None) -> ValidationResult:
    errors: list[ValidationIssue] = []
    warnings: list[ValidationIssue] = []
    context = context or ValidationContext(artifact_type=artifact_type)

    if artifact_type != "a1_draft":
        errors.append(
            ValidationIssue(
                rule_id="G-01",
                severity=Severity.ERROR,
                code="unsupported_artifact_type",
                message=f"Unsupported artifact_type: {artifact_type}",
                path="$.artifact_type",
            )
        )
        return ValidationResult(ok=False, errors=errors, warnings=warnings)

    if not isinstance(payload, dict):
        errors.append(
            ValidationIssue(
                rule_id="G-16",
                severity=Severity.ERROR,
                code="non_json_payload",
                message="Artifact payload must be a JSON object",
                path="$",
            )
        )
        return ValidationResult(ok=False, errors=errors, warnings=warnings)

    for rule in iter_rules(artifact_type, context.mode):
        rule_issues = rule.func(payload, context)
        for issue in rule_issues:
            if issue.severity == Severity.ERROR:
                errors.append(issue)
            else:
                warnings.append(issue)

    return ValidationResult(ok=not errors, errors=errors, warnings=warnings)
