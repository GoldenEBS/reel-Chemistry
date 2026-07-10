"""Deep test for sliding-session extension in get_current_user.

We register a user via the public API, then reach directly into MongoDB
(same DB the backend uses locally) to move the session's expires_at to
within the 7-day sliding window, then call /auth/me and assert the DB
now shows an expiry ~30 days in the future.
"""

import os
import time
from datetime import datetime, timezone, timedelta

import pytest
import requests
from pymongo import MongoClient


BASE_URL = os.environ.get("EXPO_PUBLIC_BACKEND_URL", "").rstrip("/")
MONGO_URL = os.environ.get("MONGO_URL", "mongodb://localhost:27017")
DB_NAME = os.environ.get("DB_NAME", "test_database")


@pytest.fixture(scope="module")
def mongo():
    client = MongoClient(MONGO_URL)
    yield client[DB_NAME]
    client.close()


def _unique_email(tag: str) -> str:
    return f"TEST_slide_{tag}_{int(time.time() * 1000)}@reelconnection.app"


def test_session_within_7_days_gets_renewed_to_30(mongo):
    email = _unique_email("renew")
    r = requests.post(f"{BASE_URL}/api/auth/register", json={
        "email": email, "password": "Test1234", "name": "SlidingSessionTest"
    })
    assert r.status_code == 200, f"register failed: {r.status_code} {r.text}"
    token = r.json()["session_token"]

    # Force expiry to be 3 days from now (well within 7-day sliding window)
    soon = datetime.now(timezone.utc) + timedelta(days=3)
    res = mongo.user_sessions.update_one(
        {"session_token": token}, {"$set": {"expires_at": soon}}
    )
    assert res.modified_count == 1, "Test setup failed: could not shorten session expiry"

    # Hit /auth/me — should trigger sliding renewal
    r = requests.get(f"{BASE_URL}/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200, f"/auth/me failed after shortening expiry: {r.text}"

    # Read expiry back from DB — should be ~30 days out now
    doc = mongo.user_sessions.find_one({"session_token": token})
    assert doc is not None
    new_exp = doc["expires_at"]
    if new_exp.tzinfo is None:
        new_exp = new_exp.replace(tzinfo=timezone.utc)
    delta = new_exp - datetime.now(timezone.utc)
    assert delta > timedelta(days=25), (
        f"Sliding renewal did not extend session to ~30 days. New delta: {delta}"
    )


def test_session_not_within_7_days_is_not_renewed(mongo):
    """A session with >7 days remaining should NOT be pushed forward."""
    email = _unique_email("noop")
    r = requests.post(f"{BASE_URL}/api/auth/register", json={
        "email": email, "password": "Test1234", "name": "NoRenewalTest"
    })
    assert r.status_code == 200, f"register failed: {r.status_code} {r.text}"
    token = r.json()["session_token"]

    # Force expiry to be 20 days from now (outside 7-day sliding window)
    target = datetime.now(timezone.utc) + timedelta(days=20)
    mongo.user_sessions.update_one(
        {"session_token": token}, {"$set": {"expires_at": target}}
    )
    before = mongo.user_sessions.find_one({"session_token": token})["expires_at"]
    if before.tzinfo is None:
        before = before.replace(tzinfo=timezone.utc)

    # Call /auth/me
    r = requests.get(f"{BASE_URL}/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200

    after = mongo.user_sessions.find_one({"session_token": token})["expires_at"]
    if after.tzinfo is None:
        after = after.replace(tzinfo=timezone.utc)
    # Expiry should be effectively unchanged (allow tiny clock drift)
    assert abs((after - before).total_seconds()) < 5, (
        f"Session with >7 days remaining was unexpectedly renewed. before={before} after={after}"
    )
