"""Call Back list, Call Sheet (Audition), Rehearsal, and Call-to-Set routes."""

import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException

from constants import CALLSHEET_BASE_SLOTS, CALLSHEET_MAX_PURCHASABLE, STATE_CAPITAL_COORDS
from deps import db, get_current_user
from schemas import CallSheetRequest, CallToSetRequest, User

router = APIRouter()


def approximate_midpoint(state_a: str, state_b: str) -> Optional[str]:
    a = STATE_CAPITAL_COORDS.get(state_a)
    b = STATE_CAPITAL_COORDS.get(state_b)
    if not a or not b:
        return None
    lat = (a[0] + b[0]) / 2
    lon = (a[1] + b[1]) / 2
    return f"{lat:.3f},{lon:.3f}"


@router.get("/callbacks")
async def get_callbacks(current: User = Depends(get_current_user)):
    """People the user has swiped Call Back on and hasn't yet promoted to Call Sheet."""
    callbacks = await db.likes.find(
        {
            "liker_id": current.user_id,
            "is_pass": {"$ne": True},
            "promoted_to_callsheet": {"$ne": True},
        },
        {"_id": 0},
    ).sort("created_at", -1).to_list(100)

    if not callbacks:
        return []

    liked_ids = [cb["liked_id"] for cb in callbacks]

    profile_docs = await db.profiles.find(
        {"user_id": {"$in": liked_ids}},
        {"_id": 0, "user_id": 1, "name": 1, "genre": 1, "age": 1, "location": 1, "roles": 1, "photos": 1},
    ).to_list(len(liked_ids))
    profile_by_id = {p["user_id"]: p for p in profile_docs}

    mutual_docs = await db.likes.find(
        {"liker_id": {"$in": liked_ids}, "liked_id": current.user_id, "is_pass": {"$ne": True}},
        {"_id": 0, "liker_id": 1},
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


@router.get("/callsheet")
async def get_callsheet(current: User = Depends(get_current_user)):
    """The user's Audition — their top picks (3 base slots + purchasable)."""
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
            {"_id": 0, "user_id": 1, "name": 1, "genre": 1, "age": 1, "location": 1, "roles": 1, "photos": 1},
        ).to_list(len(pick_ids))
        profile_by_id = {p["user_id"]: p for p in profile_docs}

        mutual_docs = await db.call_sheets.find(
            {"user_id": {"$in": pick_ids}, "picks.user_id": current.user_id},
            {"_id": 0, "user_id": 1},
        ).to_list(len(pick_ids))
        mutual_set = {d["user_id"] for d in mutual_docs}

        for idx, p in enumerate(picks):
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
                "slot_number": idx + 1,
                "slot_label": f"Slot {idx + 1}",
            })

    # Also emit labels for empty slots so the UI can render "Slot N — empty"
    empty_slots = []
    for i in range(len(enriched), slot_total):
        empty_slots.append({"slot_number": i + 1, "slot_label": f"Slot {i + 1}", "empty": True})

    return {
        "picks": enriched,
        "empty_slots": empty_slots,
        "slots_used": len(enriched),
        "slots_total": slot_total,
        "base_slots": base,
        "extra_slots": extra,
        "can_buy_more": extra < CALLSHEET_MAX_PURCHASABLE,
    }


@router.post("/callsheet")
async def add_to_callsheet(payload: CallSheetRequest, current: User = Depends(get_current_user)):
    """Promote someone from Call Back list to Audition (Call Sheet)."""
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
            detail=f"Call Sheet is full ({slot_total}). Remove someone or purchase more slots.",
        )

    cb = await db.likes.find_one(
        {"liker_id": current.user_id, "liked_id": payload.user_id, "is_pass": {"$ne": True}},
        {"_id": 0},
    )
    if not cb:
        await db.likes.update_one(
            {"liker_id": current.user_id, "liked_id": payload.user_id},
            {"$set": {
                "liker_id": current.user_id,
                "liked_id": payload.user_id,
                "created_at": datetime.now(timezone.utc),
                "promoted_to_callsheet": True,
            }},
            upsert=True,
        )
    else:
        await db.likes.update_one(
            {"liker_id": current.user_id, "liked_id": payload.user_id},
            {"$set": {"promoted_to_callsheet": True}},
        )

    picks.append({"user_id": payload.user_id, "added_at": datetime.now(timezone.utc)})
    await db.call_sheets.update_one(
        {"user_id": current.user_id},
        {"$set": {"user_id": current.user_id, "picks": picks}},
        upsert=True,
    )
    return {
        "ok": True,
        "slots_used": len(picks),
        "slots_total": slot_total,
        "slot_label": f"Slot {len(picks)}",
    }


@router.delete("/callsheet/{user_id}")
async def remove_from_callsheet(user_id: str, current: User = Depends(get_current_user)):
    doc = await db.call_sheets.find_one({"user_id": current.user_id}, {"_id": 0})
    if not doc:
        return {"ok": True}
    picks = [p for p in doc.get("picks", []) if p["user_id"] != user_id]
    await db.call_sheets.update_one({"user_id": current.user_id}, {"$set": {"picks": picks}})
    return {"ok": True}


@router.post("/callsheet/buy-slot")
async def buy_callsheet_slot(current: User = Depends(get_current_user)):
    doc = await db.call_sheets.find_one({"user_id": current.user_id}, {"_id": 0})
    extra = doc.get("extra_slots", 0) if doc else 0
    if extra >= CALLSHEET_MAX_PURCHASABLE:
        raise HTTPException(status_code=400, detail=f"Maximum {CALLSHEET_MAX_PURCHASABLE} extra slots reached.")
    await db.call_sheets.update_one(
        {"user_id": current.user_id},
        {"$set": {"user_id": current.user_id}, "$inc": {"extra_slots": 1}},
        upsert=True,
    )
    return {
        "ok": True,
        "extra_slots": extra + 1,
        "note": "MOCKED: slot added without real payment (tier/payment system not yet built).",
    }


# =========================
# REHEARSAL (chat session counter)
# =========================

@router.get("/rehearsal/{match_id}")
async def rehearsal_status(match_id: str, current: User = Depends(get_current_user)):
    """Get chat session progress. 1 session = 1 calendar day with activity."""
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
        "rule": "1 chat session = 1 calendar day with activity.",
    }


# =========================
# CALL TO SET (in-person date planning)
# =========================

@router.get("/call-to-set/{match_id}/suggest-venue")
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

    if same_city:
        msg = f"You're both in {p1.get('city')}, {p1.get('state')} — pick a neutral venue you both love."
    else:
        msg = f"Halfway between {p1.get('state')} and {p2.get('state')}. A Reel Connection sponsor venue will appear here once we launch partnerships."
    return {
        "match_id": match_id,
        "same_city": same_city,
        "midpoint_hint": mid,
        "message": msg,
        "sponsor_venue": None,  # MOCKED
        "privacy_note": "We never reveal either person's exact address.",
    }


@router.post("/call-to-set")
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
        "created_at": datetime.now(timezone.utc),
    })
    return {"id": plan_id, "ok": True}


@router.get("/call-to-set/{match_id}")
async def list_call_to_sets(match_id: str, current: User = Depends(get_current_user)):
    match = await db.matches.find_one({"match_id": match_id}, {"_id": 0})
    if not match or current.user_id not in [match["user1_id"], match["user2_id"]]:
        raise HTTPException(status_code=403, detail="Not a party to this match")
    return await db.call_to_sets.find({"match_id": match_id}, {"_id": 0}).sort("scheduled_for", -1).to_list(100)
