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

## Membership / Pricing System (Phase 1 — added June 2026)

**Tiers**: `FREE` · `PLUS` · `PREMIUM` — every user has a `membership_tier` and `subscription_status`
(`active | inactive | cancelled | trialing | past_due`). Access resolves to FREE when subscription
is not active, EXCEPT for OWNER/MODERATOR roles which get `effective_access_tier: PREMIUM` (staff bypass).

**Roles**: `USER` · `MODERATOR` · `OWNER`. Seeded via env var `OWNER_SEED_EMAILS` (comma-separated).
Default owner: `uitest_1783682806@reelconnection.app`.

**Grandfather Plus pricing** — 3 groups tracked in `grandfather_pricing_tracker`:
- `PLUS_FOUNDING_500` — subscribers 1–500 · $7.99/mo · $95.88/yr (lifetime while continuously subscribed)
- `PLUS_SECOND_500` — subscribers 501–1000 · $8.99/mo · $107.88/yr
- `PLUS_STANDARD` — 1001+ · $9.99/mo · $119.88/yr
Premium is $19.99/mo (or $239.88/yr); **no** grandfather groups for Premium.

**Intent lock (7 days)** — Any PATCH `/api/profile/intent` that actually changes the intent (not
first-time selection, not same-intent no-op) sets `intent_locked_until = now + 7d` and rejects
subsequent changes with `429`. Displayed as "Unlocks in Xd" pill in Me tab.

**Default discover filter (like-tags)** — GET `/api/discover` without explicit `connection_intent`
returns profiles matching **your primary intent + "open"**. "Open to Everything" users see everyone.
Bypass with `?include_all_intents=true` (session-only). At the end of the feed the frontend shows an
"End of Feed" screen with buttons: switch to another intent (7-day lock), See everyone (session-only
bypass), No thanks → route to profile.

### New endpoints (Phase 1)
- `GET /api/plans` — public; returns plans + grandfather_tracker + tier_features matrix
- `GET /api/grandfather/status` — public; live seat counts per group
- `GET /api/subscription/me` — auth; returns role, membership_tier, subscription_status, effective_access_tier

### New collections
- `membership_plans` — 9 seed rows (Free + Plus × 6 + Premium × 2)
- `grandfather_pricing_tracker` — 3 seed rows; `current_count` increments only in Phase 2 (Stripe activation)
- `subscriptions` — schema defined, populated in Phase 2

### Frontend surfaces
- `/plans` — full pricing page with founding-price banner, live progress bars, 3 tier cards, "Moderator scheduled" grayed chat-room rows, Subscribe monthly/annual CTAs (Phase 2 will wire Stripe; today they show a "Payments coming soon" alert)
- Me tab — Membership card showing current tier · role · status + tap-to-plans
- Me tab intent selector — disabled with "Unlocks in Xd" pill while locked
- Agency (discover) — end-of-feed CTA offering intent switch / See everyone / go to profile
- API types: `MembershipTier`, `MembershipPlan`, `GrandfatherTracker`, `TierFeatureMatrix`, `SubscriptionSummary`

### Tests (Phase 1)
- `/app/backend/tests/test_phase1_membership.py` — 11 passing tests covering plans catalog, grandfather groups, subscription/me, default intent filter, intent 7-day lock

## Known Limitations / Pending UI
- ⚠ Icebreaker selector UI in onboarding — backend ready, UI not yet added
- ⚠ Voice tag recorder UI — field exists in profile; record button/player not yet added
- ⚠ Call to Set form inside chat — endpoint ready, UI form not yet wired
- ⚠ Rehearsal session counter badge in chat — endpoint ready, no visual yet
- Google OAuth works on web preview only (no mobile deep-link scheme)

## Deferred (Future)
- **Phase 2 — Stripe subscriptions**: 6 SKUs (grandfather founding/second/standard × monthly/annual + Premium × 2), atomic grandfather ledger increment on activation, `locked_in_price` stored on subscription, webhook handling (`checkout.session.completed`, `invoice.paid/payment_failed`, `customer.subscription.*`), upgrade/downgrade/cancel with Plus↔Premium rules (paused grandfather only on Premium **annual** for the first year; missed 3 monthly payments forfeits grandfather; 4-mo lapse hides incoming messages; 6-mo lapse locks account)
- **Phase 3 — Moderator dashboard + Chat rooms + Industry Mixer tab**: chat room CRUD (mod/owner only), statuses draft/scheduled/open/closed/cancelled, categories (Free Community Mixer, Plus Role-Specific, Premium Expert, Premium Opportunity, Intent-Specific), capacity + intent gating, moderator dashboard, Industry Mixer 5th tab (AI-generated pretend couples via Gemini Nano Banana, moderator event-art override)
- Native video chat once Rehearsal unlock triggers
- AI compatibility scoring on role/industry overlap
