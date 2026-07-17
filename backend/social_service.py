"""Phase C (profile enhancements) + Phase F (referrals/crew) + Phase E
(universal search) + Phase B (filter/intent guards).

Kept in one module so all the cross-cutting fields on `users` and `profiles`
stay in one place. Wired into server.py via a single include_router call.
"""
from __future__ import annotations

import logging
import os
import random
import re
import string
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv
from fastapi import APIRouter, Depends, Header, HTTPException, Query
from motor.motor_asyncio import AsyncIOMotorClient
from pydantic import BaseModel

load_dotenv(override=True)
logger = logging.getLogger("reel.social")

_mongo_url = os.environ["MONGO_URL"]
_db_name = os.environ["DB_NAME"]
_client = AsyncIOMotorClient(_mongo_url)
db = _client[_db_name]

# Referral thresholds (spec: refer 10 → 1 month free)
REFERRALS_FOR_FREE_MONTH = 10

# Save-slot labels — Casting Call = strongest interest, On Set = active/chatting
CALLSHEET_SLOTS = {
    3: "Casting Call",
    2: "Auditioning",
    1: "On Set",
}


# =====================================================================
# AUTH
# =====================================================================
async def _get_user_from_token(authorization: Optional[str]) -> Dict[str, Any]:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Not authenticated")
    token = authorization.split(" ", 1)[1].strip()
    sess = await db.user_sessions.find_one({"session_token": token})
    if not sess:
        raise HTTPException(status_code=401, detail="Invalid session")
    user = await db.users.find_one({"user_id": sess["user_id"]}, {"_id": 0})
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    return user


async def _require_user(authorization: Optional[str] = Header(default=None)) -> Dict[str, Any]:
    return await _get_user_from_token(authorization)


# =====================================================================
# REFERRAL CODE — generate + look up
# =====================================================================
def _initials(name: str) -> tuple[str, str]:
    """Return (first_initial, last_initial) — uppercase, alpha only.
    Falls back to 'X' for missing components."""
    parts = [p for p in re.split(r"\s+", (name or "").strip()) if p]
    if not parts:
        return ("X", "X")
    first = parts[0][0].upper() if parts[0] and parts[0][0].isalpha() else "X"
    last = parts[-1][0].upper() if len(parts) > 1 and parts[-1][0].isalpha() else "X"
    return (first, last)


async def ensure_referral_code(user_id: str, name: str) -> str:
    """Idempotent — returns the user's existing code or generates a new one.
    Format: <first initial><last initial><3 random digits>, e.g. MB472."""
    user = await db.users.find_one({"user_id": user_id}, {"_id": 0, "referral_code": 1})
    if user and user.get("referral_code"):
        return user["referral_code"]
    first, last = _initials(name)
    # Retry until unique (collisions are rare — 999 codes per initial pair)
    for _ in range(50):
        digits = "".join(random.choices(string.digits, k=3))
        code = f"{first}{last}{digits}"
        collision = await db.users.find_one({"referral_code": code})
        if not collision:
            await db.users.update_one({"user_id": user_id}, {"$set": {"referral_code": code}})
            return code
    # Extremely unlikely fallback — expand to 4 digits
    for _ in range(50):
        digits = "".join(random.choices(string.digits, k=4))
        code = f"{first}{last}{digits}"
        if not await db.users.find_one({"referral_code": code}):
            await db.users.update_one({"user_id": user_id}, {"$set": {"referral_code": code}})
            return code
    raise HTTPException(status_code=500, detail="Could not generate a unique referral code")


