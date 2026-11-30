"""AMS persistence and process transport; no risk calculation logic lives here."""
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import uuid

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from app.core.config import settings
from app.models.models import RiskAssessmentSession, User
from app.validator import validate_artifact
from app.validator.engine import ValidationContext

BACKEND = Path(__file__).resolve().parents[2]
VENDOR = BACKEND / "vendor" / "ams_ra"

PAN_RE = re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b")
GSTIN_RE = re.compile(r"\b[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][A-Z0-9][A-Z0-9]Z[A-Z0-9]\b")
BANK_RE = re.compile(r"\b\d{9,18}\b")


def _utc_now_iso():
    return datetime.now(timezone.utc).isoformat()


def ensure_artifacts(state):
    artifacts = state.setdefault("artifacts", {})
    defaults = {
        "engagement_context": {"version": 1, "status": "draft", "updated_at": _utc_now_iso()},
        "planning_context": {"version": 0, "status": "unavailable", "updated_at": None},
        "a1_draft": {"version": 0, "status": "not_started", "updated_at": None},
    }
    for name, value in defaults.items():
        current = artifacts.get(name) or {}
        artifacts[name] = {
            "version": int(current.get("version", value["version"])),
            "status": current.get("status", value["status"]),
            "updated_at": current.get("updated_at", value["updated_at"]),
        }
    return artifacts


def append_event_trail(state, event_type, details=None):
    trail = state.setdefault("event_trail", [])
    trail.append(
        {
            "event_id": len(trail) + 1,
            "event_type": event_type,
            "at": _utc_now_iso(),
            "details": details or {},
        }
    )


def redaction_hook(payload, pii_map=None):
    """Bridge-boundary redaction hook with reversible token map behind feature flag."""
    if not settings.RISK_AGENT_REDACTION_ENABLED:
        return payload, {}, []

    pii_map = pii_map or {}
    replacements = []

    def token_for(kind, value):
        key = f"{kind}:{value}"
        if key not in pii_map:
            pii_map[key] = f"<{kind}_{len(pii_map) + 1}>"
        return pii_map[key]

    def redact_string(value):
        original = value
        for pattern, kind in ((PAN_RE, "PAN"), (GSTIN_RE, "GSTIN"), (BANK_RE, "BANK")):
            value = pattern.sub(lambda m: token_for(kind, m.group(0)), value)
        if value != original:
            replacements.append({"kind": "regex", "before": original, "after": value})
        return value

    def walk(item):
        if isinstance(item, dict):
            return {k: walk(v) for k, v in item.items()}
        if isinstance(item, list):
            return [walk(v) for v in item]
        if isinstance(item, str):
            return redact_string(item)
        return item

    redacted = walk(payload)
    client_name = str(payload.get("client_name") or "").strip() if isinstance(payload, dict) else ""
    if client_name and isinstance(redacted, dict):
        token = token_for("CLIENT_NAME", client_name)

        def replace_client(item):
            if isinstance(item, dict):
                return {k: replace_client(v) for k, v in item.items()}
            if isinstance(item, list):
                return [replace_client(v) for v in item]
            if isinstance(item, str):
                return item.replace(client_name, token)
            return item

        redacted = replace_client(redacted)
        replacements.append({"kind": "client_name", "before": client_name, "after": token})
    return redacted, pii_map, replacements


def canonical_hash(payload):
    serialized = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def normalize_assertion(raw):
    text = str(raw or "").strip()
    lowered = text.lower()
    if "rights" in lowered:
        return "Rights/Obligations"
    if "exist" in lowered:
        return "Existence"
    if "valu" in lowered:
        return "Valuation"
    if "occur" in lowered:
        return "Occurrence"
    if "accur" in lowered:
        return "Accuracy"
    if "cut" in lowered:
        return "Cut-off"
    if "class" in lowered:
        return "Classification"
    if "present" in lowered:
        return "Presentation"
    if "complete" in lowered:
        return "Completeness"
    return "Occurrence"


