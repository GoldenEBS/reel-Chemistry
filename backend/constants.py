"""Static reference data and business rules for Reel Connection.

Pure module — no imports from other project modules, no side effects.
"""
from __future__ import annotations


# =========================
# CONNECTION INTENT
# =========================
CONNECTION_INTENTS = ["dating", "friends", "collaborate", "open"]
DATING_SERIOUSNESS_VALUES = ["Long-term", "Short-term", "Casual", "Figuring it out"]

# Once a user changes connection_intent it's locked for this many days
INTENT_LOCK_DAYS = 7


# =========================
# GEOGRAPHY
# =========================
ALLOWED_STATES = [
    {"code": "PA", "name": "Pennsylvania"},
    {"code": "TX", "name": "Texas"},
    {"code": "GA", "name": "Georgia"},
    {"code": "CA", "name": "California"},
    {"code": "NY", "name": "New York"},
    {"code": "IL", "name": "Illinois"},
]
ALLOWED_STATE_CODES = [s["code"] for s in ALLOWED_STATES]

# Approximate state-capital coordinates for "Call to Set" midpoint hints
STATE_CAPITAL_COORDS = {
    "PA": (40.264, -76.884), "TX": (30.274, -97.740), "GA": (33.749, -84.388),
    "CA": (38.576, -121.493), "NY": (42.659, -73.781), "IL": (39.798, -89.654),
}


GENRES = [
    "Drama", "Comedy", "Thriller", "Horror", "Documentary",
    "Sci-Fi", "Action", "Romance", "Indie", "Experimental", "Animation"
]


# =========================
# MEMBERSHIP & ROLES (Phase 1)
# =========================
USER_ROLES = ["USER", "MODERATOR", "OWNER"]
MEMBERSHIP_TIERS = ["FREE", "PLUS", "PREMIUM"]
SUBSCRIPTION_STATUSES = ["active", "inactive", "cancelled", "trialing", "past_due"]

# Call Sheet slots
CALLSHEET_BASE_SLOTS = 3
CALLSHEET_MAX_PURCHASABLE = 3


# Grandfather groups for the Plus tier (backend is the source of truth)
GRANDFATHER_GROUPS = [
    {
        "group_name": "PLUS_FOUNDING_500",
        "tier_name": "PLUS",
        "subscriber_start_number": 1,
        "subscriber_end_number": 500,
        "price_monthly": 7.99,
        "price_annual": 95.88,
        "is_active": True,
    },
    {
        "group_name": "PLUS_SECOND_500",
        "tier_name": "PLUS",
        "subscriber_start_number": 501,
        "subscriber_end_number": 1000,
        "price_monthly": 8.99,
        "price_annual": 107.88,
        "is_active": True,
    },
    {
        "group_name": "PLUS_STANDARD",
        "tier_name": "PLUS",
        "subscriber_start_number": 1001,
        "subscriber_end_number": None,
        "price_monthly": 9.99,
        "price_annual": 119.88,
        "is_active": True,
    },
]


# Public tier catalog for the pricing page (chat-room rows carry moderator_scheduled=True
# so the UI can gray them out with a "Moderator scheduled" label).
MEMBERSHIP_PLANS_SEED = [
    {
        "id": "plan_free", "name": "Free", "tier_level": "FREE",
        "price_monthly": 0.0, "price_annual": 0.0, "billing_interval": None,
        "is_active": True, "is_grandfathered_plan": False,
        "grandfather_group_name": None, "max_subscribers_allowed": None,
        "features": [
            {"label": "Basic profile", "included": True},
            {"label": "One primary intent tag", "included": True},
            {"label": "Basic professional info", "included": True},
            {"label": "Limited profile discovery", "included": True},
            {"label": "Limited matches / introductions", "included": True},
            {"label": "Limited messaging", "included": True},
            {"label": "Free Community Mixers", "included": True, "moderator_scheduled": True},
            {"label": "General public rooms", "included": True, "moderator_scheduled": True},
            {"label": "Limited collaboration listings", "included": True},
            {"label": "Advanced filters", "included": False},
            {"label": "Role-specific rooms", "included": False},
            {"label": "Premium rooms", "included": False},
            {"label": "Create / moderate rooms", "included": False},
        ],
    },
    {"id": "plan_plus_monthly_standard", "name": "Plus — Monthly", "tier_level": "PLUS",
     "price_monthly": 9.99, "price_annual": None, "billing_interval": "monthly",
     "is_active": True, "is_grandfathered_plan": False,
     "grandfather_group_name": "PLUS_STANDARD", "max_subscribers_allowed": None},
    {"id": "plan_plus_annual_standard", "name": "Plus — Annual", "tier_level": "PLUS",
     "price_monthly": None, "price_annual": 119.88, "billing_interval": "annual",
     "is_active": True, "is_grandfathered_plan": False,
     "grandfather_group_name": "PLUS_STANDARD", "max_subscribers_allowed": None},
    {"id": "plan_plus_monthly_founding_500", "name": "Plus — Founding 500 (Monthly)", "tier_level": "PLUS",
     "price_monthly": 7.99, "price_annual": None, "billing_interval": "monthly",
     "is_active": True, "is_grandfathered_plan": True,
     "grandfather_group_name": "PLUS_FOUNDING_500", "max_subscribers_allowed": 500},
    {"id": "plan_plus_annual_founding_500", "name": "Plus — Founding 500 (Annual)", "tier_level": "PLUS",
     "price_monthly": None, "price_annual": 95.88, "billing_interval": "annual",
     "is_active": True, "is_grandfathered_plan": True,
     "grandfather_group_name": "PLUS_FOUNDING_500", "max_subscribers_allowed": 500},
    {"id": "plan_plus_monthly_second_500", "name": "Plus — Second 500 (Monthly)", "tier_level": "PLUS",
     "price_monthly": 8.99, "price_annual": None, "billing_interval": "monthly",
     "is_active": True, "is_grandfathered_plan": True,
     "grandfather_group_name": "PLUS_SECOND_500", "max_subscribers_allowed": 500},
    {"id": "plan_plus_annual_second_500", "name": "Plus — Second 500 (Annual)", "tier_level": "PLUS",
     "price_monthly": None, "price_annual": 107.88, "billing_interval": "annual",
     "is_active": True, "is_grandfathered_plan": True,
     "grandfather_group_name": "PLUS_SECOND_500", "max_subscribers_allowed": 500},
    {"id": "plan_premium_monthly", "name": "Premium — Monthly", "tier_level": "PREMIUM",
     "price_monthly": 19.99, "price_annual": None, "billing_interval": "monthly",
     "is_active": True, "is_grandfathered_plan": False,
     "grandfather_group_name": None, "max_subscribers_allowed": None},
    {"id": "plan_premium_annual", "name": "Premium — Annual", "tier_level": "PREMIUM",
     "price_monthly": None, "price_annual": 239.88, "billing_interval": "annual",
     "is_active": True, "is_grandfathered_plan": False,
     "grandfather_group_name": None, "max_subscribers_allowed": None},
]


