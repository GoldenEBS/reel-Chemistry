from fastapi import FastAPI, APIRouter, HTTPException, Depends, Header, Query, Request
from fastapi.security import HTTPBearer
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import json
import re
import logging
from pathlib import Path
from pydantic import BaseModel, Field, EmailStr
from typing import List, Optional, Dict, Any
import uuid
from datetime import datetime, timezone, timedelta
import bcrypt
import httpx
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from emergentintegrations.llm.chat import LlmChat, UserMessage, ImageContent


ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env', override=True)

# Payments module (Stripe subscription billing) — Phase 2
import payments as _payments  # noqa: E402

# AI service (Gemini via Emergent LLM Key) — Phase 3a
import ai_service as _ai  # noqa: E402

# Social service (Phase C/E/F — profile enhancements, referrals/crew, search)
import social_service as _social  # noqa: E402

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# Create the main app
app = FastAPI(title="Reel Connection API")
api_router = APIRouter(prefix="/api")

# Rate limiting (keyed by client IP) — protects auth endpoints from brute force
def _client_ip(request: Request) -> str:
    # Behind the ingress proxy, the real client IP is in X-Forwarded-For.
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return get_remote_address(request)


limiter = Limiter(key_func=_client_ip)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)


# =========================
# MODELS
# =========================

class User(BaseModel):
    user_id: str
    email: str
    name: str
    picture: Optional[str] = None
    auth_provider: str = "email"  # "email" or "google"
    onboarding_complete: bool = False
    created_at: datetime
    # Role & membership (Phase 1)
    role: str = "USER"  # USER | MODERATOR | OWNER
    membership_tier: str = "FREE"  # FREE | PLUS | PREMIUM
    subscription_status: str = "inactive"  # active | inactive | cancelled | trialing | past_due
    # Intent change lock (Phase 1) — 7-day cooldown after any change
    intent_locked_until: Optional[datetime] = None


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str
    name: str
    genre: Optional[str] = None
    dating_preference: Optional[str] = None  # "Male" | "Female" | "Other" | "Everyone"
    referred_by_code: Optional[str] = None  # Phase F — optional 3-char referral code


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class SessionRequest(BaseModel):
    session_id: str


class AuthResponse(BaseModel):
    session_token: str
    user: User


class Profile(BaseModel):
    user_id: str
    name: str
    genre: Optional[str] = None
    dating_preference: Optional[str] = None
    age: Optional[int] = None
    gender: Optional[str] = None
    orientation: Optional[str] = None
    location: Optional[str] = None  # formatted "City, ST"
    city: Optional[str] = None
    state: Optional[str] = None
    bio: Optional[str] = None
    connection_intent: Optional[str] = None  # dating | friends | collaborate | open
    dating_seriousness: List[str] = []  # only used when connection_intent is dating/open
    work_style: Optional[str] = None
    travel_frequency: Optional[str] = None
    currently_working_on: Optional[str] = None
    portfolio_url: Optional[str] = None
    roles: List[str] = []
    industries: List[str] = []
    photos: List[Dict[str, Any]] = []
    prompt_answers: List[Dict[str, str]] = []
    icebreakers: List[Dict[str, str]] = []  # [{id, question}] user picked to display
    voice_tag: Optional[Dict[str, Any]] = None  # {data, duration}
    preferences: Dict[str, Any] = {}
    onboarding_complete: bool = False
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class ProfileUpdateRequest(BaseModel):
    name: Optional[str] = None
    genre: Optional[str] = None
    dating_preference: Optional[str] = None
    age: Optional[int] = None
    gender: Optional[str] = None
    orientation: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    bio: Optional[str] = None
    connection_intent: Optional[str] = None
    dating_seriousness: Optional[List[str]] = None
    work_style: Optional[List[str]] = None
    travel_frequency: Optional[str] = None
    currently_working_on: Optional[str] = None
    portfolio_url: Optional[str] = None
    roles: Optional[List[str]] = None
    industries: Optional[List[str]] = None
    photos: Optional[List[Dict[str, Any]]] = None
    prompt_answers: Optional[List[Dict[str, str]]] = None
    icebreakers: Optional[List[Dict[str, str]]] = None
    voice_tag: Optional[Dict[str, Any]] = None
    preferences: Optional[Dict[str, Any]] = None


class LikeRequest(BaseModel):
    liked_user_id: str


class IntentUpdateRequest(BaseModel):
    connection_intent: str
    dating_seriousness: Optional[List[str]] = None
    confirmed: bool = False


class CallSheetRequest(BaseModel):
    user_id: str


class CallToSetRequest(BaseModel):
    match_id: str
    scheduled_for: str  # ISO datetime
    venue_name: str
    venue_address: str
    notes: Optional[str] = None


class LikeResponse(BaseModel):
    is_match: bool
    match_id: Optional[str] = None


class MessageRequest(BaseModel):
    match_id: str
    message_text: str


class Message(BaseModel):
    id: str
    match_id: str
    sender_id: str
    message_text: str
    created_at: datetime


class ReportRequest(BaseModel):
    reported_user_id: str
    reason: str
    details: Optional[str] = None


class BlockRequest(BaseModel):
    blocked_user_id: str


# =========================
# AUTH HELPERS
# =========================

def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, hashed: str) -> bool:
    return bcrypt.checkpw(password.encode("utf-8"), hashed.encode("utf-8"))


def generate_session_token() -> str:
    return f"sess_{uuid.uuid4().hex}{uuid.uuid4().hex}"


async def create_session(user_id: str) -> str:
    token = generate_session_token()
    expires_at = datetime.now(timezone.utc) + timedelta(days=30)
    await db.user_sessions.insert_one({
        "user_id": user_id,
        "session_token": token,
        "expires_at": expires_at,
        "created_at": datetime.now(timezone.utc)
    })
    return token


async def get_current_user(authorization: Optional[str] = Header(None)) -> User:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid authorization header")

    token = authorization.replace("Bearer ", "", 1).strip()
    session = await db.user_sessions.find_one({"session_token": token}, {"_id": 0})
    if not session:
        raise HTTPException(status_code=401, detail="Invalid session")

    expires_at = session["expires_at"]
    if isinstance(expires_at, str):
        expires_at = datetime.fromisoformat(expires_at)
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    now = datetime.now(timezone.utc)
    if expires_at < now:
        raise HTTPException(status_code=401, detail="Session expired")

    # Sliding expiration: if the session is within 7 days of expiring, push it
    # back out to a fresh 30-day window so active users are never hard-logged-out
    # mid-use. Inactive sessions still expire naturally.
    if (expires_at - now) < timedelta(days=7):
        new_expiry = now + timedelta(days=30)
        await db.user_sessions.update_one(
            {"session_token": token},
            {"$set": {"expires_at": new_expiry}}
        )

    user_doc = await db.users.find_one({"user_id": session["user_id"]}, {"_id": 0, "password_hash": 0})
    if not user_doc:
        raise HTTPException(status_code=401, detail="User not found")

    return User(**user_doc)


# =========================
# SEED DATA
# =========================

SEED_ROLES = [
    "Filmmaker", "Videographer", "Editor", "Photographer",
    "Producer", "Actor", "Writer", "Designer", "Audio Engineer"
]

SEED_INDUSTRIES = [
    "Film", "Music Videos", "Commercial", "Social Content",
    "Podcasting", "Events", "TV/Streaming"
]

SEED_PROMPTS = [
    {"id": "prompt_1", "question": "I feel most myself when..."},
    {"id": "prompt_2", "question": "The last time I cried during a film..."},
    {"id": "prompt_3", "question": "My attachment style in 3 words..."},
    {"id": "prompt_4", "question": "What I need from a partner during a hard shoot..."},
    {"id": "prompt_5", "question": "The project I was most afraid to make..."},
    {"id": "prompt_6", "question": "A role I'd never cast myself in (and why I'd want to)..."},
    {"id": "prompt_7", "question": "The version of me that shows up on set vs. at home..."},
    {"id": "prompt_8", "question": "The compliment that lands deepest with me..."},
    {"id": "prompt_9", "question": "A memory that still directs the way I love..."},
    {"id": "prompt_10", "question": "What I want someone to notice before they notice my reel..."},
    {"id": "prompt_11", "question": "The story I tell myself when I'm alone at 2am..."},
    {"id": "prompt_12", "question": "The conflict I'll always avoid (and the one I'll always step into)..."},
    {"id": "prompt_13", "question": "A boundary I used to be bad at holding..."},
    {"id": "prompt_14", "question": "What 'safe' actually looks like for me..."},
    {"id": "prompt_15", "question": "The first person I call after a really good day..."},
]


