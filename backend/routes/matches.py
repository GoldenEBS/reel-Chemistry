"""Match/like/pass/message routes."""

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException

from deps import db, get_current_user
from schemas import LikeRequest, LikeResponse, Message, MessageRequest, User

router = APIRouter()


@router.post("/likes", response_model=LikeResponse)
async def create_like(payload: LikeRequest, current: User = Depends(get_current_user)):
    if payload.liked_user_id == current.user_id:
        raise HTTPException(status_code=400, detail="Cannot like yourself")

    CALLBACK_MAX = 10
    active_callbacks = await db.likes.count_documents({
        "liker_id": current.user_id,
        "is_pass": {"$ne": True},
        "promoted_to_callsheet": {"$ne": True},
    })
    already = await db.likes.find_one(
        {"liker_id": current.user_id, "liked_id": payload.liked_user_id},
        {"_id": 0},
    )
    if not already and active_callbacks >= CALLBACK_MAX:
        raise HTTPException(
            status_code=400,
            detail=f"Your Call Back list is full ({CALLBACK_MAX}). Move someone to your Call Sheet or Cut them to make room.",
        )

    now = datetime.now(timezone.utc)

    await db.likes.update_one(
        {"liker_id": current.user_id, "liked_id": payload.liked_user_id},
        {"$set": {"liker_id": current.user_id, "liked_id": payload.liked_user_id, "created_at": now}},
        upsert=True,
    )

    reverse = await db.likes.find_one(
        {"liker_id": payload.liked_user_id, "liked_id": current.user_id},
        {"_id": 0},
    )

    if reverse:
        existing_match = await db.matches.find_one(
            {
                "$or": [
                    {"user1_id": current.user_id, "user2_id": payload.liked_user_id},
                    {"user1_id": payload.liked_user_id, "user2_id": current.user_id},
                ]
            },
            {"_id": 0},
        )

        if existing_match:
            return LikeResponse(is_match=True, match_id=existing_match["match_id"])

        match_id = f"match_{uuid.uuid4().hex[:12]}"
        await db.matches.insert_one({
            "match_id": match_id,
            "user1_id": current.user_id,
            "user2_id": payload.liked_user_id,
            "matched_at": now,
        })
        return LikeResponse(is_match=True, match_id=match_id)

    return LikeResponse(is_match=False)


@router.post("/passes")
async def create_pass(payload: LikeRequest, current: User = Depends(get_current_user)):
    await db.likes.update_one(
        {"liker_id": current.user_id, "liked_id": payload.liked_user_id},
        {"$set": {
            "liker_id": current.user_id,
            "liked_id": payload.liked_user_id,
            "is_pass": True,
            "created_at": datetime.now(timezone.utc),
        }},
        upsert=True,
    )
    return {"ok": True}


@router.get("/matches")
async def get_matches(current: User = Depends(get_current_user)):
    matches = await db.matches.find(
        {"$or": [{"user1_id": current.user_id}, {"user2_id": current.user_id}]},
        {"_id": 0},
    ).sort("matched_at", -1).to_list(500)

    if not matches:
        return []

    other_ids = [m["user2_id"] if m["user1_id"] == current.user_id else m["user1_id"] for m in matches]
    profile_docs = await db.profiles.find(
        {"user_id": {"$in": other_ids}},
        {"_id": 0, "user_id": 1, "name": 1, "age": 1, "photos": 1, "roles": 1, "connection_intent": 1},
    ).to_list(len(other_ids))
    profile_by_id = {p["user_id"]: p for p in profile_docs}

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
            "last_message": last_by_match.get(m["match_id"]),
        })
    return result


@router.get("/messages/{match_id}")
async def get_messages(match_id: str, current: User = Depends(get_current_user)):
    match = await db.matches.find_one({"match_id": match_id}, {"_id": 0})
    if not match or current.user_id not in [match["user1_id"], match["user2_id"]]:
        raise HTTPException(status_code=403, detail="Not a party to this match")

    return await db.messages.find({"match_id": match_id}, {"_id": 0}).sort("created_at", 1).to_list(1000)


@router.post("/messages", response_model=Message)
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
        "created_at": now,
    }
    await db.messages.insert_one(msg_doc)
    return Message(**msg_doc)
