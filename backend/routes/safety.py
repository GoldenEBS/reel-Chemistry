"""Safety routes: /reports, /blocks, /callbacks/{user_id} (delete)."""

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends

from deps import db, get_current_user
from schemas import BlockRequest, ReportRequest, User

router = APIRouter()


@router.post("/reports")
async def report_user(payload: ReportRequest, current: User = Depends(get_current_user)):
    await db.reports.insert_one({
        "id": f"rep_{uuid.uuid4().hex[:12]}",
        "reporter_id": current.user_id,
        "reported_id": payload.reported_user_id,
        "reason": payload.reason,
        "details": payload.details,
        "created_at": datetime.now(timezone.utc),
    })
    return {"ok": True}


@router.post("/blocks")
async def block_user(payload: BlockRequest, current: User = Depends(get_current_user)):
    await db.blocks.update_one(
        {"blocker_id": current.user_id, "blocked_id": payload.blocked_user_id},
        {"$set": {
            "blocker_id": current.user_id,
            "blocked_id": payload.blocked_user_id,
            "created_at": datetime.now(timezone.utc),
        }},
        upsert=True,
    )
    return {"ok": True}


@router.delete("/callbacks/{user_id}")
async def remove_callback(user_id: str, current: User = Depends(get_current_user)):
    """Remove a person from the current user's Call Back list."""
    await db.likes.delete_one({"liker_id": current.user_id, "liked_id": user_id})
    return {"ok": True}
