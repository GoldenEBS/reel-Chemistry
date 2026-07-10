# Reel Connection - Product Requirements Document

## Overview
**Reel Connection** (formerly SetMatch) is a niche dating platform for media production professionals and entertainment creatives. Users match on creative profession, lifestyle, and connection intent — not just photos & proximity.

## Connection Intent Tag System (replaced legacy relationship_intent — June 2026)
- `connection_intent` (single, required at onboarding step 1 of 8 "What brings you here?"): dating "Here to Date" #E85D75 · friends "Here for Friends" #4A90D9 · collaborate "Here to Collaborate" #F5A623 · open "Open to Everything" #7B61FF
- `dating_seriousness` (multi-select: Long-term/Short-term/Casual/Figuring it out) — only shown/stored when intent is dating or open; auto-cleared otherwise
- Displayed as colored badge (IntentBadge component) on: own profile (Me hero), Discover cards, match rows, chat header, user profile Lifestyle section
- Changeable anytime from Me tab → confirmation dialog required; `PATCH /api/profile/intent` needs `confirmed: true` when changing an already-set intent (409 otherwise); first-time set needs no confirmation
- Discover filters: primary `connection_intent` + secondary `dating_seriousness` (csv, shown only for dating/open)
- `relationship_intent` fully removed; startup migration maps legacy docs → connection_intent="dating" + seriousness
- Frontend source of truth: `/app/frontend/src/intents.ts`; tests: `/app/backend/tests/test_connection_intent.py` (12 passing)

## Branding Language (core vocab)
- **The Agency** — the discovery feed
- **Cut** — swipe left / pass
- **Call Back** — swipe right / like (fills Call Back list, max 10)
- **Call Sheet** — the page housing Call Backs + Audition
- **Audition** — your top picks (3 slots base, +3 purchasable → 6 max)
- **Rehearsal** — matched chat. 6 distinct chat days unlocks video
- **Call to Set** — in-person date planning with privacy-first midpoint venue

## Geography
Live in 6 states (state-level restriction). City is free-text inside the state.
- PA, TX, GA, CA, NY, IL

## Tech Stack
- Frontend: Expo SDK 54, React Native, Expo Router, TypeScript
- Backend: FastAPI + Motor (MongoDB), bcrypt, httpx
- Design: dark cinematic/editorial with Georgia serif headings + amber `#E97B15` accent

## Core Features (Shipped)
1. **Authentication** — email/password (bcrypt) + Emergent Google OAuth (web)
2. **Favorite Genre** — required at registration; displayed in parentheses next to name everywhere
3. **Onboarding** — 7-step: basics (city+state+gender) → roles → industries → lifestyle → photos → bio/prompts → auto-computed age prefs (±5 from user age, floor 18)
4. **The Agency** — card feed with `Cut` / `Call Back` actions
5. **Call Back list** — automatic from Call Back swipes, max 10
6. **Call Sheet / Audition** — promote from Call Backs into top 3 slots; buy +1 (up to +3). When promoted, the Call Back slot reopens
7. **Rehearsal** — mutual Call Back → match → chat. Polling-based messaging
8. **Rehearsal counter** — 6 distinct chat days → `video_unlocked: true`
9. **Call to Set** — date planning with midpoint venue hint (never reveals exact addresses)
10. **Icebreakers** — backend pool of 12 questions; random 3 endpoint
11. **Voice Tag** — profile field (data + duration)
12. **Safety** — Block, Report (6 reasons)

## Key API Endpoints
- `/api/auth/*` — register (with genre), login, google/session, me, logout
- `/api/roles`, `/industries`, `/prompts`, `/genres`, `/states`, `/icebreakers`, `/icebreakers/random`
- `/api/profile/me` (GET/PUT) — state enforcement; auto age preferences (±5); builds `"city, ST"` location
- `/api/discover` — filtered card feed
- `/api/likes` — Call Back (capped at 10 active), `/api/passes` — Cut
- `/api/callbacks` — Call Back list w/ mutual flag
- `/api/callsheet` (GET/POST/DELETE, POST /buy-slot) — Audition (3 slots + up to 3 purchasable). **MOCKED**: `/buy-slot` bypasses payments (tier system pending)
- `/api/rehearsal/{match_id}` — session count + `video_unlocked` boolean
- `/api/call-to-set/{match_id}/suggest-venue` — state-midpoint hint, no exact addresses
- `/api/call-to-set` (POST, GET by match) — plan date
- `/api/messages`, `/api/matches`, `/api/reports`, `/api/blocks`

## Data Model (MongoDB)
- users, user_sessions, profiles (+ `genre`, `city`, `state`, `icebreakers`, `voice_tag`)
- roles, industries, prompts (seeded on startup)
- likes (now carries `is_pass`, `promoted_to_callsheet`)
- matches, messages
- **call_sheets** — { user_id, picks: [{user_id, added_at}], extra_slots }
- **call_to_sets** — { id, match_id, scheduled_for, venue_name, address, notes, planned_by }
- reports, blocks

## Smart Business Enhancement
**Sponsor-venue midpoint**: Call to Set recommends a neutral halfway point (state-capital midpoint today) and is primed to slot in paid partner venues — a direct revenue lane (venue placement fees) that also serves as a privacy differentiator. Mid-point coordinates computed server-side; neither user's actual address is ever revealed.

## MOCKED / Placeholder Elements
- `/api/callsheet/buy-slot` — adds slot without real payment processing. Response includes `"MOCKED"` note. Real payments (tiers + in-app purchase) to come.
- Sponsor venue in `suggest-venue` response — currently `null`; partnership pipeline pending.

## AI Integrations (LIVE)
- `POST /api/photos/verify` — REAL Gemini Vision verification (gemini-3.5-flash via EMERGENT_LLM_KEY / emergentintegrations). Face photos must clearly show a human face; body photos need 3/4+ body; non-human images rejected with reason. Frontend (onboarding gallery step) shows "Verifying…" overlay, green check badge on pass, removes photo + Alert(reason) on fail; type re-tag triggers re-verify with revert on fail. NOTE: user's own GEMINI_API_KEY (in backend/.env) is dead — Google 403 "project denied access" — do not switch back to it.

## Known Limitations / Pending UI
- ⚠ Icebreaker selector UI in onboarding — backend ready, UI not yet added
- ⚠ Voice tag recorder UI — field exists in profile; record button/player not yet added
- ⚠ Call to Set form inside chat — endpoint ready, UI form not yet wired
- ⚠ Rehearsal session counter badge in chat — endpoint ready, no visual yet
- Google OAuth works on web preview only (no mobile deep-link scheme)

## Deferred (Future)
- Tier system / paid subscriptions
- Push notifications
- Native video chat once Rehearsal unlock triggers
- AI compatibility scoring on role/industry overlap
