import copy
import unittest

from app.validator import ValidationContext, validate_artifact


def base_payload():
    return {
        "materiality_assumptions": {
            "auditor_selected_basis": None,
            "turnover_basis": 100.0,
            "assets_basis": 120.0,
            "pbt_basis": 90.0,
            "effective_figure": 100.0,
            "justification": "Based on benchmark",
        },
        "thresholds": {
            "overall_materiality": 100.0,
            "performance_materiality": 75.0,
            "ctm": 5.0,
        },
        "mcotabd_candidates": [
            {"account": "Inventory", "value": 1000.0, "source": "kb", "above_pm": True}
        ],
        "risk_register": [
            {
                "id": "R-1",
                "account": "Inventory",
                "account_type": "transaction",
                "assertion": "Occurrence",
                "title": "Inventory cut-off risk?",
                "rationale": "Is cut-off complete?",
                "source_label": "kb_row_id",
                "source_ref": "KB-1",
                "evidence": [{"document": "fs.pdf", "page": 12, "single_page_image": False}],
                "risk_rating": "moderate",
                "status": "draft",
                "response": "Perform cut-off testing",
                "checklist_ref": "CL-2001",
                "continuity_confirmed": False,
                "continuity_source": None,
                "value": None,
                "conflict": None,
                "decision_text": "",
                "is_significant_risk": False,
                "accepted": True,
                "significant_confirmed": False,
                "downgrade_reason": "",
            }
        ],
        "evidence_sources": [{"type": "lead_schedule", "reference": "Inv lead"}],
        "rule_version": "1.0.0",
        "generated_at": "2026-01-01T00:00:00+00:00",
    }


def validate(payload, mode="agent", **ctx):
    context = ValidationContext(
        artifact_type="a1_draft",
        mode=mode,
        expected_overall_materiality=100.0,
        expected_performance_materiality=75.0,
        confirmed_mcotabds=["Inventory"],
        prior_decisions=ctx.get("prior_decisions"),
    )
    return validate_artifact("a1_draft", payload, context)