# Human-readable feature buckets used by the pricing page frontend.
TIER_FEATURE_MATRIX = {
    "FREE": {
        "highlights": [
            "Create a basic profile",
            "One primary intent tag",
            "Basic professional info",
            "Limited profile discovery",
            "Limited matches / introductions",
            "Limited messaging",
            "Limited collaboration listings",
        ],
        "chat_rooms": [
            {"label": "Free Community Mixers", "moderator_scheduled": True},
            {"label": "General public rooms (view only)", "moderator_scheduled": True},
        ],
        "excluded": [
            "Role-specific rooms",
            "Premium rooms",
            "Advanced filters",
            "Priority placement",
            "Create / schedule / moderate rooms",
        ],
    },
    "PLUS": {
        "highlights": [
            "Everything in Free",
            "Expanded (or unlimited) profile discovery",
            "Expanded messaging",
            "Advanced search filters (role, intent, city, experience, project interest)",
            "See who viewed / expressed interest in your profile",
            "Save profiles",
            "Ability to create collaboration posts",
            "Professional networking events",
            "Higher profile visibility",
        ],
        "chat_rooms": [
            {"label": "Free Community Mixers", "moderator_scheduled": True},
            {"label": "Plus role-specific professional rooms", "moderator_scheduled": True},
        ],
        "excluded": [
            "Premium expert rooms",
            "Paid opportunity rooms",
            "Create / schedule / moderate rooms",
        ],
    },
    "PREMIUM": {
        "highlights": [
            "Everything in Plus",
            "Priority profile & collaboration placement",
            "Private / limited-capacity events",
            "Portfolio reviews & pitch rooms",
            "Verified professional badge options",
            "Enhanced profile analytics",
            "Message priority",
            "Additional profile media",
            "Advanced compatibility filters",
            "Early access to new features",
        ],
        "chat_rooms": [
            {"label": "Free Community Mixers", "moderator_scheduled": True},
            {"label": "Plus role-specific professional rooms", "moderator_scheduled": True},
            {"label": "Premium expert rooms", "moderator_scheduled": True},
            {"label": "Paid opportunity rooms", "moderator_scheduled": True},
        ],
        "excluded": [
            "Create / schedule / moderate rooms (moderators only)",
        ],
    },
}


# =========================
# ICEBREAKERS
# =========================
ICEBREAKER_POOL = [
    {"id": "ice_1", "question": "Ask me about the weirdest shoot day I've had"},
    {"id": "ice_2", "question": "Ask me about the film that made me want to do this"},
    {"id": "ice_3", "question": "Ask me what's on my current watchlist"},
    {"id": "ice_4", "question": "Ask me about my dream collaborator"},
    {"id": "ice_5", "question": "Ask me about the last thing that made me cry on screen"},
    {"id": "ice_6", "question": "Ask me what I do between gigs"},
    {"id": "ice_7", "question": "Ask me about a project I wish I'd made"},
    {"id": "ice_8", "question": "Ask me about my favorite craft service snack"},
    {"id": "ice_9", "question": "Ask me what I'd shoot if money weren't an issue"},
    {"id": "ice_10", "question": "Ask me about the best rejection I've had"},
    {"id": "ice_11", "question": "Ask me the song I can't stop playing in the edit"},
    {"id": "ice_12", "question": "Ask me about a city that changed me"},
]
