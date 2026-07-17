"""Phase 2 — Stripe subscription billing for Reel Connection.

Design goals:
- Server is the source of truth for `locked_in_price` on every subscription.
- Grandfather seats are reserved atomically on `invoice.paid` (i.e. when the
  money actually clears), NOT on checkout creation. This prevents a race where
  a user abandons checkout but their "seat" is consumed.
- Product/Price catalog is bootstrapped once (idempotent) using Stripe
  `lookup_key`s so the same call is safe on every restart.
- The webhook handler is the single place where subscription state changes.
- Plus↔Premium upgrade rules and lapse-tier lockouts are computed in code, not
  in Stripe. Stripe just tracks billing.

This module exports:
    router     — the FastAPI APIRouter to mount on /api
    bootstrap  — coroutine to run on app startup

It intentionally re-implements `get_current_user` locally instead of importing
from server.py, both to avoid a circular import and to keep the payments layer
loosely coupled.
"""
from __future__ import annotations

import logging
import os
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import stripe
from dotenv import load_dotenv
from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from motor.motor_asyncio import AsyncIOMotorClient
from pydantic import BaseModel

load_dotenv(override=True)

logger = logging.getLogger("reel.payments")

# -------------------------
# Stripe SDK setup
# -------------------------
_STRIPE_KEY = os.environ.get("STRIPE_API_KEY", "")
_STRIPE_WEBHOOK_SECRET = os.environ.get("STRIPE_WEBHOOK_SECRET", "").strip() or None
_APP_URL = os.environ.get("APP_URL", "http://localhost:3000").rstrip("/")

stripe.api_key = _STRIPE_KEY
# If somebody accidentally puts the sk_test_emergent placeholder back, route to
# the Emergent proxy so at least product listing works. Real subscription flows
# require a real sk_test_… key.
if _STRIPE_KEY and "sk_test_emergent" in _STRIPE_KEY:
    stripe.api_base = "https://integrations.emergentagent.com/stripe"
    logger.warning("Using Emergent Stripe proxy — subscription mode is NOT supported")

# -------------------------
# Mongo connection (mirrors server.py)
# -------------------------
_mongo_url = os.environ["MONGO_URL"]
_db_name = os.environ["DB_NAME"]
_client = AsyncIOMotorClient(_mongo_url)
db = _client[_db_name]


# -------------------------
# Plan catalog — server-side source of truth
# -------------------------
# Each entry maps a MembershipPlan.id → Stripe lookup_key so the bootstrap is
# fully idempotent. If a lookup_key already exists in Stripe, we reuse the
# existing Product/Price; if not, we create it.
CATALOG: List[Dict[str, Any]] = [
    # Plus — Founding 500 (grandfather)
    {
        "plan_id": "plan_plus_monthly_founding_500",
        "lookup_key": "reel_plus_founding500_mo",
        "product_name": "Reel Connection Plus (Founding 500)",
        "unit_amount": 799,  # $7.99
        "interval": "month",
        "tier": "PLUS",
        "billing_interval": "monthly",
        "grandfather_group": "PLUS_FOUNDING_500",
        "is_grandfathered_plan": True,
    },
    {
        "plan_id": "plan_plus_annual_founding_500",
        "lookup_key": "reel_plus_founding500_yr",
        "product_name": "Reel Connection Plus (Founding 500)",
        "unit_amount": 9588,  # $95.88
        "interval": "year",
        "tier": "PLUS",
        "billing_interval": "annual",
        "grandfather_group": "PLUS_FOUNDING_500",
        "is_grandfathered_plan": True,
    },
    # Plus — Second 500
    {
        "plan_id": "plan_plus_monthly_second_500",
        "lookup_key": "reel_plus_second500_mo",
        "product_name": "Reel Connection Plus (Second 500)",
        "unit_amount": 899,
        "interval": "month",
        "tier": "PLUS",
        "billing_interval": "monthly",
        "grandfather_group": "PLUS_SECOND_500",
        "is_grandfathered_plan": True,
    },
    {
        "plan_id": "plan_plus_annual_second_500",
        "lookup_key": "reel_plus_second500_yr",
        "product_name": "Reel Connection Plus (Second 500)",
        "unit_amount": 10788,
        "interval": "year",
        "tier": "PLUS",
        "billing_interval": "annual",
        "grandfather_group": "PLUS_SECOND_500",
        "is_grandfathered_plan": True,
    },
    # Plus — Standard
    {
        "plan_id": "plan_plus_monthly_standard",
        "lookup_key": "reel_plus_std_mo",
        "product_name": "Reel Connection Plus",
        "unit_amount": 999,
        "interval": "month",
        "tier": "PLUS",
        "billing_interval": "monthly",
        "grandfather_group": "PLUS_STANDARD",
        "is_grandfathered_plan": False,
    },
    {
        "plan_id": "plan_plus_annual_standard",
        "lookup_key": "reel_plus_std_yr",
        "product_name": "Reel Connection Plus",
        "unit_amount": 11988,
        "interval": "year",
        "tier": "PLUS",
        "billing_interval": "annual",
        "grandfather_group": "PLUS_STANDARD",
        "is_grandfathered_plan": False,
    },
    # Premium
    {
        "plan_id": "plan_premium_monthly",
        "lookup_key": "reel_premium_mo",
        "product_name": "Reel Connection Premium",
        "unit_amount": 1999,
        "interval": "month",
        "tier": "PREMIUM",
        "billing_interval": "monthly",
        "grandfather_group": None,
        "is_grandfathered_plan": False,
    },
    {
        "plan_id": "plan_premium_annual",
        "lookup_key": "reel_premium_yr",
        "product_name": "Reel Connection Premium",
        "unit_amount": 23988,
        "interval": "year",
        "tier": "PREMIUM",
        "billing_interval": "annual",
        "grandfather_group": None,
        "is_grandfathered_plan": False,
    },
]