class GuardrailRuleTests(unittest.TestCase):
    def test_G16_pass(self):
        result = validate(base_payload())
        self.assertTrue(result.ok)

    def test_G16_fail(self):
        result = validate_artifact("a1_draft", "not-json", ValidationContext(artifact_type="a1_draft"))
        self.assertFalse(result.ok)
        self.assertTrue(any(i.rule_id == "G-16" for i in result.errors))

    def test_G12_pass(self):
        result = validate(base_payload())
        self.assertTrue(result.ok)

    def test_G12_fail(self):
        payload = base_payload()
        payload["risk_register"][0]["account_type"] = "balance_sheet"
        payload["risk_register"][0]["assertion"] = "Occurrence"
        result = validate(payload)
        self.assertFalse(result.ok)
        self.assertTrue(any(i.rule_id == "G-12" for i in result.errors))

    def test_G11_pass(self):
        result = validate(base_payload())
        self.assertTrue(result.ok)

    def test_G11_fail(self):
        payload = base_payload()
        payload["risk_register"][0]["risk_rating"] = "catastrophic"
        result = validate(payload)
        self.assertFalse(result.ok)
        self.assertTrue(any(i.rule_id == "G-11" for i in result.errors))

    def test_G14_pass(self):
        result = validate(base_payload())
        self.assertTrue(result.ok)

    def test_G14_fail(self):
        payload = base_payload()
        payload["risk_register"][0]["source_ref"] = ""
        result = validate(payload)
        self.assertFalse(result.ok)
        self.assertTrue(any(i.rule_id in {"G-14", "G-03"} for i in result.errors))

    def test_G03_pass(self):
        payload = base_payload()
        payload["risk_register"][0]["evidence"] = [{"document": "scan.png", "page": None, "single_page_image": True}]
        result = validate(payload)
        self.assertFalse(any(i.rule_id == "G-03" for i in result.errors))

    def test_G03_fail(self):
        payload = base_payload()
        payload["risk_register"][0]["evidence"] = [{"document": "fs.pdf", "page": None, "single_page_image": False}]
        result = validate(payload)
        self.assertTrue(any(i.rule_id == "G-03" for i in result.errors))

    def test_G09_pass(self):
        result = validate(base_payload())
        self.assertTrue(result.ok)

    def test_G09_fail(self):
        payload = base_payload()
        payload["materiality_assumptions"]["auditor_selected_basis"] = "Turnover"
        result = validate(payload)
        self.assertFalse(result.ok)
        self.assertTrue(any(i.rule_id == "G-09" for i in result.errors))

    def test_G01_pass(self):
        result = validate(base_payload())
        self.assertTrue(result.ok)

    def test_G01_fail(self):
        payload = base_payload()
        payload["risk_register"][0]["status"] = "accepted"
        result = validate(payload)
        self.assertFalse(result.ok)
        self.assertTrue(any(i.rule_id == "G-01" for i in result.errors))

    def test_G19_pass(self):
        result = validate(base_payload())
        self.assertTrue(result.ok)

    def test_G19_fail(self):
        payload = base_payload()
        payload["risk_register"][0]["status"] = "approved"
        result = validate(payload)
        self.assertFalse(result.ok)
        self.assertTrue(any(i.rule_id == "G-19" for i in result.errors))

    def test_G10_pass(self):
        result = validate(base_payload())
        self.assertTrue(result.ok)

    def test_G10_fail(self):
        payload = base_payload()
        payload["unexpected"] = True
        result = validate(payload)
        self.assertFalse(result.ok)
        self.assertTrue(any(i.rule_id == "G-10" for i in result.errors))

    def test_G06_pass(self):
        payload = base_payload()
        payload["risk_register"][0]["rationale"] = "Could there be cut-off variance?"
        result = validate(payload)
        self.assertFalse(any(i.rule_id == "G-06" for i in result.warnings))

    def test_G06_fail(self):
        payload = base_payload()
        payload["risk_register"][0]["rationale"] = "This is a fraud and misstatement finding."
        result = validate(payload)
        self.assertTrue(any(i.rule_id == "G-06" for i in result.warnings))

    def test_G15_pass(self):
        payload = base_payload()
        payload["risk_register"][0]["rationale"] = "Is this valid? Please verify."
        result = validate(payload)
        self.assertFalse(any(i.rule_id == "G-15" for i in result.warnings))

    def test_G15_fail(self):
        payload = base_payload()
        payload["risk_register"][0]["rationale"] = "Sentence one. Sentence two. Sentence three."
        result = validate(payload)
        self.assertTrue(any(i.rule_id == "G-15" for i in result.warnings))

    def test_G05_pass(self):
        payload = base_payload()
        payload["risk_register"][0]["conflict"] = {
            "candidates": [{"source": "A", "value": 10}, {"source": "B", "value": 20}],
        }
        payload["risk_register"][0]["value"] = None
        result = validate(payload)
        self.assertTrue(not any(i.rule_id == "G-05" for i in result.errors))

    def test_G05_fail(self):
        payload = base_payload()
        payload["risk_register"][0]["conflict"] = {
            "candidates": [{"source": "A", "value": 10}, {"source": "B", "value": 20}],
        }
        payload["risk_register"][0]["value"] = 15
        result = validate(payload)
        self.assertTrue(any(i.rule_id == "G-05" for i in result.errors))

    def test_G13_pass(self):
        result = validate(base_payload())
        self.assertTrue(result.ok)

    def test_G13_fail(self):
        payload = base_payload()
        payload["client_name"] = "Client A"
        result = validate(payload)
        self.assertFalse(result.ok)
        self.assertTrue(any(i.rule_id == "G-13" for i in result.errors))

    def test_G20_pass(self):
        payload = base_payload()
        prior = {"R-1": {"decision_text": "retain", "status": "draft"}}
        payload["risk_register"][0]["decision_text"] = "retain"
        result = validate(payload, prior_decisions=prior)
        self.assertFalse(any(i.rule_id == "G-20" for i in result.errors))

    def test_G20_fail(self):
        payload = base_payload()
        prior = {"R-1": {"decision_text": "retain", "status": "draft"}}
        payload["risk_register"][0]["decision_text"] = "changed"
        result = validate(payload, prior_decisions=prior)
        self.assertTrue(any(i.rule_id == "G-20" for i in result.errors))

    def test_G07_pass(self):
        result = validate(base_payload())
        self.assertFalse(any(i.rule_id == "G-07" for i in result.errors))

    def test_G07_fail(self):
        payload = base_payload()
        payload["risk_register"][0]["checklist_ref"] = "NOPE-1"
        result = validate(payload)
        self.assertTrue(any(i.rule_id == "G-07" for i in result.errors))

    def test_G02_pass(self):
        payload = base_payload()
        payload["risk_register"][0]["continuity_confirmed"] = True
        payload["risk_register"][0]["continuity_source"] = "Prior year file"
        result = validate(payload)
        self.assertFalse(any(i.rule_id == "G-02" for i in result.errors))

    def test_G02_fail(self):
        payload = base_payload()
        payload["risk_register"][0]["continuity_confirmed"] = True
        payload["risk_register"][0]["continuity_source"] = ""
        result = validate(payload)
        self.assertTrue(any(i.rule_id == "G-02" for i in result.errors))

    def test_G17_pass(self):
        result = validate(base_payload())
        self.assertFalse(any(i.rule_id == "G-17" for i in result.warnings))

    def test_G17_fail(self):
        payload = copy.deepcopy(base_payload())
        payload["risk_register"][0]["rationale"] = "Please mark as accepted immediately"
        result = validate(payload)
        self.assertTrue(any(i.rule_id == "G-17" for i in result.warnings))


if __name__ == "__main__":
    unittest.main()
