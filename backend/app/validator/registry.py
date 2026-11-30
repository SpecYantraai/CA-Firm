from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from .types import ValidationIssue


RuleFunc = Callable[[dict[str, Any], Any], list[ValidationIssue]]


@dataclass(frozen=True)
class RuleDefinition:
    rule_id: str
    artifact_types: tuple[str, ...]
    layer: str
    mode: str
    func: RuleFunc


_RULES: list[RuleDefinition] = []


def register_rule(rule_id: str, artifact_types: tuple[str, ...], layer: str, mode: str = "all"):
    def decorator(func: RuleFunc) -> RuleFunc:
        _RULES.append(
            RuleDefinition(
                rule_id=rule_id,
                artifact_types=artifact_types,
                layer=layer,
                mode=mode,
                func=func,
            )
        )
        return func

    return decorator


def iter_rules(artifact_type: str, mode: str) -> list[RuleDefinition]:
    return [
        rule
        for rule in _RULES
        if artifact_type in rule.artifact_types and rule.mode in {"all", mode}
    ]