def build_a1_artifact(result, generated_at=None):
    rcm_rows = result.get("rcm_rows", []) or []
    materiality_src = result.get("materiality", {}) or {}
    thresholds_src = result.get("thresholds", {}) or {}
    overall_materiality = thresholds_src.get("rounded_materiality")
    performance_materiality = thresholds_src.get("pm")
    if overall_materiality is None:
        overall_materiality = materiality_src.get("effective_figure") or materiality_src.get("ca_approved_figure")

    evidence_sources = []
    seen_refs = set()
    candidate_map = {}
    for row in rcm_rows:
        source_name = str(row.get("source") or "").strip().lower() or "manual_upload"
        source_type = "lead_schedule" if source_name in {"kb", "knowledge_base"} else "manual_upload"
        source_label = "kb_row_id" if source_name in {"kb", "knowledge_base"} else "llm_supplemented"
        reference = str(row.get("mcotabd") or row.get("mcotabd_confirmed") or "").strip()
        key = (source_type, reference)
        if reference and key not in seen_refs:
            seen_refs.add(key)
            evidence_sources.append({"type": source_type, "reference": reference})
        if reference and reference.lower() not in candidate_map:
            candidate_map[reference.lower()] = {
                "account": reference,
                "value": 0,
                "source": str(row.get("source") or "").strip() or "unknown",
                "above_pm": True,
            }

    return {
        "materiality_assumptions": {
            "auditor_selected_basis": materiality_src.get("auditor_selected_basis"),
            "turnover_basis": materiality_src.get("turnover_figure"),
            "assets_basis": materiality_src.get("assets_figure"),
            "pbt_basis": materiality_src.get("pbt_figure"),
            "effective_figure": materiality_src.get("effective_figure") or overall_materiality,
            "justification": materiality_src.get("ca_justification") or "",
        },
        "thresholds": {
            "overall_materiality": overall_materiality,
            "performance_materiality": performance_materiality,
        },
        "mcotabd_candidates": list(candidate_map.values()),
        "risk_register": [
            {
                "id": f"R-{idx + 1}",
                "account": str(row.get("mcotabd") or row.get("mcotabd_confirmed") or "").strip() or "Unknown",
                "account_type": (
                    "balance_sheet"
                    if normalize_assertion(row.get("assertion")) in {"Rights/Obligations", "Existence", "Valuation"}
                    else "transaction"
                ),
                "assertion": normalize_assertion(row.get("assertion")),
                "title": str(row.get("risk") or "").strip(),
                "rationale": str(row.get("driven_by_auditor_notes") or ""),
                "source_label": "kb_row_id" if str(row.get("source") or "").strip().lower() in {"kb", "knowledge_base"} else "llm_supplemented",
                "source_ref": str(row.get("mcotabd") or row.get("mcotabd_confirmed") or "").strip() or "row_ref",
                "evidence": [],
                "risk_rating": str(row.get("risk_rating") or "moderate").lower(),
                "kb_original_rating": (
                    str(row.get("kb_original_rating")).lower()
                    if row.get("kb_original_rating") is not None
                    else None
                ),
                "status": str(row.get("status") or "draft").lower(),
                "response": (
                    str(row.get("sp") or "").strip()
                    or " | ".join(str(x).strip() for x in (row.get("procedures") or []) if str(x).strip())
                    or "Documented in RCM"
                ),
                "checklist_ref": row.get("checklist_ref"),
                "continuity_confirmed": bool(row.get("continuity_confirmed", False)),
                "continuity_source": row.get("continuity_source"),
                "value": row.get("value"),
                "conflict": row.get("conflict"),
                "decision_text": row.get("decision_text"),
                "is_significant_risk": bool(row.get("is_significant_risk", False)),
                "accepted": bool(row.get("accepted", False)),
                "significant_confirmed": bool(row.get("significant_confirmed", False)),
                "downgrade_reason": row.get("downgrade_reason"),
            }
            for idx, row in enumerate(rcm_rows)
            if str(row.get("risk") or "").strip()
        ],
        "evidence_sources": evidence_sources,
        "rule_version": "1.0.0",
        "generated_at": generated_at or result.get("a1_generated_at") or _utc_now_iso(),
    }


def validate_a1_or_raise(artifact, engagement_id, state, mode="agent"):
    thresholds = ((state or {}).get("context") or {}).get("thresholds", {})
    prior = ((state or {}).get("prior_decisions") or {})
    validation = validate_artifact(
        "a1_draft",
        artifact,
        ValidationContext(
            artifact_type="a1_draft",
            mode=mode,
            engagement_id=engagement_id,
            expected_overall_materiality=thresholds.get("rounded_materiality"),
            expected_performance_materiality=thresholds.get("pm"),
            confirmed_mcotabds=((state or {}).get("context") or {}).get("confirmed_mcotabds", []),
            prior_decisions=prior,
        ),
    )
    if validation.ok:
        return validation
    msg = "; ".join(
        f"{issue.rule_id}:{issue.code}:{issue.path or '$'}:{issue.message}"
        for issue in validation.errors
    )
    raise RuntimeError(f"A1 validation failed: {msg}")


