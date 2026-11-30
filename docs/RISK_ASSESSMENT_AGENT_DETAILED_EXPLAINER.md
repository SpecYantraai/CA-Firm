# Risk Assessment Agent — Detailed Explainer

## 1. Why this document exists
This is a shareable, practical explainer of the Risk Assessment Agent in Specentra AMS.
Use it to:
- onboard new team members,
- explain architecture to stakeholders,
- continue implementation in a new environment,
- align product, engineering and audit-domain expectations.

It covers both:
- what the agent does functionally, and
- what has been implemented so far in this codebase.

---

## 2. What the Risk Assessment Agent is
The Risk Assessment Agent is a CA-supervised workflow that helps produce a reviewable risk/control matrix for an engagement.

Design intent:
- Knowledge base first (firm intelligence and standard patterns)
- LLM supplements gaps (not a full blind generation path when KB exists)
- CA remains final authority (edit/review/approve gate)

The approved result is saved to Section 2000 (planning) as a versioned working paper artifact.

---

## 3. Core principles

1. CA sovereignty
- Agent suggests.
- CA reviews, edits and approves.
- Final output is gate-controlled.

2. Deterministic where possible
- Parsing, materiality, thresholds and candidate generation are deterministic steps before model inference.

3. KB-first retrieval
- Match industry + MCOTABD in knowledge base.
- Use LLM only for unmatched areas.

4. Safe persistence and collaboration
- Engagement-scoped draft state is persisted.
- Optimistic revision checks prevent silent overwrite.

5. Source preservation
- Original supplied agent runtime is kept under vendor path and invoked through a bridge process.

---

## 4. End-to-end workflow (7 steps)

1. Engagement Details
- Inputs: legal status, client type, industry, products/services, auditor risk notes.

2. Financial Statements Upload
- Accepted: Excel/Word statements.
- Parsed into normalized financial context.

3. Materiality
- Turnover / Assets / PBT inputs.
- Benchmark + percentage + final figure + mandatory justification.

4. Thresholds
- Rounded materiality.
- PM and CTM percentages and computed amounts.

5. Scope (MCOTABD + TVT)
- Confirm final MCOTABD list.
- Provide transaction counts to derive TVT per account.

6. Risk Engine Run
- KB retrieval and LLM supplementation.
- Produces risk rows, source labels, counters and status.

7. Gate Review and Approval
- Reviewer edits risk rows.
- Approval writes final JSON working paper into Section 2000.
- Export route returns final RCM payload.

---

## 5. Technical architecture (current)

```mermaid
flowchart TD
  UI[React Risk Agent Workspace] --> API[FastAPI risk_agent endpoints]
  API --> SVC[risk_agent service state/persistence]
  SVC --> BRIDGE[agent_bridge worker.py]
  BRIDGE --> VENDOR[backend/vendor/ams_ra runtime]
  VENDOR --> KB[Knowledge Base xlsx]
  VENDOR --> LLM[Provider API: NVIDIA/OpenAI/Anthropic]

  API --> DB[(MySQL: risk_assessment_sessions + app_settings)]
  API --> FS[(FILE_STORAGE_PATH/risk-agent)]
```

Primary integration paths:
- API orchestration: `backend/app/api/v1/endpoints/risk_agent.py`
- Persistence/session helpers: `backend/app/services/risk_agent.py`
- Isolated vendor execution: `backend/agent_bridge/worker.py`
- Original vendor runtime: `backend/vendor/ams_ra/`

---

## 6. Data and state model

### 6.1 Session-level persisted state
For each engagement, the system keeps:
- `step`
- `stage` (`draft`, `running`, `complete`, `approved`, `failed`)
- `context` (all agent inputs/outputs)
- `documents`
- `financials`
- `parsed_fs`
- `candidates`
- `review_rows`
- `error`

### 6.2 Artifact version envelope (implemented)
A lightweight version envelope is now tracked in session state:
- `engagement_context`
- `planning_context` (placeholder status until planning integration)
- `a1_draft`

Each artifact carries:
- `version`
- `status`
- `updated_at`

This is groundwork for stricter spec-driven artifact contracts.

---

## 7. API surface summary (risk agent)

Base route:
- `/engagements/{engagement_id}/risk-agent`

Key operations:
- `GET /.../risk-agent` -> load persisted assessment state
- `POST /.../details`
- `POST /.../financials`
- `POST /.../materiality`
- `POST /.../thresholds`
- `POST /.../scope`
- `POST /.../run`
- `POST /.../review`
- `POST /.../approve`
- `GET /.../export`
- `POST /.../reset`

