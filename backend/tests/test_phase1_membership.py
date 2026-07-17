"""Phase 1: Membership tiers, grandfather pricing, intent-lock, default filter.

Covers only the new endpoints so it stays green even if global rate-limits push
the older register-heavy test suites into 429s.
"""
import os
import time
import pytest
import requests

BASE = os.environ.get("EXPO_PUBLIC_BACKEND_URL", "http://localhost:8001")


@pytest.fixture(scope="module")
def owner_token():
    r = requests.post(
        f"{BASE}/api/auth/login",
        json={"email": "uitest_1783682806@reelconnection.app", "password": "Test1234"},
        timeout=10,
    )
    assert r.status_code == 200, f"seed owner login failed: {r.text}"
    return r.json()["session_token"]


def _headers(token):
    return {"Authorization": f"Bearer {token}"}


class TestPlansCatalog:
    def test_plans_endpoint_returns_all_tiers(self):
        r = requests.get(f"{BASE}/api/plans", timeout=10)
        assert r.status_code == 200
        data = r.json()
        assert "plans" in data
        assert "grandfather_tracker" in data
        assert "tier_features" in data
        # 9 plans: FREE, Plus (2 std + 2 founding + 2 second500), Premium x 2
        assert len(data["plans"]) == 9
        # Grandfather groups seeded
        tracker_names = {t["group_name"] for t in data["grandfather_tracker"]}
        assert tracker_names == {"PLUS_FOUNDING_500", "PLUS_SECOND_500", "PLUS_STANDARD"}
        # Tier features present for all three tiers
        assert set(data["tier_features"].keys()) == {"FREE", "PLUS", "PREMIUM"}

    def test_plus_founding_500_has_correct_price(self):
        data = requests.get(f"{BASE}/api/plans", timeout=10).json()
        founding = [
            p for p in data["plans"] if p.get("grandfather_group_name") == "PLUS_FOUNDING_500"
        ]
        assert len(founding) == 2  # monthly + annual
        monthly = next(p for p in founding if p["billing_interval"] == "monthly")
        annual = next(p for p in founding if p["billing_interval"] == "annual")
        assert monthly["price_monthly"] == 7.99
        assert annual["price_annual"] == 95.88

    def test_plus_second_500_has_correct_price(self):
        data = requests.get(f"{BASE}/api/plans", timeout=10).json()
        second = [
            p for p in data["plans"] if p.get("grandfather_group_name") == "PLUS_SECOND_500"
        ]
        assert len(second) == 2
        monthly = next(p for p in second if p["billing_interval"] == "monthly")
        annual = next(p for p in second if p["billing_interval"] == "annual")
        assert monthly["price_monthly"] == 8.99
        assert annual["price_annual"] == 107.88

    def test_premium_has_no_grandfather_group(self):
        data = requests.get(f"{BASE}/api/plans", timeout=10).json()
        premium = [p for p in data["plans"] if p["tier_level"] == "PREMIUM"]
        assert len(premium) == 2
        for p in premium:
            assert p["is_grandfathered_plan"] is False
            assert p["grandfather_group_name"] is None

    def test_grandfather_tracker_starts_at_zero(self):
        r = requests.get(f"{BASE}/api/grandfather/status", timeout=10)
        assert r.status_code == 200
        groups = r.json()["groups"]
        founding = next(g for g in groups if g["group_name"] == "PLUS_FOUNDING_500")
        assert founding["current_count"] == 0
        assert founding["capacity"] == 500
        assert founding["remaining"] == 500

    def test_tier_feature_matrix_marks_chat_rooms_moderator_scheduled(self):
        data = requests.get(f"{BASE}/api/plans", timeout=10).json()
        for tier, spec in data["tier_features"].items():
            assert "chat_rooms" in spec, f"{tier} missing chat_rooms"
            for room in spec["chat_rooms"]:
                assert room.get("moderator_scheduled") is True, f"{tier}/{room['label']}"


class TestSubscriptionMe:
    def test_owner_gets_premium_effective_access(self, owner_token):
        r = requests.get(f"{BASE}/api/subscription/me", headers=_headers(owner_token), timeout=10)
        assert r.status_code == 200
        data = r.json()
        assert data["role"] == "OWNER"
        # Owner defaults to FREE tier but access-tier gates as PREMIUM (staff bypass)
        assert data["effective_access_tier"] == "PREMIUM"

    def test_auth_me_includes_new_fields(self, owner_token):
        r = requests.get(f"{BASE}/api/auth/me", headers=_headers(owner_token), timeout=10)
        assert r.status_code == 200
        data = r.json()
        assert data.get("role") in ("USER", "MODERATOR", "OWNER")
        assert data.get("membership_tier") in ("FREE", "PLUS", "PREMIUM")
        assert data.get("subscription_status") in (
            "active", "inactive", "cancelled", "trialing", "past_due"
        )