async def seed_database():
    """Seed roles, industries, prompts if they don't exist."""
    roles_count = await db.roles.count_documents({})
    if roles_count == 0:
        await db.roles.insert_many([
            {"id": f"role_{i}", "name": name, "order": i}
            for i, name in enumerate(SEED_ROLES)
        ])

    industries_count = await db.industries.count_documents({})
    if industries_count == 0:
        await db.industries.insert_many([
            {"id": f"industry_{i}", "name": name, "order": i}
            for i, name in enumerate(SEED_INDUSTRIES)
        ])

    prompts_count = await db.prompts.count_documents({})
    if prompts_count < len(SEED_PROMPTS):
        # Re-seed prompts to cover the new psychological pool
        await db.prompts.delete_many({})
        await db.prompts.insert_many([{**p, "order": i} for i, p in enumerate(SEED_PROMPTS)])

    # Seed demo users if empty OR if any are missing state/connection_intent (legacy migration)
    demo_count = await db.users.count_documents({"is_demo": True})
    needs_reseed = demo_count > 0 and await db.profiles.count_documents(
        {"is_demo": True, "$or": [
            {"state": {"$exists": False}},
            {"state": {"$nin": ALLOWED_STATE_CODES}},
            {"connection_intent": {"$exists": False}},
        ]}
    ) > 0
    if needs_reseed:
        logger.info("Demo users need migration — wiping and re-seeding.")
        demo_users = await db.users.find({"is_demo": True}, {"_id": 0, "user_id": 1}).to_list(10000)
        demo_ids = [u["user_id"] for u in demo_users]
        await db.users.delete_many({"is_demo": True})
        await db.profiles.delete_many({"is_demo": True})
        await db.likes.delete_many({"$or": [{"liker_id": {"$in": demo_ids}}, {"liked_id": {"$in": demo_ids}}]})
        await db.matches.delete_many({"$or": [{"user1_id": {"$in": demo_ids}}, {"user2_id": {"$in": demo_ids}}]})
        demo_count = 0

    if demo_count == 0:
        await seed_demo_users()

    # Seed membership plans + grandfather tracker + first owner (Phase 1)
    await seed_membership_and_owner()

    # Migrate legacy relationship_intent -> connection_intent/dating_seriousness on real users
    async for doc in db.profiles.find(
        {"relationship_intent": {"$exists": True}},
        {"_id": 0, "user_id": 1, "relationship_intent": 1, "connection_intent": 1}
    ):
        old = doc.get("relationship_intent")
        seriousness = old if isinstance(old, list) else ([old] if old else [])
        updates: Dict[str, Any] = {"dating_seriousness": seriousness}
        if not doc.get("connection_intent"):
            updates["connection_intent"] = "dating"
        await db.profiles.update_one(
            {"user_id": doc["user_id"]},
            {"$set": updates, "$unset": {"relationship_intent": ""}}
        )


CONNECTION_INTENTS = ["dating", "friends", "collaborate", "open"]
DATING_SERIOUSNESS_VALUES = ["Long-term", "Short-term", "Casual", "Figuring it out"]

ALLOWED_STATES = [
    {"code": "PA", "name": "Pennsylvania"},
    {"code": "TX", "name": "Texas"},
    {"code": "GA", "name": "Georgia"},
    {"code": "CA", "name": "California"},
    {"code": "NY", "name": "New York"},
    {"code": "IL", "name": "Illinois"},
]
ALLOWED_STATE_CODES = [s["code"] for s in ALLOWED_STATES]

GENRES = [
    "Drama", "Comedy", "Thriller", "Horror", "Documentary",
    "Sci-Fi", "Action", "Romance", "Indie", "Experimental", "Animation"
]

# =========================
# MEMBERSHIP & GRANDFATHER PRICING (Phase 1)
# =========================

USER_ROLES = ["USER", "MODERATOR", "OWNER"]
MEMBERSHIP_TIERS = ["FREE", "PLUS", "PREMIUM"]
SUBSCRIPTION_STATUSES = ["active", "inactive", "cancelled", "trialing", "past_due"]
INTENT_LOCK_DAYS = 7  # once a user changes their connection_intent it's locked for 7 days

# Grandfather groups for the Plus tier (backend is the source of truth for these prices)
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
        "subscriber_end_number": None,  # unlimited
        "price_monthly": 9.99,
        "price_annual": 119.88,
        "is_active": True,
    },
]

