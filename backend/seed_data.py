"""Seed data + idempotent seeding functions.

Run once at app startup by server.py to populate reference collections
(roles, industries, prompts) and demo users for the discovery feed.
"""
from __future__ import annotations

import os
import random
import uuid
from datetime import datetime, timezone
from typing import Any, Dict

from constants import (
    ALLOWED_STATE_CODES,
    GENRES,
    GRANDFATHER_GROUPS,
    ICEBREAKER_POOL,
    MEMBERSHIP_PLANS_SEED,
)
from deps import db, logger


SEED_ROLES = [
    "Filmmaker", "Videographer", "Editor", "Photographer",
    "Producer", "Actor", "Writer", "Designer", "Audio Engineer"
]

SEED_INDUSTRIES = [
    "Film", "Music Videos", "Commercial", "Social Content",
    "Podcasting", "Events", "TV/Streaming"
]

SEED_PROMPTS = [
    {"id": "prompt_1", "question": "I feel most myself when..."},
    {"id": "prompt_2", "question": "The last time I cried during a film..."},
    {"id": "prompt_3", "question": "My attachment style in 3 words..."},
    {"id": "prompt_4", "question": "What I need from a partner during a hard shoot..."},
    {"id": "prompt_5", "question": "The project I was most afraid to make..."},
    {"id": "prompt_6", "question": "A role I'd never cast myself in (and why I'd want to)..."},
    {"id": "prompt_7", "question": "The version of me that shows up on set vs. at home..."},
    {"id": "prompt_8", "question": "The compliment that lands deepest with me..."},
    {"id": "prompt_9", "question": "A memory that still directs the way I love..."},
    {"id": "prompt_10", "question": "What I want someone to notice before they notice my reel..."},
    {"id": "prompt_11", "question": "The story I tell myself when I'm alone at 2am..."},
    {"id": "prompt_12", "question": "The conflict I'll always avoid (and the one I'll always step into)..."},
    {"id": "prompt_13", "question": "A boundary I used to be bad at holding..."},
    {"id": "prompt_14", "question": "What 'safe' actually looks like for me..."},
    {"id": "prompt_15", "question": "The first person I call after a really good day..."},
]


