# AMS RA Porting Matrix

## Scope
This matrix compares three sources:
- `ams-ra-poc` (standalone prototype)
- `backend/vendor/ams_ra` (integrated agent package used by backend)
- `backend` risk-agent API/session flow

## Canonical Source Decision
- Canonical implementation: `backend/vendor/ams_ra`
- Reason: it already includes structured financial parsing, threshold operations, and API-facing bridge operations consumed by backend tests.
- `ams-ra-poc` remains a reference for UX ideas and prompt behavior, not the source of truth.

## File-Level Alignment

| Area | `ams-ra-poc` | `backend/vendor/ams_ra` | Decision |
|---|---|---|---|
| prompts (`l1`, `l2`, `ra-supplement`) | same | same | keep as-is |
| `agents/base_agent.py` | same | same | keep as-is |
| `utils/document_parser.py` | same | same | keep as-is |
| `utils/knowledge_base.py` | same | same | keep as-is |
| `agents/risk_assessment_agent.py` | older run flow | newer flow (uses UI-confirmed materiality context) | keep vendor |
| `utils/materiality.py` | older base | newer flexible benchmark logic | keep vendor |
| `llm/client.py` | model defaults differ | integrated defaults | keep vendor |
| `app.py` | Streamlit POC UI | integrated package runtime support | keep vendor |
| `requirements.txt` | differs | aligned to backend agent bridge expectations | keep vendor |

## Integration Gaps Closed In Backend (this change)
- Added artifact version envelope in risk-session state:
  - `engagement_context`
  - `planning_context` (placeholder as unavailable)
  - `a1_draft`
- Added centralized stage checks for transitions before run/review.
- Added artifact status/version bumps at key transitions:
  - details/financials/materiality/thresholds/scope
  - run start
  - run completion/failure
  - review save
  - approve
- Aligned NVIDIA default model in bridge worker to vendor default.

## Remaining Follow-up
- Introduce explicit `planning_context` producer/validator when planning agent is integrated.
- Add contract tests for artifact envelope fields and transition audit trail.
- Decide whether to archive or remove duplicated nested `ams-ra-poc/ams-ra-poc` folder to avoid drift.
