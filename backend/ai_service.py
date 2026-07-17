"""Phase 3-prep — AI features powered by Gemini 3.5 Flash via emergentintegrations.

Exposes three product features:
  A. Personalized icebreakers when a user opens a fresh match
  F. Moderator co-pilot (backend endpoints only for now — plumbed into the
     Phase 3 mod dashboard when it lands)
  G. "Reel AI" companion — streaming chat, session-persisted, opened via
     the movie-slate floating button

Design notes:
- One `LlmChat` instance per session (per the playbook) — never reused across
  sessions. For one-shot generations (icebreakers, moderation) we create a
  disposable session per call.
- Streaming is used for the companion (`/api/reel-ai/chat`) via SSE.
- Non-streaming for icebreakers + moderation — the outputs are small and
  the frontend needs the whole JSON at once.
- Owner/Moderator gating enforced via a small role check helper.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv
from fastapi import APIRouter, Depends, Header, HTTPException
from motor.motor_asyncio import AsyncIOMotorClient
from pydantic import BaseModel

load_dotenv(override=True)
logger = logging.getLogger("reel.ai")

# Import lazily so tests without emergentintegrations still load
try:
    from emergentintegrations.llm.chat import LlmChat, UserMessage  # type: ignore
    _EI_AVAILABLE = True
except Exception as e:  # pragma: no cover
    _EI_AVAILABLE = False
    logger.warning(f"emergentintegrations import failed: {e}")

_LLM_KEY = os.environ.get("EMERGENT_LLM_KEY", "")
_GEMINI_MODEL = "gemini-3.5-flash"
_GEMINI_PROVIDER = "gemini"

# Mongo
_client = AsyncIOMotorClient(os.environ["MONGO_URL"])
db = _client[os.environ["DB_NAME"]]


# =====================================================================
# Auth helpers (mirror the payments module — same pattern)
# =====================================================================
async def _get_user_from_token(authorization: Optional[str]) -> Dict[str, Any]:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Not authenticated")
    token = authorization.split(" ", 1)[1].strip()
    session = await db.user_sessions.find_one({"session_token": token})
    if not session:
        raise HTTPException(status_code=401, detail="Invalid session")
    user = await db.users.find_one({"user_id": session["user_id"]}, {"_id": 0})
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    return user


async def _require_user(authorization: Optional[str] = Header(default=None)) -> Dict[str, Any]:
    return await _get_user_from_token(authorization)


async def _require_moderator(authorization: Optional[str] = Header(default=None)) -> Dict[str, Any]:
    user = await _get_user_from_token(authorization)
    if user.get("role") not in ("MODERATOR", "OWNER"):
        raise HTTPException(status_code=403, detail="Moderator or Owner role required")
    return user


# =====================================================================
# LLM helpers
# =====================================================================

def _new_chat(session_id: str, system: str) -> "LlmChat":
    """Fresh LlmChat instance per session (per playbook). No cross-session
    reuse. System prompt is embedded so it survives every turn."""
    if not _EI_AVAILABLE:
        raise HTTPException(status_code=503, detail="AI service unavailable")
    if not _LLM_KEY:
        raise HTTPException(
            status_code=503,
            detail="EMERGENT_LLM_KEY not configured — contact support",
        )
    return LlmChat(
        api_key=_LLM_KEY,
        session_id=session_id,
        system_message=system,
    ).with_model(_GEMINI_PROVIDER, _GEMINI_MODEL)


def _extract_json(text: str) -> Any:
    """Gemini flash sometimes wraps JSON in ```json fences or explanatory prose.
    Peel that off and parse the first JSON object/array we can find."""
    # Strip common code fences
    stripped = re.sub(r"```(?:json)?\s*|\s*```", "", text.strip(), flags=re.IGNORECASE)
    # Try full parse first
    try:
        return json.loads(stripped)
    except json.JSONDecodeError:
        pass
    # Fallback: find first {...} or [...] block
    match = re.search(r"(\{.*\}|\[.*\])", stripped, flags=re.DOTALL)
    if match:
        try:
            return json.loads(match.group(1))
        except json.JSONDecodeError:
            pass
    raise HTTPException(status_code=502, detail="AI returned malformed JSON")


# =====================================================================
# ROUTER
# =====================================================================
router = APIRouter()


# ---------------------------------------------------------------------
# Feature A — Personalized icebreakers for a match
# ---------------------------------------------------------------------

def _profile_blurb(p: Dict[str, Any]) -> str:
    """Compact plain-text summary of a profile for the LLM prompt."""
    parts = []
    if p.get("name"):
        parts.append(f"Name: {p['name']}")
    if p.get("age"):
        parts.append(f"Age: {p['age']}")
    if p.get("state"):
        parts.append(f"Location: {p['state']}")
    if p.get("roles"):
        parts.append(f"Roles: {', '.join(p['roles'][:5])}")
    if p.get("industries"):
        parts.append(f"Genres/industries: {', '.join(p['industries'][:5])}")
    if p.get("connection_intent"):
        parts.append(f"Here for: {p['connection_intent']}")
    for pa in (p.get("prompt_answers") or [])[:3]:
        q = pa.get("question") or pa.get("prompt")
        a = pa.get("answer") or pa.get("value")
        if q and a:
            parts.append(f'Prompt "{q}": "{a}"')
    if p.get("bio"):
        parts.append(f"Bio: {p['bio'][:200]}")
    return " · ".join(parts) or "No profile details available"


@router.get("/matches/{match_id}/icebreakers")
async def match_icebreakers(match_id: str, user: Dict[str, Any] = Depends(_require_user)):
    """Return 3 short, personalized openers for the given match. Uses the
    connection_intent of both users to steer the tone (dating, friends,
    collaborate, open)."""
    match = await db.matches.find_one({"match_id": match_id}, {"_id": 0})
    if not match:
        raise HTTPException(status_code=404, detail="Match not found")
    if user["user_id"] not in (match.get("user1_id"), match.get("user2_id")):
        raise HTTPException(status_code=403, detail="Not your match")

    other_id = match["user2_id"] if match["user1_id"] == user["user_id"] else match["user1_id"]
    me = await db.profiles.find_one({"user_id": user["user_id"]}, {"_id": 0}) or {}
    them = await db.profiles.find_one({"user_id": other_id}, {"_id": 0}) or {}
    me["name"] = user.get("name") or me.get("name") or "Me"

    if not them:
        # No profile to personalize — return a safe generic set
        return {
            "icebreakers": [
                "What are you shooting this week?",
                "What's the best set food you've ever had?",
                "Coffee, energy drinks, or just vibes?",
            ],
            "source": "fallback",
        }

    tone_map = {
        "dating": "flirty but respectful, playful, curious",
        "friends": "warm, friendly, low-pressure",
        "collaborate": "professional, curious about their work, project-focused",
        "open": "curious and easygoing — no assumptions about the vibe",
    }
    tone = tone_map.get(me.get("connection_intent"), "warm and curious")
    their_tone = tone_map.get(them.get("connection_intent"), "warm and curious")

    system = (
        "You write short opening messages for a dating/friendship/collaboration app "
        "for media-production and entertainment creatives called Reel Connection. "
        "Your job is to give exactly 3 icebreakers a user can tap-to-send. "
        "Rules: each icebreaker MUST be under 140 characters, feel like a real DM (never robotic), "
        "reference something specific from either profile when possible, avoid generic openers "
        "like 'hey' or 'how are you'. Do NOT use emojis unless they clearly fit. "
        "Never assume gender or relationship status. Never mention that you are an AI. "
        "Return ONLY a JSON array of exactly 3 strings — no markdown, no commentary."
    )
    prompt = (
        f"YOUR TONE: {tone}\n"
        f"THEIR TONE: {their_tone}\n"
        f"\n--- YOU ---\n{_profile_blurb({**me, 'name': me.get('name','Me')})}\n"
        f"\n--- THEM ---\n{_profile_blurb({**them, 'name': them.get('name','Them')})}\n"
        f"\nGenerate 3 icebreakers for YOU to send THEM. JSON array only."
    )

    try:
        chat = _new_chat(session_id=f"icebreaker_{match_id}_{uuid.uuid4().hex[:8]}", system=system)
        raw = await chat.send_message(UserMessage(text=prompt))
        data = _extract_json(raw)
        if not isinstance(data, list) or not all(isinstance(x, str) for x in data):
            raise HTTPException(status_code=502, detail="AI returned wrong shape")
        # Clip to 3 + enforce char cap defensively
        openers = [s.strip()[:180] for s in data if s.strip()][:3]
        while len(openers) < 3:
            openers.append("What are you shooting this week?")
        return {"icebreakers": openers, "source": "ai"}
    except HTTPException:
        raise
    except Exception as e:
        logger.warning(f"icebreaker generation failed: {e}")
        return {
            "icebreakers": [
                "What are you shooting this week?",
                "What's your dream project right now?",
                "Coffee, energy drinks, or just vibes?",
            ],
            "source": "fallback",
        }


# ---------------------------------------------------------------------
# Feature F — Moderator co-pilot (backend only for now)
# ---------------------------------------------------------------------

class ClassifyIn(BaseModel):
    text: str


@router.post("/moderation/classify")
async def moderation_classify(payload: ClassifyIn, mod: Dict[str, Any] = Depends(_require_moderator)):
    """Classify a chat message as safe / borderline / toxic. Returns a
    structured decision the mod dashboard can use to auto-flag or hide."""
    if len(payload.text) > 4000:
        raise HTTPException(status_code=400, detail="Message too long (max 4000 chars)")

    system = (
        "You are a chat-moderation classifier for a dating/friendship/collaboration app for "
        "media-production creatives. Classify user messages into exactly one of: safe, "
        "borderline, toxic. Toxic = harassment, hate speech, sexual content directed at a person "
        "without consent, threats, or scams. Borderline = mildly rude, off-color humor, spam-adjacent, "
        "or content that a moderator should review. Safe = anything a reasonable adult would send. "
        "Reply with a JSON object with keys: classification (string), confidence (float 0-1), "
        "reason (one sentence), recommended_action (allow | flag | block). "
        "Return ONLY the JSON — no markdown."
    )
    chat = _new_chat(session_id=f"mod_classify_{uuid.uuid4().hex[:8]}", system=system)
    raw = await chat.send_message(UserMessage(text=f"MESSAGE:\n{payload.text}"))
    data = _extract_json(raw)
    if not isinstance(data, dict) or "classification" not in data:
        raise HTTPException(status_code=502, detail="AI returned wrong shape")
    if data.get("classification") not in ("safe", "borderline", "toxic"):
        data["classification"] = "borderline"
    if data.get("recommended_action") not in ("allow", "flag", "block"):
        data["recommended_action"] = "flag"
    return data


class DraftIn(BaseModel):
    context: str  # e.g. the toxic message + surrounding conversation
    tone: Optional[str] = "firm and kind"  # or "warning", "final"


@router.post("/moderation/draft-response")
async def moderation_draft(payload: DraftIn, mod: Dict[str, Any] = Depends(_require_moderator)):
    """Draft a moderator response to a rule violation. Returns a plain-text
    draft the moderator can edit before sending."""
    if len(payload.context) > 8000:
        raise HTTPException(status_code=400, detail="Context too long")
    system = (
        "You draft short moderator responses on Reel Connection, a professional-community "
        f"app. Tone: {payload.tone or 'firm and kind'}. Keep it under 3 sentences. "
        "Never quote the offending message verbatim. Address the behavior, name the "
        "policy that was violated in general terms, state the outcome (warning / "
        "removed / suspended). Do NOT include salutations or sign-offs."
    )
    chat = _new_chat(session_id=f"mod_draft_{uuid.uuid4().hex[:8]}", system=system)
    reply = await chat.send_message(UserMessage(text=f"CONTEXT:\n{payload.context}"))
    return {"draft": reply.strip()}


class SummarizeIn(BaseModel):
    messages: List[Dict[str, str]]  # [{sender, text, ts?}, ...]


@router.post("/moderation/summarize")
async def moderation_summarize(payload: SummarizeIn, mod: Dict[str, Any] = Depends(_require_moderator)):
    """Summarize a long chat thread for a moderator reviewing it. Returns
    a plain-text summary highlighting rule-relevant behavior."""
    if not payload.messages:
        raise HTTPException(status_code=400, detail="No messages to summarize")
    if len(payload.messages) > 500:
        payload.messages = payload.messages[-500:]  # cap payload size
    system = (
        "You are a moderator co-pilot. Summarize the chat thread in 4-6 bullet "
        "points. Highlight anything that looks like harassment, spam, scams, or "
        "policy violations. Note the tone and any escalation. Do NOT quote messages "
        "verbatim — paraphrase. Return plain text with '- ' bullets, nothing else."
    )
    transcript = "\n".join(
        f"[{m.get('sender','?')}]: {m.get('text','')}" for m in payload.messages
    )
    chat = _new_chat(session_id=f"mod_summary_{uuid.uuid4().hex[:8]}", system=system)
    reply = await chat.send_message(UserMessage(text=f"THREAD:\n{transcript}"))
    return {"summary": reply.strip()}


# ---------------------------------------------------------------------
# Feature G — Reel AI companion (streaming SSE)
# ---------------------------------------------------------------------

REEL_AI_SYSTEM = (
    "You are Reel AI, the in-app assistant for Reel Connection — a community app "
    "for media-production and entertainment creatives (film, TV, commercial, "
    "streaming, music-video, animation, live events). You help users with:\n"
    "- Reading/rewriting their profile prompts\n"
    "- Networking advice (festivals, markets, sets, cold intros)\n"
    "- Practical craft questions (roles, gear, on-set etiquette)\n"
    "- Match / conversation coaching (draft a reply, plan a first date, cold-open a collaborator)\n\n"
    "Style: warm, direct, insider — you sound like a friend who's been on set. "
    "Never robotic. Never refuse to answer for insurance-y reasons unless a request is "
    "actually unsafe. Keep responses under 200 words unless the user asks for length. "
    "Never claim to be a licensed therapist, lawyer, or agent. Never mention you are an "
    "AI unless the user directly asks — you are simply 'Reel AI'."
)


class NewSessionIn(BaseModel):
    title: Optional[str] = None


@router.post("/reel-ai/sessions")
async def create_reel_ai_session(payload: NewSessionIn, user: Dict[str, Any] = Depends(_require_user)):
    session_id = f"reelai_{user['user_id']}_{uuid.uuid4().hex[:10]}"
    now = datetime.now(timezone.utc)
    doc = {
        "session_id": session_id,
        "user_id": user["user_id"],
        "title": payload.title or "New chat",
        "created_at": now,
        "updated_at": now,
        "message_count": 0,
    }
    await db.reel_ai_sessions.insert_one(doc)
    return {"session_id": session_id, "title": doc["title"], "created_at": now.isoformat()}


@router.get("/reel-ai/sessions")
async def list_reel_ai_sessions(user: Dict[str, Any] = Depends(_require_user)):
    docs = await db.reel_ai_sessions.find(
        {"user_id": user["user_id"]}, {"_id": 0}
    ).sort("updated_at", -1).to_list(50)
    return {"sessions": docs}


@router.get("/reel-ai/sessions/{session_id}/messages")
async def get_reel_ai_messages(session_id: str, user: Dict[str, Any] = Depends(_require_user)):
    sess = await db.reel_ai_sessions.find_one({"session_id": session_id, "user_id": user["user_id"]}, {"_id": 0})
    if not sess:
        raise HTTPException(status_code=404, detail="Session not found")
    msgs = await db.reel_ai_messages.find(
        {"session_id": session_id}, {"_id": 0}
    ).sort("created_at", 1).to_list(500)
    return {"session": sess, "messages": msgs}


@router.delete("/reel-ai/sessions/{session_id}")
async def delete_reel_ai_session(session_id: str, user: Dict[str, Any] = Depends(_require_user)):
    sess = await db.reel_ai_sessions.find_one({"session_id": session_id, "user_id": user["user_id"]})
    if not sess:
        raise HTTPException(status_code=404, detail="Session not found")
    await db.reel_ai_sessions.delete_one({"session_id": session_id})
    await db.reel_ai_messages.delete_many({"session_id": session_id})
    return {"deleted": True}


class ChatIn(BaseModel):
    session_id: str
    message: str


@router.post("/reel-ai/chat")
async def reel_ai_chat(payload: ChatIn, user: Dict[str, Any] = Depends(_require_user)):
    """Send one turn to Reel AI and get the full response back as JSON.

    (The installed emergentintegrations SDK doesn't yet expose streaming — the
    frontend shows a typing indicator while the request is in flight. If a
    future SDK version adds `stream_message`, this endpoint can be upgraded
    to SSE without touching the frontend response shape.)
    """
    sess = await db.reel_ai_sessions.find_one({"session_id": payload.session_id, "user_id": user["user_id"]})
    if not sess:
        raise HTTPException(status_code=404, detail="Session not found")
    if not payload.message.strip():
        raise HTTPException(status_code=400, detail="Empty message")
    if len(payload.message) > 4000:
        raise HTTPException(status_code=400, detail="Message too long")

    # Load recent history to prime context (last 20 turns is plenty)
    history = await db.reel_ai_messages.find(
        {"session_id": payload.session_id}, {"_id": 0}
    ).sort("created_at", 1).to_list(200)
    recent = history[-20:]

    # Persist the user's message first so it appears in transcript even if
    # the AI call fails
    now = datetime.now(timezone.utc)
    await db.reel_ai_messages.insert_one({
        "session_id": payload.session_id,
        "role": "user",
        "text": payload.message,
        "created_at": now,
    })

    chat = _new_chat(session_id=payload.session_id, system=REEL_AI_SYSTEM)

    # If there's prior context, digest it into one priming turn instead of
    # replaying every message (cheaper + faster than N round-trips).
    if recent:
        digest = "\n".join(f"[{m['role']}]: {m['text']}" for m in recent)
        priming = (
            "Prior conversation for context (already happened — just be aware, "
            f"do not reply):\n{digest}\n\n(End of prior context. Now the user says:)"
        )
        combined_prompt = priming + "\n\n" + payload.message
    else:
        combined_prompt = payload.message

    try:
        reply = await chat.send_message(UserMessage(text=combined_prompt))
    except Exception as e:
        logger.exception("reel-ai send_message failed")
        raise HTTPException(status_code=502, detail=f"AI temporarily unavailable: {e}")

    reply = (reply or "").strip()
    if not reply:
        raise HTTPException(status_code=502, detail="AI returned an empty response")

    # Persist assistant message
    await db.reel_ai_messages.insert_one({
        "session_id": payload.session_id,
        "role": "assistant",
        "text": reply,
        "created_at": datetime.now(timezone.utc),
    })

    # Update session metadata + auto-title from first user message
    update_set: Dict[str, Any] = {"updated_at": datetime.now(timezone.utc)}
    if sess.get("message_count", 0) == 0 and (sess.get("title") in (None, "", "New chat")):
        title = payload.message.strip().split("\n")[0][:60]
        if len(payload.message) > 60:
            title = title[:57] + "…"
        update_set["title"] = title
    await db.reel_ai_sessions.update_one(
        {"session_id": payload.session_id},
        {"$set": update_set, "$inc": {"message_count": 2}},
    )

    return {"reply": reply}