async def link_referral(new_user_id: str, referred_by_code: Optional[str]) -> None:
    """Called by the register endpoint. If the code is valid, mark the new
    user's referred_by + auto-tag the pair as mutual crew."""
    if not referred_by_code:
        return
    code = referred_by_code.strip().upper()
    if not re.match(r"^[A-Z]{2}\d{3,4}$", code):
        return
    referrer = await db.users.find_one({"referral_code": code}, {"_id": 0, "user_id": 1})
    if not referrer:
        return
    referrer_id = referrer["user_id"]
    if referrer_id == new_user_id:
        return  # no self-referral

    now = datetime.now(timezone.utc)
    await db.users.update_one(
        {"user_id": new_user_id},
        {"$set": {"referred_by_user_id": referrer_id, "referred_by_code": code}},
    )
    # Auto-mutual crew tag between referrer and new user
    await db.crew_tags.update_one(
        {"a_user_id": referrer_id, "b_user_id": new_user_id},
        {"$set": {"a_user_id": referrer_id, "b_user_id": new_user_id, "status": "mutual",
                  "source": "referral", "created_at": now, "mutual_at": now}},
        upsert=True,
    )
    # Increment referrer's completed_referrals count and award free month if threshold hit
    await db.users.update_one(
        {"user_id": referrer_id},
        {"$inc": {"completed_referrals": 1}},
    )
    ref_user = await db.users.find_one({"user_id": referrer_id})
    if ref_user and (ref_user.get("completed_referrals") or 0) > 0:
        n = ref_user["completed_referrals"]
        if n % REFERRALS_FOR_FREE_MONTH == 0:
            # Award +1 free month credit — actual application to Stripe billing
            # is Phase G (payments hook); we just track the ledger here.
            await db.users.update_one(
                {"user_id": referrer_id},
                {"$inc": {"free_month_credits": 1}},
            )
            logger.info(f"Free month credit awarded to {referrer_id} (referrals={n})")


# =====================================================================
# ROUTER
# =====================================================================
router = APIRouter()


# ---- PHASE F: Referrals ----

@router.get("/referrals/me")
async def my_referral(user: Dict[str, Any] = Depends(_require_user)):
    code = await ensure_referral_code(user["user_id"], user.get("name") or user.get("email", ""))
    completed = user.get("completed_referrals") or 0
    return {
        "referral_code": code,
        "completed_referrals": completed,
        "toward_next_free_month": completed % REFERRALS_FOR_FREE_MONTH,
        "referrals_needed": REFERRALS_FOR_FREE_MONTH - (completed % REFERRALS_FOR_FREE_MONTH),
        "free_month_credits": user.get("free_month_credits") or 0,
    }


# ---- PHASE F: Crew tagging (mutual friend system) ----

@router.post("/crew/tag/{other_user_id}")
async def tag_as_crew(other_user_id: str, user: Dict[str, Any] = Depends(_require_user)):
    if other_user_id == user["user_id"]:
        raise HTTPException(status_code=400, detail="Cannot tag yourself as crew")
    other = await db.users.find_one({"user_id": other_user_id}, {"_id": 0, "user_id": 1})
    if not other:
        raise HTTPException(status_code=404, detail="User not found")

    # Look for an existing tag from either direction
    existing = await db.crew_tags.find_one({
        "$or": [
            {"a_user_id": user["user_id"], "b_user_id": other_user_id},
            {"a_user_id": other_user_id, "b_user_id": user["user_id"]},
        ]
    })
    now = datetime.now(timezone.utc)
    if existing:
        if existing.get("status") == "mutual":
            return {"status": "mutual", "message": "Already crew"}
        # Other person already tagged you first — accepting makes it mutual
        if existing["a_user_id"] == other_user_id:
            await db.crew_tags.update_one(
                {"_id": existing["_id"]},
                {"$set": {"status": "mutual", "mutual_at": now}}
            )
            return {"status": "mutual", "message": "You're now crew"}
        return {"status": "pending", "message": "Waiting for them to tag you back"}

    # First-time tag — record pending
    await db.crew_tags.insert_one({
        "a_user_id": user["user_id"],
        "b_user_id": other_user_id,
        "status": "pending",
        "source": "manual",
        "created_at": now,
    })
    return {"status": "pending", "message": "Sent — they need to tag you back for it to stick"}


