"""
Tests for POST /api/photos/verify (Gemini AI photo verification).

Rules under test:
  - photo_type='face' requires clearly visible human face
  - photo_type='body' requires >=3/4 body (head to knees or more)
  - photo_type='other' just requires a human present
  - Missing image_base64 -> 400
  - No auth token -> 401

Uses real public JPEG photos (Unsplash) downloaded to /tmp then base64-encoded.
Reuses a single session token across all verify calls to avoid the login rate limit.
"""

import base64
import os
import time
import pytest
import requests

BASE_URL = os.environ.get("EXPO_PUBLIC_BACKEND_URL", "").rstrip("/")
if not BASE_URL:
    pytest.fail("EXPO_PUBLIC_BACKEND_URL not set")

TEST_USER = {"email": "geminitest1@reel.com", "password": "Test1234"}

# Long timeout: Gemini vision calls typically take 3-10s
GEMINI_TIMEOUT = 90


# ---------- image fixtures ----------

def _b64_of(path: str) -> str:
    with open(path, "rb") as fh:
        return base64.b64encode(fh.read()).decode("ascii")


@pytest.fixture(scope="session")
def face_photo_b64():
    """Real human portrait (face clearly visible)."""
    return _b64_of("/tmp/face.jpg")


@pytest.fixture(scope="session")
def body_photo_b64():
    """Real human full-body photo."""
    return _b64_of("/tmp/body.jpg")


@pytest.fixture(scope="session")
def landscape_photo_b64():
    """Nature landscape (no human)."""
    return _b64_of("/tmp/landscape.jpg")


# ---------- auth fixture (shared, avoids re-login rate limit) ----------

@pytest.fixture(scope="session")
def auth_token():
    """Login once with the pre-registered test user; reuse across all tests."""
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json=TEST_USER, timeout=30)
    if r.status_code == 429:
        # Rate-limited from a prior run; wait and retry once
        time.sleep(65)
        r = s.post(f"{BASE_URL}/api/auth/login", json=TEST_USER, timeout=30)
    if r.status_code != 200:
        # If user doesn't exist (unlikely per handoff), register then login
        reg = s.post(
            f"{BASE_URL}/api/auth/register",
            json={**TEST_USER, "name": "Gemini Tester"},
            timeout=30,
        )
        if reg.status_code == 429:
            time.sleep(65)
            reg = s.post(
                f"{BASE_URL}/api/auth/register",
                json={**TEST_USER, "name": "Gemini Tester"},
                timeout=30,
            )
        assert reg.status_code in (200, 201, 409), f"register failed: {reg.status_code} {reg.text}"
        r = s.post(f"{BASE_URL}/api/auth/login", json=TEST_USER, timeout=30)
    assert r.status_code == 200, f"login failed: {r.status_code} {r.text}"
    token = r.json().get("session_token") or r.json().get("token") or r.json().get("access_token")
    assert token, f"no token in login response: {r.json()}"
    return token


@pytest.fixture
def auth_headers(auth_token):
    return {"Authorization": f"Bearer {auth_token}", "Content-Type": "application/json"}


# ---------- Auth guard tests ----------

class TestAuthGuard:
    def test_verify_requires_auth(self, face_photo_b64):
        r = requests.post(
            f"{BASE_URL}/api/photos/verify",
            json={"photo_type": "face", "image_base64": face_photo_b64},
            timeout=30,
        )
        assert r.status_code == 401, f"expected 401, got {r.status_code}: {r.text[:200]}"


# ---------- Validation tests ----------

class TestValidation:
    def test_missing_image_returns_400(self, auth_headers):
        r = requests.post(
            f"{BASE_URL}/api/photos/verify",
            headers=auth_headers,
            json={"photo_type": "face"},
            timeout=30,
        )
        assert r.status_code == 400, f"expected 400, got {r.status_code}: {r.text[:200]}"
        assert "image_base64" in r.text.lower()

    def test_empty_image_returns_400(self, auth_headers):
        r = requests.post(
            f"{BASE_URL}/api/photos/verify",
            headers=auth_headers,
            json={"photo_type": "face", "image_base64": ""},
            timeout=30,
        )
        assert r.status_code == 400


# ---------- Gemini vision tests ----------

class TestGeminiVerification:
    def test_face_photo_with_face_type_verifies(self, auth_headers, face_photo_b64):
        r = requests.post(
            f"{BASE_URL}/api/photos/verify",
            headers=auth_headers,
            json={"photo_type": "face", "image_base64": face_photo_b64},
            timeout=GEMINI_TIMEOUT,
        )
        assert r.status_code == 200, f"got {r.status_code}: {r.text[:300]}"
        data = r.json()
        assert data.get("mocked") is False, f"expected mocked=False, got {data}"
        assert set(["verified", "photo_type_detected", "confidence", "reason", "description"]).issubset(data.keys())
        assert isinstance(data["confidence"], (int, float))
        assert 0.0 <= data["confidence"] <= 1.0
        assert data["verified"] is True, f"real face photo should verify, got {data}"
        assert data["photo_type_detected"] in ("face", "body"), f"detected: {data['photo_type_detected']}"

    def test_landscape_with_face_type_fails(self, auth_headers, landscape_photo_b64):
        r = requests.post(
            f"{BASE_URL}/api/photos/verify",
            headers=auth_headers,
            json={"photo_type": "face", "image_base64": landscape_photo_b64},
            timeout=GEMINI_TIMEOUT,
        )
        assert r.status_code == 200, f"got {r.status_code}: {r.text[:300]}"
        data = r.json()
        assert data.get("mocked") is False
        assert data["verified"] is False, f"landscape should NOT verify as face, got {data}"
        assert data["reason"], "should include a human-readable reason on failure"
        assert isinstance(data["reason"], str) and len(data["reason"]) > 5

    def test_body_photo_with_body_type_verifies(self, auth_headers, body_photo_b64):
        r = requests.post(
            f"{BASE_URL}/api/photos/verify",
            headers=auth_headers,
            json={"photo_type": "body", "image_base64": body_photo_b64},
            timeout=GEMINI_TIMEOUT,
        )
        assert r.status_code == 200, f"got {r.status_code}: {r.text[:300]}"
        data = r.json()
        assert data.get("mocked") is False
        assert data["verified"] is True, f"full-body photo should verify as body, got {data}"
        assert data["photo_type_detected"] == "body"

    def test_tight_face_selfie_fails_body_type(self, auth_headers, face_photo_b64):
        # face-only 400x400 crop should fail 3/4-body check
        r = requests.post(
            f"{BASE_URL}/api/photos/verify",
            headers=auth_headers,
            json={"photo_type": "body", "image_base64": face_photo_b64},
            timeout=GEMINI_TIMEOUT,
        )
        assert r.status_code == 200, f"got {r.status_code}: {r.text[:300]}"
        data = r.json()
        assert data.get("mocked") is False
        assert data["verified"] is False, f"face-only crop should fail body check, got {data}"
        assert data["reason"] and "knees" in data["reason"].lower() or "body" in data["reason"].lower(), (
            f"expected body-related reason, got: {data['reason']}"
        )
