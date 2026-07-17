"""Profile routes: /profile/me GET+PUT, /profile/intent, /profile/{user_id}."""

from datetime import datetime, timedelta, timezone
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException

from constants import (
    ALLOWED_STATE_CODES,
    CONNECTION_INTENTS,
    DATING_SERIOUSNESS_VALUES,
    INTENT_LOCK_DAYS,
)
from deps import db, get_current_user
from schemas import IntentUpdateRequest, ProfileUpdateRequest, User

router = APIRouter()


@router.get("/profile/me")
async def get_my_profile(current: User = Depends(get_current_user)):
    profile = await db.profiles.find_one({"user_id": current.user_id}, {"_id": 0})
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found")
    return profile


@router.put("/profile/me")
async def update_my_profile(payload: ProfileUpdateRequest, current: User = Depends(get_current_user)):
    update_data = {k: v for k, v in payload.model_dump().items() if v is not None}

    if "state" in update_data and update_data["state"] not in ALLOWED_STATE_CODES:
        raise HTTPException(
            status_code=400,
            detail=f"Reel Connection is currently available in: {', '.join(ALLOWED_STATE_CODES)}.",
        )

    if "city" in update_data or "state" in update_data:
        existing = await db.profiles.find_one({"user_id": current.user_id}, {"_id": 0})
        c = update_data.get("city") or (existing.get("city") if existing else None)
        s = update_data.get("state") or (existing.get("state") if existing else None)
        if c and s:
            update_data["location"] = f"{c}, {s}"

    if "age" in update_data and update_data["age"]:
        entered_age = update_data["age"]
        prefs = update_data.get("preferences") or {}
        prefs["min_age"] = max(18, entered_age - 5)
        prefs["max_age"] = entered_age + 5
        update_data["preferences"] = prefs

    if "photos" in update_data:
        photos = update_data["photos"] or []
        if len(photos) > 10:
            raise HTTPException(status_code=400, detail="You can have up to 10 photos.")

    if update_data.get("gender_custom") and len(update_data["gender_custom"]) > 20:
        raise HTTPException(status_code=400, detail="Self-description must be 20 characters or fewer.")

    if "connection_intent" in update_data and update_data["connection_intent"] not in CONNECTION_INTENTS:
        raise HTTPException(status_code=400, detail=f"connection_intent must be one of: {', '.join(CONNECTION_INTENTS)}")
    if "dating_seriousness" in update_data:
        invalid = [s for s in update_data["dating_seriousness"] if s not in DATING_SERIOUSNESS_VALUES]
        if invalid:
            raise HTTPException(status_code=400, detail=f"Invalid dating_seriousness values: {', '.join(invalid)}")

    update_data["updated_at"] = datetime.now(timezone.utc)

    profile = await db.profiles.find_one({"user_id": current.user_id}, {"_id": 0})
    merged = {**profile, **update_data} if profile else update_data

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
            {"$set": {"onboarding_complete": True}},
        )

    await db.profiles.update_one(
        {"user_id": current.user_id},
        {"$set": update_data},
        upsert=True,
    )
    return await db.profiles.find_one({"user_id": current.user_id}, {"_id": 0})


@router.patch("/profile/intent")
async def update_connection_intent(payload: IntentUpdateRequest, current: User = Depends(get_current_user)):
    """Change connection_intent after onboarding."""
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
            detail="Changing your connection intent requires confirmation. Set confirmed=true.",
        )

    # 7-day cooldown after any real change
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
    if existing_intent and existing_intent != payload.connection_intent:
        update["intent_locked_until"] = datetime.now(timezone.utc) + timedelta(days=INTENT_LOCK_DAYS)
    if payload.connection_intent in ("dating", "open"):
        if payload.dating_seriousness is not None:
            update["dating_seriousness"] = payload.dating_seriousness
    else:
        update["dating_seriousness"] = []

    await db.profiles.update_one({"user_id": current.user_id}, {"$set": update}, upsert=True)
    return await db.profiles.find_one({"user_id": current.user_id}, {"_id": 0})


@router.get("/profile/{user_id}")
async def get_profile_by_id(user_id: str, current: User = Depends(get_current_user)):
    profile = await db.profiles.find_one({"user_id": user_id}, {"_id": 0})
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found")
    return profile
