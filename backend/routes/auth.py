"""Auth routes: register / login / Google OAuth / me / logout."""

import logging
import uuid
from datetime import datetime, timezone
from typing import Optional

import httpx
from fastapi import APIRouter, Body, Depends, Header, HTTPException, Request

import social_service as _social
from deps import create_session, db, get_current_user, hash_password, limiter, verify_password
from schemas import AuthResponse, LoginRequest, RegisterRequest, SessionRequest, User

router = APIRouter()
logger = logging.getLogger("reel_connection")


@router.post("/auth/register", response_model=AuthResponse)
@limiter.limit("5/minute")
async def register(request: Request, payload: RegisterRequest = Body(...)):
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
        "created_at": now,
    }
    await db.users.insert_one(user_doc)

    # Phase F — referral code + inviter linkage
    try:
        await _social.ensure_referral_code(user_id, payload.name)
        if payload.referred_by_code:
            await _social.link_referral(user_id, payload.referred_by_code)
    except Exception as e:
        logger.warning(f"Referral setup failed for {user_id}: {e}")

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
        "updated_at": now,
    })

    token = await create_session(user_id)
    user_clean = {k: v for k, v in user_doc.items() if k != "password_hash"}
    return AuthResponse(session_token=token, user=User(**user_clean))


@router.post("/auth/login", response_model=AuthResponse)
@limiter.limit("10/minute")
async def login(request: Request, payload: LoginRequest = Body(...)):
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


@router.post("/auth/google/session", response_model=AuthResponse)
async def google_session(payload: SessionRequest):
    """Process session_id from Emergent Auth and create/login user."""
    async with httpx.AsyncClient() as http_client:
        response = await http_client.get(
            "https://demobackend.emergentagent.com/auth/v1/env/oauth/session-data",
            headers={"X-Session-ID": payload.session_id},
            timeout=10.0,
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
            "created_at": now,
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
            "updated_at": now,
        })

    token = await create_session(user_id)
    user_doc = await db.users.find_one({"user_id": user_id}, {"_id": 0, "password_hash": 0})
    return AuthResponse(session_token=token, user=User(**user_doc))


@router.get("/auth/me", response_model=User)
async def me(current: User = Depends(get_current_user)):
    return current


@router.post("/auth/logout")
async def logout(authorization: Optional[str] = Header(None)):
    if authorization and authorization.startswith("Bearer "):
        token = authorization.replace("Bearer ", "", 1).strip()
        await db.user_sessions.delete_one({"session_token": token})
    return {"ok": True}
