# Synthetic Test Data Kit

This directory contains synthetic, inert, reproducible artifacts for manual and automated validation of upload/content-ingress and risk-agent staged payload flows.

Scope rules:
- All files are synthetic and non-production.
- No real client data or PII.
- No active payloads; executable-looking files are inert text.
- Designed for deterministic regeneration.

## Generate / Regenerate

From workspace root:

```powershell
c:/Users/Administrator/CA-Firm-main/CA-Firm-main/backend/.venv/Scripts/python.exe test-data/_generators/generate_all.py
```

## Layout

- `01-inventory-and-security/`: complete ingress inventory and security findings.
- `02-working-papers/`: WP upload/replace sample files and section guide.
- `03-client-requests/`: mixed-extension inert corpus and behavior matrix.
- `04-risk-agent/`: financial upload extension/count gate corpus.
- `05-structured-payloads/`: staged endpoint fixtures and boundary cases.
- `06-editor-callback/`: localhost-only callback mock scenarios.
- `07-esignatures/`: metadata-only e-signature samples.
- `08-account-signoff/`: account/signoff image status and placeholders.
- `09-rollforward-and-imports/`: roll-forward payload and not-found import surfaces.
- `10-end-to-end-scenarios/`: execution scenario definitions.
- `manifest.json`, `MANIFEST.md`: generated file integrity and listing.

## Safety Notes

For editor callback tests, use localhost-only mock targets in `06-editor-callback/mock-server/`.
Never test against real internal/external addresses.
