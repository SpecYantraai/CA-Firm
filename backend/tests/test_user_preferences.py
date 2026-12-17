from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.v1.endpoints.preferences import router as preferences_router
from app.core.database import Base, get_db
from app.core.deps import get_current_user
from app.models.models import User


class UserPreferencesApiTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine, expire_on_commit=False)

        with self.Session() as db:
            self.user_a = User(user_id="u-a", full_name="A", email="a@example.test", hashed_password="x", role="Admin", initials="A")
            self.user_b = User(user_id="u-b", full_name="B", email="b@example.test", hashed_password="x", role="Admin", initials="B")
            db.add_all([self.user_a, self.user_b])
            db.commit()

        app = FastAPI()
        app.include_router(preferences_router, prefix="/api/v1")

        def _db():
            with self.Session() as db:
                yield db

        app.dependency_overrides[get_db] = _db
        self.current_user = self.user_a
        app.dependency_overrides[get_current_user] = lambda: self.current_user
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()
        self.engine.dispose()

    def test_patch_and_get_preferences(self):
        ts = datetime.now(timezone.utc).isoformat()
        res = self.client.patch(
            "/api/v1/preferences",
            json={
                "items": [
                    {
                        "key": "v1.global.engagements.view",
                        "value": "grid",
                        "updated_at": ts,
                        "sync": True,
                    }
                ]
            },
        )
        self.assertEqual(res.status_code, 200, res.text)

        got = self.client.get("/api/v1/preferences")
        self.assertEqual(got.status_code, 200)
        keys = {item["key"] for item in got.json()["items"]}
        self.assertIn("v1.global.engagements.view", keys)

    def test_last_write_wins_by_timestamp(self):
        now = datetime.now(timezone.utc)
        older = (now - timedelta(minutes=1)).isoformat()
        newer = now.isoformat()

        self.client.patch(
            "/api/v1/preferences",
            json={"items": [{"key": "v1.global.engagements.view", "value": "table", "updated_at": newer, "sync": True}]},
        )
        res = self.client.patch(
            "/api/v1/preferences",
            json={"items": [{"key": "v1.global.engagements.view", "value": "grid", "updated_at": older, "sync": True}]},
        )
        self.assertEqual(res.status_code, 200)

        got = self.client.get("/api/v1/preferences").json()["items"]
        value = next(item["value"] for item in got if item["key"] == "v1.global.engagements.view")
        self.assertEqual(value, "table")

    def test_invalid_key_is_rejected(self):
        ts = datetime.now(timezone.utc).isoformat()
        res = self.client.patch(
            "/api/v1/preferences",
            json={"items": [{"key": "invalid.key", "value": 1, "updated_at": ts, "sync": True}]},
        )
        self.assertEqual(res.status_code, 400)

    def test_preferences_are_user_scoped(self):
        ts = datetime.now(timezone.utc).isoformat()
        self.client.patch(
            "/api/v1/preferences",
            json={"items": [{"key": "v1.global.engagements.view", "value": "grid", "updated_at": ts, "sync": True}]},
        )

        self.current_user = self.user_b
        got = self.client.get("/api/v1/preferences")
        self.assertEqual(got.status_code, 200)
        self.assertEqual(got.json()["items"], [])


if __name__ == "__main__":
    unittest.main()
