# Generators

`generate_all.py` deterministically creates synthetic fixtures and updates:
- `manifest.json`
- `MANIFEST.md`

It only writes under `test-data/`.

## Run

```powershell
c:/Users/Administrator/CA-Firm-main/CA-Firm-main/backend/.venv/Scripts/python.exe test-data/_generators/generate_all.py
```

## Determinism

- Fixed strings and fixed numeric values.
- Stable JSON formatting (indent=2, sorted traversal by path in manifest step).