# Lapse thresholds (per Q3 spec)
MISSED_PAYMENTS_TO_FORFEIT_GRANDFATHER = 3
MSG_VISIBILITY_LAPSE_DAYS = 4 * 30  # 4 months (~120 days) — hide incoming messages
ACCOUNT_LOCK_LAPSE_DAYS = 6 * 30    # 6 months (~180 days) — lock account


# =====================================================================
# BOOTSTRAP — idempotently create Stripe Products + Prices, wire IDs
# =====================================================================

async def bootstrap():
    """Ensure Stripe has all catalog Products/Prices and store the IDs onto
    each MembershipPlan document. Safe to run on every startup."""
    if not _STRIPE_KEY or "sk_test_emergent" in _STRIPE_KEY:
        logger.warning("STRIPE_API_KEY not configured with a real key — skipping bootstrap")
        return

    # Group catalog items by product name so we can reuse a single Product for
    # both monthly + annual prices where the customer-visible product is the
    # same (e.g. "Reel Connection Plus (Founding 500)" holds both intervals).
    products_by_name: Dict[str, str] = {}

    for item in CATALOG:
        # 1. Find or create the Product
        pname = item["product_name"]
        if pname in products_by_name:
            product_id = products_by_name[pname]
        else:
            # Try to find an existing product by exact name — Stripe test mode
            # doesn't have lookup_key on Products, so we filter client-side.
            found = None
            starting_after: Optional[str] = None
            while True:
                page = stripe.Product.list(active=True, limit=100, starting_after=starting_after) if starting_after \
                    else stripe.Product.list(active=True, limit=100)
                for p in page.data:
                    if p.name == pname and p.metadata.get("app") == "reel-connection":
                        found = p
                        break
                if found or not page.has_more:
                    break
                starting_after = page.data[-1].id
            if found is None:
                product = stripe.Product.create(
                    name=pname,
                    metadata={"app": "reel-connection", "tier": item["tier"]},
                )
                logger.info(f"Created Stripe Product: {product.id} ({pname})")
            else:
                product = found
            product_id = product.id
            products_by_name[pname] = product_id

        # 2. Find or create the Price by lookup_key
        price = None
        try:
            prices = stripe.Price.list(lookup_keys=[item["lookup_key"]], active=True, limit=1)
            if prices.data:
                price = prices.data[0]
        except Exception as e:
            logger.warning(f"Price lookup failed for {item['lookup_key']}: {e}")

        if price is None:
            price = stripe.Price.create(
                product=product_id,
                currency="usd",
                unit_amount=item["unit_amount"],
                recurring={"interval": item["interval"]},
                lookup_key=item["lookup_key"],
                metadata={
                    "app": "reel-connection",
                    "plan_id": item["plan_id"],
                    "grandfather_group": item["grandfather_group"] or "",
                    "tier": item["tier"],
                },
            )
            logger.info(f"Created Stripe Price: {price.id} ({item['lookup_key']} — ${item['unit_amount']/100})")

        # 3. Persist the Stripe IDs onto our MembershipPlan document
        await db.membership_plans.update_one(
            {"id": item["plan_id"]},
            {"$set": {
                "stripe_product_id": product_id,
                "stripe_price_id": price.id,
                "stripe_lookup_key": item["lookup_key"],
                "unit_amount_cents": item["unit_amount"],
            }},
        )

    logger.info(f"Stripe bootstrap complete: {len(CATALOG)} price entries verified.")


