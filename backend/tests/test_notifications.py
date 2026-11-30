"""Notification API and event-hook tests."""
from __future__ import annotations

import tempfile
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.v1.endpoints.engagements import router as engagements_router
from app.api.v1.endpoints.notifications import router as notifications_router
from app.core.database import Base, get_db
from app.core.deps import get_current_user
from app.core.config import settings
from app.models.models import (
    ClientRequest,
    Engagement,
    EngagementUser,
    Notification,
    RiskAssessmentSession,
    Section,
    User,
)
from app.services import notifications as notification_service
from app.services import risk_agent as risk_bridge


class _ValidationStub:
    def to_dict(self):
        return {"ok": True, "errors": [], "warnings": []}


class NotificationApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.old_storage = settings.FILE_STORAGE_PATH
        settings.FILE_STORAGE_PATH = self.temp.name

        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine, expire_on_commit=False)

        with self.Session() as db:
            self.admin = User(user_id="admin", full_name="Admin", email="admin@example.test", hashed_password="x", role="Admin", initials="AD")
            self.manager = User(user_id="manager", full_name="Manager", email="manager@example.test", hashed_password="x", role="Audit Manager", initials="MG")
            self.staff = User(user_id="staff", full_name="Staff", email="staff@example.test", hashed_password="x", role="Audit Executive", initials="ST")
            db.add_all([self.admin, self.manager, self.staff])

            db.add(Engagement(engagement_id="eng-a", client_name="Client A", financial_year="2025-26", created_by="admin", workflow_override=True))
            db.add(Engagement(engagement_id="eng-b", client_name="Client B", financial_year="2025-26", created_by="admin", workflow_override=True))
            db.add(EngagementUser(engagement_id="eng-a", user_id="staff", role="Preparer", assigned_by="admin"))
            db.add(Section(section_id="sec-a-2000", engagement_id="eng-a", section_code="2000", section_name="Planning"))

            db.add(ClientRequest(
                request_id="req-1",
                engagement_id="eng-a",
                title="Upload FS",
                created_by="manager",
                created_by_name="Manager",
            ))

            db.add(RiskAssessmentSession(
                engagement_id="eng-a",
                revision=1,
                state={
                    "stage": "running",
                    "context": {
                        "confirmed_mcotabds": ["Inventory"],
                        "thresholds": {"rounded_materiality": 1000, "pm": 750},
                        "materiality": {"effective_figure": 1000, "turnover_basis": 1000, "assets_basis": 1000, "pbt_basis": 1000},
                    },
                    "review_rows": [],
                    "trace": {"runs": []},
                },
                updated_by="staff",
            ))

            db.commit()

        app = FastAPI()
        app.include_router(engagements_router, prefix="/api/v1")
        app.include_router(notifications_router, prefix="/api/v1")

        def _db():
            with self.Session() as db:
                yield db

        app.dependency_overrides[get_db] = _db
        self.current_user = self.staff
        app.dependency_overrides[get_current_user] = lambda: self.current_user
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()
        self.engine.dispose()
        settings.FILE_STORAGE_PATH = self.old_storage
        self.temp.cleanup()

    def test_unread_and_mark_read_flow(self):
        with self.Session() as db:
            notification_service.create_notification(
                db,
                user_id="staff",
                event_type="test.event",
                category="general",
                title="Test",
                engagement_id="eng-a",
            )
            db.commit()

        counts = self.client.get("/api/v1/notifications/unread-count")
        self.assertEqual(counts.status_code, 200)
        self.assertEqual(counts.json()["unread_count"], 1)

        listed = self.client.get("/api/v1/notifications")
        self.assertEqual(listed.status_code, 200)
        item = listed.json()["data"][0]
        mark = self.client.patch(f"/api/v1/notifications/{item['notification_id']}/read")
        self.assertEqual(mark.status_code, 200)

        counts_after = self.client.get("/api/v1/notifications/unread-count")
        self.assertEqual(counts_after.json()["unread_count"], 0)

    def test_permission_filtering_hides_other_engagement_details(self):
        with self.Session() as db:
            notification_service.create_notification(
                db,
                user_id="staff",
                event_type="test.event",
                category="general",
                title="Visible",
                engagement_id="eng-a",
            )
            notification_service.create_notification(
                db,
                user_id="staff",
                event_type="test.event",
                category="general",
                title="Hidden",
                engagement_id="eng-b",
            )
            db.commit()

        listed = self.client.get("/api/v1/notifications")
        self.assertEqual(listed.status_code, 200)
        titles = {row["title"] for row in listed.json()["data"]}
        self.assertIn("Visible", titles)
        self.assertNotIn("Hidden", titles)

    def test_client_reply_notification_created(self):
        self.current_user = self.manager
        file_content = b"dummy client file"
        res = self.client.post(
            "/api/v1/engagements/client-requests/req-1/upload",
            files={"file": ("evidence.txt", file_content, "text/plain")},
        )
        self.assertEqual(res.status_code, 200, res.text)

        with self.Session() as db:
            row = db.query(Notification).filter(Notification.event_type == "client_request.reply").first()
            self.assertIsNotNone(row)
            self.assertEqual(row.engagement_id, "eng-a")

    def test_engagement_delete_notification_created(self):
        self.current_user = self.admin
        res = self.client.patch(
            "/api/v1/engagements/eng-a/delete",
            json={
                "reason": "Test delete path",
                "confirm_client_name": "Client A",
                "confirm_sensitive_delete": True,
            },
        )
        self.assertEqual(res.status_code, 200, res.text)

        with self.Session() as db:
            row = db.query(Notification).filter(Notification.event_type == "engagement.deleted").first()
            self.assertIsNotNone(row)

    def test_risk_agent_complete_and_failed_notifications_created(self):
        def _call_agent_success(operation, data=None, **kwargs):
            if operation == "configuration":
                return {"provider": "test", "model": "test-model", "knowledge_base": {"source": "kb"}}
            if operation == "run":
                return {
                    "agent_version": "v1",
                    "rcm_rows": [
                        {
                            "mcotabd": "Inventory",
                            "assertion": "Occurrence",
                            "risk": "Inventory valuation risk",
                            "ca": "Control",
                            "sp": "Procedure",
                            "source": "llm_generated",
                        }
                    ],
                }
            raise AssertionError(operation)

        with patch("app.core.database.SessionLocal", self.Session), patch.object(risk_bridge, "call_agent", side_effect=_call_agent_success), patch.object(risk_bridge, "validate_a1_or_raise", return_value=_ValidationStub()):
            risk_bridge.execute_run("eng-a", 1, "staff", "Staff")

        with self.Session() as db:
            self.assertIsNotNone(db.query(Notification).filter(Notification.event_type == "risk_agent.gate_pending").first())

        with self.Session() as db:
            session = db.get(RiskAssessmentSession, "eng-a")
            session.revision += 1
            session.state["stage"] = "running"
            db.commit()

        def _call_agent_failure(operation, data=None, **kwargs):
            if operation == "configuration":
                return {"provider": "test", "model": "test-model", "knowledge_base": {"source": "kb"}}
            if operation == "run":
                raise RuntimeError("Boom")
            raise AssertionError(operation)

        with patch("app.core.database.SessionLocal", self.Session), patch.object(risk_bridge, "call_agent", side_effect=_call_agent_failure):
            risk_bridge.execute_run("eng-a", 3, "staff", "Staff")

        with self.Session() as db:
            self.assertIsNotNone(db.query(Notification).filter(Notification.event_type == "risk_agent.failed").first())


if __name__ == "__main__":
    unittest.main()
