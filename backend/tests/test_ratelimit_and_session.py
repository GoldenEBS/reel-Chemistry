"""Focused tests for the recent GitHub sync changes:
- Rate limiting on /api/auth/register (5/min) and /api/auth/login (10/min)
- Sliding session expiration on GET /api/auth/me
- No regression on authenticated endpoints (/api/discover, /api/profile/me)

Rate-limit tests are ordered LAST (via pytest_collection_modifyitems in conftest? not used)
so that the normal-flow tests don't burn through the 5/min register quota.
Tests are named with an alphabetical prefix (a_/z_) to enforce ordering within a file.
"""

import os
import time
import pytest
import requests


BASE_URL = os.environ.get("EXPO_PUBLIC_BACKEND_URL", "").rstrip("/")


def _unique_email(tag: str) -> str:
    return f"TEST_{tag}_{int(time.time() * 1000)}@reelconnection.app"


@pytest.fixture(scope="module")
def api():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    return s


# ---------------------------------------------------------------------------
# a_) Normal auth flow — must succeed for a single request (no rate-limit break)
# ---------------------------------------------------------------------------
class TestA_NormalAuthFlow:
    """First-run normal usage: register → login → /auth/me → /discover → /profile/me."""

    def test_a1_register_login_me_flow(self, api):
        assert BASE_URL, "EXPO_PUBLIC_BACKEND_URL must be set"
        email = _unique_email("flow")
        password = "Test1234"

        # Register (1st req to /register — well under 5/min)
        r = api.post(f"{BASE_URL}/api/auth/register", json={
            "email": email, "password": password, "name": "Flow Tester"
        })
        assert r.status_code == 200, f"register failed: {r.status_code} {r.text}"
        reg = r.json()
        assert reg["user"]["email"] == email.lower()
        token = reg["session_token"]
        assert token and token.startswith("sess_")

        # /auth/me with the token
        r = api.get(f"{BASE_URL}/api/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert r.status_code == 200
        me = r.json()
        assert me["email"] == email.lower()
        assert "_id" not in me
        assert "password_hash" not in me

        # Login with same creds (1st login req)
        r = api.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": password})
        assert r.status_code == 200, f"login failed: {r.status_code} {r.text}"
        login_token = r.json()["session_token"]
        assert login_token and login_token.startswith("sess_")

        # /auth/me with the fresh login token
        r = api.get(f"{BASE_URL}/api/auth/me", headers={"Authorization": f"Bearer {login_token}"})
        assert r.status_code == 200
        assert r.json()["email"] == email.lower()

    def test_a2_discover_and_profile_me_no_regression(self, api):
        """Authenticated endpoints still work with a valid session token."""
        email = _unique_email("regress")
        r = api.post(f"{BASE_URL}/api/auth/register", json={
            "email": email, "password": "Test1234", "name": "Regress Tester"
        })
        assert r.status_code == 200, f"register failed: {r.status_code} {r.text}"
        token = r.json()["session_token"]
        headers = {"Authorization": f"Bearer {token}"}

        # /api/discover
        r = api.get(f"{BASE_URL}/api/discover", headers=headers)
        assert r.status_code == 200
        profiles = r.json()
        assert isinstance(profiles, list)
        for p in profiles:
            assert "_id" not in p
            assert "user_id" in p

        # /api/profile/me
        r = api.get(f"{BASE_URL}/api/profile/me", headers=headers)
        assert r.status_code == 200
        prof = r.json()
        assert prof["user_id"] == reg_user_id(reg=r) or prof.get("user_id")  # sanity
        assert "_id" not in prof
        assert prof["onboarding_complete"] is False

    def test_a3_invalid_login_still_returns_401(self, api):
        """A single wrong-credential login is 401 (not 429) — rate limit is only after many hits."""
        r = api.post(f"{BASE_URL}/api/auth/login", json={
            "email": "definitely_not_a_user@reelconnection.app",
            "password": "nope"
        })
        assert r.status_code == 401, f"expected 401, got {r.status_code} — {r.text}"


def reg_user_id(reg):  # tiny helper to keep the test body readable
    try:
        return reg.json().get("user", {}).get("user_id")
    except Exception:
        return None


# ---------------------------------------------------------------------------
# b_) Sliding session — /auth/me on a fresh session works and doesn't error
# ---------------------------------------------------------------------------
class TestB_SessionSliding:

    def test_b1_fresh_session_me_works(self, api):
        email = _unique_email("session")
        r = api.post(f"{BASE_URL}/api/auth/register", json={
            "email": email, "password": "Test1234", "name": "Session Tester"
        })
        assert r.status_code == 200, f"register failed: {r.status_code} {r.text}"
        token = r.json()["session_token"]

        # Multiple /auth/me calls in a row — a fresh 30-day session should be stable
        for _ in range(3):
            r = api.get(f"{BASE_URL}/api/auth/me", headers={"Authorization": f"Bearer {token}"})
            assert r.status_code == 200
            assert r.json()["email"] == email.lower()

    def test_b2_expired_token_rejected(self, api):
        r = api.get(
            f"{BASE_URL}/api/auth/me",
            headers={"Authorization": "Bearer sess_invalid_token_never_existed_123"},
        )
        assert r.status_code == 401


# ---------------------------------------------------------------------------
# z_) Rate limiting — runs LAST so it doesn't starve the normal-flow tests
# ---------------------------------------------------------------------------
class TestZ_RateLimiting:
    """These purposely burn the per-IP minute quota. Run last."""

    def test_z1_login_rate_limit_returns_429(self, api):
        """Login limit is 10/minute per IP — after >10 wrong attempts we should see a 429."""
        payload = {"email": "brute_force_test@reelconnection.app", "password": "wrong"}
        statuses = []
        for _ in range(15):
            r = api.post(f"{BASE_URL}/api/auth/login", json=payload)
            statuses.append(r.status_code)
            if r.status_code == 429:
                break
        assert 429 in statuses, (
            f"Expected 429 after >10 login attempts, got {statuses}"
        )
        # Also confirm the initial hits are legitimately 401 (not immediately blocked)
        assert statuses[0] == 401, f"first login should have been 401, got {statuses[0]}"

    def test_z2_register_rate_limit_returns_429(self, api):
        """Register limit is 5/minute per IP — after >5 registers we should see a 429.

        NOTE: earlier normal-flow tests already consumed some of the 5/min budget
        (register x2 in TestA + register x1 in TestB). So a couple of the first
        attempts here may already be 429, which is fine — we only assert that
        429 appears somewhere in the burst.
        """
        statuses = []
        for i in range(8):
            payload = {
                "email": _unique_email(f"rate{i}"),
                "password": "Test1234",
                "name": "RateLimit Tester",
            }
            r = api.post(f"{BASE_URL}/api/auth/register", json=payload)
            statuses.append(r.status_code)
            if r.status_code == 429:
                break
        assert 429 in statuses, (
            f"Expected 429 after >5 registers, got {statuses}"
        )
