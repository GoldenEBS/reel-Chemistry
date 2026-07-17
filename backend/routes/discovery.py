"""Discovery route: /discover with age/role/industry/intent filters."""

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from constants import CONNECTION_INTENTS
from deps import db, get_current_user
from schemas import User

router = APIRouter()


@router.get("/discover")
async def discover(
    current: User = Depends(get_current_user),
    min_age: Optional[int] = Query(None),
    max_age: Optional[int] = Query(None),
    roles: Optional[str] = Query(None),
    industries: Optional[str] = Query(None),
    connection_intent: Optional[str] = Query(None),
    dating_seriousness: Optional[str] = Query(None),
    include_all_intents: bool = Query(False),
    limit: int = Query(20, le=50),
):
    liked_docs = await db.likes.find({"liker_id": current.user_id}, {"_id": 0, "liked_id": 1}).to_list(2000)
    liked_ids = {d["liked_id"] for d in liked_docs}

    block_docs = await db.blocks.find(
        {"$or": [{"blocker_id": current.user_id}, {"blocked_id": current.user_id}]},
        {"_id": 0, "blocker_id": 1, "blocked_id": 1},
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
    #   1. Explicit connection_intent wins
    #   2. Else, include_all_intents=true bypasses
    #   3. Else, default = user's own intent PLUS "open"
    if connection_intent:
        if connection_intent not in CONNECTION_INTENTS:
            raise HTTPException(
                status_code=400,
                detail=f"connection_intent must be one of: {', '.join(CONNECTION_INTENTS)}",
            )
        query["connection_intent"] = connection_intent
    elif not include_all_intents:
        me_profile_for_intent = await db.profiles.find_one(
            {"user_id": current.user_id}, {"_id": 0, "connection_intent": 1}
        )
        my_intent = (me_profile_for_intent or {}).get("connection_intent")
        if my_intent == "open":
            pass  # open users see everyone
        elif my_intent in ("dating", "friends", "collaborate"):
            query["connection_intent"] = {"$in": [my_intent, "open"]}

    if dating_seriousness:
        s_list = [s.strip() for s in dating_seriousness.split(",") if s.strip()]
        if s_list:
            query["dating_seriousness"] = {"$in": s_list}

    # Dating preference (gender filter)
    me_profile = await db.profiles.find_one({"user_id": current.user_id}, {"_id": 0, "dating_preference": 1})
    pref = (me_profile or {}).get("dating_preference")
    if pref == "Male":
        query["gender"] = "Male"
    elif pref == "Female":
        query["gender"] = "Female"
    elif pref == "Other":
        query["gender"] = {"$in": ["Non-binary", "Prefer to self-describe"]}

    return await db.profiles.find(query, {"_id": 0}).limit(limit).to_list(limit)
