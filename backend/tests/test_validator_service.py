from copy import deepcopy
from datetime import datetime, timezone
import unittest
from unittest.mock import patch

from tests import test_risk_agent as helpers
from app.core.config import settings
from app.api.v1.endpoints import agent_settings
from app.models.models import AppSetting, RiskAssessmentSession
from app.services import risk_agent


def valid_run_result(status="draft", risk_rating="moderate", extra=None):
    row = {
        "mcotabd": "Inventory",
        "assertion": "Occurrence",
        "risk": "Inventory overstatement?",
        "ca": "Review inventory controls",
        "sp": "Test cut-off",
        "source": "kb",
        "status": status,
        "risk_rating": risk_rating,
        "decision_text": "retain",
    }
    if extra:
        row.update(extra)
    return {
        "thresholds": {"rounded_materiality": 1000, "pm": 750},
        "materiality": {
            "turnover_figure": 100,
            "assets_figure": 120,
            "pbt_figure": 90,
            "effective_figure": 1000,
        },
        "rcm_rows": [row],
    }


class ValidatorPlatformTests(unittest.TestCase):
    def setUp(self):
        helpers.AgentIntegrationTests.setUp(self)
        self.api.app.include_router(agent_settings.router, prefix="/api/v1")
        self.url = "/api/v1/engagements/eng-a/risk-agent"
        self.endpoint = "/api/v1/settings/ai-agents"

    tearDown = helpers.AgentIntegrationTests.tearDown

    def save(self, operation, data, expected=200):
        revision = self.api.get(self.url).json()["revision"]
        response = self.api.post(f"{self.url}/{operation}", json={"revision": revision, **data})
        self.assertEqual(response.status_code, expected, response.text)
        return response.json()

    def details(self):
        return self.save("details", {"legal_status": "Private Limited Company", "client_type": "New client", "industry": "Manufacturing", "products": "Components", "auditor_risk_notes": "Prior year inventory risk"})

    def _prepare_scope(self):
        self.details()
        revision = self.api.get(self.url).json()["revision"]
        self.api.post(
            self.url + "/financials",
            data={"revision": revision},
            files=[("files", ("fs.xlsx", helpers.workbook_bytes("Inventory"), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"))],
        )
        self.save("materiality", {"turnover": 120000000, "total_assets": 50000000, "pbt": 10000000, "justification": "policy"})
        self.save("thresholds", {"pm_pct": 75, "ctm_pct": 5})
        self.save("scope", {"confirmed_mcotabds": ["Inventory"], "tvt_transaction_counts": {"Inventory": 10}})

    def _patched_call_agent(self, run_payload):
        original = risk_agent.call_agent

        def dispatch(operation, data=None, **kwargs):
            if operation == "configuration":
                return {
                    "knowledge_base": {"loaded": True, "source": "knowledge_base.xlsx"},
                    "provider": "nvidia",
                    "model": "nvidia/nemotron-3.5-lightning-30b-a3b",
                    "key_configured": True,
                    "configuration_source": "admin",
                }
            if operation == "run":
                payload = deepcopy(run_payload)
                if isinstance(data, dict):
                    thresholds = data.get("thresholds", {}) or {}
                    materiality = data.get("materiality", {}) or {}
                    payload["thresholds"] = {
                        "rounded_materiality": thresholds.get("rounded_materiality", payload.get("thresholds", {}).get("rounded_materiality", 1000)),
                        "pm": thresholds.get("pm", payload.get("thresholds", {}).get("pm", 750)),
                    }
                    payload["materiality"] = {
                        "turnover_figure": materiality.get("turnover_figure", 100),
                        "assets_figure": materiality.get("assets_figure", 120),
                        "pbt_figure": materiality.get("pbt_figure", 90),
                        "effective_figure": materiality.get("effective_figure", thresholds.get("rounded_materiality", 1000)),
                    }
                return payload
            return original(operation, data, **kwargs)

        return dispatch

    def _wait_for_stage(self, allowed, max_polls=40):
        for _ in range(max_polls):
            payload = self.api.get(self.url).json()
            stage = payload["state"]["stage"]
            if stage in allowed:
                return payload
        return self.api.get(self.url).json()

    def test_envelope_transitions_and_event_trail(self):
        self._prepare_scope()
        rows = None
        with patch.object(risk_agent, "call_agent", side_effect=self._patched_call_agent(valid_run_result())):
            self.save("run", {"idempotency_key": "k1"}, expected=202)
        run_response = self._wait_for_stage({"complete", "failed"})
        self.assertEqual(run_response["state"]["stage"], "complete")
        rows = []
        for row in run_response["state"]["review_rows"]:
            rows.append({
                "key": row["key"], "assertion": row["assertion"], "risk": row["risk"],
                "controls": row["controls"], "procedures": row["procedures"],
                "accepted": True, "is_significant_risk": False, "significant_confirmed": False,
                "risk_rating": "moderate", "decision_text": "retain",
            })
        self.save("review", {"rows": rows})
        self.actor = self.admin
        approved = self.save("approve", {"rows": rows})
        self.assertEqual(approved["state"]["stage"], "approved")
        events = approved["state"]["event_trail"]
        self.assertTrue(events)
        self.assertEqual([e["event_id"] for e in events], list(range(1, len(events) + 1)))

    def test_stale_version_returns_409(self):
        self._prepare_scope()
        with self.Session() as db:
            session = db.get(RiskAssessmentSession, "eng-a")
            state = deepcopy(session.state)
            state["required_engagement_context_version"] = state["artifacts"]["engagement_context"]["version"] - 1
            session.state = state
            db.commit()
        revision = self.api.get(self.url).json()["revision"]
        response = self.api.post(self.url + "/run", json={"revision": revision, "idempotency_key": "sv1"})
        self.assertEqual(response.status_code, 409)

    def test_G18_pass(self):
        self._prepare_scope()
        with patch.object(risk_agent, "call_agent", side_effect=self._patched_call_agent(valid_run_result())):
            self.save("run", {"idempotency_key": "g18-pass"}, expected=202)
        payload = self._wait_for_stage({"complete", "failed"})
        self.assertEqual(payload["state"]["stage"], "complete")

    def test_G18_fail(self):
        self.test_stale_version_returns_409()

    def test_immutability_hash_blocks_tamper_after_review(self):
        self._prepare_scope()
        with patch.object(risk_agent, "call_agent", side_effect=self._patched_call_agent(valid_run_result())):
            self.save("run", {"idempotency_key": "k2"}, expected=202)
        run_response = self._wait_for_stage({"complete", "failed"})
        rows = []
        for row in run_response["state"]["review_rows"]:
            rows.append({
                "key": row["key"], "assertion": row["assertion"], "risk": row["risk"],
                "controls": row["controls"], "procedures": row["procedures"],
                "accepted": True, "is_significant_risk": False, "significant_confirmed": False,
                "risk_rating": "moderate", "decision_text": "retain",
            })
        self.save("review", {"rows": rows})
        with self.Session() as db:
            session = db.get(RiskAssessmentSession, "eng-a")
            state = deepcopy(session.state)
            state["context"]["rcm_rows"][0]["risk"] = "tampered"
            session.state = state
            db.commit()
        self.actor = self.admin
        revision = self.api.get(self.url).json()["revision"]
        response = self.api.post(self.url + "/approve", json={"revision": revision, "rows": rows})
        self.assertEqual(response.status_code, 409)

    def test_retry_once_then_failed_quarantine_no_draft_rows(self):
        with self.Session() as db:
            session = db.get(RiskAssessmentSession, "eng-a")
            if not session:
                state = risk_agent.initial_state(db.get(helpers.Engagement, "eng-a"))
                session = RiskAssessmentSession(engagement_id="eng-a", revision=1, state=state, updated_by="client")
                db.add(session)
            session.state["stage"] = "running"
            session.state["context"]["thresholds"] = {"rounded_materiality": 1000, "pm": 750}
            session.state["context"]["materiality"] = {"effective_figure": 1000, "turnover_figure": 100, "assets_figure": 120, "pbt_figure": 90}
            db.commit()

        bad = valid_run_result(status="accepted")
        with patch.object(risk_agent, "call_agent", side_effect=self._patched_call_agent(bad)):
            risk_agent.execute_run("eng-a", 1, "client", "Client")
        with self.Session() as db:
            session = db.get(RiskAssessmentSession, "eng-a")
            self.assertEqual(session.state["stage"], "failed")
            self.assertEqual(session.state.get("quarantine", {}).get("status"), "quarantined")
            self.assertEqual(session.state.get("review_rows", []), [])

    def test_non_json_output_quarantined(self):
        with self.Session() as db:
            session = db.get(RiskAssessmentSession, "eng-a")
            if not session:
                state = risk_agent.initial_state(db.get(helpers.Engagement, "eng-a"))
                session = RiskAssessmentSession(engagement_id="eng-a", revision=1, state=state, updated_by="client")
                db.add(session)
            session.state["stage"] = "running"
            session.state["context"]["thresholds"] = {"rounded_materiality": 1000, "pm": 750}
            session.state["context"]["materiality"] = {"effective_figure": 1000, "turnover_figure": 100, "assets_figure": 120, "pbt_figure": 90}
            db.commit()

        def bad_dispatch(operation, data=None, **kwargs):
            if operation == "configuration":
                return {
                    "knowledge_base": {"loaded": True, "source": "knowledge_base.xlsx"},
                    "provider": "nvidia",
                    "model": "nvidia/nemotron-3.5-lightning-30b-a3b",
                    "key_configured": True,
                    "configuration_source": "admin",
                }
            if operation == "run":
                return "not-json"
            return {}

        with patch.object(risk_agent, "call_agent", side_effect=bad_dispatch):
            risk_agent.execute_run("eng-a", 1, "client", "Client")
        with self.Session() as db:
            session = db.get(RiskAssessmentSession, "eng-a")
            self.assertEqual(session.state["stage"], "failed")
            self.assertEqual(session.state.get("quarantine", {}).get("status"), "quarantined")

    def test_approve_blocked_when_rows_unreviewed(self):
        self._prepare_scope()
        with patch.object(risk_agent, "call_agent", side_effect=self._patched_call_agent(valid_run_result())):
            self.save("run", {"idempotency_key": "k3"}, expected=202)
        run_response = self._wait_for_stage({"complete", "failed"})
        rows = []
        for row in run_response["state"]["review_rows"]:
            rows.append({
                "key": row["key"], "assertion": row["assertion"], "risk": row["risk"],
                "controls": row["controls"], "procedures": row["procedures"],
                "accepted": False, "is_significant_risk": False, "significant_confirmed": False,
                "risk_rating": "moderate", "decision_text": "retain",
            })
        self.actor = self.admin
        revision = self.api.get(self.url).json()["revision"]
        response = self.api.post(self.url + "/approve", json={"revision": revision, "rows": rows})
        self.assertEqual(response.status_code, 400)

    def test_concurrent_run_rejected(self):
        self._prepare_scope()
        with self.Session() as db:
            session = db.get(RiskAssessmentSession, "eng-a")
            state = deepcopy(session.state)
            state["stage"] = "running"
            state["run_started_at"] = datetime.now(timezone.utc).isoformat()
            session.state = state
            db.commit()
        revision = self.api.get(self.url).json()["revision"]
        response = self.api.post(self.url + "/run", json={"revision": revision, "idempotency_key": "k4"})
        self.assertEqual(response.status_code, 409)

    def test_agent_credentials_cannot_call_gate_endpoints(self):
        self.actor = self.client_user
        revision = self.api.get(self.url).json()["revision"]
        self.assertEqual(self.api.post(self.url + "/approve", json={"revision": revision, "rows": []}).status_code, 403)
        self.assertEqual(self.api.post(self.url + "/send-back", json={"revision": revision}).status_code, 403)

    def test_G21_pass(self):
        self._prepare_scope()
        with patch.object(risk_agent, "call_agent", side_effect=self._patched_call_agent(valid_run_result())):
            self.save("run", {"idempotency_key": "g21-pass"}, expected=202)
        payload = self._wait_for_stage({"complete", "failed"})
        self.assertEqual(payload["state"]["stage"], "complete")
        self.actor = self.admin
        revision = self.api.get(self.url).json()["revision"]
        response = self.api.post(self.url + "/send-back", json={"revision": revision})
        self.assertEqual(response.status_code, 200)

    def test_G21_fail(self):
        self.test_agent_credentials_cannot_call_gate_endpoints()

    def test_G22_pass(self):
        self._prepare_scope()
        with patch.object(risk_agent, "call_agent", side_effect=self._patched_call_agent(valid_run_result())):
            self.save("run", {"idempotency_key": "g22-pass"}, expected=202)
        payload = self._wait_for_stage({"complete", "failed"})
        trace = payload["state"].get("trace", {}).get("runs", [])
        self.assertTrue(trace)
        latest = trace[-1]
        for field in ("run_id", "prompt_version", "model_id", "provider", "input_hash", "kb_version", "validator_ruleset_version", "latency_ms", "validation"):
            self.assertIn(field, latest)

    def test_G22_fail(self):
        self._prepare_scope()
        with patch.object(risk_agent, "call_agent", side_effect=self._patched_call_agent(valid_run_result())):
            self.save("run", {"idempotency_key": "g22-fail"}, expected=202)
        payload = self._wait_for_stage({"complete", "failed"})
        rows = []
        for row in payload["state"]["review_rows"]:
            rows.append({
                "key": row["key"], "assertion": row["assertion"], "risk": row["risk"],
                "controls": row["controls"], "procedures": row["procedures"],
                "accepted": True, "is_significant_risk": False, "significant_confirmed": False,
                "risk_rating": "moderate", "decision_text": "retain",
            })
        self.save("review", {"rows": rows})
        with self.Session() as db:
            session = db.get(RiskAssessmentSession, "eng-a")
            state = deepcopy(session.state)
            state["trace"]["runs"] = []
            session.state = state
            db.commit()
        self.actor = self.admin
        revision = self.api.get(self.url).json()["revision"]
        response = self.api.post(self.url + "/approve", json={"revision": revision, "rows": rows})
        self.assertEqual(response.status_code, 400)

    def test_G23_pass(self):
        self._prepare_scope()
        with patch.object(settings, "RISK_AGENT_ALLOWED_MODELS", "nvidia/nemotron-3.5-lightning-30b-a3b"):
            with patch.object(risk_agent, "call_agent", side_effect=self._patched_call_agent(valid_run_result())):
                self.save("run", {"idempotency_key": "g23-pass"}, expected=202)
        payload = self._wait_for_stage({"complete", "failed"})
        self.assertEqual(payload["state"]["stage"], "complete")

    def test_G23_fail(self):
        self._prepare_scope()
        with patch.object(settings, "RISK_AGENT_ALLOWED_MODELS", "some-other-model"):
            revision = self.api.get(self.url).json()["revision"]
            response = self.api.post(self.url + "/run", json={"revision": revision, "idempotency_key": "g23-fail"})
            self.assertEqual(response.status_code, 400)

    def test_kill_switch_fail(self):
        self._prepare_scope()
        with patch.object(settings, "RISK_AGENT_ENABLED", False):
            revision = self.api.get(self.url).json()["revision"]
            response = self.api.post(self.url + "/run", json={"revision": revision, "idempotency_key": "ks-off"})
            self.assertEqual(response.status_code, 503)

    def test_kill_switch_pass(self):
        self._prepare_scope()
        with patch.object(settings, "RISK_AGENT_ENABLED", True):
            with patch.object(risk_agent, "call_agent", side_effect=self._patched_call_agent(valid_run_result())):
                self.save("run", {"idempotency_key": "ks-on"}, expected=202)
        payload = self._wait_for_stage({"complete", "failed"})
        self.assertEqual(payload["state"]["stage"], "complete")

    def test_idempotency_replay_same_key(self):
        self._prepare_scope()
        with patch.object(risk_agent, "call_agent", side_effect=self._patched_call_agent(valid_run_result())):
            first = self.save("run", {"idempotency_key": "idem-1"}, expected=202)
            second = self.save("run", {"idempotency_key": "idem-1"}, expected=202)
        self.assertEqual(second["state"].get("run_initiated_by"), first["state"].get("run_initiated_by"))
        self.assertIn(second["state"]["stage"], {"running", "complete"})

    def test_run_cap_fail(self):
        self._prepare_scope()
        with self.Session() as db:
            session = db.get(RiskAssessmentSession, "eng-a")
            state = deepcopy(session.state)
            state["run_history"] = [datetime.now(timezone.utc).isoformat()]
            session.state = state
            db.commit()
        with patch.object(settings, "RISK_AGENT_RUN_CAP_PER_ENGAGEMENT_PER_DAY", 1):
            revision = self.api.get(self.url).json()["revision"]
            response = self.api.post(self.url + "/run", json={"revision": revision, "idempotency_key": "cap-1"})
            self.assertEqual(response.status_code, 429)

    def test_redaction_trace_enabled(self):
        self._prepare_scope()
        with patch.object(settings, "RISK_AGENT_REDACTION_ENABLED", True):
            with patch.object(risk_agent, "call_agent", side_effect=self._patched_call_agent(valid_run_result())):
                self.save("run", {"idempotency_key": "redact-on"}, expected=202)
        payload = self._wait_for_stage({"complete", "failed"})
        redaction = payload["state"].get("trace", {}).get("runs", [])[-1].get("redaction", {})
        self.assertTrue(redaction.get("enabled"))
        self.assertIn("token_map", redaction)

    def test_approver_separation_flag_fail(self):
        self.actor = self.admin
        self._prepare_scope()
        with patch.object(settings, "RISK_AGENT_REQUIRE_DIFFERENT_APPROVER", True):
            with patch.object(risk_agent, "call_agent", side_effect=self._patched_call_agent(valid_run_result())):
                self.save("run", {"idempotency_key": "sep-1"}, expected=202)
            payload = self._wait_for_stage({"complete", "failed"})
            rows = []
            for row in payload["state"]["review_rows"]:
                rows.append({
                    "key": row["key"], "assertion": row["assertion"], "risk": row["risk"],
                    "controls": row["controls"], "procedures": row["procedures"],
                    "accepted": True, "is_significant_risk": False, "significant_confirmed": False,
                    "risk_rating": "moderate", "decision_text": "retain",
                })
            self.save("review", {"rows": rows})
            # Initiator is admin; fail when same user tries to approve under policy.
            revision = self.api.get(self.url).json()["revision"]
            response = self.api.post(self.url + "/approve", json={"revision": revision, "rows": rows})
            self.assertEqual(response.status_code, 403)

    def test_non_admin_cannot_change_agent_settings(self):
        self.actor = self.client_user
        payload = {
            "enabled": True,
            "provider": "openai-compatible",
            "model": "local",
            "base_url": "http://127.0.0.1:9000/v1",
            "timeout_seconds": 45,
            "api_key": "dummy",
        }
        self.assertEqual(self.api.put(self.endpoint, json=payload).status_code, 403)

    def test_bypass_no_persistence_of_unvalidated_output(self):
        self._prepare_scope()
        bad = valid_run_result(status="accepted")
        with patch.object(risk_agent, "call_agent", side_effect=self._patched_call_agent(bad)):
            self.save("run", {"idempotency_key": "k5"}, expected=202)
        session = self._wait_for_stage({"failed", "complete"})["state"]
        self.assertEqual(session["stage"], "failed")
        self.assertEqual(session.get("review_rows", []), [])
        self.assertEqual(session.get("quarantine", {}).get("status"), "quarantined")


if __name__ == "__main__":
    unittest.main()