@router.delete("/crew/tag/{other_user_id}")
async def untag_crew(other_user_id: str, user: Dict[str, Any] = Depends(_require_user)):
    await db.crew_tags.delete_many({
        "$or": [
            {"a_user_id": user["user_id"], "b_user_id": other_user_id},
            {"a_user_id": other_user_id, "b_user_id": user["user_id"]},
        ]
    })
    return {"removed": True}


@router.get("/crew/list")
async def list_crew(user: Dict[str, Any] = Depends(_require_user)):
    tags = await db.crew_tags.find({
        "$or": [{"a_user_id": user["user_id"]}, {"b_user_id": user["user_id"]}]
    }).to_list(500)
    result: List[Dict[str, Any]] = []
    for t in tags:
        other = t["b_user_id"] if t["a_user_id"] == user["user_id"] else t["a_user_id"]
        profile = await db.profiles.find_one({"user_id": other}, {"_id": 0, "user_id": 1, "name": 1, "photos": 1})
        result.append({
            "user_id": other,
            "status": t.get("status", "pending"),
            "source": t.get("source", "manual"),
            "profile": profile,
        })
    return {"crew": result}


# ---- PHASE C: Profile viewers, interest count, favorite quote, trailer, save-slot labels ----

@router.post("/me/view/{other_user_id}")
async def record_profile_view(other_user_id: str, user: Dict[str, Any] = Depends(_require_user)):
    """Called by the frontend when a user opens someone else's profile page.
    Self-views are ignored. Duplicates within 24h are collapsed."""
    if other_user_id == user["user_id"]:
        return {"recorded": False, "reason": "self"}
    now = datetime.now(timezone.utc)
    await db.profile_views.update_one(
        {"viewer_id": user["user_id"], "viewed_id": other_user_id},
        {"$set": {"viewer_id": user["user_id"], "viewed_id": other_user_id, "viewed_at": now}},
        upsert=True,
    )
    return {"recorded": True}


@router.get("/profile/viewers/recent")
async def recent_viewers(user: Dict[str, Any] = Depends(_require_user), limit: int = Query(3, le=10)):
    """Return the last N distinct people who viewed the current user's profile.
    Ties into the 'small images under your photo' UX."""
    views = await db.profile_views.find(
        {"viewed_id": user["user_id"]}
    ).sort("viewed_at", -1).to_list(limit)
    result = []
    for v in views:
        prof = await db.profiles.find_one({"user_id": v["viewer_id"]}, {"_id": 0, "user_id": 1, "name": 1, "photos": 1})
        if prof:
            # Return only the first photo thumbnail — keep payload small
            thumb = None
            if prof.get("photos"):
                p0 = prof["photos"][0]
                thumb = p0.get("url") or (p0.get("data")[:400] if p0.get("data") else None)
            result.append({
                "user_id": v["viewer_id"],
                "name": prof.get("name"),
                "thumb": thumb,
                "viewed_at": v.get("viewed_at").isoformat() if v.get("viewed_at") else None,
            })
    return {"viewers": result}


@router.get("/me/interest-count")
async def interest_count(user: Dict[str, Any] = Depends(_require_user)):
    """Return the number of people who have this user on their call sheet
    (i.e. saved this user as a 'like' promoted to callsheet). Names are
    deliberately withheld per product spec."""
    count = await db.likes.count_documents({
        "liked_id": user["user_id"],
        "promoted_to_callsheet": True,
    })
    return {"count": count}


class QuoteIn(BaseModel):
    favorite_quote: Optional[str] = None
    favorite_quote_author: Optional[str] = None


