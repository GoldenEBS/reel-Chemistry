"""Phase 2: Stripe subscription billing tests.

These tests exercise the full webhook state machine using real Stripe test-mode
API calls. They only rely on the OWNER seed account (created by
seed_membership_and_owner) so they run cleanly on any pod.
"""
import json
import os
import time
import uuid
from typing import Any, Dict

import pytest
import requests
import stripe
from dotenv import load_dotenv

load_dotenv("/app/backend/.env", override=True)
BASE = os.environ.get("EXPO_PUBLIC_BACKEND_URL", "http://localhost:8001")
stripe.api_key = os.environ["STRIPE_API_KEY"]


@pytest.fixture(scope="module")
def owner_token():
    r = requests.post(
        f"{BASE}/api/auth/login",
        json={"email": "uitest_1783682806@reelconnection.app", "password": "Test1234"},
        timeout=10,
    )
    assert r.status_code == 200
    return r.json()["session_token"]


@pytest.fixture(scope="module")
def fresh_user_token():
    """Register a brand-new user for full lifecycle tests so we don't pollute
    the OWNER account (which is a real UI test seed)."""
    suffix = str(int(time.time()))[-6:]
    email = f"phase2pytest_{suffix}@reelconnection.app"
    r = requests.post(
        f"{BASE}/api/auth/register",
        json={"email": email, "password": "Test1234", "name": f"Phase2 {suffix}"},
        timeout=10,
    )
    if r.status_code == 429:
        pytest.skip("Rate limited on /auth/register — retry in 60s")
    assert r.status_code == 200, r.text
    return {
        "token": r.json()["session_token"],
        "user_id": r.json()["user"]["user_id"],
        "email": email,
    }


def _h(tok: str) -> Dict[str, str]:
    return {"Authorization": f"Bearer {tok}"}


class TestStripeCatalog:
    def test_stripe_price_ids_are_bootstrapped(self):
        r = requests.get(f"{BASE}/api/plans", timeout=10)
        data = r.json()
        subscribable_plans = [p for p in data["plans"] if p["tier_level"] != "FREE"]
        for p in subscribable_plans:
            assert p.get("stripe_price_id"), (
                f"plan {p['id']} missing stripe_price_id — bootstrap didn't run"
            )
            assert p["stripe_price_id"].startswith("price_"), p["stripe_price_id"]


class TestCheckoutSession:
    def test_plus_monthly_cascades_to_founding_500(self, fresh_user_token):
        tok = fresh_user_token["token"]
        r = requests.post(
            f"{BASE}/api/checkout/session",
            headers=_h(tok),
            json={"tier": "PLUS", "interval": "monthly"},
            timeout=15,
        )
        assert r.status_code == 200, r.text
        j = r.json()
        assert j["url"].startswith("https://checkout.stripe.com/"), j["url"][:80]
        assert j["plan"]["plan_id"] == "plan_plus_monthly_founding_500"
        assert j["plan"]["grandfather_group"] == "PLUS_FOUNDING_500"
        assert j["plan"]["unit_amount"] == 799  # $7.99

    def test_premium_annual_uses_standard_price(self, fresh_user_token):
        tok = fresh_user_token["token"]
        r = requests.post(
            f"{BASE}/api/checkout/session",
            headers=_h(tok),
            json={"tier": "PREMIUM", "interval": "annual"},
            timeout=15,
        )
        assert r.status_code == 200
        j = r.json()
        assert j["plan"]["plan_id"] == "plan_premium_annual"
        assert j["plan"]["grandfather_group"] is None  # no grandfather for Premium
        assert j["plan"]["unit_amount"] == 23988

    def test_invalid_tier_rejected(self, fresh_user_token):
        r = requests.post(
            f"{BASE}/api/checkout/session",
            headers=_h(fresh_user_token["token"]),
            json={"tier": "FREE", "interval": "monthly"},
            timeout=10,
        )
        assert r.status_code == 400

    def test_unauth_rejected(self):
        r = requests.post(
            f"{BASE}/api/checkout/session",
            json={"tier": "PLUS", "interval": "monthly"},
            timeout=10,
        )
        assert r.status_code == 401


