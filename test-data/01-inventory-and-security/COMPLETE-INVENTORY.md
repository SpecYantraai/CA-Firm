# Complete Ingress Inventory (Phase 0)

This document expands discovery to all requested surfaces.

## Legend
- Status: `Found`, `Not Found`, or `UI Placeholder Only`.
- Validator: endpoint inline checks, schema model, or none.

## File / Content Ingress Matrix

| Surface | Status | Screen / API Client | Backend Endpoint | Accepted Extensions / Input Type | Size Limit | MIME vs Extension Check | Validator Applied | Notes |
|---|---|---|---|---|---|---|---|---|
| Working papers upload (File Explorer) | Found | `UploadModal` via `wpApi.upload` | `POST /engagements/{engagement_id}/wps` | `.xlsx,.xls,.docx,.doc,.pdf,.jpg,.jpeg,.png,.csv,.zip` (allow-list) | Global 100 MB | Extension check only (`Path.suffix` vs allow-list) | Endpoint inline + `ALLOWED_EXTENSIONS` | No MIME sniffing / magic-byte check. |
| Working papers replace/version upload | Found | `WPDetailPanel` via `wpApi.replace` | `POST /wps/{wp_id}/replace` | Same allow-list as above | Global 100 MB | Extension check only | Endpoint inline + `ALLOWED_EXTENSIONS` | Creates new `FileVersion`. |
| Working papers version download | Found (egress only) | `wpApi.downloadVersion` | `GET /wps/{wp_id}/versions/{version}/download` | N/A | N/A | N/A | N/A | Not an ingress path. |
| Folder import | Not Found | No UI route discovered | No endpoint discovered | N/A | N/A | N/A | N/A | Folder APIs are create/rename/delete metadata only. |
| Client Requests attachment upload | Found | `EngagementDetailPage` via `engApi.uploadClientRequestFile` | `POST /engagements/client-requests/{request_id}/upload` | Any filename extension accepted | Global 100 MB | No extension/MIME/magic-byte checks | Endpoint inline size check only | Security finding A. |
| E-Signatures document upload | Not Found | E-signature panel has metadata form only | `POST /engagements/{engagement_id}/e-signatures` (metadata) and `POST /engagements/e-signatures/{request_id}/sign` (signature text) | Text metadata only (no file binary) | N/A | N/A | Pydantic model for metadata/sign text | Links optional existing WP via `wp_id`; no file upload. |
| E-Signatures signature image upload | Not Found | No file input in e-signature panel | No endpoint discovered | N/A | N/A | N/A | N/A | Signature is plain text field. |
| Account/Sign-off identity image upload | UI Placeholder Only | `AccountSignOff` shows disabled dropzone | No endpoint discovered | Placeholder text says PNG up to 1MB | Not enforced (no backend path) | N/A | N/A | Explicitly marked coming soon in UI. |
| AI Agent KB workbook upload | Found | `RiskAgentSettings` via `riskAgentApi.uploadKnowledgeBase` | `POST /agents/risk-assessment/knowledge-base` | `.xlsx` only | Global 100 MB | Extension check only | Endpoint inline + `write_upload` | Additional semantic check: Data sheet must parse as expected KB format. |
| Risk-agent financial statements upload | Found | `RiskAssessmentPanel` via `riskAgentApi.upload` | `POST /engagements/{engagement_id}/risk-agent/financials` | `.xlsx,.xls,.docx,.doc`; count 1..20 | Global 100 MB per file | Extension check only | Endpoint inline + `write_upload` + count gate | Also runtime checks for prior step state. |
| External editor callback ingest (ONLYOFFICE) | Found | Editor callback URL emitted by server | `POST /wps/{wp_id}/editor/callback` | JSON body with remote file URL; server downloads bytes | Implicit by downstream save path; no explicit pre-download cap in callback function | No extension allow-list at callback fetch stage | Token match + state checks + status checks | Security finding B (remote URL fetch surface). |
| External editor WOPI PUT ingest (Collabora) | Found | WOPI client posts body bytes | `POST /wopi/files/{wp_id}/contents` | Raw bytes | Global 100 MB | No MIME/extension check in this method | Token match + edit permission + size check | Separate from callback URL fetch path. |
| Engagement roll-forward import | Partial Found | `RollForwardModal` via `engApi.rollforward` | `POST /engagements/{engagement_id}/rollforward` | JSON payload (`new_financial_year`, `copy_prior_wps`) | N/A | N/A | Pydantic request model + business checks | Copies existing structure and selected prior WPs server-side; not user file upload. |
| Bulk user import | Not Found | No UI discovered | No endpoint discovered in `users.py` | N/A | N/A | N/A | N/A | User management is create/update/deactivate/reset only. |

## Code-Evidence Summary

- Working paper upload/replace checks: `backend/app/api/v1/endpoints/wps.py`
- Client request upload size-only behavior: `backend/app/api/v1/endpoints/engagements.py`
- KB/financial upload gates: `backend/app/api/v1/endpoints/risk_agent.py`
- Global size/allow-list settings: `backend/app/core/config.py`
- Account signoff image is placeholder-only: `frontend-build/src/pages/account/AccountSignOff.jsx`
- E-signature metadata flow (no file upload): `backend/app/api/v1/endpoints/engagements.py`, `frontend-build/src/pages/EngagementDetailPage.jsx`
