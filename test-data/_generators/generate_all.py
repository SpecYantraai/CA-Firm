#!/usr/bin/env python3
"""Deterministically generate synthetic test-data artifacts.

This script writes files only under test-data/.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]


def ensure_parent(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)


def write_text(rel_path: str, text: str) -> None:
    path = ROOT / rel_path
    ensure_parent(path)
    path.write_text(text, encoding="utf-8", newline="\n")


def write_json(rel_path: str, payload: Any) -> None:
    path = ROOT / rel_path
    ensure_parent(path)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=True) + "\n", encoding="utf-8", newline="\n")


def write_binary(rel_path: str, data: bytes) -> None:
    path = ROOT / rel_path
    ensure_parent(path)
    path.write_bytes(data)


def inert_file(rel_path: str, label: str) -> None:
    write_text(
        rel_path,
        (
            "SYNTHETIC TEST FILE\n"
            "Purpose: upload-gate behavior test only\n"
            f"Label: {label}\n"
            "Safety: inert text content, no executable payload\n"
        ),
    )


def generate_client_request_mixed_extensions() -> None:
    base = "03-client-requests/mixed-extensions"
    inert_file(f"{base}/inert-executable-name.exe", "exe-named-but-inert")
    inert_file(f"{base}/inert-script-name.bat", "bat-named-but-inert")
    inert_file(f"{base}/script-text.html", "html-with-script-text")
    inert_file(f"{base}/script-text.svg", "svg-with-script-text")
    inert_file(f"{base}/double-extension.pdf.exe", "double-extension")
    inert_file(f"{base}/no-extension", "no-extension")
    inert_file(f"{base}/UPPERCASE.PNG", "uppercase-extension")

    write_json(
        f"{base}/expected-outcomes.json",
        {
            "notes": "Current behavior is based on endpoint-level checks in engagements.upload_client_request_file.",
            "cases": [
                {
                    "file": "inert-executable-name.exe",
                    "current_behavior": "Accepted when <= size limit",
                    "recommended_behavior": "Rejected by extension allow-list + MIME/magic-byte mismatch",
                },
                {
                    "file": "inert-script-name.bat",
                    "current_behavior": "Accepted when <= size limit",
                    "recommended_behavior": "Rejected by extension allow-list",
                },
                {
                    "file": "script-text.html",
                    "current_behavior": "Accepted when <= size limit",
                    "recommended_behavior": "Rejected by extension allow-list",
                },
                {
                    "file": "script-text.svg",
                    "current_behavior": "Accepted when <= size limit",
                    "recommended_behavior": "Rejected by extension allow-list",
                },
                {
                    "file": "double-extension.pdf.exe",
                    "current_behavior": "Accepted when <= size limit",
                    "recommended_behavior": "Rejected by final extension + magic-byte mismatch",
                },
                {
                    "file": "no-extension",
                    "current_behavior": "Accepted when <= size limit",
                    "recommended_behavior": "Rejected: missing extension and MIME allow-list mismatch",
                },
                {
                    "file": "UPPERCASE.PNG",
                    "current_behavior": "Accepted when <= size limit",
                    "recommended_behavior": "Accepted only when MIME/magic-byte indicates image/png",
                },
            ],
        },
    )


def generate_risk_agent_financial_corpus() -> None:
    valid_ext = ["xlsx", "xls", "docx", "doc"]
    invalid_ext = ["pdf", "csv", "png", "zip"]

    for ext in valid_ext:
        inert_file(
            f"04-risk-agent/financials/extensions-valid/financial-statement-valid.{ext}",
            f"risk-agent-allowed-extension-{ext}",
        )
    for ext in invalid_ext:
        inert_file(
            f"04-risk-agent/financials/extensions-invalid/financial-statement-invalid.{ext}",
            f"risk-agent-disallowed-extension-{ext}",
        )

    write_json(
        "04-risk-agent/financials/count-gate-scenarios.json",
        {
            "endpoint": "POST /engagements/{engagement_id}/risk-agent/financials",
            "constraints": {
                "min_files": 1,
                "max_files": 20,
                "allowed_extensions": [".xlsx", ".xls", ".docx", ".doc"],
            },
            "scenarios": [
                {"id": "count_0", "file_count": 0, "expected": "HTTP 400"},
                {"id": "count_1", "file_count": 1, "expected": "Passes count gate"},
                {"id": "count_20", "file_count": 20, "expected": "Passes count gate"},
                {"id": "count_21", "file_count": 21, "expected": "HTTP 400"},
            ],
        },
    )

    # Parser-capability fixtures (real files where practical)
    # The runtime currently routes both .xlsx and .xls to openpyxl;
    # openpyxl cannot read legacy BIFF .xls files.
    xlsx_path = ROOT / "04-risk-agent/financials/parser-capability/financial-statement-parser-valid.xlsx"
    xlsx_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        import openpyxl

        wb = openpyxl.Workbook()
        ws_bs = wb.active
        ws_bs.title = "BS"
        ws_bs.cell(row=4, column=2, value="Particulars")
        ws_bs.cell(row=4, column=3, value="Note")
        ws_bs.cell(row=4, column=4, value="Current Year")
        ws_bs.cell(row=5, column=2, value="Cash and cash equivalents")
        ws_bs.cell(row=5, column=3, value="1")
        ws_bs.cell(row=5, column=4, value=500)
        ws_bs.cell(row=6, column=2, value="Total Assets")
        ws_bs.cell(row=6, column=4, value=500)

        ws_pl = wb.create_sheet("P&L")
        ws_pl.cell(row=4, column=2, value="Particulars")
        ws_pl.cell(row=4, column=3, value="Note")
        ws_pl.cell(row=4, column=4, value="Current Year")
        ws_pl.cell(row=5, column=2, value="Revenue from operations")
        ws_pl.cell(row=5, column=3, value="6.18")
        ws_pl.cell(row=5, column=4, value=1200)
        ws_pl.cell(row=6, column=2, value="Profit/(loss) before tax")
        ws_pl.cell(row=6, column=4, value=100)

        wb.save(xlsx_path)
    except Exception:
        inert_file(
            "04-risk-agent/financials/parser-capability/financial-statement-parser-valid.xlsx",
            "fallback-parser-valid-xlsx-placeholder",
        )

    docx_path = ROOT / "04-risk-agent/financials/parser-capability/financial-statement-parser-valid.docx"
    docx_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        from docx import Document

        doc = Document()
        doc.add_heading("Synthetic financial statement narrative", level=1)
        doc.add_paragraph("Revenue from operations: 1200")
        doc.add_paragraph("Profit/(loss) before tax: 100")
        doc.save(docx_path)
    except Exception:
        inert_file(
            "04-risk-agent/financials/parser-capability/financial-statement-parser-valid.docx",
            "fallback-parser-valid-docx-placeholder",
        )

    # Keep extension-gate coverage, but make common .xlsx/.docx fixtures truly parseable
    # so manual UI tests do not fail with "file is not a zip file" on expected-success paths.
    shutil.copyfile(
        xlsx_path,
        ROOT / "04-risk-agent/financials/extensions-valid/financial-statement-valid.xlsx",
    )
    shutil.copyfile(
        docx_path,
        ROOT / "04-risk-agent/financials/extensions-valid/financial-statement-valid.docx",
    )

    write_json(
        "04-risk-agent/financials/parser-capability/matrix.json",
        {
            "endpoint": "POST /engagements/{engagement_id}/risk-agent/financials",
            "note": "Extension gate and parser capability are different concerns.",
            "cases": [
                {
                    "extension": ".xlsx",
                    "extension_gate": "pass",
                    "parser_expectation": "pass with real XLSX workbook",
                    "example": "parser-capability/financial-statement-parser-valid.xlsx",
                },
                {
                    "extension": ".xls",
                    "extension_gate": "pass",
                    "parser_expectation": "fail in current runtime because openpyxl does not support BIFF .xls",
                    "example": "extensions-valid/financial-statement-valid.xls",
                },
                {
                    "extension": ".docx",
                    "extension_gate": "pass",
                    "parser_expectation": "pass with real DOCX",
                    "example": "parser-capability/financial-statement-parser-valid.docx",
                },
                {
                    "extension": ".doc",
                    "extension_gate": "pass",
                    "parser_expectation": "may fail unless converted/compatible; current parser uses python-docx loader",
                    "example": "extensions-valid/financial-statement-valid.doc",
                },
            ],
        },
    )


def _text(n: int, ch: str = "A") -> str:
    return ch * n


def generate_structured_payloads() -> None:
    # details
    write_json(
        "05-structured-payloads/details/valid.json",
        {
            "revision": 0,
            "legal_status": "Private Limited Company",
            "client_type": "New client",
            "industry": "Software Services",
            "products": "ERP implementation",
            "auditor_risk_notes": "Synthetic test record",
        },
    )
    write_json(
        "05-structured-payloads/details/boundary-industry-min.json",
        {
            "revision": 0,
            "legal_status": "Private Limited Company",
            "client_type": "New client",
            "industry": _text(1),
            "products": "",
            "auditor_risk_notes": "",
        },
    )
    write_json(
        "05-structured-payloads/details/boundary-industry-max.json",
        {
            "revision": 0,
            "legal_status": "Private Limited Company",
            "client_type": "New client",
            "industry": _text(255),
            "products": "",
            "auditor_risk_notes": "",
        },
    )
    write_json(
        "05-structured-payloads/details/invalid-industry-empty.json",
        {
            "revision": 0,
            "legal_status": "Private Limited Company",
            "client_type": "New client",
            "industry": "",
            "products": "",
            "auditor_risk_notes": "",
        },
    )
    write_json(
        "05-structured-payloads/details/invalid-industry-maxplus1.json",
        {
            "revision": 0,
            "legal_status": "Private Limited Company",
            "client_type": "New client",
            "industry": _text(256),
            "products": "",
            "auditor_risk_notes": "",
        },
    )
    write_json(
        "05-structured-payloads/details/boundary-products-max.json",
        {
            "revision": 0,
            "legal_status": "Private Limited Company",
            "client_type": "New client",
            "industry": "Retail",
            "products": _text(10000, "P"),
            "auditor_risk_notes": "",
        },
    )
    write_json(
        "05-structured-payloads/details/invalid-products-maxplus1.json",
        {
            "revision": 0,
            "legal_status": "Private Limited Company",
            "client_type": "New client",
            "industry": "Retail",
            "products": _text(10001, "P"),
            "auditor_risk_notes": "",
        },
    )
    write_json(
        "05-structured-payloads/details/boundary-notes-max.json",
        {
            "revision": 0,
            "legal_status": "Private Limited Company",
            "client_type": "New client",
            "industry": "Retail",
            "products": "",
            "auditor_risk_notes": _text(20000, "N"),
        },
    )
    write_json(
        "05-structured-payloads/details/invalid-notes-maxplus1.json",
        {
            "revision": 0,
            "legal_status": "Private Limited Company",
            "client_type": "New client",
            "industry": "Retail",
            "products": "",
            "auditor_risk_notes": _text(20001, "N"),
        },
    )

    # materiality
    write_json(
        "05-structured-payloads/materiality/valid.json",
        {
            "revision": 0,
            "turnover": 1000000,
            "total_assets": 500000,
            "pbt": 100000,
            "benchmark": "System suggestion (lowest of three)",
            "percentage": 0.5,
            "custom_figure": None,
            "final_figure": 50000,
            "justification": "Synthetic benchmark selection",
        },
    )
    write_json(
        "05-structured-payloads/materiality/boundary-turnover-min.json",
        {"revision": 0, "turnover": 0, "total_assets": 1, "pbt": 0, "benchmark": "Turnover", "percentage": 0.1, "custom_figure": None, "final_figure": 1, "justification": "ok"},
    )
    write_json(
        "05-structured-payloads/materiality/invalid-turnover-minminus1.json",
        {"revision": 0, "turnover": -1, "total_assets": 1, "pbt": 0, "benchmark": "Turnover", "percentage": 0.1, "custom_figure": None, "final_figure": 1, "justification": "x"},
    )
    write_json(
        "05-structured-payloads/materiality/boundary-total-assets-min.json",
        {"revision": 0, "turnover": 1, "total_assets": 0, "pbt": 0, "benchmark": "Total Assets", "percentage": 1, "custom_figure": None, "final_figure": 1, "justification": "ok"},
    )
    write_json(
        "05-structured-payloads/materiality/invalid-total-assets-minminus1.json",
        {"revision": 0, "turnover": 1, "total_assets": -1, "pbt": 0, "benchmark": "Total Assets", "percentage": 1, "custom_figure": None, "final_figure": 1, "justification": "x"},
    )
    write_json(
        "05-structured-payloads/materiality/boundary-percentage-min.json",
        {"revision": 0, "turnover": 1, "total_assets": 1, "pbt": 1, "benchmark": "Turnover", "percentage": 0.1, "custom_figure": None, "final_figure": 1, "justification": "ok"},
    )
    write_json(
        "05-structured-payloads/materiality/boundary-percentage-max.json",
        {"revision": 0, "turnover": 1, "total_assets": 1, "pbt": 1, "benchmark": "Turnover", "percentage": 10, "custom_figure": None, "final_figure": 1, "justification": "ok"},
    )
    write_json(
        "05-structured-payloads/materiality/invalid-percentage-minminus.json",
        {"revision": 0, "turnover": 1, "total_assets": 1, "pbt": 1, "benchmark": "Turnover", "percentage": 0.09, "custom_figure": None, "final_figure": 1, "justification": "x"},
    )
    write_json(
        "05-structured-payloads/materiality/invalid-percentage-maxplus.json",
        {"revision": 0, "turnover": 1, "total_assets": 1, "pbt": 1, "benchmark": "Turnover", "percentage": 10.01, "custom_figure": None, "final_figure": 1, "justification": "x"},
    )
    write_json(
        "05-structured-payloads/materiality/boundary-custom-figure-min.json",
        {"revision": 0, "turnover": 1, "total_assets": 1, "pbt": 1, "benchmark": "Custom figure", "percentage": None, "custom_figure": 0, "final_figure": 0, "justification": "ok"},
    )
    write_json(
        "05-structured-payloads/materiality/invalid-custom-figure-minminus1.json",
        {"revision": 0, "turnover": 1, "total_assets": 1, "pbt": 1, "benchmark": "Custom figure", "percentage": None, "custom_figure": -1, "final_figure": 0, "justification": "x"},
    )
    write_json(
        "05-structured-payloads/materiality/boundary-final-figure-min.json",
        {"revision": 0, "turnover": 1, "total_assets": 1, "pbt": 1, "benchmark": "Custom figure", "percentage": None, "custom_figure": 1, "final_figure": 0, "justification": "ok"},
    )
    write_json(
        "05-structured-payloads/materiality/invalid-final-figure-minminus1.json",
        {"revision": 0, "turnover": 1, "total_assets": 1, "pbt": 1, "benchmark": "Custom figure", "percentage": None, "custom_figure": 1, "final_figure": -1, "justification": "x"},
    )
    write_json(
        "05-structured-payloads/materiality/boundary-justification-max.json",
        {"revision": 0, "turnover": 1, "total_assets": 1, "pbt": 1, "benchmark": "Turnover", "percentage": 1, "custom_figure": None, "final_figure": 1, "justification": _text(20000, "J")},
    )
    write_json(
        "05-structured-payloads/materiality/invalid-justification-maxplus1.json",
        {"revision": 0, "turnover": 1, "total_assets": 1, "pbt": 1, "benchmark": "Turnover", "percentage": 1, "custom_figure": None, "final_figure": 1, "justification": _text(20001, "J")},
    )

    # thresholds
    write_json("05-structured-payloads/thresholds/valid.json", {"revision": 0, "pm_pct": 75, "ctm_pct": 5})
    write_json("05-structured-payloads/thresholds/boundary-pm-min.json", {"revision": 0, "pm_pct": 60, "ctm_pct": 5})
    write_json("05-structured-payloads/thresholds/boundary-pm-max.json", {"revision": 0, "pm_pct": 90, "ctm_pct": 5})
    write_json("05-structured-payloads/thresholds/invalid-pm-minminus1.json", {"revision": 0, "pm_pct": 59.99, "ctm_pct": 5})
    write_json("05-structured-payloads/thresholds/invalid-pm-maxplus1.json", {"revision": 0, "pm_pct": 90.01, "ctm_pct": 5})
    write_json("05-structured-payloads/thresholds/boundary-ctm-min.json", {"revision": 0, "pm_pct": 75, "ctm_pct": 1})
    write_json("05-structured-payloads/thresholds/boundary-ctm-max.json", {"revision": 0, "pm_pct": 75, "ctm_pct": 5})
    write_json("05-structured-payloads/thresholds/invalid-ctm-minminus1.json", {"revision": 0, "pm_pct": 75, "ctm_pct": 0.99})
    write_json("05-structured-payloads/thresholds/invalid-ctm-maxplus1.json", {"revision": 0, "pm_pct": 75, "ctm_pct": 5.01})

    # scope
    write_json("05-structured-payloads/scope/valid.json", {"revision": 0, "confirmed_mcotabds": ["Revenue"], "tvt_transaction_counts": {"Revenue": 100}})
    write_json("05-structured-payloads/scope/boundary-list-min.json", {"revision": 0, "confirmed_mcotabds": ["A"], "tvt_transaction_counts": {"A": 1}})
    write_json("05-structured-payloads/scope/invalid-list-minminus1.json", {"revision": 0, "confirmed_mcotabds": [], "tvt_transaction_counts": {}})
    write_json("05-structured-payloads/scope/boundary-list-max.json", {"revision": 0, "confirmed_mcotabds": [f"ACC-{i:03d}" for i in range(1, 301)], "tvt_transaction_counts": {f"ACC-{i:03d}": 1 for i in range(1, 301)}})
    write_json("05-structured-payloads/scope/invalid-list-maxplus1.json", {"revision": 0, "confirmed_mcotabds": [f"ACC-{i:03d}" for i in range(1, 302)], "tvt_transaction_counts": {f"ACC-{i:03d}": 1 for i in range(1, 302)}})
    write_json("05-structured-payloads/scope/boundary-count-min.json", {"revision": 0, "confirmed_mcotabds": ["Revenue"], "tvt_transaction_counts": {"Revenue": 1}})
    write_json("05-structured-payloads/scope/boundary-count-max.json", {"revision": 0, "confirmed_mcotabds": ["Revenue"], "tvt_transaction_counts": {"Revenue": 1000000000}})
    write_json("05-structured-payloads/scope/invalid-count-minminus1.json", {"revision": 0, "confirmed_mcotabds": ["Revenue"], "tvt_transaction_counts": {"Revenue": 0}})
    write_json("05-structured-payloads/scope/invalid-count-maxplus1.json", {"revision": 0, "confirmed_mcotabds": ["Revenue"], "tvt_transaction_counts": {"Revenue": 1000000001}})
    write_json("05-structured-payloads/scope/invalid-name-empty-runtime-check.json", {"revision": 0, "confirmed_mcotabds": [""], "tvt_transaction_counts": {"": 1}})
    write_json("05-structured-payloads/scope/invalid-name-maxplus1-runtime-check.json", {"revision": 0, "confirmed_mcotabds": [_text(501, "M")], "tvt_transaction_counts": {_text(501, "M"): 1}})

    # run
    write_json("05-structured-payloads/run/valid.json", {"revision": 0, "idempotency_key": "run-001"})
    write_json("05-structured-payloads/run/boundary-idempotency-max.json", {"revision": 0, "idempotency_key": _text(200, "K")})
    write_json("05-structured-payloads/run/invalid-idempotency-maxplus1.json", {"revision": 0, "idempotency_key": _text(201, "K")})

    # review/approve
    base_row = {
        "key": "row-1",
        "assertion": "Existence",
        "risk": "Synthetic risk",
        "controls": ["Synthetic control"],
        "procedures": ["Synthetic procedure"],
        "accepted": False,
        "is_significant_risk": False,
        "significant_confirmed": False,
        "risk_rating": "moderate",
        "downgrade_reason": None,
        "checklist_ref": "CHK-1",
        "continuity_confirmed": False,
        "continuity_source": None,
        "decision_text": None,
    }
    write_json("05-structured-payloads/review/valid.json", {"revision": 0, "rows": [base_row]})
    write_json("05-structured-payloads/review/boundary-list-min.json", {"revision": 0, "rows": [base_row]})
    write_json("05-structured-payloads/review/invalid-list-minminus1.json", {"revision": 0, "rows": []})
    write_json("05-structured-payloads/review/boundary-list-max.json", {"revision": 0, "rows": [{**base_row, "key": f"row-{i}"} for i in range(1, 3001)]})
    write_json("05-structured-payloads/review/invalid-list-maxplus1.json", {"revision": 0, "rows": [{**base_row, "key": f"row-{i}"} for i in range(1, 3002)]})
    write_json("05-structured-payloads/review/boundary-assertion-max.json", {"revision": 0, "rows": [{**base_row, "assertion": _text(5000, "A")}]})
    write_json("05-structured-payloads/review/invalid-assertion-maxplus1.json", {"revision": 0, "rows": [{**base_row, "assertion": _text(5001, "A")}]})
    write_json("05-structured-payloads/review/boundary-risk-max.json", {"revision": 0, "rows": [{**base_row, "risk": _text(20000, "R")}]})
    write_json("05-structured-payloads/review/invalid-risk-maxplus1.json", {"revision": 0, "rows": [{**base_row, "risk": _text(20001, "R")}]})
    write_json("05-structured-payloads/review/boundary-controls-max.json", {"revision": 0, "rows": [{**base_row, "controls": ["C"] * 200}]})
    write_json("05-structured-payloads/review/invalid-controls-maxplus1.json", {"revision": 0, "rows": [{**base_row, "controls": ["C"] * 201}]})
    write_json("05-structured-payloads/review/boundary-procedures-max.json", {"revision": 0, "rows": [{**base_row, "procedures": ["P"] * 200}]})
    write_json("05-structured-payloads/review/invalid-procedures-maxplus1.json", {"revision": 0, "rows": [{**base_row, "procedures": ["P"] * 201}]})
    write_json("05-structured-payloads/review/boundary-downgrade-reason-max.json", {"revision": 0, "rows": [{**base_row, "downgrade_reason": _text(20000, "D")}]})
    write_json("05-structured-payloads/review/invalid-downgrade-reason-maxplus1.json", {"revision": 0, "rows": [{**base_row, "downgrade_reason": _text(20001, "D")}]})
    write_json("05-structured-payloads/review/boundary-continuity-source-max.json", {"revision": 0, "rows": [{**base_row, "continuity_source": _text(20000, "S")}]})
    write_json("05-structured-payloads/review/invalid-continuity-source-maxplus1.json", {"revision": 0, "rows": [{**base_row, "continuity_source": _text(20001, "S")}]})
    write_json("05-structured-payloads/review/boundary-decision-text-max.json", {"revision": 0, "rows": [{**base_row, "decision_text": _text(20000, "T")}]})
    write_json("05-structured-payloads/review/invalid-decision-text-maxplus1.json", {"revision": 0, "rows": [{**base_row, "decision_text": _text(20001, "T")}]})

    # approve uses same schema as review; duplicate fixtures for endpoint-specific testing
    approve_fixtures = {
        "valid.json": {"revision": 0, "rows": [base_row]},
        "boundary-list-min.json": {"revision": 0, "rows": [base_row]},
        "invalid-list-minminus1.json": {"revision": 0, "rows": []},
        "boundary-list-max.json": {"revision": 0, "rows": [{**base_row, "key": f"row-{i}"} for i in range(1, 3001)]},
        "invalid-list-maxplus1.json": {"revision": 0, "rows": [{**base_row, "key": f"row-{i}"} for i in range(1, 3002)]},
        "boundary-assertion-max.json": {"revision": 0, "rows": [{**base_row, "assertion": _text(5000, "A")}]},
        "invalid-assertion-maxplus1.json": {"revision": 0, "rows": [{**base_row, "assertion": _text(5001, "A")}]},
        "boundary-risk-max.json": {"revision": 0, "rows": [{**base_row, "risk": _text(20000, "R")}]},
        "invalid-risk-maxplus1.json": {"revision": 0, "rows": [{**base_row, "risk": _text(20001, "R")}]},
        "boundary-controls-max.json": {"revision": 0, "rows": [{**base_row, "controls": ["C"] * 200}]},
        "invalid-controls-maxplus1.json": {"revision": 0, "rows": [{**base_row, "controls": ["C"] * 201}]},
        "boundary-procedures-max.json": {"revision": 0, "rows": [{**base_row, "procedures": ["P"] * 200}]},
        "invalid-procedures-maxplus1.json": {"revision": 0, "rows": [{**base_row, "procedures": ["P"] * 201}]},
        "boundary-downgrade-reason-max.json": {"revision": 0, "rows": [{**base_row, "downgrade_reason": _text(20000, "D")}]},
        "invalid-downgrade-reason-maxplus1.json": {"revision": 0, "rows": [{**base_row, "downgrade_reason": _text(20001, "D")}]},
        "boundary-continuity-source-max.json": {"revision": 0, "rows": [{**base_row, "continuity_source": _text(20000, "S")}]},
        "invalid-continuity-source-maxplus1.json": {"revision": 0, "rows": [{**base_row, "continuity_source": _text(20001, "S")}]},
        "boundary-decision-text-max.json": {"revision": 0, "rows": [{**base_row, "decision_text": _text(20000, "T")}]},
        "invalid-decision-text-maxplus1.json": {"revision": 0, "rows": [{**base_row, "decision_text": _text(20001, "T")}]},
    }
    for filename, payload in approve_fixtures.items():
        write_json(f"05-structured-payloads/approve/{filename}", payload)

    # generic revision boundaries
    write_json("05-structured-payloads/common/boundary-revision-min.json", {"revision": 0})
    write_json("05-structured-payloads/common/invalid-revision-minminus1.json", {"revision": -1})


def generate_editor_callback_scenarios() -> None:
    write_json(
        "06-editor-callback/scenarios.json",
        {
            "safety": "Use localhost mock server only. Do not use external/internal real hosts.",
            "cases": [
                {"id": "valid_editor_host", "url": "http://127.0.0.1:18080/valid/document", "expected_current": "Accepted path candidate"},
                {"id": "different_host", "url": "http://127.0.0.1:18081/foreign/document", "expected_current": "May be fetched unless restricted upstream"},
                {"id": "redirect_other_host", "url": "http://127.0.0.1:18080/redirect-foreign", "expected_current": "urllib may follow redirect"},
                {"id": "private_ip_literal", "url": "http://127.0.0.1:18080/private-ip-simulated", "expected_current": "Localhost simulation only"},
                {"id": "oversized_response", "url": "http://127.0.0.1:18080/oversized", "expected_current": "No explicit callback-size precheck"},
                {"id": "slow_response", "url": "http://127.0.0.1:18080/slow", "expected_current": "Subject to urlopen timeout"},
            ],
            "recommended_controls": [
                "Allow-list callback download host to configured editor host",
                "Reject private/loopback/link-local or non-allow-listed hosts",
                "Disallow redirects to different hosts",
                "Stream with strict byte limit and read timeout",
                "Validate content type and expected extension policy",
            ],
        },
    )

    write_text(
        "06-editor-callback/mock-server/localhost_callback_mock.py",
        "#!/usr/bin/env python3\n"
        "\"\"\"Local-only dummy server for editor callback safety tests.\"\"\"\n"
        "from http.server import BaseHTTPRequestHandler, HTTPServer\n"
        "import time\n\n"
        "MAX = 1024 * 1024 * 2\n\n"
        "class H(BaseHTTPRequestHandler):\n"
        "    def do_GET(self):\n"
        "        if self.path == '/valid/document':\n"
        "            body = b'SYNTHETIC-DOC-CONTENT\\n'\n"
        "            self.send_response(200); self.send_header('Content-Type', 'application/octet-stream'); self.send_header('Content-Length', str(len(body))); self.end_headers(); self.wfile.write(body); return\n"
        "        if self.path == '/redirect-foreign':\n"
        "            self.send_response(302); self.send_header('Location', 'http://127.0.0.1:18081/foreign/document'); self.end_headers(); return\n"
        "        if self.path == '/oversized':\n"
        "            body = b'X' * (MAX + 1)\n"
        "            self.send_response(200); self.send_header('Content-Type', 'application/octet-stream'); self.send_header('Content-Length', str(len(body))); self.end_headers(); self.wfile.write(body); return\n"
        "        if self.path == '/slow':\n"
        "            self.send_response(200); self.send_header('Content-Type', 'application/octet-stream'); self.end_headers();\n"
        "            for _ in range(5):\n"
        "                self.wfile.write(b'chunk\\n'); self.wfile.flush(); time.sleep(15)\n"
        "            return\n"
        "        if self.path == '/private-ip-simulated':\n"
        "            body = b'LOCALHOST-SIMULATION-ONLY\\n'\n"
        "            self.send_response(200); self.send_header('Content-Type', 'text/plain'); self.send_header('Content-Length', str(len(body))); self.end_headers(); self.wfile.write(body); return\n"
        "        self.send_response(404); self.end_headers()\n\n"
        "if __name__ == '__main__':\n"
        "    HTTPServer(('127.0.0.1', 18080), H).serve_forever()\n"
    )

    write_text(
        "06-editor-callback/mock-server/README.txt",
        "Run only on localhost for synthetic safety testing.\n"
        "1) python localhost_callback_mock.py\n"
        "2) Use URLs listed in ../scenarios.json\n"
        "Never target real internal or external hosts.\n",
    )


def generate_end_to_end_scenarios() -> None:
    write_json(
        "10-end-to-end-scenarios/scenarios.json",
        {
            "scenarios": [
                {
                    "id": "e2e_wp_upload_replace_version",
                    "steps": [
                        "Upload synthetic WP file in 02-working-papers",
                        "Replace file with alternate extension fixture",
                        "Download version history and verify increment",
                    ],
                },
                {
                    "id": "e2e_client_request_mixed_extension",
                    "steps": [
                        "Create client request",
                        "Upload each mixed-extension file",
                        "Record current acceptance and recommended policy result",
                    ],
                },
                {
                    "id": "e2e_risk_agent_boundaries",
                    "steps": [
                        "Submit valid staged payload sequence",
                        "Submit min-1/max+1 payloads and assert validation errors",
                    ],
                },
            ]
        },
    )


def generate_working_paper_samples() -> None:
    inert_file("02-working-papers/sample-upload.xlsx", "wp-upload-sample-xlsx")
    inert_file("02-working-papers/sample-replace.docx", "wp-replace-sample-docx")


def generate_rollforward_and_import_samples() -> None:
    write_json(
        "09-rollforward-and-imports/rollforward-request-sample.json",
        {"new_financial_year": "2027-28", "copy_prior_wps": True},
    )
    write_text(
        "09-rollforward-and-imports/bulk-user-import-status.txt",
        "No bulk user import endpoint found in current backend/frontend code.\n",
    )
    write_text(
        "09-rollforward-and-imports/folder-import-status.txt",
        "No folder file-import endpoint found; folder operations are create/rename/delete metadata only.\n",
    )


def build_manifest() -> None:
    ignore_names = {"manifest.json", "MANIFEST.md"}
    records = []
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file():
            continue
        if path.name in ignore_names:
            continue
        rel = path.relative_to(ROOT).as_posix()
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        size = path.stat().st_size
        records.append({"path": rel, "sha256": digest, "size_bytes": size})

    write_json("manifest.json", {"generated_by": "_generators/generate_all.py", "file_count": len(records), "files": records})

    lines = ["# Test Data Manifest", "", f"Generated files: {len(records)}", "", "| Path | Size (bytes) | SHA256 |", "|---|---:|---|"]
    for r in records:
        lines.append(f"| {r['path']} | {r['size_bytes']} | {r['sha256']} |")
    write_text("MANIFEST.md", "\n".join(lines) + "\n")


def main() -> None:
    generate_client_request_mixed_extensions()
    generate_risk_agent_financial_corpus()
    generate_structured_payloads()
    generate_editor_callback_scenarios()
    generate_end_to_end_scenarios()
    generate_working_paper_samples()
    generate_rollforward_and_import_samples()
    build_manifest()


if __name__ == "__main__":
    main()