class TestDefaultIntentFilter:
    def test_default_filter_scopes_to_user_intent_plus_open(self, owner_token):
        # Owner user has intent=friends; default feed should show friends + open only
        p = requests.get(f"{BASE}/api/profile/me", headers=_headers(owner_token), timeout=10).json()
        my_intent = p.get("connection_intent")
        assert my_intent in ("dating", "friends", "collaborate", "open")

        r = requests.get(
            f"{BASE}/api/discover?limit=30", headers=_headers(owner_token), timeout=10
        )
        assert r.status_code == 200
        profiles = r.json()
        if my_intent == "open":
            # open sees everyone
            return
        seen_intents = {p.get("connection_intent") for p in profiles if p.get("connection_intent")}
        for i in seen_intents:
            assert i in (my_intent, "open"), f"unexpected intent {i} for user {my_intent}"

    def test_include_all_intents_bypasses_default(self, owner_token):
        r = requests.get(
            f"{BASE}/api/discover?limit=30&include_all_intents=true",
            headers=_headers(owner_token),
            timeout=10,
        )
        assert r.status_code == 200
        profiles = r.json()
        # Should see at least one intent not equal to owner's own
        p_me = requests.get(f"{BASE}/api/profile/me", headers=_headers(owner_token), timeout=10).json()
        my_intent = p_me.get("connection_intent")
        seen = {p.get("connection_intent") for p in profiles if p.get("connection_intent")}
        assert any(i not in (my_intent, "open") for i in seen), (
            f"include_all_intents did not broaden view (seen={seen}, my_intent={my_intent})"
        )


class TestIntentLock:
    """The 7-day lock only applies to genuine intent CHANGES, not first-time
    selection. To avoid locking the seeded owner user out for a week, we clean
    up the lock at the end.
    """

    def test_intent_change_sets_7_day_lock_and_second_change_returns_429(self, owner_token):
        # Read current
        p = requests.get(f"{BASE}/api/profile/me", headers=_headers(owner_token), timeout=10).json()
        original = p.get("connection_intent") or "friends"
        alt = "dating" if original != "dating" else "friends"

        # Make sure no lock is active before we start
        # (We'll rely on the immediate change; skip if already locked.)
        if p.get("intent_locked_until"):
            pytest.skip("owner intent already locked from previous run; test needs cleanup")

        # First change → 200, sets lock
        r1 = requests.patch(
            f"{BASE}/api/profile/intent",
            headers=_headers(owner_token),
            json={"connection_intent": alt, "confirmed": True},
            timeout=10,
        )
        assert r1.status_code == 200, r1.text
        assert r1.json().get("intent_locked_until") is not None

        # Immediate second change → 429
        third = "collaborate" if alt != "collaborate" else "open"
        r2 = requests.patch(
            f"{BASE}/api/profile/intent",
            headers=_headers(owner_token),
            json={"connection_intent": third, "confirmed": True},
            timeout=10,
        )
        assert r2.status_code == 429
        detail = r2.json().get("detail", {})
        # detail can be a dict OR string depending on FastAPI behavior — accept both
        if isinstance(detail, dict):
            assert "locked_until" in detail
            assert "locked" in detail.get("message", "").lower()
        else:
            assert "lock" in str(detail).lower()

        # Same-intent PATCH is a no-op (doesn't reset lock)
        r3 = requests.patch(
            f"{BASE}/api/profile/intent",
            headers=_headers(owner_token),
            json={"connection_intent": alt, "confirmed": True},
            timeout=10,
        )
        assert r3.status_code == 200

        # CLEANUP: reset the lock and the intent so the owner isn't blocked in production
        _reset_owner_intent(original)


def _reset_owner_intent(intent: str):
    """Directly clean the intent_locked_until field via Mongo — the API can't
    (by design). Uses the same env as backend."""
    import asyncio
    from motor.motor_asyncio import AsyncIOMotorClient
    from dotenv import load_dotenv
    load_dotenv("/app/backend/.env")

    async def go():
        c = AsyncIOMotorClient(os.environ["MONGO_URL"])
        db = c[os.environ["DB_NAME"]]
        user = await db.users.find_one({"email": "uitest_1783682806@reelconnection.app"})
        if not user:
            return
        await db.profiles.update_one(
            {"user_id": user["user_id"]},
            {
                "$unset": {"intent_locked_until": ""},
                "$set": {"connection_intent": intent},
            },
        )

    asyncio.run(go())
