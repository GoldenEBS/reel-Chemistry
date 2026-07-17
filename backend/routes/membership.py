"""Membership / pricing routes: /plans, /grandfather/status, /subscription/me.

Payments (Stripe) live in `payments.py`; this module only exposes public
catalog and the authenticated summary used by the profile tab.
"""

from fastapi import APIRouter, Depends

import payments as _payments
from constants import TIER_FEATURE_MATRIX
from deps import db, get_current_user
from schemas import User

router = APIRouter()


@router.get("/plans")
async def list_membership_plans():
    """Public: all active membership plans + tier feature matrix + grandfather counts."""
    plans = await db.membership_plans.find({"is_active": True}, {"_id": 0}).to_list(50)
    trackers = await db.grandfather_pricing_tracker.find({"is_active": True}, {"_id": 0}).to_list(20)

    tracker_summaries = []
    for t in trackers:
        cap = t.get("subscriber_end_number")
        current = t.get("current_count", 0)
        start = t.get("subscriber_start_number", 1)
        window_size = (cap - start + 1) if cap else None
        remaining = max(0, window_size - current) if window_size is not None else None
        tracker_summaries.append({
            "group_name": t.get("group_name"),
            "tier_name": t.get("tier_name"),
            "price_monthly": t.get("price_monthly"),
            "price_annual": t.get("price_annual"),
            "subscriber_start_number": start,
            "subscriber_end_number": cap,
            "current_count": current,
            "remaining": remaining,
            "is_full": (remaining == 0) if remaining is not None else False,
        })

    return {
        "plans": plans,
        "grandfather_tracker": tracker_summaries,
        "tier_features": TIER_FEATURE_MATRIX,
    }


@router.get("/grandfather/status")
async def get_grandfather_status():
    """Public: how many Plus grandfather seats remain in each group."""
    trackers = await db.grandfather_pricing_tracker.find(
        {"is_active": True}, {"_id": 0}
    ).sort("subscriber_start_number", 1).to_list(20)

    out = []
    for t in trackers:
        cap = t.get("subscriber_end_number")
        current = t.get("current_count", 0)
        start = t.get("subscriber_start_number", 1)
        window_size = (cap - start + 1) if cap else None
        remaining = max(0, window_size - current) if window_size is not None else None
        out.append({
            "group_name": t.get("group_name"),
            "price_monthly": t.get("price_monthly"),
            "price_annual": t.get("price_annual"),
            "current_count": current,
            "capacity": window_size,
            "remaining": remaining,
        })
    return {"groups": out}


@router.get("/subscription/me")
async def get_my_subscription(current: User = Depends(get_current_user)):
    """Auth: current user's membership summary."""
    user_doc = await db.users.find_one(
        {"user_id": current.user_id},
        {"_id": 0, "role": 1, "membership_tier": 1, "subscription_status": 1, "stripe_customer_id": 1},
    ) or {}
    sub_doc = await db.subscriptions.find_one(
        {"user_id": current.user_id, "status": {"$in": ["active", "trialing", "past_due"]}},
        {"_id": 0},
        sort=[("started_at", -1)],
    )
    effective_tier = user_doc.get("membership_tier", "FREE")
    status_val = user_doc.get("subscription_status", "inactive")
    role_val = user_doc.get("role", "USER")

    if role_val in ("OWNER", "MODERATOR"):
        effective_access_tier = "PREMIUM"  # staff always sees everything
    elif status_val in ("active", "trialing", "past_due"):
        effective_access_tier = effective_tier
    else:
        effective_access_tier = "FREE"

    lapse = await _payments.compute_lapse_status(current.user_id)

    return {
        "role": role_val,
        "membership_tier": effective_tier,
        "subscription_status": status_val,
        "effective_access_tier": effective_access_tier,
        "subscription": sub_doc,
        "has_stripe_customer": bool(user_doc.get("stripe_customer_id")),
        "lapse": lapse,
    }