DEMO_PROFILES = [
    {"name": "Aurora Silva", "age": 28, "gender": "Female", "orientation": "Straight",
     "city": "Austin", "state": "TX", "location": "Austin, TX",
     "bio": "DP with a love for shadows. Currently shooting an indie thriller in the hill country.",
     "connection_intent": "dating", "dating_seriousness": ["Long-term"],
     "work_style": "Freelance", "travel_frequency": "High",
     "roles": ["Filmmaker", "Videographer"], "industries": ["Film", "Commercial"],
     "currently_working_on": "Neon-lit thriller feature",
     "prompt_answers": [
         {"prompt_id": "prompt_1", "question": "My creative life looks like...", "answer": "Dawn coffee, dusty lenses, and magic hour obsession."},
         {"prompt_id": "prompt_3", "question": "One film I love and why...", "answer": "In the Mood for Love — every frame is a poem."},
     ], "photo_seed": "woman-filmmaker"},
    {"name": "Marcus Chen", "age": 31, "gender": "Male", "orientation": "Straight",
     "city": "Pittsburgh", "state": "PA", "location": "Pittsburgh, PA",
     "bio": "Sound designer for indie films. I hear the world in layers.",
     "connection_intent": "friends", "dating_seriousness": [],
     "work_style": "Agency", "travel_frequency": "Medium",
     "roles": ["Audio Engineer", "Editor"], "industries": ["Film", "Podcasting"],
     "currently_working_on": "Season 2 of a narrative podcast",
     "prompt_answers": [{"prompt_id": "prompt_2", "question": "Perfect date after a shoot...", "answer": "Ramen, then vinyl at some dim basement bar."}],
     "photo_seed": "man-editor"},
    {"name": "Zara Okonkwo", "age": 26, "gender": "Female", "orientation": "Bi",
     "city": "Atlanta", "state": "GA", "location": "Atlanta, GA",
     "bio": "Music video director. Color stories, big feelings.",
     "connection_intent": "collaborate", "dating_seriousness": [],
     "work_style": "Freelance", "travel_frequency": "High",
     "roles": ["Filmmaker", "Designer"], "industries": ["Music Videos", "Commercial"],
     "currently_working_on": "A surrealist rap visual",
     "prompt_answers": [{"prompt_id": "prompt_4", "question": "What I need in a partner during crunch time...", "answer": "Quiet company and good takeout."}],
     "photo_seed": "woman-director"},
    {"name": "Theo Laurent", "age": 34, "gender": "Male", "orientation": "Straight",
     "city": "Brooklyn", "state": "NY", "location": "Brooklyn, NY",
     "bio": "Producer chasing stories that matter. Currently prepping a documentary in the South.",
     "connection_intent": "open", "dating_seriousness": ["Long-term"],
     "work_style": "On-set heavy", "travel_frequency": "High",
     "roles": ["Producer", "Writer"], "industries": ["Film", "TV/Streaming"],
     "currently_working_on": "Documentary about master craftsmen",
     "prompt_answers": [{"prompt_id": "prompt_5", "question": "The project I'm most proud of...", "answer": "A 10-minute short that lost me money and changed my life."}],
     "photo_seed": "man-producer"},
    {"name": "Isla Reyes", "age": 29, "gender": "Female", "orientation": "Straight",
     "city": "Los Angeles", "state": "CA", "location": "Los Angeles, CA",
     "bio": "Stills and motion photographer for fashion. Obsessed with analog film.",
     "connection_intent": "dating", "dating_seriousness": ["Casual"],
     "work_style": "Freelance", "travel_frequency": "Medium",
     "roles": ["Photographer"], "industries": ["Commercial", "Social Content"],
     "currently_working_on": "Editorial series on night workers",
     "prompt_answers": [{"prompt_id": "prompt_1", "question": "My creative life looks like...", "answer": "A darkroom at 2am with cold coffee."}],
     "photo_seed": "woman-photographer"},
    {"name": "Jasper Wolfe", "age": 33, "gender": "Male", "orientation": "Gay",
     "city": "Austin", "state": "TX", "location": "Austin, TX",
     "bio": "Actor / writer. I wrote my last short on a napkin at a gas station.",
     "connection_intent": "dating", "dating_seriousness": ["Long-term"],
     "work_style": "Freelance", "travel_frequency": "Low",
     "roles": ["Actor", "Writer"], "industries": ["Film", "TV/Streaming"],
     "currently_working_on": "A one-act play about grief",
     "prompt_answers": [{"prompt_id": "prompt_3", "question": "One film I love and why...", "answer": "Paris, Texas — the loneliest colors in cinema."}],
     "photo_seed": "man-actor"},
    {"name": "Nina Volkov", "age": 27, "gender": "Female", "orientation": "Straight",
     "city": "Chicago", "state": "IL", "location": "Chicago, IL",
     "bio": "Editor for documentary. I find the story in the silence.",
     "connection_intent": "friends", "dating_seriousness": [],
     "work_style": "Remote", "travel_frequency": "Low",
     "roles": ["Editor"], "industries": ["Film", "TV/Streaming"],
     "currently_working_on": "Editing a 6-part doc series",
     "prompt_answers": [{"prompt_id": "prompt_4", "question": "What I need in a partner during crunch time...", "answer": "Zero drama, maximum tea."}],
     "photo_seed": "woman-editor"},
    {"name": "Kai Mendoza", "age": 30, "gender": "Male", "orientation": "Bi",
     "city": "Atlanta", "state": "GA", "location": "Atlanta, GA",
     "bio": "Art director for brands you've heard of. I collect typefaces.",
     "connection_intent": "open", "dating_seriousness": ["Long-term"],
     "work_style": "Agency", "travel_frequency": "Medium",
     "roles": ["Designer"], "industries": ["Commercial", "Social Content"],
     "currently_working_on": "Rebrand for a skincare startup",
     "prompt_answers": [{"prompt_id": "prompt_2", "question": "Perfect date after a shoot...", "answer": "Walk the Beltline and argue about kerning."}],
     "photo_seed": "man-designer"},
    {"name": "Sienna Park", "age": 25, "gender": "Female", "orientation": "Straight",
     "city": "Philadelphia", "state": "PA", "location": "Philadelphia, PA",
     "bio": "Actor and voice artist. Bilingual storytelling.",
     "connection_intent": "collaborate", "dating_seriousness": [],
     "work_style": "Freelance", "travel_frequency": "High",
     "roles": ["Actor"], "industries": ["Film", "TV/Streaming", "Podcasting"],
     "currently_working_on": "An anime dub and a pilot",
     "prompt_answers": [{"prompt_id": "prompt_1", "question": "My creative life looks like...", "answer": "Airports, scripts, and overpriced matcha."}],
     "photo_seed": "woman-actor"},
    {"name": "Dmitri Volkov", "age": 36, "gender": "Male", "orientation": "Straight",
     "city": "Austin", "state": "TX", "location": "Austin, TX",
     "bio": "Cinematographer. I've shot in 14 countries and still get nervous on set.",
     "connection_intent": "dating", "dating_seriousness": ["Long-term"],
     "work_style": "On-set heavy", "travel_frequency": "High",
     "roles": ["Videographer", "Filmmaker"], "industries": ["Film", "Commercial"],
     "currently_working_on": "A spec commercial in Big Bend",
     "prompt_answers": [{"prompt_id": "prompt_5", "question": "The project I'm most proud of...", "answer": "A music video shot entirely on expired 16mm."}],
     "photo_seed": "man-cinematographer"},
    {"name": "Lila Harper", "age": 28, "gender": "Female", "orientation": "Straight",
     "city": "New York", "state": "NY", "location": "New York, NY",
     "bio": "Producer / writer. Love a good cold open.",
     "connection_intent": "open", "dating_seriousness": ["Long-term"],
     "work_style": "Agency", "travel_frequency": "Medium",
     "roles": ["Producer", "Writer"], "industries": ["TV/Streaming", "Podcasting"],
     "currently_working_on": "Pilot for a prestige drama",
     "prompt_answers": [{"prompt_id": "prompt_3", "question": "One film I love and why...", "answer": "The Handmaiden — a masterclass in structure."}],
     "photo_seed": "woman-producer"},
    {"name": "Ravi Patel", "age": 32, "gender": "Male", "orientation": "Straight",
     "city": "Pittsburgh", "state": "PA", "location": "Pittsburgh, PA",
     "bio": "Director of photography. I chase light for a living.",
     "connection_intent": "friends", "dating_seriousness": [],
     "work_style": "Freelance", "travel_frequency": "High",
     "roles": ["Filmmaker", "Photographer"], "industries": ["Film", "Music Videos"],
     "currently_working_on": "A regional musical drama",
     "prompt_answers": [{"prompt_id": "prompt_2", "question": "Perfect date after a shoot...", "answer": "Street food, then stars from a rooftop."}],
     "photo_seed": "man-dp"},
]


