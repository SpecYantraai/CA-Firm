from __future__ import annotations

from typing import Any, Mapping


ALLOWED_EVIDENCE_SOURCE_TYPES = {
    "tb",
    "lead_schedule",
    "financial_statement",
    "gl",
    "subledger",
    "manual_upload",
}


class ContractError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class JsonContract:
    """Strict contract checker for dict/list/primitive JSON structures."""

    @staticmethod
    def require_object(value: Any, path: str) -> dict[str, Any]:
        if not isinstance(value, dict):
            raise ContractError("type_object_required", f"{path or '$'} must be an object")
        return value

    @staticmethod
    def require_array(value: Any, path: str) -> list[Any]:
        if not isinstance(value, list):
            raise ContractError("type_array_required", f"{path or '$'} must be an array")
        return value

    @staticmethod
    def reject_extra_keys(obj: Mapping[str, Any], allowed: set[str], path: str) -> None:
        extras = [k for k in obj.keys() if k not in allowed]
        if extras:
            extras_str = ", ".join(sorted(extras))
            raise ContractError("extra_keys", f"Unexpected keys at {path or '$'}: {extras_str}")

    @staticmethod
    def require_keys(obj: Mapping[str, Any], required: set[str], path: str) -> None:
        missing = [k for k in required if k not in obj]
        if missing:
            missing_str = ", ".join(sorted(missing))
            raise ContractError("missing_keys", f"Missing required keys at {path or '$'}: {missing_str}")

    @staticmethod
    def require_non_empty_string(value: Any, path: str) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ContractError("non_empty_string", f"{path or '$'} must be a non-empty string")
        return value.strip()

    @staticmethod
    def require_number(value: Any, path: str) -> float:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ContractError("number_required", f"{path or '$'} must be a number")
        return float(value)

    @staticmethod
    def validate_evidence_source(value: Any, path: str) -> dict[str, Any]:
        source = JsonContract.require_object(value, path)
        JsonContract.require_keys(source, {"type", "reference"}, path)
        JsonContract.reject_extra_keys(source, {"type", "reference"}, path)
        source_type = JsonContract.require_non_empty_string(source.get("type"), f"{path}.type")
        if source_type not in ALLOWED_EVIDENCE_SOURCE_TYPES:
            allowed = ", ".join(sorted(ALLOWED_EVIDENCE_SOURCE_TYPES))
            raise ContractError(
                "invalid_evidence_source_type",
                f"{path}.type must be one of: {allowed}",
            )
        JsonContract.require_non_empty_string(source.get("reference"), f"{path}.reference")
        return source