async def _get_plan_for_new_plus_subscriber(billing_interval: str) -> Dict[str, Any]:
    """Pick the correct Plus catalog entry for a *new* subscriber based on how
    many grandfather seats remain. NOTE: the seat is not actually reserved
    until `invoice.paid` — this is just the price we present at Checkout.

    If a user later fails to pay, the seat isn't consumed."""
    for group in ("PLUS_FOUNDING_500", "PLUS_SECOND_500", "PLUS_STANDARD"):
        tracker = await db.grandfather_pricing_tracker.find_one({"group_name": group})
        if not tracker:
            continue
        cap = tracker.get("subscriber_end_number")
        if cap is None:
            # standard = unlimited
            return _find_plan_by_group(group, billing_interval)
        remaining = (cap - tracker.get("subscriber_start_number", 1) + 1) - tracker.get("current_count", 0)
        if remaining > 0:
            return _find_plan_by_group(group, billing_interval)
    return _find_plan_by_group("PLUS_STANDARD", billing_interval)


def _find_plan_by_group(group: str, interval: str) -> Dict[str, Any]:
    for item in CATALOG:
        if item["grandfather_group"] == group and item["billing_interval"] == interval:
            return item
    raise RuntimeError(f"No plan for group={group}, interval={interval}")


def _find_plan_by_price_id_sync(price_id: str, plans: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    for p in plans:
        if p.get("stripe_price_id") == price_id:
            return p
    return None


# =====================================================================
# AUTH — thin re-implementation for this router
# =====================================================================

async def _get_user_from_token(authorization: Optional[str]) -> Dict[str, Any]:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Not authenticated")
    token = authorization.split(" ", 1)[1].strip()
    session = await db.user_sessions.find_one({"session_token": token})
    if not session:
        raise HTTPException(status_code=401, detail="Invalid session")
    user = await db.users.find_one({"user_id": session["user_id"]}, {"_id": 0})
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    return user


async def _require_user(authorization: Optional[str] = Header(default=None)) -> Dict[str, Any]:
    return await _get_user_from_token(authorization)


# =====================================================================
# Public helper — compute lapse-tier lockouts for an arbitrary user
# =====================================================================

async def compute_lapse_status(user_id: str) -> Dict[str, Any]:
    """Returns {msg_visibility_locked, account_locked, days_since_lapse}
    based on the user's most recent lapsed subscription. Used by the /auth/me
    hook and by feature gates elsewhere in the app.
    """
    user = await db.users.find_one({"user_id": user_id})
    if not user:
        return {"msg_visibility_locked": False, "account_locked": False, "days_since_lapse": 0}

    # Staff bypass — Owners and Moderators are never locked
    if user.get("role") in ("OWNER", "MODERATOR"):
        return {"msg_visibility_locked": False, "account_locked": False, "days_since_lapse": 0}

    # No active/trialing/past_due subscription found? → look at most recent
    sub = await db.subscriptions.find_one(
        {"user_id": user_id},
        sort=[("started_at", -1)],
    )
    if not sub:
        return {"msg_visibility_locked": False, "account_locked": False, "days_since_lapse": 0}

    if sub.get("status") in ("active", "trialing"):
        return {"msg_visibility_locked": False, "account_locked": False, "days_since_lapse": 0}

    lapse_start = sub.get("last_lapse_start_at") or sub.get("cancelled_at") or sub.get("lapsed_at")
    if not lapse_start:
        return {"msg_visibility_locked": False, "account_locked": False, "days_since_lapse": 0}

    if isinstance(lapse_start, str):
        try:
            lapse_start = datetime.fromisoformat(lapse_start.replace("Z", "+00:00"))
        except ValueError:
            return {"msg_visibility_locked": False, "account_locked": False, "days_since_lapse": 0}
    if lapse_start.tzinfo is None:
        lapse_start = lapse_start.replace(tzinfo=timezone.utc)

    days = (datetime.now(timezone.utc) - lapse_start).days
    return {
        "msg_visibility_locked": days >= MSG_VISIBILITY_LAPSE_DAYS,
        "account_locked": days >= ACCOUNT_LOCK_LAPSE_DAYS,
        "days_since_lapse": days,
    }


# =====================================================================
# ROUTER
# =====================================================================

router = APIRouter()


class CheckoutRequest(BaseModel):
    tier: str  # "PLUS" | "PREMIUM"
    interval: str  # "monthly" | "annual"


@router.post("/checkout/session")
async def create_checkout_session(payload: CheckoutRequest, user: Dict[str, Any] = Depends(_require_user)):
    """Create a Stripe Checkout Session for the given tier + interval.

    For Plus, we cascade to the correct grandfather group based on live seat
    availability. The chosen `stripe_price_id` is written into the session
    metadata so the webhook can verify it later.
    """
    if payload.tier not in ("PLUS", "PREMIUM"):
        raise HTTPException(status_code=400, detail="tier must be PLUS or PREMIUM")
    if payload.interval not in ("monthly", "annual"):
        raise HTTPException(status_code=400, detail="interval must be monthly or annual")

    # Look up the user's current active subscription — needed to make upgrade
    # decisions and to preserve grandfather metadata when upgrading Plus→Premium.
    existing_sub = await db.subscriptions.find_one(
        {"user_id": user["user_id"], "status": {"$in": ["active", "trialing", "past_due"]}},
        sort=[("started_at", -1)],
    )

    # Resolve the correct plan
    if payload.tier == "PREMIUM":
        target = next(p for p in CATALOG if p["tier"] == "PREMIUM" and p["billing_interval"] == payload.interval)
    else:
        # Plus — pick founding500 → second500 → standard based on live seats.
        # BUT: if the user is renewing (already grandfathered on Plus) — reuse
        # their locked-in group. Handled via metadata on the existing sub.
        if existing_sub and existing_sub.get("membership_tier") == "PLUS" and existing_sub.get("grandfather_group"):
            target = _find_plan_by_group(existing_sub["grandfather_group"], payload.interval)
        else:
            target = await _get_plan_for_new_plus_subscriber(payload.interval)

    plan_doc = await db.membership_plans.find_one({"id": target["plan_id"]})
    if not plan_doc or not plan_doc.get("stripe_price_id"):
        raise HTTPException(status_code=500, detail=f"Stripe price not bootstrapped for {target['plan_id']}. Restart backend.")

    # Ensure the user has a Stripe Customer
    user_stripe_id = user.get("stripe_customer_id")
    if not user_stripe_id:
        cust = stripe.Customer.create(
            email=user["email"],
            name=user.get("name"),
            metadata={"user_id": user["user_id"]},
        )
        user_stripe_id = cust.id
        await db.users.update_one(
            {"user_id": user["user_id"]},
            {"$set": {"stripe_customer_id": user_stripe_id}},
        )

    # Preserve-grandfather metadata for Plus→Premium upgrade
    metadata: Dict[str, str] = {
        "user_id": user["user_id"],
        "target_tier": payload.tier,
        "target_interval": payload.interval,
        "target_price_id": plan_doc["stripe_price_id"],
        "target_grandfather_group": target["grandfather_group"] or "",
    }
    if (
        existing_sub
        and existing_sub.get("membership_tier") == "PLUS"
        and payload.tier == "PREMIUM"
        and existing_sub.get("locked_in_price_type") == "grandfathered"
    ):
        # Q3 rule: Plus grandfather preserved (paused) only for Premium ANNUAL
        # first-year upgrades. Premium monthly puts the grandfather at-risk.
        metadata["preserve_grandfather"] = "true"
        metadata["preserve_grandfather_mode"] = (
            "paused_premium_annual" if payload.interval == "annual" else "at_risk_premium_monthly"
        )
        metadata["preserve_grandfather_group"] = existing_sub.get("grandfather_group") or ""
        metadata["preserve_plus_price_id"] = existing_sub.get("stripe_price_id") or ""
        metadata["preserve_plus_sequence"] = str(existing_sub.get("plus_signup_sequence_number") or "")

    session = stripe.checkout.Session.create(
        mode="subscription",
        customer=user_stripe_id,
        line_items=[{"price": plan_doc["stripe_price_id"], "quantity": 1}],
        success_url=f"{_APP_URL}/plans?checkout=success&session_id={{CHECKOUT_SESSION_ID}}",
        cancel_url=f"{_APP_URL}/plans?checkout=cancelled",
        metadata=metadata,
        subscription_data={"metadata": metadata},
        allow_promotion_codes=True,
    )

    return {"url": session.url, "session_id": session.id, "plan": target}


@router.post("/portal/session")
async def create_portal_session(user: Dict[str, Any] = Depends(_require_user)):
    """Open a Stripe Customer Portal session so the user can manage their
    subscription (upgrade/downgrade/cancel/update card)."""
    if not user.get("stripe_customer_id"):
        raise HTTPException(status_code=400, detail="No billing account. Subscribe first.")
    try:
        session = stripe.billing_portal.Session.create(
            customer=user["stripe_customer_id"],
            return_url=f"{_APP_URL}/plans",
        )
    except stripe.error.InvalidRequestError as e:
        # If the portal isn't configured yet, surface a helpful message
        raise HTTPException(status_code=500, detail=f"Portal not available: {e.user_message or str(e)}. Configure at https://dashboard.stripe.com/test/settings/billing/portal")
    return {"url": session.url}


# =====================================================================
# WEBHOOK — the single point of truth for subscription state
# =====================================================================

@router.post("/webhook/stripe")
async def stripe_webhook(request: Request):
    payload = await request.body()
    sig = request.headers.get("stripe-signature") or ""

    # Verify signature if configured; otherwise trust the payload (dev mode).
    if _STRIPE_WEBHOOK_SECRET:
        try:
            event = stripe.Webhook.construct_event(payload, sig, _STRIPE_WEBHOOK_SECRET)
        except Exception as e:
            logger.warning(f"Webhook signature verify failed: {e}")
            raise HTTPException(status_code=400, detail="Invalid signature")
    else:
        import json
        try:
            event = json.loads(payload.decode("utf-8"))
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Invalid JSON: {e}")

    etype = event.get("type")
    obj = (event.get("data") or {}).get("object") or {}
    logger.info(f"Stripe webhook: {etype} ({event.get('id')})")

    try:
        if etype == "checkout.session.completed":
            await _handle_checkout_completed(obj)
        elif etype == "invoice.paid" or etype == "invoice.payment_succeeded":
            await _handle_invoice_paid(obj)
        elif etype == "invoice.payment_failed":
            await _handle_payment_failed(obj)
        elif etype == "customer.subscription.updated":
            await _handle_subscription_updated(obj)
        elif etype == "customer.subscription.deleted":
            await _handle_subscription_deleted(obj)
        else:
            logger.debug(f"Ignored event type: {etype}")
    except Exception as e:
        logger.exception(f"Webhook handler failed for {etype}: {e}")
        # We still return 200 so Stripe doesn't retry indefinitely on a code
        # bug. Real errors show up in logs and can be reprocessed via
        # `stripe events resend` from the CLI.
        return {"received": True, "handled": False, "error": str(e)}

    return {"received": True, "handled": True}


async def _handle_checkout_completed(session: Dict[str, Any]):
    """Fired the moment the customer completes the Stripe-hosted checkout.
    We create the local Subscription record here; the seat is not yet
    reserved (that happens on invoice.paid below)."""
    meta = session.get("metadata") or {}
    user_id = meta.get("user_id")
    if not user_id:
        logger.warning("checkout.session.completed with no user_id — skipping")
        return

    stripe_sub_id = session.get("subscription")
    stripe_cust_id = session.get("customer")

    # Retrieve the subscription to get current status + price + period info.
    # Stripe SDK v15 returns objects that don't reliably support dict.get(),
    # so we serialize via JSON to get a plain nested dict.
    import json as _json
    stripe_sub_obj = stripe.Subscription.retrieve(stripe_sub_id) if stripe_sub_id else None
    stripe_sub = _json.loads(str(stripe_sub_obj)) if stripe_sub_obj else None
    if not stripe_sub:
        logger.warning(f"checkout.session.completed but no subscription id for user {user_id}")
        return

    price_obj = stripe_sub["items"]["data"][0]["price"]
    price_id = price_obj["id"]
    plan_doc = await db.membership_plans.find_one({"stripe_price_id": price_id})
    catalog = next((c for c in CATALOG if c["plan_id"] == (plan_doc or {}).get("id")), None)
    if not catalog:
        logger.warning(f"No catalog entry for price {price_id}")
        return

    now = datetime.now(timezone.utc)
    sub_doc = {
        "user_id": user_id,
        "stripe_customer_id": stripe_cust_id,
        "stripe_subscription_id": stripe_sub_id,
        "stripe_price_id": price_id,
        "plan_id": plan_doc["id"],
        "membership_tier": catalog["tier"],
        "billing_interval": catalog["billing_interval"],
        "locked_in_price_cents": catalog["unit_amount"],
        "locked_in_price_type": "grandfathered" if catalog["is_grandfathered_plan"] else "standard",
        "grandfather_group": catalog["grandfather_group"],
        "plus_signup_sequence_number": None,  # assigned on first invoice.paid
        "grandfather_status": "active" if catalog["is_grandfathered_plan"] else "n/a",
        "status": stripe_sub.get("status", "incomplete"),
        "missed_payment_count": 0,
        "started_at": now,
        "renews_at": datetime.fromtimestamp(stripe_sub["current_period_end"], tz=timezone.utc)
            if stripe_sub.get("current_period_end") else None,
        "cancelled_at": None,
        "lapsed_at": None,
        "last_lapse_start_at": None,
        "seat_reserved": False,  # flipped on first invoice.paid
    }

    # If we're upgrading Plus→Premium with grandfather preservation, snapshot
    # the previous Plus locked-in details onto this new Premium subscription
    if meta.get("preserve_grandfather") == "true":
        sub_doc["preserved_plus_snapshot"] = {
            "grandfather_group": meta.get("preserve_grandfather_group"),
            "stripe_price_id": meta.get("preserve_plus_price_id"),
            "plus_signup_sequence_number": _safe_int(meta.get("preserve_plus_sequence")),
            "mode": meta.get("preserve_grandfather_mode"),  # paused_premium_annual | at_risk_premium_monthly
        }
        if meta.get("preserve_grandfather_mode") == "paused_premium_annual":
            sub_doc["premium_annual_first_year_ends_at"] = now + timedelta(days=365)
        # Mark the old Plus sub as superseded
        await db.subscriptions.update_many(
            {
                "user_id": user_id,
                "membership_tier": "PLUS",
                "status": {"$in": ["active", "trialing", "past_due"]},
            },
            {"$set": {"status": "superseded", "superseded_at": now}},
        )

    await db.subscriptions.insert_one(sub_doc)

    # Flip the user to the new tier + status
    await db.users.update_one(
        {"user_id": user_id},
        {"$set": {
            "membership_tier": catalog["tier"],
            "subscription_status": stripe_sub.get("status", "incomplete"),
        }},
    )
    logger.info(f"Subscription created: user={user_id} tier={catalog['tier']} interval={catalog['billing_interval']} price={price_id}")


async def _handle_invoice_paid(invoice: Dict[str, Any]):
    """Fired every time an invoice is paid — first activation AND every
    renewal. This is where we atomically reserve grandfather seats and clear
    any past-due state."""
    sub_id = invoice.get("subscription")
    if not sub_id:
        return
    sub = await db.subscriptions.find_one({"stripe_subscription_id": sub_id})
    if not sub:
        # Race: webhook arrived before checkout.session.completed. Re-fetch
        # and create it now to be safe.
        try:
            stripe_sub_obj = stripe.Subscription.retrieve(sub_id)
            import json as _json
            stripe_sub = _json.loads(str(stripe_sub_obj))
            fake_session = {
                "metadata": stripe_sub.get("metadata") or {},
                "subscription": sub_id,
                "customer": stripe_sub.get("customer"),
            }
            await _handle_checkout_completed(fake_session)
            sub = await db.subscriptions.find_one({"stripe_subscription_id": sub_id})
        except Exception as e:
            logger.warning(f"Could not reconstruct sub {sub_id}: {e}")
            return
        if not sub:
            return

    now = datetime.now(timezone.utc)

    # Atomically claim the grandfather seat if this is the first paid invoice
    # and the price is a grandfathered one.
    if (
        not sub.get("seat_reserved")
        and sub.get("locked_in_price_type") == "grandfathered"
        and sub.get("grandfather_group")
    ):
        seq = await _claim_grandfather_seat(sub["grandfather_group"])
        if seq is None:
            # Group is now full — auto-migrate to the next tier's price
            logger.warning(
                f"Grandfather group {sub['grandfather_group']} is full at invoice.paid time"
                f" for user={sub['user_id']}. Migrating to next available Plus tier."
            )
            fallback_group, fallback_seq = await _cascade_claim_plus()
            await db.subscriptions.update_one(
                {"_id": sub["_id"]},
                {"$set": {
                    "grandfather_group": fallback_group,
                    "grandfather_status": "active" if fallback_group != "PLUS_STANDARD" else "n/a",
                    "locked_in_price_type": "grandfathered" if fallback_group != "PLUS_STANDARD" else "standard",
                    "plus_signup_sequence_number": fallback_seq,
                    "seat_reserved": True,
                }},
            )
        else:
            await db.subscriptions.update_one(
                {"_id": sub["_id"]},
                {"$set": {
                    "seat_reserved": True,
                    "plus_signup_sequence_number": seq,
                }},
            )

    period_end = invoice.get("period_end") or invoice.get("lines", {}).get("data", [{}])[0].get("period", {}).get("end")
    renews_at = datetime.fromtimestamp(period_end, tz=timezone.utc) if period_end else None

    await db.subscriptions.update_one(
        {"_id": sub["_id"]},
        {"$set": {
            "status": "active",
            "renews_at": renews_at,
            "last_paid_at": now,
            "missed_payment_count": 0,
            "last_lapse_start_at": None,
        }},
    )
    await db.users.update_one(
        {"user_id": sub["user_id"]},
        {"$set": {"subscription_status": "active"}},
    )
    logger.info(f"Invoice paid: sub={sub_id} user={sub['user_id']} tier={sub['membership_tier']}")


async def _handle_payment_failed(invoice: Dict[str, Any]):
    sub_id = invoice.get("subscription")
    if not sub_id:
        return
    sub = await db.subscriptions.find_one({"stripe_subscription_id": sub_id})
    if not sub:
        return

    now = datetime.now(timezone.utc)
    new_count = (sub.get("missed_payment_count") or 0) + 1

    updates: Dict[str, Any] = {
        "status": "past_due",
        "missed_payment_count": new_count,
        "last_missed_payment_at": now,
    }
    if not sub.get("last_lapse_start_at"):
        updates["last_lapse_start_at"] = now

    # Q3 spec: 3 missed monthly payments → forfeit grandfather (whether they're
    # on Plus at-risk or on Premium monthly with preserved-Plus).
    if new_count >= MISSED_PAYMENTS_TO_FORFEIT_GRANDFATHER:
        if sub.get("locked_in_price_type") == "grandfathered":
            updates["grandfather_status"] = "forfeited"
            updates["locked_in_price_type"] = "forfeited_grandfather"
            updates["grandfather_forfeited_at"] = now
        # If they had a preserved Plus snapshot, forfeit that too
        if sub.get("preserved_plus_snapshot"):
            updates["preserved_plus_snapshot"] = None
            updates["preserved_plus_forfeited_at"] = now

    await db.subscriptions.update_one({"_id": sub["_id"]}, {"$set": updates})
    await db.users.update_one(
        {"user_id": sub["user_id"]},
        {"$set": {"subscription_status": "past_due"}},
    )
    logger.info(f"Payment failed: sub={sub_id} count={new_count} grandfather_status={updates.get('grandfather_status')}")


async def _handle_subscription_updated(stripe_sub: Dict[str, Any]):
    """Handles Stripe-side upgrade/downgrade changes and status shifts."""
    sub = await db.subscriptions.find_one({"stripe_subscription_id": stripe_sub.get("id")})
    if not sub:
        return

    status_val = stripe_sub.get("status", "active")
    updates: Dict[str, Any] = {"status": status_val}

    # Detect price change (tier / interval switch via Customer Portal)
    items = (stripe_sub.get("items") or {}).get("data") or []
    if items:
        new_price_id = items[0]["price"]["id"]
        if new_price_id != sub.get("stripe_price_id"):
            plan_doc = await db.membership_plans.find_one({"stripe_price_id": new_price_id})
            catalog = next((c for c in CATALOG if c["plan_id"] == (plan_doc or {}).get("id")), None)
            if catalog:
                updates.update({
                    "stripe_price_id": new_price_id,
                    "plan_id": plan_doc["id"],
                    "membership_tier": catalog["tier"],
                    "billing_interval": catalog["billing_interval"],
                    "locked_in_price_cents": catalog["unit_amount"],
                    "locked_in_price_type": (
                        "grandfathered" if catalog["is_grandfathered_plan"] else "standard"
                    ),
                    "grandfather_group": catalog["grandfather_group"],
                })
                await db.users.update_one(
                    {"user_id": sub["user_id"]},
                    {"$set": {"membership_tier": catalog["tier"]}},
                )

    if status_val in ("canceled", "cancelled"):
        updates["cancelled_at"] = datetime.now(timezone.utc)
        updates["last_lapse_start_at"] = datetime.now(timezone.utc)

    await db.subscriptions.update_one({"_id": sub["_id"]}, {"$set": updates})
    await db.users.update_one(
        {"user_id": sub["user_id"]},
        {"$set": {"subscription_status": status_val}},
    )


async def _handle_subscription_deleted(stripe_sub: Dict[str, Any]):
    """Fired when a subscription is fully cancelled (end of billing period)."""
    sub = await db.subscriptions.find_one({"stripe_subscription_id": stripe_sub.get("id")})
    if not sub:
        return
    now = datetime.now(timezone.utc)
    updates = {
        "status": "cancelled",
        "cancelled_at": now,
        "lapsed_at": now,
        "last_lapse_start_at": now,
    }
    # Grandfather is forfeited on cancel (Q3 rule)
    if sub.get("locked_in_price_type") == "grandfathered":
        updates["grandfather_status"] = "forfeited"
        updates["locked_in_price_type"] = "forfeited_grandfather"
    await db.subscriptions.update_one({"_id": sub["_id"]}, {"$set": updates})
    # Fall back to FREE tier on the user document
    await db.users.update_one(
        {"user_id": sub["user_id"]},
        {"$set": {"membership_tier": "FREE", "subscription_status": "cancelled"}},
    )


# =====================================================================
# GRANDFATHER LEDGER — atomic seat claim
# =====================================================================

async def _claim_grandfather_seat(group: str) -> Optional[int]:
    """Atomically increment current_count if there is a seat available.
    Returns the new sequence number, or None if the group is full."""
    tracker = await db.grandfather_pricing_tracker.find_one({"group_name": group})
    if not tracker:
        return None
    cap = tracker.get("subscriber_end_number")
    start = tracker.get("subscriber_start_number", 1)
    if cap is None:
        # PLUS_STANDARD — unlimited, we still increment for stats
        result = await db.grandfather_pricing_tracker.find_one_and_update(
            {"group_name": group},
            {"$inc": {"current_count": 1}, "$set": {"updated_at": datetime.now(timezone.utc)}},
            return_document=True,
        )
        return start + (result["current_count"] - 1) if result else None
    # Bounded — only increment if not at capacity
    result = await db.grandfather_pricing_tracker.find_one_and_update(
        {
            "group_name": group,
            "$expr": {"$lt": ["$current_count", cap - start + 1]},
        },
        {"$inc": {"current_count": 1}, "$set": {"updated_at": datetime.now(timezone.utc)}},
        return_document=True,
    )
    if not result:
        return None
    return start + (result["current_count"] - 1)


async def _cascade_claim_plus() -> Tuple[str, int]:
    """Try to claim a seat starting from FOUNDING_500 → SECOND_500 → STANDARD."""
    for group in ("PLUS_FOUNDING_500", "PLUS_SECOND_500", "PLUS_STANDARD"):
        seq = await _claim_grandfather_seat(group)
        if seq is not None:
            return group, seq
    # Should never happen since STANDARD is unlimited
    return "PLUS_STANDARD", 0


def _safe_int(val: Optional[str]) -> Optional[int]:
    if val is None or val == "":
        return None
    try:
        return int(val)
    except (TypeError, ValueError):
        return None