class TestWebhookStateMachine:
    """Full end-to-end: register → checkout → simulate webhooks → verify DB state."""

    def _do_full_lifecycle(self, token: str) -> Dict[str, Any]:
        # 1) Create checkout session
        r = requests.post(
            f"{BASE}/api/checkout/session",
            headers=_h(token),
            json={"tier": "PLUS", "interval": "monthly"},
            timeout=15,
        )
        assert r.status_code == 200, r.text
        session_id = r.json()["session_id"]

        # 2) Retrieve Stripe session to get customer id + plain metadata
        sess = json.loads(str(stripe.checkout.Session.retrieve(session_id)))
        meta = sess.get("metadata") or {}
        customer_id = sess["customer"]

        # 3) Attach a test card + create a real Stripe subscription
        pm = stripe.PaymentMethod.create(type="card", card={"token": "tok_visa"})
        stripe.PaymentMethod.attach(pm.id, customer=customer_id)
        stripe.Customer.modify(
            customer_id, invoice_settings={"default_payment_method": pm.id}
        )
        # Look up price via plans API
        plans = requests.get(f"{BASE}/api/plans", timeout=10).json()["plans"]
        price_id = next(
            p["stripe_price_id"]
            for p in plans
            if p["id"] == "plan_plus_monthly_founding_500"
        )
        stripe_sub = stripe.Subscription.create(
            customer=customer_id, items=[{"price": price_id}], metadata=meta
        )
        sub_id = stripe_sub.id

        # 4) Fire the webhooks
        r1 = requests.post(
            f"{BASE}/api/webhook/stripe",
            json={
                "id": "evt_" + uuid.uuid4().hex[:8],
                "type": "checkout.session.completed",
                "data": {"object": {
                    "id": session_id, "subscription": sub_id,
                    "customer": customer_id, "metadata": meta,
                }},
            },
            timeout=15,
        )
        assert r1.status_code == 200 and r1.json()["handled"], r1.text

        r2 = requests.post(
            f"{BASE}/api/webhook/stripe",
            json={
                "id": "evt_" + uuid.uuid4().hex[:8],
                "type": "invoice.paid",
                "data": {"object": {
                    "id": "in_test", "subscription": sub_id,
                    "period_end": int(time.time()) + 30 * 86400,
                }},
            },
            timeout=10,
        )
        assert r2.status_code == 200

        return {"sub_id": sub_id, "customer_id": customer_id, "session_id": session_id}

    def test_checkout_completed_and_invoice_paid_activates_plus(self, fresh_user_token):
        tok = fresh_user_token["token"]
        ctx = self._do_full_lifecycle(tok)
        try:
            sm = requests.get(f"{BASE}/api/subscription/me", headers=_h(tok), timeout=10).json()
            assert sm["membership_tier"] == "PLUS"
            assert sm["subscription_status"] == "active"
            assert sm["effective_access_tier"] == "PLUS"
            sd = sm["subscription"]
            assert sd is not None
            assert sd["seat_reserved"] is True
            assert sd["grandfather_group"] == "PLUS_FOUNDING_500"
            assert sd["locked_in_price_cents"] == 799
            assert sd["locked_in_price_type"] == "grandfathered"
            assert sd["plus_signup_sequence_number"] is not None
            assert sd["plus_signup_sequence_number"] >= 1
        finally:
            _cleanup_sub(ctx["sub_id"])

    def test_three_payment_failures_forfeit_grandfather(self, fresh_user_token):
        tok = fresh_user_token["token"]
        ctx = self._do_full_lifecycle(tok)
        try:
            for i in range(3):
                requests.post(
                    f"{BASE}/api/webhook/stripe",
                    json={
                        "id": f"evt_f{i}_{uuid.uuid4().hex[:6]}",
                        "type": "invoice.payment_failed",
                        "data": {"object": {"subscription": ctx["sub_id"], "id": f"in_f{i}"}},
                    },
                    timeout=10,
                )
            sm = requests.get(f"{BASE}/api/subscription/me", headers=_h(tok), timeout=10).json()
            sd = sm["subscription"]
            assert sd["missed_payment_count"] == 3
            assert sd["grandfather_status"] == "forfeited"
            assert sd["locked_in_price_type"] == "forfeited_grandfather"
            assert sd["status"] == "past_due"
        finally:
            _cleanup_sub(ctx["sub_id"])

    def test_subscription_deleted_reverts_to_free(self, fresh_user_token):
        tok = fresh_user_token["token"]
        ctx = self._do_full_lifecycle(tok)
        try:
            requests.post(
                f"{BASE}/api/webhook/stripe",
                json={
                    "id": "evt_del_" + uuid.uuid4().hex[:6],
                    "type": "customer.subscription.deleted",
                    "data": {"object": {"id": ctx["sub_id"]}},
                },
                timeout=10,
            )
            sm = requests.get(f"{BASE}/api/subscription/me", headers=_h(tok), timeout=10).json()
            assert sm["membership_tier"] == "FREE"
            assert sm["subscription_status"] == "cancelled"
        finally:
            _cleanup_sub(ctx["sub_id"])


class TestGrandfatherLedger:
    def test_seat_actually_increments_on_invoice_paid(self, fresh_user_token):
        # Baseline
        r0 = requests.get(f"{BASE}/api/grandfather/status", timeout=10).json()
        founding_before = next(g for g in r0["groups"] if g["group_name"] == "PLUS_FOUNDING_500")

        tok = fresh_user_token["token"]
        # Skip if we've already run the lifecycle test on this user (has a sub)
        sm_pre = requests.get(f"{BASE}/api/subscription/me", headers=_h(tok), timeout=10).json()
        if sm_pre.get("subscription"):
            pytest.skip("User already has a subscription — skip second-lifecycle test")

        machine = TestWebhookStateMachine()
        ctx = machine._do_full_lifecycle(tok)
        try:
            r1 = requests.get(f"{BASE}/api/grandfather/status", timeout=10).json()
            founding_after = next(g for g in r1["groups"] if g["group_name"] == "PLUS_FOUNDING_500")
            assert founding_after["current_count"] == founding_before["current_count"] + 1
            assert founding_after["remaining"] == (founding_before["remaining"] - 1)
        finally:
            _cleanup_sub(ctx["sub_id"])


def _cleanup_sub(sub_id: str):
    """Cancel the Stripe subscription created during a test."""
    try:
        stripe.Subscription.delete(sub_id)
    except Exception:
        pass
