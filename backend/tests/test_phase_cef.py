"""
Backend smoke tests for Phase C (profile enhancements) + Phase E (universal search)
+ Phase F (referral code + crew tagging).
"""
import os
import time
import pytest
import requests

BASE_URL = os.environ.get("EXPO_PUBLIC_BACKEND_URL", "").rstrip("/") or \
           os.environ.get("EXPO_BACKEND_URL", "").rstrip("/")

OWNER_EMAIL = "uitest_1783682806@reelconnection.app"
OWNER_PASSWORD = "Test1234"
EXPECTED_REFERRAL_CODE = "UX068"


@pytest.fixture(scope="module")
def owner_token():
    """Log in as the OWNER test user and return the session token."""
    assert BASE_URL, "EXPO_PUBLIC_BACKEND_URL missing from env"
    resp = requests.post(
        f"{BASE_URL}/api/auth/login",
        json={"email": OWNER_EMAIL, "password": OWNER_PASSWORD},
        timeout=15,
    )
    assert resp.status_code == 200, f"OWNER login failed: {resp.status_code} {resp.text}"
    data = resp.json()
    token = data.get("session_token") or data.get("token")
    assert token, f"No token in login response: {data}"
    return token


@pytest.fixture(scope="module")
def owner_headers(owner_token):
    return {"Authorization": f"Bearer {owner_token}", "Content-Type": "application/json"}


# ─────────────────────────── Phase F: Referral ───────────────────────────
class TestReferrals:
    def test_referrals_me(self, owner_headers):
        r = requests.get(f"{BASE_URL}/api/referrals/me", headers=owner_headers, timeout=10)
        assert r.status_code == 200, f"{r.status_code} {r.text}"
        d = r.json()
        assert d.get("referral_code") == EXPECTED_REFERRAL_CODE, f"Got code: {d.get('referral_code')}"
        assert d.get("completed_referrals") == 0
        assert d.get("referrals_needed") == 10
        assert d.get("free_month_credits") == 0


# ─────────────────────────── Phase C: Quote of the day ──────────────────
class TestQuoteOfDay:
    def test_quote_shape_and_nonempty(self, owner_headers):
        r = requests.get(f"{BASE_URL}/api/quote-of-the-day", headers=owner_headers, timeout=15)
        assert r.status_code == 200, f"{r.status_code} {r.text}"
        d = r.json()
        for k in ("intent", "quote", "author"):
            assert k in d, f"Missing field {k} in {d}"
        assert isinstance(d["quote"], str) and len(d["quote"].strip()) > 0


# ─────────────────────────── Phase C: Interest count ────────────────────
class TestInterestCount:
    def test_interest_count(self, owner_headers):
        r = requests.get(f"{BASE_URL}/api/me/interest-count", headers=owner_headers, timeout=10)
        assert r.status_code == 200, f"{r.status_code} {r.text}"
        d = r.json()
        assert "count" in d
        assert d["count"] == 0


# ─────────────────────────── Phase C: Favorite quote ────────────────────
class TestFavoriteQuote:
    def test_patch_and_verify_persist(self, owner_headers):
        payload = {"favorite_quote": "TEST_ Test quote", "favorite_quote_author": "TEST_ Test Author"}
        r = requests.patch(
            f"{BASE_URL}/api/me/favorite-quote",
            headers=owner_headers,
            json=payload,
            timeout=10,
        )
        assert r.status_code == 200, f"{r.status_code} {r.text}"
        assert r.json().get("ok") is True

        # Verify persisted via GET /profile/me
        g = requests.get(f"{BASE_URL}/api/profile/me", headers=owner_headers, timeout=10)
        assert g.status_code == 200
        prof = g.json()
        assert prof.get("favorite_quote") == payload["favorite_quote"]
        assert prof.get("favorite_quote_author") == payload["favorite_quote_author"]


