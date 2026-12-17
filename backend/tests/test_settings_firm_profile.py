import unittest

from tests import test_risk_agent as helpers
from app.api.v1.endpoints import settings, engagements


class FirmProfileSettingsTests(unittest.TestCase):
    def setUp(self):
        helpers.AgentIntegrationTests.setUp(self)
        self.api.app.include_router(settings.router, prefix="/api/v1")
        self.api.app.include_router(engagements.router, prefix="/api/v1")
        self.endpoint = "/api/v1/settings/firm-profile"
        self.actor = self.admin

    tearDown = helpers.AgentIntegrationTests.tearDown

    def test_firm_profile_admin_only_and_persistence(self):
        self.actor = self.client_user
        payload = {
            "firm_name": "Specentra & Associates",
            "frn": "123456W",
            "pan": "ABCDE1234F",
            "gstin": "27ABCDE1234F1Z5",
            "contact_email": "office@specentra.test",
            "phone": "+91-1234567890",
            "address": "Mumbai",
            "fy_start_month": 4,
            "partners": ["CA Partner"],
            "signatories": ["CA Partner"],
            "letterhead_note": "Confidential",
            "logo_data_url": None,
            "logo_name": None,
            "logo_mime_type": None,
            "logo_size_bytes": None,
        }
        self.assertEqual(self.api.get(self.endpoint).status_code, 403)
        self.assertEqual(self.api.put(self.endpoint, json=payload).status_code, 403)

        self.actor = self.admin
        result = self.api.put(self.endpoint, json=payload)
        self.assertEqual(result.status_code, 200, result.text)
        data = result.json()["data"]
        self.assertEqual(data["frn"], "123456W")
        self.assertEqual(data["pan"], "ABCDE1234F")
        self.assertEqual(data["gstin"], "27ABCDE1234F1Z5")
        self.assertEqual(data["firm_name"], payload["firm_name"])
        self.assertEqual(data["partners"], ["CA Partner"])

        loaded = self.api.get(self.endpoint)
        self.assertEqual(loaded.status_code, 200)
        self.assertEqual(loaded.json()["firm_name"], payload["firm_name"])

    def test_firm_profile_validation(self):
        self.actor = self.admin
        bad = {
            "firm_name": "Specentra",
            "frn": "12X",
            "fy_start_month": 4,
            "partners": [],
            "signatories": [],
        }
        result = self.api.put(self.endpoint, json=bad)
        self.assertEqual(result.status_code, 400)
        self.assertIn("FRN", result.text)

    def test_workflow_override_requires_reason(self):
        self.actor = self.admin
        endpoint = "/api/v1/engagements/eng-a/toggle-workflow-override"
        missing = self.api.patch(endpoint, json={})
        self.assertEqual(missing.status_code, 422)

        short = self.api.patch(endpoint, json={"reason": "short"})
        self.assertEqual(short.status_code, 422)

        valid = self.api.patch(endpoint, json={"reason": "Urgent review unblocked for gate issue."})
        self.assertEqual(valid.status_code, 200, valid.text)


if __name__ == "__main__":
    unittest.main()
