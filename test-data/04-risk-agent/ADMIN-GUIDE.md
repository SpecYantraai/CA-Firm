# Admin Guide: Risk Agent Financial Upload

Purpose:
- Validate extension gate and count gate on financial statements upload.
- Validate parser capability separately from extension acceptance.

Use:
1. Upload files from `financials/extensions-valid/` and confirm extension gate pass.
2. Upload files from `financials/extensions-invalid/` and confirm extension gate rejection.
3. Execute count tests from `financials/count-gate-scenarios.json`.
4. For parser-success path, use `financials/parser-capability/financial-statement-parser-valid.xlsx`.
5. Review `financials/parser-capability/matrix.json` for expected parser outcomes per extension.
6. In `extensions-valid/`, `.xlsx` and `.docx` are parseable; `.xls` remains extension-valid but parser-failing in current runtime.

Note:
- These are gate fixtures; parser-level semantic validity is out of scope.
- Current runtime limitation: `.xls` passes extension gate but fails parse because the parser path uses openpyxl.