# ─────────────────────────── Phase C: Trailer toggle ────────────────────
class TestTrailer:
    def test_toggle_on_then_off(self, owner_headers):
        try:
            r = requests.patch(
                f"{BASE_URL}/api/me/trailer",
                headers=owner_headers,
                json={"in_trailer": True},
                timeout=10,
            )
            assert r.status_code == 200, f"{r.status_code} {r.text}"
            assert r.json().get("in_trailer") is True

            # verify via profile
            g = requests.get(f"{BASE_URL}/api/profile/me", headers=owner_headers, timeout=10)
            assert g.json().get("in_trailer") is True
        finally:
            # Always restore to false
            r2 = requests.patch(
                f"{BASE_URL}/api/me/trailer",
                headers=owner_headers,
                json={"in_trailer": False},
                timeout=10,
            )
            assert r2.status_code == 200
            assert r2.json().get("in_trailer") is False


# ─────────────────────────── Phase E: Universal search ──────────────────
class TestSearch:
    def test_search_by_state(self, owner_headers):
        r = requests.get(
            f"{BASE_URL}/api/search",
            headers=owner_headers,
            params={"state": "CA"},
            timeout=15,
        )
        assert r.status_code == 200, f"{r.status_code} {r.text}"
        d = r.json()
        # Accept either list or dict-with-results shape
        results = d if isinstance(d, list) else d.get("results", [])
        assert isinstance(results, list)
        assert len(results) >= 1, f"Expected >=1 CA profile, got: {results}"


# ─────────────────────────── Phase F: Crew tag mutual promotion ─────────
class TestCrewTagMutual:
    """Register two fresh users and tag each other; verify mutual promotion."""

    def _register(self, prefix):
        ts = int(time.time() * 1000)
        email = f"{prefix}{ts}@reelconnection.app"
        r = requests.post(
            f"{BASE_URL}/api/auth/register",
            json={
                "email": email,
                "password": "Test1234",
                "name": prefix.rstrip("_"),
                "genre": "Drama",
                "connection_intent": "open",
            },
            timeout=15,
        )
        if r.status_code == 429:
            pytest.skip("Register rate-limited; skipping crew mutual test (not a bug)")
        assert r.status_code in (200, 201), f"register failed: {r.status_code} {r.text}"
        data = r.json()
        token = data.get("session_token") or data.get("token")
        user_id = (data.get("user") or {}).get("id") or data.get("user_id")
        assert token, f"no token in {data}"
        # Fetch profile if user_id is missing
        if not user_id:
            me = requests.get(
                f"{BASE_URL}/api/profile/me",
                headers={"Authorization": f"Bearer {token}"},
                timeout=10,
            )
            if me.status_code == 200:
                user_id = me.json().get("user_id") or me.json().get("id")
        return token, user_id, email

    def test_mutual_tag_promotion(self):
        try:
            a_token, a_uid, a_email = self._register("phase6ta_")
            time.sleep(1.0)
            b_token, b_uid, b_email = self._register("phase6tb_")
        except pytest.skip.Exception:
            raise

        assert a_uid and b_uid, f"could not obtain user ids: a={a_uid}, b={b_uid}"

        headers_a = {"Authorization": f"Bearer {a_token}", "Content-Type": "application/json"}
        headers_b = {"Authorization": f"Bearer {b_token}", "Content-Type": "application/json"}

        def _is_mutual(d):
            return d.get("mutual") is True or d.get("status") == "mutual"

        # A tags B
        r1 = requests.post(f"{BASE_URL}/api/crew/tag/{b_uid}", headers=headers_a, timeout=10)
        assert r1.status_code == 200, f"A→B tag failed: {r1.status_code} {r1.text}"
        d1 = r1.json()
        assert not _is_mutual(d1), f"Should not be mutual yet: {d1}"

        # B tags A → should promote to mutual
        r2 = requests.post(f"{BASE_URL}/api/crew/tag/{a_uid}", headers=headers_b, timeout=10)
        assert r2.status_code == 200, f"B→A tag failed: {r2.status_code} {r2.text}"
        d2 = r2.json()
        assert _is_mutual(d2), f"Expected mutual, got: {d2}"