Admin model/KB config:
- `GET /settings/ai-agents`
- `PUT /settings/ai-agents`
- `POST /settings/ai-agents/test`
- `POST /agents/risk-assessment/knowledge-base`

---

## 8. LLM/provider behavior

Supported providers:
- NVIDIA
- OpenAI
- Anthropic
- OpenAI-compatible endpoints

Runtime behavior:
- Backend stores encrypted key + model config in app settings.
- Bridge injects runtime provider env before invoking vendor engine.
- Connection test checks provider connectivity without running a full agent pass.

Current validated provider setup in this environment:
- Provider: NVIDIA
- Base URL: `https://integrate.api.nvidia.com/v1`
- Model: `nvidia/nemotron-3.5-lightning-30b-a3b`

Proxy note:
- Provider calls require proxy env vars in this environment.
- See migration runbook for exact values and commands.

---

## 9. What has been done so far (implementation log)

1. Integration baseline and tests
- Risk agent integration tests run and pass.
- End-to-end workflow validation exists in test suite.

2. POC vs vendor alignment analysis
- Compared standalone `ams-ra-poc` against `backend/vendor/ams_ra`.
- Decision: vendor path is canonical implementation source.
- Captured in `docs/AMS_RA_PORTING_MATRIX.md`.

3. Bridge model default alignment
- Updated bridge default NVIDIA model to match vendor defaults.
- Avoids model drift between bridge and vendor runtime.

4. Session artifact envelope + transition hardening
- Added artifact envelope helpers in service layer.
- Added stage transition checks around run/review flow.
- Added artifact status/version bumps during details/financials/materiality/thresholds/scope/run/review/approve lifecycle.

5. Environment migration documentation
- Added environment transfer + restart runbook:
  - `docs/ENVIRONMENT_MIGRATION_RUNBOOK.md`

6. NVIDIA key setup and connectivity
- Saved NVIDIA key in encrypted app settings.
- Verified `configuration` reports key configured.
- Verified provider connection test succeeds when proxy is set.

---

## 10. Current local repo state (important before zipping)

As of this document creation, local working tree contains uncommitted changes.
This is expected if work is in progress.

Changed/new files include:
- `README.md`
- `backend/agent_bridge/worker.py`
- `backend/app/api/v1/endpoints/risk_agent.py`
- `backend/app/services/risk_agent.py`
- `docs/AMS_RA_PORTING_MATRIX.md`
- `docs/ENVIRONMENT_MIGRATION_RUNBOOK.md`
- `docs/RISK_ASSESSMENT_AGENT_DETAILED_EXPLAINER.md` (this file)

Before sharing zip to another environment, commit your latest intended changes.

---

## 11. How to continue work in next environment

1. Restore code + DB + uploads.
2. Start backend and frontend.
3. Run health check.
4. Validate AI-agent config and provider test.
5. Run risk-agent tests.
6. Resume from open items below.

Use:
- `docs/ENVIRONMENT_MIGRATION_RUNBOOK.md` for exact commands.

---

## 12. Open items / next engineering priorities

1. Planning context integration
- Replace placeholder `planning_context` with real producer/validator.

2. Contract tests for artifact envelope
- Verify version/status transitions and event trail deterministically.

3. Guardrail completion
- Align remaining backend validations with handoff guardrail expectations.

4. Drift cleanup
- Decide archival/removal strategy for duplicate standalone POC folders to reduce confusion.

5. Operational hardening
- Add startup diagnostics for provider/key/proxy readiness.

---

## 13. Suggested stakeholder talking points

When explaining to non-implementation stakeholders:

- "This is not an auto-approval AI; CA always remains approver."
- "The system starts from firm knowledge and uses LLM as gap filler, not as first source."
- "The process is persisted and revision-safe for collaboration."
- "Approval creates an auditable planning artifact in Section 2000."
- "We have already validated this path with integration tests and provider connectivity checks."

---

## 14. Related documents
- `README.md`
- `docs/RISK_ASSESSMENT_INTEGRATION.md`
- `docs/AMS_RA_PORTING_MATRIX.md`
- `docs/ENVIRONMENT_MIGRATION_RUNBOOK.md`

---

## 15. One-line summary
The Risk Assessment Agent is now a KB-first, CA-governed, persisted workflow integrated into AMS with tested API flow, encrypted model config, versioned artifact envelope foundation, and environment migration guidance ready for handoff.
