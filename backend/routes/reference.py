"""Reference-data routes: roles, industries, prompts, states, genres, icebreakers."""

import random
from typing import Optional

from fastapi import APIRouter, Query

from constants import ALLOWED_STATES, GENRES, ICEBREAKER_POOL
from deps import db

router = APIRouter()


@router.get("/roles")
async def get_roles():
    return await db.roles.find({}, {"_id": 0}).sort("order", 1).to_list(100)


@router.get("/industries")
async def get_industries():
    return await db.industries.find({}, {"_id": 0}).sort("order", 1).to_list(100)


@router.get("/prompts")
async def get_prompts():
    return await db.prompts.find({}, {"_id": 0}).sort("order", 1).to_list(100)


@router.get("/prompts/random")
async def get_random_prompts(count: int = Query(3, le=10), exclude: Optional[str] = Query(None)):
    exclude_ids = set((exclude or "").split(",")) if exclude else set()
    all_prompts = await db.prompts.find({"id": {"$nin": list(exclude_ids)}}, {"_id": 0}).to_list(200)
    if not all_prompts:
        all_prompts = await db.prompts.find({}, {"_id": 0}).to_list(200)
    return random.sample(all_prompts, min(count, len(all_prompts)))


@router.get("/cities")
async def get_cities():
    # Legacy — returns allowed states as location options
    return [{"id": s["code"], "name": s["name"], "code": s["code"]} for s in ALLOWED_STATES]


@router.get("/states")
async def get_states():
    return ALLOWED_STATES


@router.get("/genres")
async def get_genres():
    return [{"id": g.lower().replace(" ", "-"), "name": g} for g in GENRES]


@router.get("/icebreakers")
async def get_icebreakers():
    return ICEBREAKER_POOL


@router.get("/icebreakers/random")
async def get_random_icebreakers(count: int = Query(3, le=6)):
    return random.sample(ICEBREAKER_POOL, min(count, len(ICEBREAKER_POOL)))
