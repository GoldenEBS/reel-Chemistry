"""Reel Chemistry API — application bootstrap.

All business logic lives in separate modules to keep this file thin and
keep future features easy to slot in without merge-conflict headaches:

  * schemas.py         Pydantic models
  * constants.py       Static reference data (intents, states, tiers, etc.)
  * seed_data.py       Demo profiles + idempotent seeding functions
  * deps.py            MongoDB client, rate limiter, auth helpers
  * routes/            Endpoint modules (auth, profiles, discovery, matches…)
  * payments.py        Stripe subscription billing (self-contained)
  * ai_service.py      Gemini AI endpoints (self-contained)
  * social_service.py  Referrals / quotes / trailer mode (self-contained)
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, FastAPI
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from starlette.middleware.cors import CORSMiddleware

import ai_service as _ai
import payments as _payments
import social_service as _social
from deps import client, db, limiter, logger
from routes import (
    auth as auth_routes,
    callsheet as callsheet_routes,
    discovery as discovery_routes,
    matches as matches_routes,
    membership as membership_routes,
    photos as photos_routes,
    profiles as profiles_routes,
    reference as reference_routes,
    safety as safety_routes,
    waitlist as waitlist_routes,
    docs as docs_routes,
)
from seed_data import seed_database


# --- App + rate limiter --------------------------------------------------
app = FastAPI(title="Reel Chemistry API")
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)


# --- Router assembly ------------------------------------------------------
# All in-house routes are grouped under `/api`. External-facing modules
# (payments/ai/social) already expose their own APIRouter and get mounted
# under `/api` here too.
api_router = APIRouter(prefix="/api")


@api_router.get("/")
async def root():
    return {"service": "Reel Chemistry API", "status": "ok"}


# Register endpoint modules on the main /api router
for module in (
    auth_routes,
    reference_routes,
    profiles_routes,
    discovery_routes,
    matches_routes,
    safety_routes,
    callsheet_routes,
    photos_routes,
    membership_routes,
    waitlist_routes,
    docs_routes,
):
    api_router.include_router(module.router)

app.include_router(api_router)
app.include_router(_payments.router, prefix="/api")
app.include_router(_ai.router, prefix="/api")
app.include_router(_social.router, prefix="/api")

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)


# --- Startup / shutdown ---------------------------------------------------
@app.on_event("startup")
async def on_startup():
    await seed_database()

    # Performance indexes (idempotent)
    try:
        await db.likes.create_index("liker_id")
        await db.likes.create_index([("liker_id", 1), ("liked_id", 1)])
        await db.blocks.create_index("blocker_id")
        await db.blocks.create_index("blocked_id")
        await db.matches.create_index([("user1_id", 1), ("matched_at", -1)])
        await db.matches.create_index([("user2_id", 1), ("matched_at", -1)])
        await db.matches.create_index("match_id", unique=True)
        await db.messages.create_index([("match_id", 1), ("created_at", -1)])
        await db.profiles.create_index("user_id", unique=True)
        await db.profiles.create_index([("onboarding_complete", 1), ("state", 1)])
        await db.user_sessions.create_index("session_token", unique=True)
        await db.user_sessions.create_index("expires_at", expireAfterSeconds=0)
        await db.users.create_index("email", unique=True)
        # Phase 1 membership indexes
        await db.membership_plans.create_index("id", unique=True)
        await db.grandfather_pricing_tracker.create_index("group_name", unique=True)
        await db.subscriptions.create_index("user_id")
        await db.subscriptions.create_index([("user_id", 1), ("status", 1)])
        await db.subscriptions.create_index("stripe_subscription_id")
        # AI session indexes
        await db.reel_ai_sessions.create_index([("user_id", 1), ("updated_at", -1)])
        await db.reel_ai_sessions.create_index("session_id", unique=True)
        await db.reel_ai_messages.create_index([("session_id", 1), ("created_at", 1)])
        # Phase C/E/F social indexes
        await db.users.create_index("referral_code", unique=True, sparse=True)
        await db.crew_tags.create_index([("a_user_id", 1), ("b_user_id", 1)], unique=True)
        await db.crew_tags.create_index("b_user_id")
        await db.profile_views.create_index([("viewer_id", 1), ("viewed_id", 1)], unique=True)
        await db.profile_views.create_index([("viewed_id", 1), ("viewed_at", -1)])
        # Waitlist indexes — email must be unique so double-signups return the same slot
        await db.waitlist.create_index("email", unique=True)
        await db.waitlist.create_index("position")
    except Exception as e:
        logger.warning(f"Index creation warning (non-fatal): {e}")

    # Phase 2 — bootstrap Stripe products/prices (safe to re-run)
    try:
        await _payments.bootstrap()
    except Exception as e:
        logger.warning(f"Stripe bootstrap warning (non-fatal, will retry on next restart): {e}")

    # Phase C/E/F — backfill referral codes and social counters
    try:
        await _social.bootstrap_social()
    except Exception as e:
        logger.warning(f"Social bootstrap warning: {e}")

    logger.info("Reel Chemistry API started and seeded.")


@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()
