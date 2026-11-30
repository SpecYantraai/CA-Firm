# Agent Validator

## Purpose
The validator enforces non-bypassable guardrails for agent output before persistence. It is designed to run in-process now and be extracted later as a standalone service with the same interface.

## Architecture
- Module root: `backend/app/validator`
- Entry point: `validate_artifact(artifact_type, payload, context)` in `backend/app/validator/engine.py`
- Rule registry: `backend/app/validator/registry.py`
- Typed schema (strict, extra fields forbidden): `backend/app/validator/schemas.py`
- Rule implementations: `backend/app/validator/rules.py`
- Versioned checklist data: `backend/app/validator/data/checklist_v1.json`

## Interface
- `validate_artifact(artifact_type, payload, ValidationContext)` returns `ValidationResult`
- `ValidationResult`
  - `ok: bool`
  - `errors: ValidationIssue[]` (blocking)
  - `warnings: ValidationIssue[]` (non-blocking)
- `ValidationIssue`
  - `rule_id`
  - `severity`
  - `code`
  - `message`
  - `path`

## Mandatory Enforcement Points
- Run persistence choke point: `backend/app/services/risk_agent.py::execute_run`
  - Retry once on validation failure
  - Quarantine rejected payload and errors after second failure
  - No partial draft persistence
- Human review and approve paths: `backend/app/api/v1/endpoints/risk_agent.py`
  - `save_review` and `approve` both validate with `mode="human"`

## Rule Catalogue (A1)
- G-16: Strict JSON/schema validity (`test_G16_pass`, `test_G16_fail`)
- G-12: Assertion enum + account-type alignment (`test_G12_pass`, `test_G12_fail`)
- G-11: Rating vocabulary enum (`test_G11_pass`, `test_G11_fail`)
- G-14: Source labels/references per row (`test_G14_pass`, `test_G14_fail`)
- G-03: Evidence provenance/page requirements (`test_G03_pass`, `test_G03_fail`)
- G-09: Materiality basis restrictions and server-side parity (`test_G09_pass`, `test_G09_fail`)
- G-01: Agent cannot set accepted/approved/cleared (`test_G01_pass`, `test_G01_fail`)
- G-19: Agent rows must remain draft (`test_G19_pass`, `test_G19_fail`)
- G-10: Reject extra keys (`test_G10_pass`, `test_G10_fail`)
- G-06: Movement language warning (`test_G06_pass`, `test_G06_fail`)
- G-15: Rationale length warning (`test_G15_pass`, `test_G15_fail`)
- G-05: Conflict handling with null value and 2 candidates (`test_G05_pass`, `test_G05_fail`)
- G-13: Identity field-copy rejection (`test_G13_pass`, `test_G13_fail`)
- G-20: Preserve prior CA decisions (`test_G20_pass`, `test_G20_fail`)
- G-07: Checklist reference existence (`test_G07_pass`, `test_G07_fail`)
- G-02: Continuity confirmed requires source (`test_G02_pass`, `test_G02_fail`)
- G-17: Injection-like phrase flagging (`test_G17_pass`, `test_G17_fail`)
- COMPLETE: Deterministic completeness warning (`rule_completeness`)
- REVIEW-GATE: accepted/significant/downgrade gating (`save_review`/`approve` flow tests)

## Platform Guardrails
- G-18 stale upstream/version
  - Enforced by artifact envelope version check + revision check in run endpoint
  - Tests: `test_G18_pass`, `test_G18_fail`
- Approved-content immutability
  - Enforced by `a1_payload_hash` recomputation at approve
  - Test: `test_immutability_hash_blocks_tamper_after_review`
- G-21 gate endpoint authorization
  - Enforced by `require_roles` on approve/send-back
  - Tests: `test_G21_pass`, `test_G21_fail`
- Review gating
  - Enforced in validator `REVIEW-GATE` during review/approve
  - Tests: `test_approve_blocked_when_rows_unreviewed`, rule tests above
- G-22 traceability
  - Persisted per run: run_id, provider/model, prompt_version, input_hash, kb_version, validator version, latency, validation, redaction trace
  - Enforced on approve via `require_traceability_or_raise`
  - Tests: `test_G22_pass`, `test_G22_fail`
