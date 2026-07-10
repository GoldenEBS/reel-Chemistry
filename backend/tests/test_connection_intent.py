"""Tests for the connection_intent tag system (replaces legacy relationship_intent).

Uses module-scoped users (2 registrations total) to stay under the
register rate limit (5/minute per IP). Tests within classes are order-dependent.
"""
import time

import pytest


@pytest.fixture(scope="module")
def intent_user(base_url):
    """Fresh user for the PATCH intent flow tests."""
    import requests
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    email = f"intent_a_{int(time.time() * 1000)}@setmatch.com"
    resp = s.post(
        f"{base_url}/api/auth/register",
        json={"email": email, "password": "Test1234", "name": "IntentTesterA"},
    )
    assert resp.status_code == 200, resp.text
    token = resp.json()["session_token"]
    return {"headers": {"Authorization": f"Bearer {token}"}}


@pytest.fixture(scope="module")
def profile_user(base_url):
    """Fresh user for profile PUT + discover filter tests."""
    import requests
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    email = f"intent_b_{int(time.time() * 1000)}@setmatch.com"
    resp = s.post(
        f"{base_url}/api/auth/register",
        json={"email": email, "password": "Test1234", "name": "IntentTesterB"},
    )
    assert resp.status_code == 200, resp.text
    token = resp.json()["session_token"]
    return {"headers": {"Authorization": f"Bearer {token}"}}


class TestIntentPatch:
    """PATCH /api/profile/intent — first-time set vs confirmed change (ordered)."""

    def test_01_first_time_set_needs_no_confirmation(self, base_url, api_client, intent_user):
        resp = api_client.patch(
            f"{base_url}/api/profile/intent",
            json={"connection_intent": "dating", "dating_seriousness": ["Long-term"]},
            headers=intent_user["headers"],
        )
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["connection_intent"] == "dating"
        assert data["dating_seriousness"] == ["Long-term"]

    def test_02_change_without_confirmation_rejected(self, base_url, api_client, intent_user):
        resp = api_client.patch(
            f"{base_url}/api/profile/intent",
            json={"connection_intent": "friends"},
            headers=intent_user["headers"],
        )
        assert resp.status_code == 409
        assert "confirm" in resp.json()["detail"].lower()

    def test_03_change_with_confirmation_succeeds_and_clears_seriousness(self, base_url, api_client, intent_user):
        resp = api_client.patch(
            f"{base_url}/api/profile/intent",
            json={"connection_intent": "collaborate", "confirmed": True},
            headers=intent_user["headers"],
        )
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["connection_intent"] == "collaborate"
        # non-dating/open intents must not carry seriousness
        assert data["dating_seriousness"] == []

    def test_04_same_intent_reset_needs_no_confirmation(self, base_url, api_client, intent_user):
        resp = api_client.patch(
            f"{base_url}/api/profile/intent",
            json={"connection_intent": "collaborate"},
            headers=intent_user["headers"],
        )
        assert resp.status_code == 200

    def test_05_invalid_intent_rejected(self, base_url, api_client, intent_user):
        resp = api_client.patch(
            f"{base_url}/api/profile/intent",
            json={"connection_intent": "networking"},
            headers=intent_user["headers"],
        )
        assert resp.status_code == 400

    def test_06_requires_auth(self, base_url, api_client):
        resp = api_client.patch(
            f"{base_url}/api/profile/intent",
            json={"connection_intent": "dating"},
        )
        assert resp.status_code == 401


class TestProfilePutIntent:
    """PUT /api/profile/me with the new fields (onboarding path)."""

    def test_put_profile_with_intent_fields(self, base_url, api_client, profile_user):
        resp = api_client.put(
            f"{base_url}/api/profile/me",
            json={
                "name": "Intent Tester",
                "age": 30,
                "connection_intent": "open",
                "dating_seriousness": ["Long-term", "Figuring it out"],
            },
            headers=profile_user["headers"],
        )
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["connection_intent"] == "open"
        assert data["dating_seriousness"] == ["Long-term", "Figuring it out"]
        assert "relationship_intent" not in data

    def test_put_profile_invalid_intent_rejected(self, base_url, api_client, profile_user):
        resp = api_client.put(
            f"{base_url}/api/profile/me",
            json={"connection_intent": "situationship"},
            headers=profile_user["headers"],
        )
        assert resp.status_code == 400

    def test_put_profile_clears_seriousness_for_friends(self, base_url, api_client, profile_user):
        resp = api_client.put(
            f"{base_url}/api/profile/me",
            json={"connection_intent": "friends", "dating_seriousness": ["Casual"]},
            headers=profile_user["headers"],
        )
        assert resp.status_code == 200
        assert resp.json()["dating_seriousness"] == []


class TestDiscoverIntentFilters:
    """GET /api/discover filtering by connection_intent + dating_seriousness."""

    def test_filter_each_intent_returns_only_that_intent(self, base_url, api_client, profile_user):
        for intent in ["dating", "friends", "collaborate", "open"]:
            resp = api_client.get(
                f"{base_url}/api/discover?connection_intent={intent}&limit=50",
                headers=profile_user["headers"],
            )
            assert resp.status_code == 200
            for profile in resp.json():
                assert profile.get("connection_intent") == intent
                assert "relationship_intent" not in profile

    def test_filter_seriousness_within_dating(self, base_url, api_client, profile_user):
        resp = api_client.get(
            f"{base_url}/api/discover?connection_intent=dating&dating_seriousness=Long-term,Casual&limit=50",
            headers=profile_user["headers"],
        )
        assert resp.status_code == 200
        for profile in resp.json():
            assert profile.get("connection_intent") == "dating"
            assert set(profile.get("dating_seriousness", [])) & {"Long-term", "Casual"}

    def test_invalid_intent_filter_rejected(self, base_url, api_client, profile_user):
        resp = api_client.get(
            f"{base_url}/api/discover?connection_intent=romance",
            headers=profile_user["headers"],
        )
        assert resp.status_code == 400
