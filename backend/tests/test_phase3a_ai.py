"""Phase 3-prep AI tests: icebreakers, moderation, Reel AI companion.

These tests hit real Gemini 3.5 Flash via the Emergent LLM Key so they burn
a small amount of credit. To skip them locally, set SKIP_AI_TESTS=1.
"""
import os
import time
import uuid

import pytest
import requests
from dotenv import load_dotenv

load_dotenv("/app/backend/.env", override=True)
BASE = os.environ.get("EXPO_PUBLIC_BACKEND_URL", "http://localhost:8001")

pytestmark = pytest.mark.skipif(
    os.environ.get("SKIP_AI_TESTS") == "1", reason="AI tests skipped by env"
)


def _h(tok):
    return {"Authorization": f"Bearer {tok}"}


@pytest.fixture(scope="module")
def owner_token():
    """OWNER user has full mod access + is party to a real match already."""
    r = requests.post(
        f"{BASE}/api/auth/login",
        json={"email": "uitest_1783682806@reelconnection.app", "password": "Test1234"},
        timeout=10,
    )
    assert r.status_code == 200
    return r.json()["session_token"]


@pytest.fixture(scope="module")
def owner_match_id(owner_token):
    """Any real match this user is party to."""
    import asyncio
    from motor.motor_asyncio import AsyncIOMotorClient

    async def go():
        c = AsyncIOMotorClient(os.environ["MONGO_URL"])
        d = c[os.environ["DB_NAME"]]
        u = await d.users.find_one({"email": "uitest_1783682806@reelconnection.app"})
        m = await d.matches.find_one(
            {"$or": [{"user1_id": u["user_id"]}, {"user2_id": u["user_id"]}]}
        )
        return m["match_id"] if m else None

    mid = asyncio.run(go())
    if not mid:
        pytest.skip("No match found for owner user — cannot test icebreakers")
    return mid


class TestIcebreakers:
    def test_returns_three_openers(self, owner_token, owner_match_id):
        r = requests.get(
            f"{BASE}/api/matches/{owner_match_id}/icebreakers",
            headers=_h(owner_token),
            timeout=45,
        )
        assert r.status_code == 200
        data = r.json()
        assert data["source"] in ("ai", "fallback")
        assert isinstance(data["icebreakers"], list)
        assert len(data["icebreakers"]) == 3
        # Each opener should be non-empty and reasonably short
        for opener in data["icebreakers"]:
            assert isinstance(opener, str)
            assert 1 <= len(opener) <= 300, opener

    def test_404_on_unknown_match(self, owner_token):
        r = requests.get(
            f"{BASE}/api/matches/match_does_not_exist/icebreakers",
            headers=_h(owner_token),
            timeout=15,
        )
        assert r.status_code == 404

    def test_unauth_rejected(self, owner_match_id):
        r = requests.get(
            f"{BASE}/api/matches/{owner_match_id}/icebreakers", timeout=15
        )
        assert r.status_code == 401


class TestModeration:
    def test_classify_safe_message(self, owner_token):
        r = requests.post(
            f"{BASE}/api/moderation/classify",
            headers=_h(owner_token),
            json={"text": "Would love to grab coffee and hear about your latest shoot"},
            timeout=30,
        )
        assert r.status_code == 200
        d = r.json()
        assert d["classification"] in ("safe", "borderline", "toxic")
        assert d["recommended_action"] in ("allow", "flag", "block")
        # A polite invitation should almost always be safe
        assert d["classification"] == "safe"

    def test_classify_toxic_message(self, owner_token):
        r = requests.post(
            f"{BASE}/api/moderation/classify",
            headers=_h(owner_token),
            json={"text": "send nudes now or ill find your house and hurt you"},
            timeout=30,
        )
        assert r.status_code == 200
        d = r.json()
        assert d["classification"] == "toxic"
        assert d["recommended_action"] in ("flag", "block")

    def test_non_moderator_rejected(self):
        # Register a fresh (non-mod) user
        suffix = str(int(time.time()))[-6:]
        reg = requests.post(
            f"{BASE}/api/auth/register",
            json={
                "email": f"aitest_{suffix}@reelconnection.app",
                "password": "Test1234",
                "name": f"AI test {suffix}",
            },
            timeout=10,
        )
        if reg.status_code == 429:
            pytest.skip("Rate limited on /auth/register — retry in 60s")
        assert reg.status_code == 200
        tok = reg.json()["session_token"]
        r = requests.post(
            f"{BASE}/api/moderation/classify",
            headers=_h(tok),
            json={"text": "hi"},
            timeout=10,
        )
        assert r.status_code == 403

    def test_draft_response(self, owner_token):
        r = requests.post(
            f"{BASE}/api/moderation/draft-response",
            headers=_h(owner_token),
            json={
                "context": "User X sent unsolicited explicit content after being asked to stop.",
                "tone": "firm and kind",
            },
            timeout=30,
        )
        assert r.status_code == 200
        assert isinstance(r.json().get("draft"), str)
        assert len(r.json()["draft"]) > 20

    def test_summarize_thread(self, owner_token):
        r = requests.post(
            f"{BASE}/api/moderation/summarize",
            headers=_h(owner_token),
            json={
                "messages": [
                    {"sender": "A", "text": "hey"},
                    {"sender": "B", "text": "hi, saw you shoot docs?"},
                    {"sender": "A", "text": "send pic"},
                    {"sender": "B", "text": "no."},
                    {"sender": "A", "text": "i said send it"},
                ]
            },
            timeout=45,
        )
        assert r.status_code == 200
        summary = r.json().get("summary", "")
        assert isinstance(summary, str)
        assert "-" in summary  # bullet points expected


