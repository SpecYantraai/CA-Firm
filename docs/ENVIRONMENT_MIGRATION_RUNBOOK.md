# Specentra AMS Environment Migration Runbook

## Purpose
Use this runbook when zipping this project and restoring it in another machine/environment.
It documents what to copy, what to configure, and how to verify the app and Risk Assessment Agent.

## Repository Snapshot (2026-11-18)
- Branch: `main`
- Last pushed commit: `f95614d`
- Local uncommitted changes present:
  - `backend/agent_bridge/worker.py`
  - `backend/app/api/v1/endpoints/risk_agent.py`
  - `backend/app/services/risk_agent.py`
  - `docs/AMS_RA_PORTING_MATRIX.md` (new)
- Canonical agent implementation source: `backend/vendor/ams_ra`
- Standalone POC (`../ams-ra-poc`) is reference only.

## What Must Be Migrated

### 1. Source code
Copy the entire repo folder:
- `CA-Firm-main/CA-Firm-main`

### 2. Backend runtime storage
Copy backend uploads and generated files (if you need existing data/session continuity):
- `backend/uploads/`

Important paths used by Risk Agent runtime:
- `FILE_STORAGE_PATH/risk-agent/knowledge_base.xlsx`
- `FILE_STORAGE_PATH/risk-agent/<engagement-id>/...`

### 3. Database
The app state is in MySQL (`specentra` DB). Without DB backup/restore, users/engagements/drafts/settings will be lost.

Backup command example:
```powershell
mysqldump -u specentra -p --databases specentra > specentra_backup.sql
```

Restore example:
```powershell
mysql -u specentra -p < specentra_backup.sql
```

### 4. Secrets and environment
Do not commit secrets. Recreate on target environment:
- `backend/.env`
- frontend env (if used): `frontend-build/.env`
- AI provider keys via Admin UI/API settings (recommended)

## Prerequisites on Target Environment
- Windows or Linux environment capable of running:
  - Python 3.12.x
  - Node.js 20+
  - MySQL 8+
- Network access to model provider endpoint(s)

## Backend Setup (Target)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: -r requirements.txt
```

Create `backend/.env` from example and set at least:
- `DATABASE_URL`
- `SECRET_KEY`
- `FILE_STORAGE_PATH`
- `ALLOWED_ORIGINS`

Start backend:
```powershell
.\.venv\Scripts\python.exe -m uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

Health check:
```powershell
Invoke-WebRequest -UseBasicParsing http://localhost:8000/api/health
```

## Frontend Setup (Target)
```powershell
cd frontend-build
npm.cmd ci
npm.cmd run dev -- --host 0.0.0.0 --port 5173
```

## AI Agent Model Configuration (NVIDIA)
Configure from Admin UI (recommended) or API.

Expected working values:
- Provider: `nvidia`
- Base URL: `https://integrate.api.nvidia.com/v1`
- Model: `nvidia/nemotron-3.5-lightning-30b-a3b`
- Timeout: `60`

Note: API keys are encrypted and stored in DB key `ai_agent_model_settings`.

## Proxy Requirements (Important)
In this environment, NVIDIA connection works only when proxy is set.

Current working session variables:
```powershell
$env:HTTP_PROXY='http://10.194.10.21:3128'
$env:HTTPS_PROXY='http://10.194.10.21:3128'
$env:NO_PROXY='localhost,127.0.0.1,.otxlab.net,10.0.0.0/8'
```

Persistent user-level variables (optional):
```powershell
setx HTTP_PROXY  "http://10.194.10.21:3128"
setx HTTPS_PROXY "http://10.194.10.21:3128"
setx NO_PROXY    "localhost,127.0.0.1,.otxlab.net,10.0.0.0/8"
```

## Risk Agent Connectivity Verification
Run from `backend/`:
```powershell
.\.venv\Scripts\python.exe -c "from app.services import risk_agent as bridge; import json; print(json.dumps(bridge.call_agent('configuration'), ensure_ascii=True))"
```

Provider test:
```powershell
.\.venv\Scripts\python.exe -c "from app.services import risk_agent as bridge; import json; print(json.dumps(bridge.call_agent('test_connection'), ensure_ascii=True))"
```

Expected success shape:
```json
{"connected": true, "model_listed": true}
```

## Test and Validation Checklist

### Backend tests
```powershell
cd backend
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_risk_agent.py
```

Expected: `OK` (5 tests).

### Manual smoke
1. Login at frontend.
2. Open an engagement.
3. Open Risk Assessment Agent.
4. Ensure KB loaded and provider key configured.
5. Run through details -> upload -> materiality -> thresholds -> scope -> run.
6. Verify review and approval flow.

## Default Local Credentials (seed)
- Admin: `admin@specentra.com` / `Admin@123`
- Partner: `partner@specentra.com` / `Partner@123`

Change these in non-dev environments.

## Current Integration Notes
- Artifact envelope has been introduced in risk session state:
  - `engagement_context`
  - `planning_context` (placeholder)
  - `a1_draft`
- Stage transition checks were tightened around run/review lifecycle.
- NVIDIA default model in bridge worker aligned to vendor defaults.

## Recommended Commit Before Migration
Before zipping/moving, commit current local changes:
```powershell
git add backend/agent_bridge/worker.py backend/app/api/v1/endpoints/risk_agent.py backend/app/services/risk_agent.py docs/AMS_RA_PORTING_MATRIX.md docs/ENVIRONMENT_MIGRATION_RUNBOOK.md
git commit -m "docs: add migration runbook and risk-agent integration updates"
```

Then zip and transfer the repo + DB backup + uploads.

## Continue Work Plan After Restore
1. Start backend/frontend.
2. Verify `/api/health`.
3. Verify agent `configuration` and `test_connection`.
4. Run risk agent tests.
5. Resume feature work from risk-agent files and `docs/AMS_RA_PORTING_MATRIX.md`.