DEMO_PHOTO_URLS = {
    "woman-filmmaker": "https://images.unsplash.com/photo-1534528741775-53994a69daeb?w=800&q=80",
    "man-editor": "https://images.unsplash.com/photo-1507003211169-0a1dd7228f2d?w=800&q=80",
    "woman-director": "https://images.unsplash.com/photo-1531123897727-8f129e1688ce?w=800&q=80",
    "man-producer": "https://images.unsplash.com/photo-1519085360753-af0119f7cbe7?w=800&q=80",
    "woman-photographer": "https://images.unsplash.com/photo-1522075469751-3a6694fb2f61?w=800&q=80",
    "man-actor": "https://images.unsplash.com/photo-1500648767791-00dcc994a43e?w=800&q=80",
    "woman-editor": "https://images.unsplash.com/photo-1580489944761-15a19d654956?w=800&q=80",
    "man-designer": "https://images.unsplash.com/photo-1539571696357-5a69c17a67c6?w=800&q=80",
    "woman-actor": "https://images.unsplash.com/photo-1545912452-8aea7e25a3d3?w=800&q=80",
    "man-cinematographer": "https://images.unsplash.com/photo-1492562080023-ab3db95bfbce?w=800&q=80",
    "woman-producer": "https://images.unsplash.com/photo-1596815064285-45ed8a9c0463?w=800&q=80",
    "man-dp": "https://images.unsplash.com/photo-1552058544-f2b08422138a?w=800&q=80",
}


async def seed_demo_users():
    """Create demo users so Discovery feed has content."""
    for profile in DEMO_PROFILES:
        user_id = f"demo_{uuid.uuid4().hex[:12]}"
        now = datetime.now(timezone.utc)

        await db.users.insert_one({
            "user_id": user_id,
            "email": f"{profile['name'].lower().replace(' ', '.')}@reelconnection.demo",
            "name": profile["name"],
            "auth_provider": "demo",
            "is_demo": True,
            "onboarding_complete": True,
            "role": "USER",
            "membership_tier": "FREE",
            "subscription_status": "inactive",
            "created_at": now,
        })

        photo_url = DEMO_PHOTO_URLS.get(profile["photo_seed"], "")
        photos = [{"id": f"photo_{uuid.uuid4().hex[:8]}", "url": photo_url, "order": 0}] if photo_url else []
        icebreakers = random.sample(ICEBREAKER_POOL, 2)

        await db.profiles.insert_one({
            "user_id": user_id,
            "name": profile["name"],
            "genre": random.choice(GENRES),
            "age": profile["age"],
            "gender": profile["gender"],
            "orientation": profile["orientation"],
            "city": profile.get("city"),
            "state": profile.get("state"),
            "location": profile["location"],
            "bio": profile["bio"],
            "connection_intent": profile["connection_intent"],
            "dating_seriousness": profile.get("dating_seriousness", []),
            "work_style": profile["work_style"],
            "travel_frequency": profile["travel_frequency"],
            "currently_working_on": profile["currently_working_on"],
            "portfolio_url": None,
            "roles": profile["roles"],
            "industries": profile["industries"],
            "photos": photos,
            "prompt_answers": profile["prompt_answers"],
            "icebreakers": icebreakers,
            "voice_tag": None,
            "preferences": {},
            "onboarding_complete": True,
            "is_demo": True,
            "created_at": now,
            "updated_at": now,
        })