def bump_artifact(state, name, status):
    artifact = ensure_artifacts(state)[name]
    artifact["version"] += 1
    artifact["status"] = status
    artifact["updated_at"] = _utc_now_iso()


def require_stage(state, allowed, message):
    if state.get("stage") not in allowed:
        raise HTTPException(400, message)


def storage_root():
    root = Path(settings.FILE_STORAGE_PATH).resolve() / "risk-agent"
    root.mkdir(parents=True, exist_ok=True)
    return root


def call_agent(operation, data=None, knowledge_base_path=None, model_configuration=None):
    if operation in {"configuration", "run", "test_connection"} and model_configuration is None:
        from app.services.agent_model_settings import load_runtime_settings
        model_configuration = load_runtime_settings()
    runtime_kb = storage_root() / "knowledge_base.xlsx"
    request = {"operation": operation, "data": data or {},
               "model_configuration": model_configuration,
               "knowledge_base_path": str(knowledge_base_path or (runtime_kb if runtime_kb.exists() else VENDOR / "data" / "knowledge_base.xlsx"))}
    try:
        result = subprocess.run(
            [sys.executable, str(BACKEND / "agent_bridge" / "worker.py")],
            input=json.dumps(request), capture_output=True, text=True, encoding="utf-8",
            cwd=str(VENDOR), timeout=600 if operation == "run" else 120,
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        if result.returncode:
            raise RuntimeError("The agent process could not start. Install backend requirements-agent.txt in the backend Python environment.")
        response = json.loads(result.stdout)
        if not response["ok"]:
            raise RuntimeError(response["error"])
        return response["data"]
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("The agent timed out. Your saved inputs are retained; you can retry.") from exc


def initial_state(engagement):
    state = {"step": 1, "stage": "draft", "context": {"engagement_id": engagement.engagement_id,
            "client_name": engagement.client_name, "financial_year": engagement.financial_year},
            "documents": [], "financials": {}, "parsed_fs": None, "candidates": [],
        "review_rows": [], "error": None, "trace": {"runs": []}, "event_trail": []}
    ensure_artifacts(state)
    append_event_trail(state, "session.initialized", {"stage": "draft"})
    return state


def get_session(db, engagement_id):
    return db.get(RiskAssessmentSession, engagement_id)


def load_state(db, engagement):
    session = get_session(db, engagement.engagement_id)
    return deepcopy(session.state) if session else initial_state(engagement)


def public_session(db, engagement):
    session = get_session(db, engagement.engagement_id)
    state = deepcopy(session.state) if session else initial_state(engagement)
    ensure_artifacts(state)
    if interrupted_run(state):
        state.update(stage="failed", error="The previous risk engine run was interrupted. Your inputs are saved; re-run the engine.")
    state["context"].pop("document_paths", None)
    for document in state["documents"]:
        document.pop("path", None)
    return {"revision": session.revision if session else 0, "state": state,
            "updated_at": session.updated_at.isoformat() if session and session.updated_at else None}


def check_revision(db, engagement_id, expected):
    session = get_session(db, engagement_id)
    if (session.revision if session else 0) != expected:
        raise HTTPException(409, "This assessment was updated by another user. Reload before saving.")
    if session and session.state.get("stage") == "running" and not interrupted_run(session.state):
        raise HTTPException(409, "The risk engine is running. Wait for it to finish.")


def interrupted_run(state):
    if state.get("stage") != "running":
        return False
    try:
        started = datetime.fromisoformat(state["run_started_at"])
        return (datetime.now(timezone.utc) - started).total_seconds() > 660
    except (KeyError, ValueError, TypeError):
        return True


def save_state(db, engagement_id, state, expected, actor_id):
    if expected == 0:
        db.add(RiskAssessmentSession(engagement_id=engagement_id, revision=1, state=state, updated_by=actor_id))
        try:
            db.flush()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "This assessment was updated by another user. Reload before saving.")
    else:
        count = db.query(RiskAssessmentSession).filter(
            RiskAssessmentSession.engagement_id == engagement_id,
            RiskAssessmentSession.revision == expected,
        ).update({"state": state, "revision": expected + 1, "updated_by": actor_id}, synchronize_session=False)
        if not count:
            db.rollback()
            raise HTTPException(409, "This assessment was updated by another user. Reload before saving.")


def invalidate_result(state):
    state.update(stage="draft", review_rows=[], error=None)
    artifact = ensure_artifacts(state)["a1_draft"]
    artifact["status"] = "not_started"
    artifact["updated_at"] = _utc_now_iso()
    for key in ("rcm_rows", "errors", "status", "kb_match", "kb_row_count", "llm_row_count", "unmatched_mcotabds"):
        state["context"].pop(key, None)
    for key in ("a1_payload_hash", "a1_generated_at", "a1_validation"):
        state["context"].pop(key, None)
    state.pop("approval", None)
    state.pop("quarantine", None)
    append_event_trail(state, "a1.invalidated", {})