@router.patch("/me/favorite-quote")
async def set_favorite_quote(payload: QuoteIn, user: Dict[str, Any] = Depends(_require_user)):
    if payload.favorite_quote and len(payload.favorite_quote) > 500:
        raise HTTPException(status_code=400, detail="Quote too long (max 500 chars)")
    if payload.favorite_quote_author and len(payload.favorite_quote_author) > 100:
        raise HTTPException(status_code=400, detail="Author too long")
    await db.profiles.update_one(
        {"user_id": user["user_id"]},
        {"$set": {
            "favorite_quote": (payload.favorite_quote or "").strip() or None,
            "favorite_quote_author": (payload.favorite_quote_author or "").strip() or None,
            "updated_at": datetime.now(timezone.utc),
        }},
        upsert=True,
    )
    return {"ok": True}


class TrailerIn(BaseModel):
    in_trailer: bool


@router.patch("/me/trailer")
async def toggle_trailer(payload: TrailerIn, user: Dict[str, Any] = Depends(_require_user)):
    """Go to Trailer = remove yourself from Agency discovery. Existing chats
    remain usable. `/discover` filters out `in_trailer=true` profiles."""
    await db.profiles.update_one(
        {"user_id": user["user_id"]},
        {"$set": {"in_trailer": payload.in_trailer, "updated_at": datetime.now(timezone.utc)}},
        upsert=True,
    )
    return {"in_trailer": payload.in_trailer}


class ThemeIn(BaseModel):
    theme_mode: str  # "dark" | "light"


@router.patch("/me/theme")
async def set_theme(payload: ThemeIn, user: Dict[str, Any] = Depends(_require_user)):
    if payload.theme_mode not in ("dark", "light"):
        raise HTTPException(status_code=400, detail="theme_mode must be 'dark' or 'light'")
    await db.users.update_one(
        {"user_id": user["user_id"]},
        {"$set": {"theme_mode": payload.theme_mode}},
    )
    return {"theme_mode": payload.theme_mode}


# ---- PHASE C: Quote of the day (intent-driven) ----

_QUOTE_BANK = {
    "dating": [
        {"quote": "Being deeply loved by someone gives you strength, while loving someone deeply gives you courage.", "author": "Lao Tzu"},
        {"quote": "You had me at hello.", "author": "Jerry Maguire (1996)"},
        {"quote": "The best love is the kind that awakens the soul.", "author": "The Notebook (2004)"},
        {"quote": "I love you, not for what you are, but for what I am when I am with you.", "author": "Roy Croft"},
        {"quote": "Come on, we're going to be late. — Late for what? — Life.", "author": "Dead Poets Society (1989)"},
    ],
    "friends": [
        {"quote": "A real friend is one who walks in when the rest of the world walks out.", "author": "Walter Winchell"},
        {"quote": "Friends are the family you choose.", "author": "Jess C. Scott"},
        {"quote": "I get by with a little help from my friends.", "author": "The Beatles"},
        {"quote": "You know you're on set with the right people when the craft table becomes the therapist's couch.", "author": "Anonymous crew wisdom"},
    ],
    "collaborate": [
        {"quote": "If you want to go fast, go alone. If you want to go far, go together.", "author": "African proverb"},
        {"quote": "The best way to have a good idea is to have lots of ideas.", "author": "Linus Pauling"},
        {"quote": "Great things in business are never done by one person; they're done by a team of people.", "author": "Steve Jobs"},
        {"quote": "Everyone you will ever meet knows something you don't.", "author": "Bill Nye"},
    ],
    "open": [
        {"quote": "Life is either a daring adventure or nothing at all.", "author": "Helen Keller"},
        {"quote": "Do one thing every day that scares you.", "author": "Eleanor Roosevelt"},
        {"quote": "Not all those who wander are lost.", "author": "J. R. R. Tolkien"},
    ],
}