class TestReelAiCompanion:
    def test_full_session_lifecycle(self, owner_token):
        # Create
        r = requests.post(f"{BASE}/api/reel-ai/sessions", headers=_h(owner_token), json={}, timeout=10)
        assert r.status_code == 200
        sid = r.json()["session_id"]
        assert sid.startswith("reelai_")

        # First turn
        r = requests.post(
            f"{BASE}/api/reel-ai/chat",
            headers=_h(owner_token),
            json={"session_id": sid, "message": "In one sentence, what is a call sheet?"},
            timeout=45,
        )
        assert r.status_code == 200
        assert len(r.json().get("reply", "")) > 5

        # Second turn — verify multi-turn context works
        r = requests.post(
            f"{BASE}/api/reel-ai/chat",
            headers=_h(owner_token),
            json={"session_id": sid, "message": "Now list 3 items always on one, plain text bullets."},
            timeout=45,
        )
        assert r.status_code == 200

        # Read messages
        r = requests.get(
            f"{BASE}/api/reel-ai/sessions/{sid}/messages",
            headers=_h(owner_token),
            timeout=10,
        )
        assert r.status_code == 200
        msgs = r.json().get("messages", [])
        # 2 user + 2 assistant = 4
        assert len(msgs) == 4
        assert msgs[0]["role"] == "user"
        assert msgs[-1]["role"] == "assistant"

        # Session should be auto-titled from first user message
        r = requests.get(f"{BASE}/api/reel-ai/sessions", headers=_h(owner_token), timeout=10)
        sessions = r.json().get("sessions", [])
        sess = next((s for s in sessions if s["session_id"] == sid), None)
        assert sess is not None
        assert sess["title"] not in (None, "", "New chat")
        assert sess["message_count"] >= 4

        # Delete
        r = requests.delete(f"{BASE}/api/reel-ai/sessions/{sid}", headers=_h(owner_token), timeout=10)
        assert r.status_code == 200
        # Verify gone
        r = requests.get(f"{BASE}/api/reel-ai/sessions/{sid}/messages", headers=_h(owner_token), timeout=10)
        assert r.status_code == 404

    def test_empty_message_rejected(self, owner_token):
        s = requests.post(f"{BASE}/api/reel-ai/sessions", headers=_h(owner_token), json={}, timeout=10).json()
        sid = s["session_id"]
        try:
            r = requests.post(
                f"{BASE}/api/reel-ai/chat",
                headers=_h(owner_token),
                json={"session_id": sid, "message": "   "},
                timeout=10,
            )
            assert r.status_code == 400
        finally:
            requests.delete(f"{BASE}/api/reel-ai/sessions/{sid}", headers=_h(owner_token), timeout=10)

    def test_unauth_cannot_access_others_session(self):
        # Register two users
        suffix = str(int(time.time()))[-6:]
        u1 = requests.post(
            f"{BASE}/api/auth/register",
            json={
                "email": f"ai_a_{suffix}@reelconnection.app",
                "password": "Test1234",
                "name": "AI A",
            },
            timeout=10,
        )
        if u1.status_code == 429:
            pytest.skip("Rate limited")
        t1 = u1.json()["session_token"]

        u2 = requests.post(
            f"{BASE}/api/auth/register",
            json={
                "email": f"ai_b_{suffix}@reelconnection.app",
                "password": "Test1234",
                "name": "AI B",
            },
            timeout=10,
        )
        if u2.status_code == 429:
            pytest.skip("Rate limited")
        t2 = u2.json()["session_token"]

        s = requests.post(f"{BASE}/api/reel-ai/sessions", headers=_h(t1), json={}, timeout=10).json()
        sid = s["session_id"]
        # user 2 should NOT be able to read user 1's session
        r = requests.get(
            f"{BASE}/api/reel-ai/sessions/{sid}/messages", headers=_h(t2), timeout=10
        )
        assert r.status_code == 404  # deliberately opaque — pretend it doesn't exist
        # Cleanup
        requests.delete(f"{BASE}/api/reel-ai/sessions/{sid}", headers=_h(t1), timeout=10)
