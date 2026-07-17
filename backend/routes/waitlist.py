"""Waitlist routes (public, no auth) — first 100 users get on the list.

Once WAITLIST_CAP entries exist, the waitlist is considered "full" and the
frontend flips to normal registration. Email delivery is currently
MOCKED — we persist the entry and log the intended email, and the frontend
receives the position (#N of 100) so it can display the confirmation.
Wire a real email provider by replacing `_send_waitlist_email`.
"""

import logging
import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, EmailStr

from deps import db
from email_service import (
    is_configured as email_is_configured,
    send_email,
    waitlist_confirmation_html,
    waitlist_confirmation_text,
)

router = APIRouter()
logger = logging.getLogger("reel_connection")

WAITLIST_CAP = 100


class WaitlistSignupIn(BaseModel):
    email: EmailStr
    name: Optional[str] = None
    source: Optional[str] = None  # e.g. "welcome_screen", "referral_XYZ"


class WaitlistSignupOut(BaseModel):
    position: int
    total: int
    cap: int
    is_full: bool
    already_on_list: bool
    email: str


async def _send_waitlist_email(
    email: str, name: Optional[str], position: int
) -> bool:
    """Send the "you're on the list" confirmation via SMTP (Gmail)."""
    if not email_is_configured():
        logger.warning(
            "[EMAIL NOT CONFIGURED] Skipping waitlist email to=%s position=%d — "
            "set SMTP_USER/SMTP_PASSWORD in backend/.env",
            email,
            position,
        )
        return False
    subject = f"You're #{position} on the Reel Chemistry waitlist"
    html = waitlist_confirmation_html(name, position, WAITLIST_CAP)
    text = waitlist_confirmation_text(name, position, WAITLIST_CAP)
    return await send_email(email, subject, html, text)


@router.post("/waitlist/signup", response_model=WaitlistSignupOut)
async def waitlist_signup(payload: WaitlistSignupIn):
    email = payload.email.lower().strip()

    # If they're already on the list, return their existing position — this
    # makes the endpoint idempotent so accidental double-taps don't create
    # duplicates or bump their spot.
    existing = await db.waitlist.find_one({"email": email}, {"_id": 0})
    if existing:
        total = await db.waitlist.count_documents({})
        return WaitlistSignupOut(
            position=int(existing.get("position", 0)),
            total=total,
            cap=WAITLIST_CAP,
            is_full=total >= WAITLIST_CAP,
            already_on_list=True,
            email=email,
        )

    # Also don't add users who already have full accounts — they should just
    # sign in, and their position number would be meaningless.
    user = await db.users.find_one({"email": email}, {"_id": 0, "email": 1})
    if user:
        raise HTTPException(
            status_code=409,
            detail="This email is already registered — please sign in instead.",
        )

    # Assign the next available position atomically-ish: count first, then
    # write. Position = count + 1. This can race with concurrent signups
    # (giving two users the same number) but with a 100-cap product it's
    # not worth a distributed counter.
    total = await db.waitlist.count_documents({})
    position = total + 1
    now = datetime.now(timezone.utc)

    await db.waitlist.insert_one({
        "id": f"wl_{uuid.uuid4().hex[:12]}",
        "email": email,
        "name": (payload.name or "").strip() or None,
        "source": (payload.source or "").strip() or None,
        "position": position,
        "notified": False,
        "created_at": now,
    })

    # Best-effort thank-you email via Gmail SMTP
    try:
        await _send_waitlist_email(email, payload.name, position)
    except Exception as e:
        logger.warning("Waitlist email send failed for %s: %s", email, e)

    new_total = position
    return WaitlistSignupOut(
        position=position,
        total=new_total,
        cap=WAITLIST_CAP,
        is_full=new_total >= WAITLIST_CAP,
        already_on_list=False,
        email=email,
    )


@router.get("/waitlist/status")
async def waitlist_status():
    """Public: how many people are on the list. Frontend uses this on the
    welcome screen to decide whether to show the waitlist form or send the
    user straight into registration."""
    total = await db.waitlist.count_documents({})
    return {
        "total": total,
        "cap": WAITLIST_CAP,
        "remaining": max(0, WAITLIST_CAP - total),
        "is_full": total >= WAITLIST_CAP,
    }
