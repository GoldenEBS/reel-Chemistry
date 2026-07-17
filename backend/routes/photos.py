"""Photo verification via Gemini Vision (gemini-3.5-flash)."""

import json
import logging
import os
import re
import uuid
from typing import Any, Dict

from emergentintegrations.llm.chat import ImageContent, LlmChat, UserMessage
from fastapi import APIRouter, Depends, HTTPException

from deps import get_current_user
from schemas import User

router = APIRouter()
logger = logging.getLogger("reel_connection")


@router.post("/photos/verify")
async def verify_photo(payload: Dict[str, Any], current: User = Depends(get_current_user)):
    """AI photo verification. Rules: 'face' photos must clearly show a human face;
    'body' photos must show at least a 3/4 human body; all photos must contain a real person.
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