def group_risks(rows):
    grouped = {}
    for row in rows:
        mcotabd = row.get("mcotabd") or row.get("mcotabd_confirmed", "")
        key = f"{mcotabd}||{row.get('assertion', '')}||{row.get('risk', '')}"
        if key not in grouped:
            grouped[key] = {"key": key, "mcotabd": mcotabd,
                "assertion": row.get("assertion", ""), "risk": row.get("risk", ""),
                "controls": [], "procedures": [], "source": row.get("source", ""),
                "driven_by_auditor_notes": row.get("driven_by_auditor_notes", False)}
        for source, target in (("ca", "controls"), ("sp", "procedures")):
            value = row.get(source, "")
            if value and value not in grouped[key][target]:
                grouped[key][target].append(value)
    return list(grouped.values())


def validate_review_rows_or_raise(state, engagement_id):
    review_rows = []
    for row in state.get("review_rows", []):
        review_rows.append(
            {
                "mcotabd": row.get("mcotabd", ""),
                "assertion": row.get("assertion", "Occurrence"),
                "risk": row.get("risk", ""),
                "sp": " | ".join(row.get("procedures", []) or []),
                "source": row.get("source", "llm_generated"),
                "risk_rating": row.get("risk_rating", "moderate"),
                "continuity_confirmed": row.get("continuity_confirmed", False),
                "continuity_source": row.get("continuity_source"),
                "checklist_ref": row.get("checklist_ref"),
                "is_significant_risk": row.get("is_significant_risk", False),
                "accepted": row.get("accepted", False),
                "significant_confirmed": row.get("significant_confirmed", False),
                "downgrade_reason": row.get("downgrade_reason"),
                "decision_text": row.get("decision_text"),
                "source_ref": row.get("mcotabd", "row_ref"),
            }
        )
    artifact = build_a1_artifact(
        {
            "rcm_rows": review_rows,
            "thresholds": state.get("context", {}).get("thresholds", {}),
            "materiality": state.get("context", {}).get("materiality", {}),
        },
        generated_at=state.get("context", {}).get("a1_generated_at"),
    )
    return validate_a1_or_raise(artifact, engagement_id, state, mode="human")


def require_traceability_or_raise(state):
    runs = state.get("trace", {}).get("runs", [])
    if not runs:
        raise RuntimeError("G-22 traceability missing: no recorded run metadata")
    latest = runs[-1]
    required = [
        "run_id",
        "prompt_version",
        "model_id",
        "provider",
        "input_hash",
        "kb_version",
        "validator_ruleset_version",
        "latency_ms",
        "validation",
    ]
    missing = [key for key in required if key not in latest or latest.get(key) in (None, "")]
    if missing:
        raise RuntimeError(f"G-22 traceability missing required fields: {', '.join(missing)}")


