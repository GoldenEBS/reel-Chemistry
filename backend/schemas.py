"""Pydantic models for Reel Connection API.

All request/response models used across route modules live here so route
files can stay small and focused on their business logic.
"""

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, EmailStr


class User(BaseModel):
    user_id: str
    email: str
    name: str
    picture: Optional[str] = None
    auth_provider: str = "email"  # "email" or "google"
    onboarding_complete: bool = False
    created_at: datetime
    # Role & membership (Phase 1)
    role: str = "USER"  # USER | MODERATOR | OWNER
    membership_tier: str = "FREE"  # FREE | PLUS | PREMIUM
    subscription_status: str = "inactive"  # active | inactive | cancelled | trialing | past_due
    # Intent change lock (Phase 1) — 7-day cooldown after any change
    intent_locked_until: Optional[datetime] = None


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str
    name: str
    genre: Optional[str] = None
    dating_preference: Optional[str] = None  # "Male" | "Female" | "Other" | "Everyone"
    referred_by_code: Optional[str] = None  # Phase F — optional 3-char referral code


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class SessionRequest(BaseModel):
    session_id: str


class AuthResponse(BaseModel):
    session_token: str
    user: User


class Profile(BaseModel):
    user_id: str
    name: str
    genre: Optional[str] = None
    dating_preference: Optional[str] = None
    age: Optional[int] = None
    gender: Optional[str] = None
    orientation: Optional[str] = None
    location: Optional[str] = None  # formatted "City, ST"
    city: Optional[str] = None
    state: Optional[str] = None
    bio: Optional[str] = None
    connection_intent: Optional[str] = None  # dating | friends | collaborate | open
    dating_seriousness: List[str] = []
    work_style: Optional[str] = None
    travel_frequency: Optional[str] = None
    currently_working_on: Optional[str] = None
    portfolio_url: Optional[str] = None
    roles: List[str] = []
    industries: List[str] = []
    photos: List[Dict[str, Any]] = []
    prompt_answers: List[Dict[str, str]] = []
    icebreakers: List[Dict[str, str]] = []
    voice_tag: Optional[Dict[str, Any]] = None
    preferences: Dict[str, Any] = {}
    onboarding_complete: bool = False
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class ProfileUpdateRequest(BaseModel):
    name: Optional[str] = None
    genre: Optional[str] = None
    dating_preference: Optional[str] = None
    age: Optional[int] = None
    gender: Optional[str] = None
    orientation: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    bio: Optional[str] = None
    connection_intent: Optional[str] = None
    dating_seriousness: Optional[List[str]] = None
    work_style: Optional[List[str]] = None
    travel_frequency: Optional[str] = None
    currently_working_on: Optional[str] = None
    portfolio_url: Optional[str] = None
    roles: Optional[List[str]] = None
    industries: Optional[List[str]] = None
    photos: Optional[List[Dict[str, Any]]] = None
    prompt_answers: Optional[List[Dict[str, str]]] = None
    icebreakers: Optional[List[Dict[str, str]]] = None
    voice_tag: Optional[Dict[str, Any]] = None
    preferences: Optional[Dict[str, Any]] = None


class LikeRequest(BaseModel):
    liked_user_id: str


class IntentUpdateRequest(BaseModel):
    connection_intent: str
    dating_seriousness: Optional[List[str]] = None
    confirmed: bool = False


class CallSheetRequest(BaseModel):
    user_id: str


class CallToSetRequest(BaseModel):
    match_id: str
    scheduled_for: str  # ISO datetime
    venue_name: str
    venue_address: str
    notes: Optional[str] = None


class LikeResponse(BaseModel):
    is_match: bool
    match_id: Optional[str] = None


class MessageRequest(BaseModel):
    match_id: str
    message_text: str


class Message(BaseModel):
    id: str
    match_id: str
    sender_id: str
    message_text: str
    created_at: datetime


class ReportRequest(BaseModel):
    reported_user_id: str
    reason: str
    details: Optional[str] = None


class BlockRequest(BaseModel):
    blocked_user_id: str