async def seed_membership_and_owner():
    """Idempotent: seed membership plans, grandfather tracker rows, promote seed emails to OWNER."""
    # 1. Backfill tier/role/status on legacy users
    await db.users.update_many(
        {"role": {"$exists": False}},
        {"$set": {"role": "USER", "membership_tier": "FREE", "subscription_status": "inactive"}}
    )
    await db.users.update_many(
        {"membership_tier": {"$exists": False}},
        {"$set": {"membership_tier": "FREE"}}
    )
    await db.users.update_many(
        {"subscription_status": {"$exists": False}},
        {"$set": {"subscription_status": "inactive"}}
    )

    # 2. Seed membership plans (upsert-by-id)
    for plan in MEMBERSHIP_PLANS_SEED:
        await db.membership_plans.update_one(
            {"id": plan["id"]},
            {"$set": plan},
            upsert=True,
        )

    # 3. Seed grandfather tracker rows if not present
    for g in GRANDFATHER_GROUPS:
        existing = await db.grandfather_pricing_tracker.find_one({"group_name": g["group_name"]})
        if not existing:
            now = datetime.now(timezone.utc)
            await db.grandfather_pricing_tracker.insert_one({
                **g,
                "current_count": 0,
                "created_at": now,
                "updated_at": now,
            })

    # 4. Promote configured emails to OWNER
    default_owner_emails = ["uitest_1783682806@reelconnection.app"]
    env_emails = os.environ.get("OWNER_SEED_EMAILS", "")
    owner_emails = [
        e.strip().lower()
        for e in (env_emails.split(",") if env_emails else default_owner_emails)
        if e.strip()
    ]
    if owner_emails:
        result = await db.users.update_many(
            {"email": {"$in": owner_emails}, "role": {"$ne": "OWNER"}},
            {"$set": {"role": "OWNER"}}
        )
        if result.modified_count:
            logger.info(f"Promoted {result.modified_count} user(s) to OWNER: {owner_emails}")


async def seed_database():
    """Seed roles, industries, prompts, demo users, and membership plans."""
    roles_count = await db.roles.count_documents({})
    if roles_count == 0:
        await db.roles.insert_many([
            {"id": f"role_{i}", "name": name, "order": i}
            for i, name in enumerate(SEED_ROLES)
        ])

    industries_count = await db.industries.count_documents({})
    if industries_count == 0:
        await db.industries.insert_many([
            {"id": f"industry_{i}", "name": name, "order": i}
            for i, name in enumerate(SEED_INDUSTRIES)
        ])

    prompts_count = await db.prompts.count_documents({})
    if prompts_count < len(SEED_PROMPTS):
        await db.prompts.delete_many({})
        await db.prompts.insert_many([{**p, "order": i} for i, p in enumerate(SEED_PROMPTS)])

    # Seed demo users if empty or if any are missing state/connection_intent
    demo_count = await db.users.count_documents({"is_demo": True})
    needs_reseed = demo_count > 0 and await db.profiles.count_documents(
        {"is_demo": True, "$or": [
            {"state": {"$exists": False}},
            {"state": {"$nin": ALLOWED_STATE_CODES}},
            {"connection_intent": {"$exists": False}},
        ]}
    ) > 0
    if needs_reseed:
        logger.info("Demo users need migration — wiping and re-seeding.")
        demo_users = await db.users.find({"is_demo": True}, {"_id": 0, "user_id": 1}).to_list(10000)
        demo_ids = [u["user_id"] for u in demo_users]
        await db.users.delete_many({"is_demo": True})
        await db.profiles.delete_many({"is_demo": True})
        await db.likes.delete_many({"$or": [{"liker_id": {"$in": demo_ids}}, {"liked_id": {"$in": demo_ids}}]})
        await db.matches.delete_many({"$or": [{"user1_id": {"$in": demo_ids}}, {"user2_id": {"$in": demo_ids}}]})
        demo_count = 0

    if demo_count == 0:
        await seed_demo_users()

    # Seed membership plans + grandfather tracker + first owner
    await seed_membership_and_owner()

    # Migrate legacy relationship_intent -> connection_intent/dating_seriousness
    async for doc in db.profiles.find(
        {"relationship_intent": {"$exists": True}},
        {"_id": 0, "user_id": 1, "relationship_intent": 1, "connection_intent": 1}
    ):
        old = doc.get("relationship_intent")
        seriousness = old if isinstance(old, list) else ([old] if old else [])
        updates: Dict[str, Any] = {"dating_seriousness": seriousness}
        if not doc.get("connection_intent"):
            updates["connection_intent"] = "dating"
        await db.profiles.update_one(
            {"user_id": doc["user_id"]},
            {"$set": updates, "$unset": {"relationship_intent": ""}}
        )