# Public tier catalog — chat-room rows show as "Moderator scheduled" until Phase 3
# activates them. This drives the pricing page UI.
MEMBERSHIP_PLANS_SEED = [
    {
        "id": "plan_free",
        "name": "Free",
        "tier_level": "FREE",
        "price_monthly": 0.0,
        "price_annual": 0.0,
        "billing_interval": None,
        "is_active": True,
        "is_grandfathered_plan": False,
        "grandfather_group_name": None,
        "max_subscribers_allowed": None,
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
    {
        "id": "plan_plus_monthly_standard",
        "name": "Plus — Monthly",
        "tier_level": "PLUS",
        "price_monthly": 9.99,
        "price_annual": None,
        "billing_interval": "monthly",
        "is_active": True,
        "is_grandfathered_plan": False,
        "grandfather_group_name": "PLUS_STANDARD",
        "max_subscribers_allowed": None,
    },
    {
        "id": "plan_plus_annual_standard",
        "name": "Plus — Annual",
        "tier_level": "PLUS",
        "price_monthly": None,
        "price_annual": 119.88,
        "billing_interval": "annual",
        "is_active": True,
        "is_grandfathered_plan": False,
        "grandfather_group_name": "PLUS_STANDARD",
        "max_subscribers_allowed": None,
    },
    {
        "id": "plan_plus_monthly_founding_500",
        "name": "Plus — Founding 500 (Monthly)",
        "tier_level": "PLUS",
        "price_monthly": 7.99,
        "price_annual": None,
        "billing_interval": "monthly",
        "is_active": True,
        "is_grandfathered_plan": True,
        "grandfather_group_name": "PLUS_FOUNDING_500",
        "max_subscribers_allowed": 500,
    },
    {
        "id": "plan_plus_annual_founding_500",
        "name": "Plus — Founding 500 (Annual)",
        "tier_level": "PLUS",
        "price_monthly": None,
        "price_annual": 95.88,
        "billing_interval": "annual",
        "is_active": True,
        "is_grandfathered_plan": True,
        "grandfather_group_name": "PLUS_FOUNDING_500",
        "max_subscribers_allowed": 500,
    },
    {
        "id": "plan_plus_monthly_second_500",
        "name": "Plus — Second 500 (Monthly)",
        "tier_level": "PLUS",
        "price_monthly": 8.99,
        "price_annual": None,
        "billing_interval": "monthly",
        "is_active": True,
        "is_grandfathered_plan": True,
        "grandfather_group_name": "PLUS_SECOND_500",
        "max_subscribers_allowed": 500,
    },
    {
        "id": "plan_plus_annual_second_500",
        "name": "Plus — Second 500 (Annual)",
        "tier_level": "PLUS",
        "price_monthly": None,
        "price_annual": 107.88,
        "billing_interval": "annual",
        "is_active": True,
        "is_grandfathered_plan": True,
        "grandfather_group_name": "PLUS_SECOND_500",
        "max_subscribers_allowed": 500,
    },
    {
        "id": "plan_premium_monthly",
        "name": "Premium — Monthly",
        "tier_level": "PREMIUM",
        "price_monthly": 19.99,
        "price_annual": None,
        "billing_interval": "monthly",
        "is_active": True,
        "is_grandfathered_plan": False,
        "grandfather_group_name": None,
        "max_subscribers_allowed": None,
    },
    {
        "id": "plan_premium_annual",
        "name": "Premium — Annual",
        "tier_level": "PREMIUM",
        "price_monthly": None,
        "price_annual": 239.88,
        "billing_interval": "annual",
        "is_active": True,
        "is_grandfathered_plan": False,
        "grandfather_group_name": None,
        "max_subscribers_allowed": None,
    },
]

# Human-readable feature buckets used by the frontend pricing page.
# Chat-room rows carry moderator_scheduled=True → UI grays them and shows the label.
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


DEMO_PROFILES = [
    {
        "name": "Aurora Silva",
        "age": 28,
        "gender": "Female",
        "orientation": "Straight",
        "city": "Austin", "state": "TX", "location": "Austin, TX",
        "bio": "DP with a love for shadows. Currently shooting an indie thriller in the hill country.",
        "connection_intent": "dating",
        "dating_seriousness": ["Long-term"],
        "work_style": "Freelance",
        "travel_frequency": "High",
        "roles": ["Filmmaker", "Videographer"],
        "industries": ["Film", "Commercial"],
        "currently_working_on": "Neon-lit thriller feature",
        "prompt_answers": [
            {"prompt_id": "prompt_1", "question": "My creative life looks like...", "answer": "Dawn coffee, dusty lenses, and magic hour obsession."},
            {"prompt_id": "prompt_3", "question": "One film I love and why...", "answer": "In the Mood for Love — every frame is a poem."},
        ],
        "photo_seed": "woman-filmmaker"
    },
    {
        "name": "Marcus Chen",
        "age": 31,
        "gender": "Male",
        "orientation": "Straight",
        "city": "Pittsburgh", "state": "PA", "location": "Pittsburgh, PA",
        "bio": "Sound designer for indie films. I hear the world in layers.",
        "connection_intent": "friends",
        "dating_seriousness": [],
        "work_style": "Agency",
        "travel_frequency": "Medium",
        "roles": ["Audio Engineer", "Editor"],
        "industries": ["Film", "Podcasting"],
        "currently_working_on": "Season 2 of a narrative podcast",
        "prompt_answers": [
            {"prompt_id": "prompt_2", "question": "Perfect date after a shoot...", "answer": "Ramen, then vinyl at some dim basement bar."},
        ],
        "photo_seed": "man-editor"
    },
    {
        "name": "Zara Okonkwo",
        "age": 26,
        "gender": "Female",
        "orientation": "Bi",
        "city": "Atlanta", "state": "GA", "location": "Atlanta, GA",
        "bio": "Music video director. Color stories, big feelings.",
        "connection_intent": "collaborate",
        "dating_seriousness": [],
        "work_style": "Freelance",
        "travel_frequency": "High",
        "roles": ["Filmmaker", "Designer"],
        "industries": ["Music Videos", "Commercial"],
        "currently_working_on": "A surrealist rap visual",
        "prompt_answers": [
            {"prompt_id": "prompt_4", "question": "What I need in a partner during crunch time...", "answer": "Quiet company and good takeout."},
        ],
        "photo_seed": "woman-director"
    },
    {
        "name": "Theo Laurent",
        "age": 34,
        "gender": "Male",
        "orientation": "Straight",
        "city": "Brooklyn", "state": "NY", "location": "Brooklyn, NY",
        "bio": "Producer chasing stories that matter. Currently prepping a documentary in the South.",
        "connection_intent": "open",
        "dating_seriousness": ["Long-term"],
        "work_style": "On-set heavy",
        "travel_frequency": "High",
        "roles": ["Producer", "Writer"],
        "industries": ["Film", "TV/Streaming"],
        "currently_working_on": "Documentary about master craftsmen",
        "prompt_answers": [
            {"prompt_id": "prompt_5", "question": "The project I'm most proud of...", "answer": "A 10-minute short that lost me money and changed my life."},
        ],
        "photo_seed": "man-producer"
    },
    {
        "name": "Isla Reyes",
        "age": 29,
        "gender": "Female",
        "orientation": "Straight",
        "city": "Los Angeles", "state": "CA", "location": "Los Angeles, CA",
        "bio": "Stills and motion photographer for fashion. Obsessed with analog film.",
        "connection_intent": "dating",
        "dating_seriousness": ["Casual"],
        "work_style": "Freelance",
        "travel_frequency": "Medium",
        "roles": ["Photographer"],
        "industries": ["Commercial", "Social Content"],
        "currently_working_on": "Editorial series on night workers",
        "prompt_answers": [
            {"prompt_id": "prompt_1", "question": "My creative life looks like...", "answer": "A darkroom at 2am with cold coffee."},
        ],
        "photo_seed": "woman-photographer"
    },
    {
        "name": "Jasper Wolfe",
        "age": 33,
        "gender": "Male",
        "orientation": "Gay",
        "city": "Austin", "state": "TX", "location": "Austin, TX",
        "bio": "Actor / writer. I wrote my last short on a napkin at a gas station.",
        "connection_intent": "dating",
        "dating_seriousness": ["Long-term"],
        "work_style": "Freelance",
        "travel_frequency": "Low",
        "roles": ["Actor", "Writer"],
        "industries": ["Film", "TV/Streaming"],
        "currently_working_on": "A one-act play about grief",
        "prompt_answers": [
            {"prompt_id": "prompt_3", "question": "One film I love and why...", "answer": "Paris, Texas — the loneliest colors in cinema."},
        ],
        "photo_seed": "man-actor"
    },
    {
        "name": "Nina Volkov",
        "age": 27,
        "gender": "Female",
        "orientation": "Straight",
        "city": "Chicago", "state": "IL", "location": "Chicago, IL",
        "bio": "Editor for documentary. I find the story in the silence.",
        "connection_intent": "friends",
        "dating_seriousness": [],
        "work_style": "Remote",
        "travel_frequency": "Low",
        "roles": ["Editor"],
        "industries": ["Film", "TV/Streaming"],
        "currently_working_on": "Editing a 6-part doc series",
        "prompt_answers": [
            {"prompt_id": "prompt_4", "question": "What I need in a partner during crunch time...", "answer": "Zero drama, maximum tea."},
        ],
        "photo_seed": "woman-editor"
    },
    {
        "name": "Kai Mendoza",
        "age": 30,
        "gender": "Male",
        "orientation": "Bi",
        "city": "Atlanta", "state": "GA", "location": "Atlanta, GA",
        "bio": "Art director for brands you've heard of. I collect typefaces.",
        "connection_intent": "open",
        "dating_seriousness": ["Long-term"],
        "work_style": "Agency",
        "travel_frequency": "Medium",
        "roles": ["Designer"],
        "industries": ["Commercial", "Social Content"],
        "currently_working_on": "Rebrand for a skincare startup",
        "prompt_answers": [
            {"prompt_id": "prompt_2", "question": "Perfect date after a shoot...", "answer": "Walk the Beltline and argue about kerning."},
        ],
        "photo_seed": "man-designer"
    },
    {
        "name": "Sienna Park",
        "age": 25,
        "gender": "Female",
        "orientation": "Straight",
        "city": "Philadelphia", "state": "PA", "location": "Philadelphia, PA",
        "bio": "Actor and voice artist. Bilingual storytelling.",
        "connection_intent": "collaborate",
        "dating_seriousness": [],
        "work_style": "Freelance",
        "travel_frequency": "High",
        "roles": ["Actor"],
        "industries": ["Film", "TV/Streaming", "Podcasting"],
        "currently_working_on": "An anime dub and a pilot",
        "prompt_answers": [
            {"prompt_id": "prompt_1", "question": "My creative life looks like...", "answer": "Airports, scripts, and overpriced matcha."},
        ],
        "photo_seed": "woman-actor"
    },
    {
        "name": "Dmitri Volkov",
        "age": 36,
        "gender": "Male",
        "orientation": "Straight",
        "city": "Austin", "state": "TX", "location": "Austin, TX",
        "bio": "Cinematographer. I've shot in 14 countries and still get nervous on set.",
        "connection_intent": "dating",
        "dating_seriousness": ["Long-term"],
        "work_style": "On-set heavy",
        "travel_frequency": "High",
        "roles": ["Videographer", "Filmmaker"],
        "industries": ["Film", "Commercial"],
        "currently_working_on": "A spec commercial in Big Bend",
        "prompt_answers": [
            {"prompt_id": "prompt_5", "question": "The project I'm most proud of...", "answer": "A music video shot entirely on expired 16mm."},
        ],
        "photo_seed": "man-cinematographer"
    },
    {
        "name": "Lila Harper",
        "age": 28,
        "gender": "Female",
        "orientation": "Straight",
        "city": "New York", "state": "NY", "location": "New York, NY",
        "bio": "Producer / writer. Love a good cold open.",
        "connection_intent": "open",
        "dating_seriousness": ["Long-term"],
        "work_style": "Agency",
        "travel_frequency": "Medium",
        "roles": ["Producer", "Writer"],
        "industries": ["TV/Streaming", "Podcasting"],
        "currently_working_on": "Pilot for a prestige drama",
        "prompt_answers": [
            {"prompt_id": "prompt_3", "question": "One film I love and why...", "answer": "The Handmaiden — a masterclass in structure."},
        ],
        "photo_seed": "woman-producer"
    },
    {
        "name": "Ravi Patel",
        "age": 32,
        "gender": "Male",
        "orientation": "Straight",
        "city": "Pittsburgh", "state": "PA", "location": "Pittsburgh, PA",
        "bio": "Director of photography. I chase light for a living.",
        "connection_intent": "friends",
        "dating_seriousness": [],
        "work_style": "Freelance",
        "travel_frequency": "High",
        "roles": ["Filmmaker", "Photographer"],
        "industries": ["Film", "Music Videos"],
        "currently_working_on": "A regional musical drama",
        "prompt_answers": [
            {"prompt_id": "prompt_2", "question": "Perfect date after a shoot...", "answer": "Street food, then stars from a rooftop."},
        ],
        "photo_seed": "man-dp"
    }
]

# Cinematic portrait placeholders (used as base64 data URIs - we'll use picsum URLs as a stand-in since base64 encoding is too heavy for seed data, fetched as remote images)
# We'll generate simple gradient placeholders with initials as fallback
DEMO_PHOTO_URLS = {
    "woman-filmmaker": "https://images.unsplash.com/photo-1534528741775-53994a69daeb?w=800&q=80",
    "man-editor": "https://images.unsplash.com/photo-1507003211169-0a1dd7228f2d?w=800&q=80",
    "woman-director": "https://images.unsplash.com/photo-1531123897727-8f129e1688ce?w=800&q=80",
    "man-producer": "https://images.unsplash.com/photo-1519085360753-af0119f7cbe7?w=800&q=80",
    "woman-photographer": "https://images.unsplash.com/photo-1522075469751-3a6694fb2f61?w=800&q=80",
    "man-actor": "https://images.unsplash.com/photo-1500648767791-00dcc994a43e?w=800&q=80",
    "woman-editor": "https://images.unsplash.com/photo-1580489944761-15a19d654956?w=800&q=80",
    "man-designer": "https://images.unsplash.com/photo-1539571696357-5a69c17a67c6?w=800&q=80",
    "woman-actor": "https://images.unsplash.com/photo-1545912452-8aea7e25a3d3?w=800&q=80",
    "man-cinematographer": "https://images.unsplash.com/photo-1492562080023-ab3db95bfbce?w=800&q=80",
    "woman-producer": "https://images.unsplash.com/photo-1596815064285-45ed8a9c0463?w=800&q=80",
    "man-dp": "https://images.unsplash.com/photo-1552058544-f2b08422138a?w=800&q=80",
}


async def seed_demo_users():
    """Create demo users so Discovery feed has content."""
    import random
    genres_pool = GENRES
    for profile in DEMO_PROFILES:
        user_id = f"demo_{uuid.uuid4().hex[:12]}"
        now = datetime.now(timezone.utc)

        await db.users.insert_one({
            "user_id": user_id,
            "email": f"{profile['name'].lower().replace(' ', '.')}@reelconnection.demo",
            "name": profile["name"],
            "auth_provider": "demo",
            "is_demo": True,
            "onboarding_complete": True,
            "role": "USER",
            "membership_tier": "FREE",
            "subscription_status": "inactive",
            "created_at": now
        })

        photo_url = DEMO_PHOTO_URLS.get(profile["photo_seed"], "")
        photos = [{"id": f"photo_{uuid.uuid4().hex[:8]}", "url": photo_url, "order": 0}] if photo_url else []
        # Pick 2 icebreakers randomly
        icebreakers = random.sample(ICEBREAKER_POOL, 2)

        await db.profiles.insert_one({
            "user_id": user_id,
            "name": profile["name"],
            "genre": random.choice(genres_pool),
            "age": profile["age"],
            "gender": profile["gender"],
            "orientation": profile["orientation"],
            "city": profile.get("city"),
            "state": profile.get("state"),
            "location": profile["location"],
            "bio": profile["bio"],
            "connection_intent": profile["connection_intent"],
            "dating_seriousness": profile.get("dating_seriousness", []),
            "work_style": profile["work_style"],
            "travel_frequency": profile["travel_frequency"],
            "currently_working_on": profile["currently_working_on"],
            "portfolio_url": None,
            "roles": profile["roles"],
            "industries": profile["industries"],
            "photos": photos,
            "prompt_answers": profile["prompt_answers"],
            "icebreakers": icebreakers,
            "voice_tag": None,
            "preferences": {},
            "onboarding_complete": True,
            "is_demo": True,
            "created_at": now,
            "updated_at": now
        })


async def seed_membership_and_owner():
    """Idempotent: seed membership plans, grandfather tracker rows, and promote
    seed emails to OWNER role. Backfills the new tier/role/status fields on any
    existing users that predate this migration.
    """
    # 1. Backfill tier/role/status on legacy users (idempotent)
    await db.users.update_many(
        {"role": {"$exists": False}},
        {"$set": {"role": "USER", "membership_tier": "FREE", "subscription_status": "inactive"}}
    )
    # Any docs missing just one of the three fields — fill it in
    await db.users.update_many(
        {"membership_tier": {"$exists": False}},
        {"$set": {"membership_tier": "FREE"}}
    )
    await db.users.update_many(
        {"subscription_status": {"$exists": False}},
        {"$set": {"subscription_status": "inactive"}}
    )

    # 2. Seed membership plans (upsert-by-id so edits to prices stay in sync
    # without duplicating rows on restart)
    for plan in MEMBERSHIP_PLANS_SEED:
        await db.membership_plans.update_one(
            {"id": plan["id"]},
            {"$set": plan},
            upsert=True
        )

    # 3. Seed grandfather tracker rows if not present. current_count is only
    # touched by real subscription activations (Phase 2), never by re-seeds.
    for g in GRANDFATHER_GROUPS:
        existing = await db.grandfather_pricing_tracker.find_one({"group_name": g["group_name"]})
        if not existing:
            now = datetime.now(timezone.utc)
            await db.grandfather_pricing_tracker.insert_one({
                **g,
                "current_count": 0,
                "created_at": now,
                "updated_at": now,
            })

    # 4. Promote configured emails to OWNER. OWNER_SEED_EMAILS is a comma-separated
    # list in the environment. Falls back to the existing UI test user so the
    # user Q&A option 2b (promote existing test account) works out-of-the-box.
    default_owner_emails = ["uitest_1783682806@reelconnection.app"]
    env_emails = os.environ.get("OWNER_SEED_EMAILS", "")
    owner_emails = [e.strip().lower() for e in (env_emails.split(",") if env_emails else default_owner_emails) if e.strip()]
    if owner_emails:
        result = await db.users.update_many(
            {"email": {"$in": owner_emails}, "role": {"$ne": "OWNER"}},
            {"$set": {"role": "OWNER"}}
        )
        if result.modified_count:
            logger.info(f"Promoted {result.modified_count} user(s) to OWNER: {owner_emails}")


# =========================
# AUTH ROUTES
# =========================

@api_router.post("/auth/register", response_model=AuthResponse)
@limiter.limit("5/minute")
async def register(request: Request, payload: RegisterRequest):
    existing = await db.users.find_one({"email": payload.email.lower()})
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")

    user_id = f"user_{uuid.uuid4().hex[:12]}"
    now = datetime.now(timezone.utc)

    user_doc = {
        "user_id": user_id,
        "email": payload.email.lower(),
        "name": payload.name,
        "password_hash": hash_password(payload.password),
        "auth_provider": "email",
        "onboarding_complete": False,
        "role": "USER",
        "membership_tier": "FREE",
        "subscription_status": "inactive",
        "created_at": now
    }
    await db.users.insert_one(user_doc)

    # Phase F — auto-generate this user's referral code and link the inviter
    try:
        await _social.ensure_referral_code(user_id, payload.name)
        if payload.referred_by_code:
            await _social.link_referral(user_id, payload.referred_by_code)
    except Exception as e:
        logger.warning(f"Referral setup failed for {user_id}: {e}")

    # Create bare profile with genre from register payload
    await db.profiles.insert_one({
        "user_id": user_id,
        "name": payload.name,
        "genre": payload.genre,
        "onboarding_complete": False,
        "photos": [],
        "roles": [],
        "industries": [],
        "prompt_answers": [],
        "icebreakers": [],
        "voice_tag": None,
        "preferences": {},
        "created_at": now,
        "updated_at": now
    })

    token = await create_session(user_id)
    user_clean = {k: v for k, v in user_doc.items() if k != "password_hash"}
    return AuthResponse(session_token=token, user=User(**user_clean))


@api_router.post("/auth/login", response_model=AuthResponse)
@limiter.limit("10/minute")
async def login(request: Request, payload: LoginRequest):
    user = await db.users.find_one({"email": payload.email.lower()})
    if not user:
        raise HTTPException(status_code=401, detail="Invalid credentials")

    if not user.get("password_hash"):
        raise HTTPException(status_code=401, detail="This account uses Google sign-in")

    if not verify_password(payload.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid credentials")

    token = await create_session(user["user_id"])
    user_clean = {k: v for k, v in user.items() if k not in ["password_hash", "_id"]}
    return AuthResponse(session_token=token, user=User(**user_clean))


@api_router.post("/auth/google/session", response_model=AuthResponse)
async def google_session(payload: SessionRequest):
    """Process session_id from Emergent Auth and create/login user."""
    async with httpx.AsyncClient() as http_client:
        response = await http_client.get(
            "https://demobackend.emergentagent.com/auth/v1/env/oauth/session-data",
            headers={"X-Session-ID": payload.session_id},
            timeout=10.0
        )
        if response.status_code != 200:
            raise HTTPException(status_code=401, detail="Invalid session ID")
        session_data = response.json()

    email = session_data["email"].lower()
    name = session_data.get("name", "")
    picture = session_data.get("picture")

    existing = await db.users.find_one({"email": email})
    if existing:
        user_id = existing["user_id"]
        # Update picture if empty
        if picture and not existing.get("picture"):
            await db.users.update_one({"user_id": user_id}, {"$set": {"picture": picture}})
    else:
        user_id = f"user_{uuid.uuid4().hex[:12]}"
        now = datetime.now(timezone.utc)
        await db.users.insert_one({
            "user_id": user_id,
            "email": email,
            "name": name,
            "picture": picture,
            "auth_provider": "google",
            "onboarding_complete": False,
            "role": "USER",
            "membership_tier": "FREE",
            "subscription_status": "inactive",
            "created_at": now
        })
        await db.profiles.insert_one({
            "user_id": user_id,
            "name": name,
            "onboarding_complete": False,
            "photos": [],
            "roles": [],
            "industries": [],
            "prompt_answers": [],
            "preferences": {},
            "created_at": now,
            "updated_at": now
        })

    token = await create_session(user_id)
    user_doc = await db.users.find_one({"user_id": user_id}, {"_id": 0, "password_hash": 0})
    return AuthResponse(session_token=token, user=User(**user_doc))


@api_router.get("/auth/me", response_model=User)
async def me(current: User = Depends(get_current_user)):
    return current


@api_router.post("/auth/logout")
async def logout(authorization: Optional[str] = Header(None)):
    if authorization and authorization.startswith("Bearer "):
        token = authorization.replace("Bearer ", "", 1).strip()
        await db.user_sessions.delete_one({"session_token": token})
    return {"ok": True}


# =========================
# REFERENCE DATA
# =========================

@api_router.get("/roles")
async def get_roles():
    roles = await db.roles.find({}, {"_id": 0}).sort("order", 1).to_list(100)
    return roles


@api_router.get("/industries")
async def get_industries():
    industries = await db.industries.find({}, {"_id": 0}).sort("order", 1).to_list(100)
    return industries


@api_router.get("/prompts")
async def get_prompts():
    prompts = await db.prompts.find({}, {"_id": 0}).sort("order", 1).to_list(100)
    return prompts


@api_router.get("/prompts/random")
async def get_random_prompts(count: int = Query(3, le=10), exclude: Optional[str] = Query(None)):
    import random
    exclude_ids = set((exclude or "").split(",")) if exclude else set()
    all_prompts = await db.prompts.find({"id": {"$nin": list(exclude_ids)}}, {"_id": 0}).to_list(200)
    if not all_prompts:
        all_prompts = await db.prompts.find({}, {"_id": 0}).to_list(200)
    pick = random.sample(all_prompts, min(count, len(all_prompts)))
    return pick


# =========================
# PROFILE ROUTES
# =========================

@api_router.get("/profile/me")
async def get_my_profile(current: User = Depends(get_current_user)):
    profile = await db.profiles.find_one({"user_id": current.user_id}, {"_id": 0})
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found")
    return profile


@api_router.put("/profile/me")
async def update_my_profile(payload: ProfileUpdateRequest, current: User = Depends(get_current_user)):
    update_data = {k: v for k, v in payload.model_dump().items() if v is not None}

    # Enforce allowed states
    if "state" in update_data and update_data["state"] not in ALLOWED_STATE_CODES:
        raise HTTPException(
            status_code=400,
            detail=f"Reel Connection is currently available in: {', '.join(ALLOWED_STATE_CODES)}."
        )

    # Build "location" string from city + state if either provided
    if "city" in update_data or "state" in update_data:
        existing = await db.profiles.find_one({"user_id": current.user_id}, {"_id": 0})
        c = update_data.get("city") or (existing.get("city") if existing else None)
        s = update_data.get("state") or (existing.get("state") if existing else None)
        if c and s:
            update_data["location"] = f"{c}, {s}"

    # Auto-compute age preferences = entered_age ± 5 (min floor 18)
    if "age" in update_data and update_data["age"]:
        entered_age = update_data["age"]
        prefs = update_data.get("preferences") or {}
        prefs["min_age"] = max(18, entered_age - 5)
        prefs["max_age"] = entered_age + 5
        update_data["preferences"] = prefs

    # Enforce photo minimums: at least 1 face + 1 body (user-tagged), max 10
    if "photos" in update_data:
        photos = update_data["photos"] or []
        if len(photos) > 10:
            raise HTTPException(status_code=400, detail="You can have up to 10 photos.")
        # Only enforce type minimums once onboarding-complete fields are all set (let partial saves work)

    # Enforce gender_custom length
    if update_data.get("gender_custom") and len(update_data["gender_custom"]) > 20:
        raise HTTPException(status_code=400, detail="Self-description must be 20 characters or fewer.")

    # Validate connection intent system
    if "connection_intent" in update_data and update_data["connection_intent"] not in CONNECTION_INTENTS:
        raise HTTPException(status_code=400, detail=f"connection_intent must be one of: {', '.join(CONNECTION_INTENTS)}")
    if "dating_seriousness" in update_data:
        invalid = [s for s in update_data["dating_seriousness"] if s not in DATING_SERIOUSNESS_VALUES]
        if invalid:
            raise HTTPException(status_code=400, detail=f"Invalid dating_seriousness values: {', '.join(invalid)}")

    update_data["updated_at"] = datetime.now(timezone.utc)

    # Mark onboarding complete if key fields are filled
    profile = await db.profiles.find_one({"user_id": current.user_id}, {"_id": 0})
    merged = {**profile, **update_data} if profile else update_data

    # Seriousness only applies to dating/open intents
    if merged.get("connection_intent") not in ("dating", "open"):
        update_data["dating_seriousness"] = []

    has_face = any((p.get("photo_type") == "face") for p in (merged.get("photos", []) or []))
    has_body = any((p.get("photo_type") == "body") for p in (merged.get("photos", []) or []))

    required_ok = (
        merged.get("name") and merged.get("age") and merged.get("city") and merged.get("state")
        and len(merged.get("photos", []) or []) >= 2
        and has_face and has_body
        and len(merged.get("roles", []) or []) >= 1
    )
    if required_ok:
        update_data["onboarding_complete"] = True
        await db.users.update_one(
            {"user_id": current.user_id},
            {"$set": {"onboarding_complete": True}}
        )

    await db.profiles.update_one(
        {"user_id": current.user_id},
        {"$set": update_data},
        upsert=True
    )
    updated = await db.profiles.find_one({"user_id": current.user_id}, {"_id": 0})
    return updated


@api_router.patch("/profile/intent")
async def update_connection_intent(payload: IntentUpdateRequest, current: User = Depends(get_current_user)):
    """Change connection_intent after onboarding.

    First-time selection needs no confirmation; changing an already-set intent
    requires confirmed=true (client shows a confirmation dialog).
    """
    if payload.connection_intent not in CONNECTION_INTENTS:
        raise HTTPException(status_code=400, detail=f"connection_intent must be one of: {', '.join(CONNECTION_INTENTS)}")
    if payload.dating_seriousness:
        invalid = [s for s in payload.dating_seriousness if s not in DATING_SERIOUSNESS_VALUES]
        if invalid:
            raise HTTPException(status_code=400, detail=f"Invalid dating_seriousness values: {', '.join(invalid)}")

    profile = await db.profiles.find_one({"user_id": current.user_id}, {"_id": 0})
    existing_intent = (profile or {}).get("connection_intent")

    if existing_intent and existing_intent != payload.connection_intent and not payload.confirmed:
        raise HTTPException(
            status_code=409,
            detail="Changing your connection intent requires confirmation. Set confirmed=true."
        )

    # 7-day cooldown after any real change (not first-time selection)
    if existing_intent and existing_intent != payload.connection_intent:
        locked_until = (profile or {}).get("intent_locked_until")
        if isinstance(locked_until, str):
            try:
                locked_until = datetime.fromisoformat(locked_until.replace("Z", "+00:00"))
            except ValueError:
                locked_until = None
        if locked_until:
            if locked_until.tzinfo is None:
                locked_until = locked_until.replace(tzinfo=timezone.utc)
            now = datetime.now(timezone.utc)
            if locked_until > now:
                remaining_days = max(1, (locked_until - now).days)
                raise HTTPException(
                    status_code=429,
                    detail={
                        "message": (
                            f"Your intent is locked in for {remaining_days} more day"
                            + ("s" if remaining_days != 1 else "")
                            + "."
                        ),
                        "locked_until": locked_until.isoformat(),
                    },
                )

    update: Dict[str, Any] = {
        "connection_intent": payload.connection_intent,
        "updated_at": datetime.now(timezone.utc),
    }
    # Set lock on real intent changes (not first-time selection from empty)
    if existing_intent and existing_intent != payload.connection_intent:
        update["intent_locked_until"] = datetime.now(timezone.utc) + timedelta(days=INTENT_LOCK_DAYS)
    if payload.connection_intent in ("dating", "open"):
        if payload.dating_seriousness is not None:
            update["dating_seriousness"] = payload.dating_seriousness
    else:
        update["dating_seriousness"] = []

    await db.profiles.update_one({"user_id": current.user_id}, {"$set": update}, upsert=True)
    updated = await db.profiles.find_one({"user_id": current.user_id}, {"_id": 0})
    return updated


@api_router.get("/profile/{user_id}")
async def get_profile_by_id(user_id: str, current: User = Depends(get_current_user)):
    profile = await db.profiles.find_one({"user_id": user_id}, {"_id": 0})
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found")
    return profile


# =========================
# DISCOVERY
# =========================

@api_router.get("/discover")
async def discover(
    current: User = Depends(get_current_user),
    min_age: Optional[int] = Query(None),
    max_age: Optional[int] = Query(None),
    roles: Optional[str] = Query(None),  # csv
    industries: Optional[str] = Query(None),  # csv
    connection_intent: Optional[str] = Query(None),
    dating_seriousness: Optional[str] = Query(None),  # csv, only relevant for dating/open
    include_all_intents: bool = Query(False),  # bypass the default like-tag filter
    limit: int = Query(20, le=50)
):
    # Build exclusion list (capped reads, indexed fields)
    liked_docs = await db.likes.find({"liker_id": current.user_id}, {"_id": 0, "liked_id": 1}).to_list(2000)
    liked_ids = {d["liked_id"] for d in liked_docs}

    block_docs = await db.blocks.find(
        {"$or": [{"blocker_id": current.user_id}, {"blocked_id": current.user_id}]},
        {"_id": 0, "blocker_id": 1, "blocked_id": 1}
    ).to_list(1000)
    blocked_ids = set()
    for d in block_docs:
        if d.get("blocker_id") == current.user_id:
            blocked_ids.add(d.get("blocked_id"))
        else:
            blocked_ids.add(d.get("blocker_id"))

    exclude_ids = liked_ids | blocked_ids | {current.user_id}

    query: Dict[str, Any] = {
        "user_id": {"$nin": list(exclude_ids)},
        "onboarding_complete": True,
        "in_trailer": {"$ne": True},  # Phase C — respect Go-to-Trailer
    }

    if min_age is not None or max_age is not None:
        age_q: Dict[str, int] = {}
        if min_age is not None:
            age_q["$gte"] = min_age
        if max_age is not None:
            age_q["$lte"] = max_age
        query["age"] = age_q

    if roles:
        role_list = [r.strip() for r in roles.split(",") if r.strip()]
        if role_list:
            query["roles"] = {"$in": role_list}

    if industries:
        ind_list = [i.strip() for i in industries.split(",") if i.strip()]
        if ind_list:
            query["industries"] = {"$in": ind_list}

    # Intent filter resolution:
    #   1. Explicit connection_intent query param wins (single-intent view)
    #   2. Else, if include_all_intents=true → no intent filter (session bypass)
    #   3. Else, default to user's own intent PLUS "open" (like-tags)
    #      "open" users see everyone since every intent is compatible with open.
    if connection_intent:
        if connection_intent not in CONNECTION_INTENTS:
            raise HTTPException(status_code=400, detail=f"connection_intent must be one of: {', '.join(CONNECTION_INTENTS)}")
        query["connection_intent"] = connection_intent
    elif not include_all_intents:
        me_profile_for_intent = await db.profiles.find_one(
            {"user_id": current.user_id}, {"_id": 0, "connection_intent": 1}
        )
        my_intent = (me_profile_for_intent or {}).get("connection_intent")
        if my_intent == "open":
            pass  # open users see everyone (all intents compatible)
        elif my_intent in ("dating", "friends", "collaborate"):
            query["connection_intent"] = {"$in": [my_intent, "open"]}

    if dating_seriousness:
        s_list = [s.strip() for s in dating_seriousness.split(",") if s.strip()]
        if s_list:
            query["dating_seriousness"] = {"$in": s_list}

    # Apply the user's stored dating preference (gender filter)
    me_profile = await db.profiles.find_one({"user_id": current.user_id}, {"_id": 0, "dating_preference": 1})
    pref = (me_profile or {}).get("dating_preference")
    if pref == "Male":
        query["gender"] = "Male"
    elif pref == "Female":
        query["gender"] = "Female"
    elif pref == "Other":
        query["gender"] = {"$in": ["Non-binary", "Prefer to self-describe"]}
    # "Everyone" or unset → no gender filter

    profiles = await db.profiles.find(query, {"_id": 0}).limit(limit).to_list(limit)
    return profiles


# =========================
# LIKES & MATCHES
# =========================

@api_router.post("/likes", response_model=LikeResponse)
async def create_like(payload: LikeRequest, current: User = Depends(get_current_user)):
    if payload.liked_user_id == current.user_id:
        raise HTTPException(status_code=400, detail="Cannot like yourself")

    # Enforce Call Back list cap of 10
    CALLBACK_MAX = 10
    active_callbacks = await db.likes.count_documents({
        "liker_id": current.user_id,
        "is_pass": {"$ne": True},
        "promoted_to_callsheet": {"$ne": True}
    })
    already = await db.likes.find_one({
        "liker_id": current.user_id, "liked_id": payload.liked_user_id
    }, {"_id": 0})
    if not already and active_callbacks >= CALLBACK_MAX:
        raise HTTPException(
            status_code=400,
            detail=f"Your Call Back list is full ({CALLBACK_MAX}). Move someone to your Call Sheet or Cut them to make room."
        )

    now = datetime.now(timezone.utc)

    # Upsert like
    await db.likes.update_one(
        {"liker_id": current.user_id, "liked_id": payload.liked_user_id},
        {"$set": {"liker_id": current.user_id, "liked_id": payload.liked_user_id, "created_at": now}},
        upsert=True
    )

    # Check mutual
    reverse = await db.likes.find_one({
        "liker_id": payload.liked_user_id,
        "liked_id": current.user_id
    }, {"_id": 0})

    if reverse:
        # Check match exists
        existing_match = await db.matches.find_one({
            "$or": [
                {"user1_id": current.user_id, "user2_id": payload.liked_user_id},
                {"user1_id": payload.liked_user_id, "user2_id": current.user_id},
            ]
        }, {"_id": 0})

        if existing_match:
            return LikeResponse(is_match=True, match_id=existing_match["match_id"])

        match_id = f"match_{uuid.uuid4().hex[:12]}"
        await db.matches.insert_one({
            "match_id": match_id,
            "user1_id": current.user_id,
            "user2_id": payload.liked_user_id,
            "matched_at": now
        })
        return LikeResponse(is_match=True, match_id=match_id)

    return LikeResponse(is_match=False)


@api_router.post("/passes")
async def create_pass(payload: LikeRequest, current: User = Depends(get_current_user)):
    # Track passes to exclude from future discovery
    await db.likes.update_one(
        {"liker_id": current.user_id, "liked_id": payload.liked_user_id},
        {"$set": {
            "liker_id": current.user_id,
            "liked_id": payload.liked_user_id,
            "is_pass": True,
            "created_at": datetime.now(timezone.utc)
        }},
        upsert=True
    )
    return {"ok": True}


@api_router.get("/matches")
async def get_matches(current: User = Depends(get_current_user)):
    matches = await db.matches.find({
        "$or": [
            {"user1_id": current.user_id},
            {"user2_id": current.user_id},
        ]
    }, {"_id": 0}).sort("matched_at", -1).to_list(500)

    if not matches:
        return []

    # Batch fetch profiles for all "other users" in one query
    other_ids = [m["user2_id"] if m["user1_id"] == current.user_id else m["user1_id"] for m in matches]
    profile_docs = await db.profiles.find(
        {"user_id": {"$in": other_ids}},
        {"_id": 0, "user_id": 1, "name": 1, "age": 1, "photos": 1, "roles": 1, "connection_intent": 1}
    ).to_list(len(other_ids))
    profile_by_id = {p["user_id"]: p for p in profile_docs}

    # Batch fetch last messages using aggregation
    match_ids = [m["match_id"] for m in matches]
    last_msg_pipeline = [
        {"$match": {"match_id": {"$in": match_ids}}},
        {"$sort": {"created_at": -1}},
        {"$group": {"_id": "$match_id", "last_message": {"$first": "$$ROOT"}}},
    ]
    last_by_match = {}
    async for doc in db.messages.aggregate(last_msg_pipeline):
        msg = doc["last_message"]
        msg.pop("_id", None)
        last_by_match[doc["_id"]] = msg

    result = []
    for m in matches:
        other_id = m["user2_id"] if m["user1_id"] == current.user_id else m["user1_id"]
        other = profile_by_id.get(other_id)
        if not other:
            continue
        result.append({
            "match_id": m["match_id"],
            "matched_at": m["matched_at"],
            "other_user": {
                "user_id": other["user_id"],
                "name": other.get("name"),
                "age": other.get("age"),
                "photos": other.get("photos", []),
                "roles": other.get("roles", []),
                "connection_intent": other.get("connection_intent"),
            },
            "last_message": last_by_match.get(m["match_id"])
        })
    return result


# =========================
# MESSAGES
# =========================

@api_router.get("/messages/{match_id}")
async def get_messages(match_id: str, current: User = Depends(get_current_user)):
    # Verify user is part of this match
    match = await db.matches.find_one({"match_id": match_id}, {"_id": 0})
    if not match or current.user_id not in [match["user1_id"], match["user2_id"]]:
        raise HTTPException(status_code=403, detail="Not a party to this match")

    messages = await db.messages.find({"match_id": match_id}, {"_id": 0}).sort("created_at", 1).to_list(1000)
    return messages


@api_router.post("/messages", response_model=Message)
async def send_message(payload: MessageRequest, current: User = Depends(get_current_user)):
    match = await db.matches.find_one({"match_id": payload.match_id}, {"_id": 0})
    if not match or current.user_id not in [match["user1_id"], match["user2_id"]]:
        raise HTTPException(status_code=403, detail="Not a party to this match")

    msg_id = f"msg_{uuid.uuid4().hex[:12]}"
    now = datetime.now(timezone.utc)
    msg_doc = {
        "id": msg_id,
        "match_id": payload.match_id,
        "sender_id": current.user_id,
        "message_text": payload.message_text,
        "created_at": now
    }
    await db.messages.insert_one(msg_doc)
    return Message(**msg_doc)


# =========================
# SAFETY
# =========================

@api_router.post("/reports")
async def report_user(payload: ReportRequest, current: User = Depends(get_current_user)):
    await db.reports.insert_one({
        "id": f"rep_{uuid.uuid4().hex[:12]}",
        "reporter_id": current.user_id,
        "reported_id": payload.reported_user_id,
        "reason": payload.reason,
        "details": payload.details,
        "created_at": datetime.now(timezone.utc)
    })
    return {"ok": True}


@api_router.post("/blocks")
async def block_user(payload: BlockRequest, current: User = Depends(get_current_user)):
    await db.blocks.update_one(
        {"blocker_id": current.user_id, "blocked_id": payload.blocked_user_id},
        {"$set": {
            "blocker_id": current.user_id,
            "blocked_id": payload.blocked_user_id,
            "created_at": datetime.now(timezone.utc)
        }},
        upsert=True
    )
    return {"ok": True}


@api_router.delete("/callbacks/{user_id}")
async def remove_callback(user_id: str, current: User = Depends(get_current_user)):
    """Remove a person from the current user's Call Sheet (Call Back list)."""
    await db.likes.delete_one({"liker_id": current.user_id, "liked_id": user_id})
    return {"ok": True}


# =========================
# CALL BACK LIST & CALL SHEET (Audition)
# =========================

CALLSHEET_BASE_SLOTS = 3
CALLSHEET_MAX_PURCHASABLE = 3


@api_router.get("/callbacks")
async def get_callbacks(current: User = Depends(get_current_user)):
    """People the current user has swiped 'Call Back' on and hasn't yet promoted to Call Sheet."""
    callbacks = await db.likes.find({
        "liker_id": current.user_id,
        "is_pass": {"$ne": True},
        "promoted_to_callsheet": {"$ne": True}
    }, {"_id": 0}).sort("created_at", -1).to_list(100)

    if not callbacks:
        return []

    liked_ids = [cb["liked_id"] for cb in callbacks]

    profile_docs = await db.profiles.find(
        {"user_id": {"$in": liked_ids}},
        {"_id": 0, "user_id": 1, "name": 1, "genre": 1, "age": 1, "location": 1, "roles": 1, "photos": 1}
    ).to_list(len(liked_ids))
    profile_by_id = {p["user_id"]: p for p in profile_docs}

    mutual_docs = await db.likes.find(
        {"liker_id": {"$in": liked_ids}, "liked_id": current.user_id, "is_pass": {"$ne": True}},
        {"_id": 0, "liker_id": 1}
    ).to_list(len(liked_ids))
    mutual_set = {d["liker_id"] for d in mutual_docs}

    result = []
    for cb in callbacks:
        prof = profile_by_id.get(cb["liked_id"])
        if not prof:
            continue
        result.append({
            "user_id": prof["user_id"],
            "name": prof.get("name"),
            "genre": prof.get("genre"),
            "age": prof.get("age"),
            "location": prof.get("location"),
            "roles": prof.get("roles", []),
            "photos": prof.get("photos", []),
            "added_at": cb.get("created_at"),
            "mutual": cb["liked_id"] in mutual_set,
        })
    return result


@api_router.get("/callsheet")
async def get_callsheet(current: User = Depends(get_current_user)):
    """The user's Audition — their top picks (3 slots base + purchasable)."""
    doc = await db.call_sheets.find_one({"user_id": current.user_id}, {"_id": 0})
    base = CALLSHEET_BASE_SLOTS
    extra = doc.get("extra_slots", 0) if doc else 0
    slot_total = base + extra

    picks = doc.get("picks", []) if doc else []
    enriched = []
    if picks:
        pick_ids = [p["user_id"] for p in picks]
        profile_docs = await db.profiles.find(
            {"user_id": {"$in": pick_ids}},
            {"_id": 0, "user_id": 1, "name": 1, "genre": 1, "age": 1, "location": 1, "roles": 1, "photos": 1}
        ).to_list(len(pick_ids))
        profile_by_id = {p["user_id"]: p for p in profile_docs}

        mutual_docs = await db.call_sheets.find(
            {"user_id": {"$in": pick_ids}, "picks.user_id": current.user_id},
            {"_id": 0, "user_id": 1}
        ).to_list(len(pick_ids))
        mutual_set = {d["user_id"] for d in mutual_docs}

        for p in picks:
            prof = profile_by_id.get(p["user_id"])
            if not prof:
                continue
            enriched.append({
                "user_id": prof["user_id"],
                "name": prof.get("name"),
                "genre": prof.get("genre"),
                "age": prof.get("age"),
                "location": prof.get("location"),
                "roles": prof.get("roles", []),
                "photos": prof.get("photos", []),
                "added_at": p.get("added_at"),
                "mutual_audition": p["user_id"] in mutual_set,
            })

    return {
        "picks": enriched,
        "slots_used": len(enriched),
        "slots_total": slot_total,
        "base_slots": base,
        "extra_slots": extra,
        "can_buy_more": extra < CALLSHEET_MAX_PURCHASABLE,
    }


@api_router.post("/callsheet")
async def add_to_callsheet(payload: CallSheetRequest, current: User = Depends(get_current_user)):
    """Promote someone from Call Back list to Audition (Call Sheet). Frees a Call Back slot."""
    if payload.user_id == current.user_id:
        raise HTTPException(status_code=400, detail="Cannot add yourself")

    doc = await db.call_sheets.find_one({"user_id": current.user_id}, {"_id": 0})
    slot_total = CALLSHEET_BASE_SLOTS + (doc.get("extra_slots", 0) if doc else 0)
    picks = doc.get("picks", []) if doc else []

    if any(p["user_id"] == payload.user_id for p in picks):
        raise HTTPException(status_code=400, detail="Already on your Call Sheet")

    if len(picks) >= slot_total:
        raise HTTPException(
            status_code=400,
            detail=f"Call Sheet is full ({slot_total}). Remove someone or purchase more slots."
        )

    # Must have them on Call Back list first
    cb = await db.likes.find_one({
        "liker_id": current.user_id,
        "liked_id": payload.user_id,
        "is_pass": {"$ne": True}
    }, {"_id": 0})
    if not cb:
        # Auto-create a Call Back entry so direct promotion works too
        await db.likes.update_one(
            {"liker_id": current.user_id, "liked_id": payload.user_id},
            {"$set": {
                "liker_id": current.user_id,
                "liked_id": payload.user_id,
                "created_at": datetime.now(timezone.utc),
                "promoted_to_callsheet": True
            }},
            upsert=True
        )
    else:
        # Mark as promoted so it frees a Call Back slot
        await db.likes.update_one(
            {"liker_id": current.user_id, "liked_id": payload.user_id},
            {"$set": {"promoted_to_callsheet": True}}
        )

    picks.append({"user_id": payload.user_id, "added_at": datetime.now(timezone.utc)})
    await db.call_sheets.update_one(
        {"user_id": current.user_id},
        {"$set": {"user_id": current.user_id, "picks": picks}},
        upsert=True
    )
    return {"ok": True, "slots_used": len(picks), "slots_total": slot_total}


@api_router.delete("/callsheet/{user_id}")
async def remove_from_callsheet(user_id: str, current: User = Depends(get_current_user)):
    doc = await db.call_sheets.find_one({"user_id": current.user_id}, {"_id": 0})
    if not doc:
        return {"ok": True}
    picks = [p for p in doc.get("picks", []) if p["user_id"] != user_id]
    await db.call_sheets.update_one(
        {"user_id": current.user_id},
        {"$set": {"picks": picks}}
    )
    return {"ok": True}


@api_router.post("/callsheet/buy-slot")
async def buy_callsheet_slot(current: User = Depends(get_current_user)):
    doc = await db.call_sheets.find_one({"user_id": current.user_id}, {"_id": 0})
    extra = doc.get("extra_slots", 0) if doc else 0
    if extra >= CALLSHEET_MAX_PURCHASABLE:
        raise HTTPException(status_code=400, detail=f"Maximum {CALLSHEET_MAX_PURCHASABLE} extra slots reached.")
    await db.call_sheets.update_one(
        {"user_id": current.user_id},
        {"$set": {"user_id": current.user_id}, "$inc": {"extra_slots": 1}},
        upsert=True
    )
    return {"ok": True, "extra_slots": extra + 1, "note": "MOCKED: slot added without real payment (tier/payment system not yet built)."}


# =========================
# REHEARSAL (chat session counter)
# =========================

@api_router.get("/rehearsal/{match_id}")
async def rehearsal_status(match_id: str, current: User = Depends(get_current_user)):
    """Get chat session progress. 1 session = 1 calendar day with at least one message. 6 sessions → video unlocked."""
    match = await db.matches.find_one({"match_id": match_id}, {"_id": 0})
    if not match or current.user_id not in [match["user1_id"], match["user2_id"]]:
        raise HTTPException(status_code=403, detail="Not a party to this match")

    msgs = await db.messages.find({"match_id": match_id}, {"_id": 0, "created_at": 1}).to_list(10000)
    distinct_days = set()
    for m in msgs:
        ts = m["created_at"]
        if isinstance(ts, str):
            ts = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        distinct_days.add(ts.strftime("%Y-%m-%d"))
    session_count = len(distinct_days)
    return {
        "match_id": match_id,
        "sessions_completed": session_count,
        "sessions_required": 6,
        "video_unlocked": session_count >= 6,
        "rule": "1 chat session = 1 calendar day with activity."
    }


# =========================
# CALL TO SET (in-person date planning)
# =========================

# Simple state-capital midpoint table (approximate). Coordinates (lat, lon)
STATE_CAPITAL_COORDS = {
    "PA": (40.264, -76.884), "TX": (30.274, -97.740), "GA": (33.749, -84.388),
    "CA": (38.576, -121.493), "NY": (42.659, -73.781), "IL": (39.798, -89.654),
}


def approximate_midpoint(state_a: str, state_b: str) -> Optional[str]:
    a = STATE_CAPITAL_COORDS.get(state_a)
    b = STATE_CAPITAL_COORDS.get(state_b)
    if not a or not b:
        return None
    lat = (a[0] + b[0]) / 2
    lon = (a[1] + b[1]) / 2
    return f"{lat:.3f},{lon:.3f}"


@api_router.get("/call-to-set/{match_id}/suggest-venue")
async def suggest_venue(match_id: str, current: User = Depends(get_current_user)):
    """Suggest a neutral midpoint between two users without revealing their addresses."""
    match = await db.matches.find_one({"match_id": match_id}, {"_id": 0})
    if not match or current.user_id not in [match["user1_id"], match["user2_id"]]:
        raise HTTPException(status_code=403, detail="Not a party to this match")

    p1 = await db.profiles.find_one({"user_id": match["user1_id"]}, {"_id": 0, "state": 1, "city": 1})
    p2 = await db.profiles.find_one({"user_id": match["user2_id"]}, {"_id": 0, "state": 1, "city": 1})
    if not p1 or not p2:
        raise HTTPException(status_code=404, detail="Profiles not found")

    mid = approximate_midpoint(p1.get("state"), p2.get("state"))
    same_city = p1.get("city") == p2.get("city") and p1.get("state") == p2.get("state")

    # We never reveal exact addresses — only high-level guidance
    if same_city:
        msg = f"You're both in {p1.get('city')}, {p1.get('state')} — pick a neutral venue you both love."
    else:
        msg = f"Halfway between {p1.get('state')} and {p2.get('state')}. A Reel Connection sponsor venue will appear here once we launch partnerships."
    return {
        "match_id": match_id,
        "same_city": same_city,
        "midpoint_hint": mid,
        "message": msg,
        "sponsor_venue": None,  # MOCKED: will be populated once sponsorship system is live
        "privacy_note": "We never reveal either person's exact address."
    }


@api_router.post("/call-to-set")
async def plan_call_to_set(payload: CallToSetRequest, current: User = Depends(get_current_user)):
    match = await db.matches.find_one({"match_id": payload.match_id}, {"_id": 0})
    if not match or current.user_id not in [match["user1_id"], match["user2_id"]]:
        raise HTTPException(status_code=403, detail="Not a party to this match")
    plan_id = f"cts_{uuid.uuid4().hex[:12]}"
    await db.call_to_sets.insert_one({
        "id": plan_id,
        "match_id": payload.match_id,
        "planned_by": current.user_id,
        "scheduled_for": payload.scheduled_for,
        "venue_name": payload.venue_name,
        "venue_address": payload.venue_address,
        "notes": payload.notes,
        "created_at": datetime.now(timezone.utc)
    })
    return {"id": plan_id, "ok": True}


@api_router.get("/call-to-set/{match_id}")
async def list_call_to_sets(match_id: str, current: User = Depends(get_current_user)):
    match = await db.matches.find_one({"match_id": match_id}, {"_id": 0})
    if not match or current.user_id not in [match["user1_id"], match["user2_id"]]:
        raise HTTPException(status_code=403, detail="Not a party to this match")
    plans = await db.call_to_sets.find({"match_id": match_id}, {"_id": 0}).sort("scheduled_for", -1).to_list(100)
    return plans


@api_router.post("/photos/verify")
async def verify_photo(payload: Dict[str, Any], current: User = Depends(get_current_user)):
    """AI photo verification via Gemini Vision (gemini-3.5-flash).

    Rules: 'face' photos must clearly show a human face; 'body' photos must show
    at least a 3/4 human body; all photos must contain a real person.
    Returns {verified, photo_type_detected, confidence, reason, description}.
    """
    declared_type = payload.get("photo_type", "other")
    image_data = (payload.get("image_base64") or "").strip()
    if image_data.startswith("data:"):
        image_data = image_data.split(",", 1)[1] if "," in image_data else ""
    if not image_data:
        raise HTTPException(status_code=400, detail="image_base64 is required")

    gemini_key = os.environ.get("EMERGENT_LLM_KEY", "")
    if not gemini_key:
        raise HTTPException(status_code=500, detail="Photo verification is not configured")

    chat = LlmChat(
        api_key=gemini_key,
        session_id=f"photo-verify-{uuid.uuid4()}",
        system_message=(
            "You are a strict photo moderator for a dating app for film/TV professionals. "
            "Analyze the photo and respond with ONLY a JSON object (no markdown fences) in this exact shape: "
            '{"human_present": true, "clear_face": true, "three_quarter_body": false, '
            '"confidence": 0.9, "description": "one short sentence"} '
            "Definitions: human_present = a real human being is in the photo (not a cartoon, object, or animal). "
            "clear_face = a real human face is clearly visible and identifiable (not obscured, cropped out, or a drawing). "
            "three_quarter_body = at least three-quarters of a human body (head to roughly the knees or more) is visible in frame."
        ),
    ).with_model("gemini", "gemini-3.5-flash")

    try:
        raw = await chat.send_message(UserMessage(
            text=f"The user tagged this as their '{declared_type}' photo. Analyze it and return the JSON.",
            file_contents=[ImageContent(image_base64=image_data)],
        ))
    except Exception as e:
        logger.error(f"Gemini photo verification failed: {e}")
        raise HTTPException(status_code=502, detail="Photo verification is temporarily unavailable. Please try again.")

    match = re.search(r"\{.*\}", str(raw), re.DOTALL)
    if not match:
        logger.error(f"Unparseable Gemini verification response: {str(raw)[:300]}")
        raise HTTPException(status_code=502, detail="Photo verification returned an unexpected response. Please try again.")
    try:
        analysis = json.loads(match.group(0))
    except json.JSONDecodeError:
        logger.error(f"Invalid JSON from Gemini verification: {match.group(0)[:300]}")
        raise HTTPException(status_code=502, detail="Photo verification returned an unexpected response. Please try again.")

    human = bool(analysis.get("human_present"))
    clear_face = bool(analysis.get("clear_face"))
    body_ok = bool(analysis.get("three_quarter_body"))
    try:
        confidence = max(0.0, min(1.0, float(analysis.get("confidence") or 0)))
    except (TypeError, ValueError):
        confidence = 0.0
    detected = "body" if body_ok else ("face" if clear_face else "other")

    if declared_type == "face":
        verified = human and clear_face
        reason = None if verified else (
            "We couldn't detect a person in this photo." if not human
            else "Your face isn't clearly visible. Use a well-lit selfie where your face is easy to see."
        )
    elif declared_type == "body":
        verified = human and body_ok
        reason = None if verified else (
            "We couldn't detect a person in this photo." if not human
            else "This doesn't look like a 3/4 or full body shot. Use a photo showing at least head to knees."
        )
    else:
        verified = human
        reason = None if verified else "We couldn't detect a person in this photo."

    return {
        "verified": verified,
        "photo_type_detected": detected,
        "confidence": confidence,
        "reason": reason,
        "description": analysis.get("description", ""),
        "mocked": False,
    }


# =========================
# HEALTH & META
# =========================

@api_router.get("/")
async def root():
    return {"service": "Reel Connection API", "status": "ok"}


@api_router.get("/cities")
async def get_cities():
    # Legacy — returns allowed states as location options
    return [{"id": s["code"], "name": s["name"], "code": s["code"]} for s in ALLOWED_STATES]


@api_router.get("/states")
async def get_states():
    return ALLOWED_STATES


@api_router.get("/genres")
async def get_genres():
    return [{"id": g.lower().replace(" ", "-"), "name": g} for g in GENRES]


@api_router.get("/icebreakers")
async def get_icebreakers():
    return ICEBREAKER_POOL


@api_router.get("/icebreakers/random")
async def get_random_icebreakers(count: int = Query(3, le=6)):
    import random
    return random.sample(ICEBREAKER_POOL, min(count, len(ICEBREAKER_POOL)))


# =========================
# MEMBERSHIP / PRICING (Phase 1 — public + auth summaries)
# Payments are wired in Phase 2. These endpoints power the pricing page and
# the "My membership" summary in the profile tab.
# =========================

@api_router.get("/plans")
async def list_membership_plans():
    """Public: all active membership plans + tier feature matrix + grandfather
    counts. Frontend uses this to render the pricing page and the tier cards.
    """
    plans = await db.membership_plans.find(
        {"is_active": True}, {"_id": 0}
    ).to_list(50)

    trackers = await db.grandfather_pricing_tracker.find(
        {"is_active": True}, {"_id": 0}
    ).to_list(20)

    # Compute remaining seats per tracker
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


@api_router.get("/grandfather/status")
async def get_grandfather_status():
    """Public: how many Plus grandfather seats remain in each group.
    Used by the marketing copy on the pricing page.
    """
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


@api_router.get("/subscription/me")
async def get_my_subscription(current: User = Depends(get_current_user)):
    """Auth: current user's membership summary. Includes any active
    subscription record (locked-in price is stored here so grandfathered
    pricing survives frontend refreshes)."""
    user_doc = await db.users.find_one(
        {"user_id": current.user_id},
        {"_id": 0, "role": 1, "membership_tier": 1, "subscription_status": 1, "stripe_customer_id": 1}
    ) or {}
    sub_doc = await db.subscriptions.find_one(
        {"user_id": current.user_id, "status": {"$in": ["active", "trialing", "past_due"]}},
        {"_id": 0},
        sort=[("started_at", -1)]
    )
    effective_tier = user_doc.get("membership_tier", "FREE")
    status_val = user_doc.get("subscription_status", "inactive")
    role_val = user_doc.get("role", "USER")

    # Access resolution: if subscription is not active/trialing/past_due, the
    # user is FREE for gating purposes UNLESS they are OWNER/MODERATOR.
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


# Include the router in the main app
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
logger = logging.getLogger(__name__)


@app.on_event("startup")
async def on_startup():
    await seed_database()
    # Performance indexes for hot-path queries (idempotent)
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

    logger.info("Reel Connection API started and seeded.")


@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()