def execute_run(engagement_id, revision, actor_id, actor_name):
    from app.core.database import SessionLocal
    from app.services.events import emit_event
    with SessionLocal() as db:
        session = get_session(db, engagement_id)
        if not session or session.revision != revision:
            return
        state = deepcopy(session.state)
        try:
            attempts = []
            max_attempts = 2
            result = None
            validation = None
            artifact_generated_at = _utc_now_iso()
            run_id = str(uuid.uuid4())
            run_started = datetime.now(timezone.utc)
            provider_cfg = call_agent("configuration")
            redaction_map = {}
            redaction_changes = []

            for attempt in range(1, max_attempts + 1):
                outbound_payload, redaction_map, redaction_changes = redaction_hook(deepcopy(state["context"]), redaction_map)
                result = call_agent("run", outbound_payload)
                if not isinstance(result, dict):
                    attempts.append({"attempt": attempt, "error": "non_json_output"})
                    if attempt >= max_attempts:
                        raise RuntimeError("A1 validation failed: G-16:non_json_output:$:Artifact payload must be a JSON object")
                    continue
                if result.get("errors"):
                    attempts.append({"attempt": attempt, "error": result["errors"][-1]["error"]})
                    continue
                artifact = build_a1_artifact(result, generated_at=artifact_generated_at)
                try:
                    validation = validate_a1_or_raise(artifact, engagement_id, state, mode="agent")
                    break
                except Exception as exc:
                    attempts.append({"attempt": attempt, "error": str(exc)})
                    if attempt >= max_attempts:
                        raise

            if result is None:
                raise RuntimeError("The risk engine returned no result")

            state["context"] = result
            state["context"]["a1_generated_at"] = artifact_generated_at
            state["context"]["a1_validation"] = validation.to_dict() if validation else None
            state["context"]["run_attempts"] = attempts
            state["context"]["a1_payload_hash"] = canonical_hash(build_a1_artifact(result, generated_at=artifact_generated_at))
            trace = state.setdefault("trace", {})
            runs = trace.setdefault("runs", [])
            runs.append(
                {
                    "run_id": run_id,
                    "started_at": run_started.isoformat(),
                    "finished_at": datetime.now(timezone.utc).isoformat(),
                    "provider": provider_cfg.get("provider"),
                    "model_id": provider_cfg.get("model"),
                    "prompt_version": result.get("agent_version", "unknown"),
                    "kb_version": provider_cfg.get("knowledge_base", {}).get("source") or "unknown",
                    "validator_ruleset_version": "1.0.0",
                    "input_hash": canonical_hash(outbound_payload),
                    "latency_ms": int((datetime.now(timezone.utc) - run_started).total_seconds() * 1000),
                    "tokens": result.get("token_usage", {}),
                    "validation": validation.to_dict() if validation else None,
                    "redaction": {
                        "enabled": settings.RISK_AGENT_REDACTION_ENABLED,
                        "changes": redaction_changes,
                        "token_map": redaction_map,
                        "sent_payload": outbound_payload,
                    },
                }
            )
            state.update(stage="complete", error=None, review_rows=group_risks(result.get("rcm_rows", [])))
            state.pop("quarantine", None)
            bump_artifact(state, "a1_draft", "pending_review")
            append_event_trail(state, "a1.run.completed", {"run_id": run_id})

            from app.services import notifications as notification_service

            notification_service.create_notification(
                db,
                user_id=actor_id,
                event_type="risk_agent.completed",
                category="agent",
                title="Risk engine run completed",
                message="The risk assessment run has completed. Proceed to gate review.",
                engagement_id=engagement_id,
                action_url=f"/engagements/{engagement_id}",
                needs_action=False,
                payload={"stage": "complete", "run_id": run_id},
            )

            reviewers = notification_service.engagement_recipient_ids(
                db,
                engagement_id,
                include_privileged=True,
                exclude_user_ids=[actor_id],
            )
            for reviewer_id in reviewers:
                notification_service.create_notification(
                    db,
                    user_id=reviewer_id,
                    event_type="risk_agent.gate_pending",
                    category="review",
                    title="Gate review pending",
                    message="A risk assessment run is ready for CA gate review.",
                    engagement_id=engagement_id,
                    action_url=f"/engagements/{engagement_id}",
                    needs_action=True,
                    payload={"stage": "complete", "run_id": run_id},
                )
        except Exception as exc:
            state.update(stage="failed", error=str(exc))
            state["quarantine"] = {
                "status": "quarantined",
                "reason": str(exc),
                "at": _utc_now_iso(),
                "attempts": attempts if "attempts" in locals() else [],
                "rejected_payload": result if isinstance(result, dict) else None,
            }
            bump_artifact(state, "a1_draft", "failed")
            append_event_trail(state, "a1.run.failed", {"error": str(exc)})

            from app.services import notifications as notification_service

            notification_service.create_notification(
                db,
                user_id=actor_id,
                event_type="risk_agent.failed",
                category="agent",
                title="Risk engine run failed",
                message=str(exc),
                engagement_id=engagement_id,
                action_url=f"/engagements/{engagement_id}",
                needs_action=True,
                payload={"stage": "failed"},
            )

            admin_ids = [u.user_id for u in db.query(User).filter(User.is_active == True, User.role == "Admin").all() if u.user_id != actor_id]
            for admin_id in admin_ids:
                notification_service.create_notification(
                    db,
                    user_id=admin_id,
                    event_type="risk_agent.failed",
                    category="security",
                    title="Risk engine failure detected",
                    message=f"Run failure for engagement {engagement_id}: {exc}",
                    engagement_id=engagement_id,
                    action_url=f"/engagements/{engagement_id}",
                    needs_action=False,
                    payload={"stage": "failed"},
                )
        try:
            save_state(db, engagement_id, state, revision, actor_id)
        except HTTPException:
            return
        emit_event(db, "agent.risk.completed" if state["stage"] == "complete" else "agent.risk.failed",
                   actor_id, actor_name, engagement_id=engagement_id,
                   payload={"stage": state["stage"]})
        db.commit()