- G-23 model pinning
  - Enforced at run endpoint via `RISK_AGENT_ALLOWED_MODELS`
  - Tests: `test_G23_pass`, `test_G23_fail`
- Operational controls
  - Concurrent run lock + stage/running checks (`test_concurrent_run_rejected`)
  - Idempotency key on run request
  - Per-engagement daily cap
  - Existing upload type/size limits
- Kill switch
  - Enforced by `RISK_AGENT_ENABLED` in run endpoint

## Redaction Hook
- Bridge-boundary pre-call redaction implemented in `risk_agent.redaction_hook`
- Feature flag: `RISK_AGENT_REDACTION_ENABLED`
- Reversible token map and sent-payload trace persisted in run trace metadata

## Extending Rules
1. Add typed fields in `schemas.py` if needed.
2. Add a new `@register_rule(...)` function in `rules.py` with a unique guardrail ID.
3. Add pass/fail tests in `tests/test_validator_rules.py` (or platform tests if endpoint-level).
4. Ensure enforcement path has no bypass route.

## Ruleset Versioning
- Current ruleset version used by A1 artifact mapping: `1.0.0`
- Update when adding/removing breaking rules and document changes in release notes.

## Guardrail Matrix (G-01..G-23)
| Guardrail | Layer(s) | Status | Enforcement | Tests |
|---|---|---|---|---|
| G-01 | Validator + Platform | Implemented | Agent status prohibition in validator; human-only gate endpoints | `test_G01_pass/fail`, `test_G21_fail` |
| G-02 | Validator | Implemented | Continuity confirmed requires source | `test_G02_pass/fail` |
| G-03 | Validator | Implemented | Evidence page/source checks | `test_G03_pass/fail` |
| G-04 | Validator | Implemented | Source/evidence structure enforcement with page requirements | `test_G14_pass/fail`, `test_G03_pass/fail` |
| G-05 | Validator | Implemented | Conflict requires 2 candidates and null value | `test_G05_pass/fail` |
| G-06 | Validator (warn) | Implemented | Negative finding wording warning | `test_G06_pass/fail` |
| G-07 | Validator | Implemented | Checklist reference existence check | `test_G07_pass/fail` |
| G-08 | N/A for A1 scope | Not applicable | Not explicitly specified in current A1 implementation brief scope | no test |
| G-09 | Validator + Platform | Implemented | Materiality basis restrictions + server parity | `test_G09_pass/fail` |
| G-10 | Validator | Implemented | Extra keys rejected | `test_G10_pass/fail` |
| G-11 | Validator | Implemented | Rating vocabulary enum | `test_G11_pass/fail` |
| G-12 | Validator | Implemented | Assertion enum/type matching | `test_G12_pass/fail` |
| G-13 | Validator | Implemented | Identity field-copy rejection | `test_G13_pass/fail` |
| G-14 | Validator | Implemented | Source labels/refs per row | `test_G14_pass/fail` |
| G-15 | Validator (warn) | Implemented | Rationale sentence cap warning | `test_G15_pass/fail` |
| G-16 | Validator | Implemented | JSON/schema contract enforcement | `test_G16_pass/fail` |
| G-17 | Validator (warn) | Implemented | Prompt-injection-like content flagging | `test_G17_pass/fail` |
| G-18 | Platform | Implemented | stale_version 409 + revision lock | `test_G18_pass/fail` |
| G-19 | Validator | Implemented | Draft-only agent statuses | `test_G19_pass/fail` |
| G-20 | Validator | Implemented | CA decision preservation | `test_G20_pass/fail` |
| G-21 | Platform | Implemented | Role-gated approve/send-back endpoints | `test_G21_pass/fail` |
| G-22 | Platform + Process | Implemented | Required run trace metadata + approval gate | `test_G22_pass/fail` |
| G-23 | Platform | Implemented | Allowed model pinning list | `test_G23_pass/fail` |

## Open Items
- G-08 is out of current A1 scope and has no implementation/tests in this cycle.