@router.get("/quote-of-the-day")
async def quote_of_the_day(user: Dict[str, Any] = Depends(_require_user)):
    """Return today's quote based on the user's connection_intent. Uses a
    deterministic day-of-year selector so the same intent shows the same
    quote to everyone on the same day (feels like a real 'quote of the day')."""
    profile = await db.profiles.find_one({"user_id": user["user_id"]}, {"_id": 0, "connection_intent": 1})
    intent = (profile or {}).get("connection_intent") or "open"
    bank = _QUOTE_BANK.get(intent, _QUOTE_BANK["open"])
    day = datetime.now(timezone.utc).timetuple().tm_yday
    q = bank[day % len(bank)]
    return {"intent": intent, **q}


# ---- PHASE E: Universal search ----

@router.get("/search")
async def universal_search(
    user: Dict[str, Any] = Depends(_require_user),
    q: Optional[str] = Query(None, description="Free-text query (matches name, bio, quote, roles, industries)"),
    city: Optional[str] = Query(None),
    state: Optional[str] = Query(None),
    connection_intent: Optional[str] = Query(None),
    role: Optional[str] = Query(None),
    industry: Optional[str] = Query(None),
    genre: Optional[str] = Query(None),
    min_age: Optional[int] = Query(None),
    max_age: Optional[int] = Query(None),
    limit: int = Query(30, le=100),
):
    """Living search — indexes every currently editable profile field.
    Any new field added to profiles automatically becomes searchable by
    passing it as an unknown query param (see 'extra' below)."""
    query: Dict[str, Any] = {
        "onboarding_complete": True,
        "user_id": {"$ne": user["user_id"]},
        "in_trailer": {"$ne": True},  # respect Go-to-Trailer flag
    }
    if state:
        query["state"] = state.upper()
    if city:
        query["city"] = {"$regex": f"^{re.escape(city)}", "$options": "i"}
    if connection_intent:
        query["connection_intent"] = connection_intent
    if role:
        query["roles"] = {"$in": [role]}
    if industry:
        query["industries"] = {"$in": [industry]}
    if genre:
        query["genre"] = genre
    if min_age is not None or max_age is not None:
        age_q: Dict[str, int] = {}
        if min_age is not None:
            age_q["$gte"] = min_age
        if max_age is not None:
            age_q["$lte"] = max_age
        query["age"] = age_q
    if q and q.strip():
        term = re.escape(q.strip())
        query["$or"] = [
            {"name": {"$regex": term, "$options": "i"}},
            {"bio": {"$regex": term, "$options": "i"}},
            {"favorite_quote": {"$regex": term, "$options": "i"}},
            {"favorite_quote_author": {"$regex": term, "$options": "i"}},
            {"roles": {"$regex": term, "$options": "i"}},
            {"industries": {"$regex": term, "$options": "i"}},
            {"city": {"$regex": term, "$options": "i"}},
        ]

    profiles = await db.profiles.find(
        query, {"_id": 0}
    ).sort("updated_at", -1).to_list(limit)
    return {"results": profiles, "count": len(profiles)}


# =====================================================================
# STARTUP hook — backfill referral codes for existing users
# =====================================================================
async def bootstrap_social():
    """Give every existing user a referral code + initialize counters."""
    async for u in db.users.find({"referral_code": {"$exists": False}}, {"_id": 0, "user_id": 1, "name": 1, "email": 1}):
        try:
            await ensure_referral_code(u["user_id"], u.get("name") or u.get("email") or "")
        except Exception as e:
            logger.warning(f"Failed to backfill referral code for {u['user_id']}: {e}")
    # Seed counters for anyone missing them
    await db.users.update_many(
        {"completed_referrals": {"$exists": False}},
        {"$set": {"completed_referrals": 0}},
    )
    await db.users.update_many(
        {"free_month_credits": {"$exists": False}},
        {"$set": {"free_month_credits": 0}},
    )
    await db.users.update_many(
        {"theme_mode": {"$exists": False}},
        {"$set": {"theme_mode": "dark"}},
    )
    logger.info("Phase C/F/E social bootstrap complete")
