# Project: VoiceDine AI — Restaurant Voice Call Center

*Last synchronized: `2026-11-28`*

## Architecture
- **Backend**: FastAPI, SQLAlchemy (SQLite in WAL mode locally / PostgreSQL 16 in Docker), Redis Pub/Sub (with FakeRedis fallback), Pydantic v2 schemas, JWT auth with RBAC (`require_role` + `enforce_restaurant_scope`) and venue-scoped demo session tokens, OpenAI/Groq LLM + Groq `whisper-large-v3-turbo` STT fallback + deterministic Egyptian Arabic (`ar-EG`) fallback, **Hybrid Menu RAG** (`menu_rag.py` — NumPy subword/culinary vectors + BM25 + RapidFuzz RRF), `OrderedDict` LRU neural TTS (`Edge-TTS` / `ElevenLabs`), and Local POS connector.
- **Frontend**: Next.js 14 (App Router), React, Tailwind CSS, Lucide icons, Web Speech API (`420ms` post-`isFinal` debounce) + `MediaRecorder` fallback / streaming WebSocket voice client with server-side `barge_in`, typed fallback, live `ai_notes`/RAG menu editor, and `VenueProvider` context.
- **AST Knowledge Graph**: Graphify CLI (`graphify-out/`).

## Feature Inventory
| # | Feature | Description | Milestone | Source |
|---|---------|-------------|-----------|--------|
| 1 | Demo Session Token Issuance | Dedicated `POST /api/v1/auth/demo-session` issuing 30-min JWT scoped to active restaurant | M1 | survey_1 (R1) |
| 2 | WebSocket & Fallback Token Validation | Enforce demo session / Owner JWT & `restaurant_id` verification on `/voice/ws`, `/voice/chat`, and `/kds/ws` | M1 | survey_1 (R1) |
| 3 | Purge Auth Bypasses | Remove `"demo-token"` bypass and silent unauthenticated admin fallback from `security.py` | M1 | survey_1 (R1) |
| 4 | Deployment Configuration Protection | Enforce `DEBUG=False` and `ALLOW_DEMO_AUTH=False` in `hosted_demo` mode; remove static passwords from `docker-compose.yml` | M1 | survey_1 (R1) |
| 5 | Truthful Model Readiness Endpoint | Accurately compute model readiness in `/voice/ai-status` without leaking API keys or secrets | M1 | survey_1 (R1) |
| 6 | Telephony Boundary Enforcement | Browser-first telephony simulator without inbound Twilio/SIP webhooks | M1 | survey_1 (R1) |
| 7 | Strict Restaurant Tax Resolution | Retrieve tax rate strictly from restaurant DB record (`14%` VAT); eliminate silent `0.0875` fallback | M2 | survey_2 (R2) |
| 8 | Database-Driven Price & Modifier Resolution | Resolve item, size variant, and modifier prices strictly from DB records; reject price overrides & invalid options | M2 | survey_2 (R2) |
| 9 | Decimal Money Arithmetic | Use `decimal.Decimal` with `ROUND_HALF_UP` for subtotals, delivery fees, discounts, taxes, and totals in `OrderEngine` | M2 | survey_2 (R2) |
| 10 | Pre-Broadcast Order Persistence | Commit DB transaction (`await self.db.commit()`) before publishing KDS events (`publish_kds_event`) | M3 | survey_2 (R4) |
| 11 | Recoverable KDS State Snapshot | Send open ticket snapshot over WebSocket on connect and upon `{"type": "reload"}`; HTTP snapshot endpoint | M3 | survey_2 (R4) |
| 12 | Frontend KDS Ticket Deduplication | Deduplicate open tickets by ID/order_number in `frontend/src/app/orders/page.tsx` on reconnect/snapshot | M3 | survey_2 (R4) |
| 13 | Disable Fake Stripe Payment Link | Disable `POST /orders/{order_id}/send-payment-link` with HTTP 400; remove SMS Link buttons in KDS and live-calls UI | M3 | survey_2 (R2) |
| 14 | Truthful Payment Display | Display payment method as Pay at Pickup / Cash on Delivery (`الدفع عند الاستلام [محاكاة - لا يتم تحصيل دفع]`) | M3 | survey_2 (R2) |
| 15 | Streamlined Active Navigation | Focus frontend dashboard strictly on active views: `/`, `/live-calls`, `/orders`, `/calls`, and `/menu` | M3 | survey_2 (R2) |
| 16 | Visible Simulated Badges | Display visible simulated badges on KDS header, ticket payment method, and staff escalation | M3 | survey_2 (R2) |
| 17 | Honest Voice AI Persona | System prompt truthfully identifies as VoiceDine AI voice assistant in Egyptian Arabic | M4 | survey_3 (R3) |
| 18 | Honest Staff Escalation Flow | Route staff handoff requests to visible operator/KDS escalation ticket without claiming to dial a phone | M4 | survey_3 (R3) |
| 19 | Allergen Grounding & Limitation Disclaimer | Check menu allergens strictly from DB; when missing/uncertain, provide explicit disclaimer and offer escalation | M4 | survey_3 (R3) |
| 20 | Voice Resumption & Duplicate Order Prevention | Support `call_id` resumption on `/voice/ws`; make draft creation and confirmation idempotent | M4 | survey_3 (R3) |
| 21 | Browser Turn Latency Tracking | Measure browser turn latency with `performance.now()`; render `<700ms` SLA pill | M4 | survey_3 (R4) |
| 22 | Dynamic VenuePresentation in AppShell | Display active venue name, currency (`EGP`), `14% VAT`, and status from `VenueProvider` | M4 | survey_3 (R4) |
| 23 | Start Demo Flow & UX Controls | Hands-free mic, acoustic echo shield, barge-in interruption, typed fallback, 1-click reset, and live thermal receipt | M4 | survey_3 (R4) |
| 24 | Mandatory Fulfillment & Confirmation Guard | Require pickup vs. delivery choice + delivery address before confirming, write `delivery_address` to DB/invoice/KDS, and enforce post-LLM server-side confirmation (`_reconcile_confirmation_after_llm`) | M5 | user_update |
| 25 | Realistic Syrian Shawarma & Grill Menu Data | Seed **شاورما أبو أنس السوري** with 24 items across 6 categories, size variants, allergens, KDS stations, `default_delivery_fee=25.0`, `ai_notes`, and `إضافات وتعديلات` (7 modifier options) in `restaurant_ai.db` & `backend/seed.py` | M6 | user_update |
| 26 | Hybrid Menu RAG & Per-Item `ai_notes` | `backend/app/ai/menu_rag.py` (NumPy subword + culinary concept vectors + BM25 + RapidFuzz via RRF with 30s freshness TTL), `search_menu` tool (`15` in `RESTAURANT_TOOLS` / `8` in `ACTIVE_VOICE_TOOLS`), compact `< 1,450`-char static prompt, `GET .../menu/rag-search`, `PATCH .../menu/items/{item_id}`, and live `ai_notes` editor + RAG search bar in `/menu` | M7 | CR-06 |
| 27 | P0/P1 Production Hardening | Per-turn isolated `AsyncSessionLocal()` with barge-in rollback + `anyio.CancelScope(shield=True)` disconnect cleanup (`ABANDONED`/`COMPLETED`) + `22s` silence watchdog, mid-turn failover idempotency, `DEMO_USER` RBAC lockdown (`require_role` + `enforce_restaurant_scope`), authenticated `/voice/caller-lookup`, trusted-proxy `X-Forwarded-For`, `Permissions-Policy: microphone=(self)`, deterministic `delivery_fee` (`25 EGP`) & `discount_amount`, Groq `whisper-large-v3-turbo` STT fallback, `OrderedDict` LRU TTS cache + startup filler pre-warm + `#1005`/fractional EGP TTS normalization, and `420ms` post-`isFinal` debounce + server-side `barge_in` + `MediaRecorder` fallback | M8 | CR-07 |
| 28 | Live Invoice Registration, Spoken Add-Ons & KDS `ACCEPTED` Dispatch | Empty-cart ground truth + `_reconcile_unregistered_items_after_llm`, spoken add-on normalization (`"بس يزود جبنة"` ➔ `"زيادة جبنة"`) & deterministic extraction printed under each item on POS receipt & KDS, `ACCEPTED` KDS prep column + `ORDER_ACCEPTED` Pub/Sub + logged-in Owner WS auth + 1-click KDS bump (`ACCEPTED` ➔ `READY` ➔ `COMPLETED`) | M9 | CR-08 |

## Milestones
| # | Name | Scope | Dependencies | Status |
|---|------|-------|-------------|--------|
| 1 | M1: Demo Session Security & Deployment Protection | `security.py`, `config.py`, `auth.py`, `voice.py`, `orders.py`, `docker-compose.yml` | none | DONE |
| 2 | M2: Server-Side Price & Tax Integrity | `order_engine.py`, `menu.py`, `order.py`, `tools.py` | none | DONE |
| 3 | M3: KDS Persistence, Snapshot & Streamlined UI | `order_engine.py`, `orders.py`, `orders/page.tsx`, `api.ts` | M1, M2 | DONE |
| 4 | M4: Voice Flow, Fallback, Honest Escalation & Venue Presentation | `prompt_builder.py`, `orchestrator.py`, `voice.py`, `AppShell.tsx`, `live-calls/page.tsx`, `calls/page.tsx` | M1, M2 | DONE |
| 5 | M5: Fulfillment Address Enforcement, Post-LLM Reconciliation & Demo Packaging | `order.py`, `database.py`, `order_engine.py`, `orchestrator.py`, `tools.py`, `prompt_builder.py`, `live-calls/page.tsx`, `orders/page.tsx`, `seed.py`, `README.md`, `.dockerignore` | M1–M4 | DONE |
| 6 | M6: Realistic Multi-Category Menu Population & Seed Sync | `backend/seed.py`, `backend/restaurant_ai.db`, `README.md`, `PROJECT.md`, `REQUIREMENTS.md` | M5 | DONE |
| 7 | M7: Hybrid Menu RAG & Per-Item `ai_notes` | `menu_rag.py`, `tools.py`, `prompt_builder.py`, `orchestrator.py`, `menus.py`, `menu.py`, `menu/page.tsx`, `seed.py`, `test_menu_rag.py` | M6 | DONE |
| 8 | M8: Architectural Audit P0/P1 Production Hardening | `voice.py`, `orchestrator.py`, `security.py`, `main.py`, `order_engine.py`, `restaurant.py`, `tts_service.py`, `live-calls/page.tsx`, `test_audit_remediation.py` | M7 | DONE |
| 9 | M9: Live Invoice Registration, Spoken Item Add-Ons & KDS `ACCEPTED` Dispatch | `orchestrator.py`, `arabic_speech_normalizer.py`, `order_engine.py`, `orders.py`, `live-calls/page.tsx`, `orders/page.tsx`, `test_audit_remediation.py`, `requirements.txt`, `docker-compose.yml`, `Makefile`, `run.ps1`, docs | M8 | DONE |

## Interface Contracts

### Demo Session & Owner Auth ↔ Voice & KDS WebSockets
- `POST /api/v1/auth/demo-session`:
  - Request: `{ "restaurant_id": "<uuid>" }` (optional, defaults to active restaurant slug)
  - Response: `{ "access_token": "<jwt>", "token_type": "bearer", "expires_in": 1800, "restaurant_id": "<uuid>", "restaurant_name": "<name>", "currency": "EGP" }`
- Token validation & RBAC (`security.py`):
  - `require_role(...)` and `enforce_restaurant_scope(...)` lock down `DEMO_USER` permissions on mutating/admin routes and enforce tenant/restaurant scoping.
  - `/api/v1/voice/caller-lookup` requires valid JWT auth.
  - `/api/v1/orders/kds/ws` accepts both demo-session tokens and logged-in `RESTAURANT_OWNER` JWTs scoped to the requested `restaurant_id`.
  - Missing/invalid/mismatched tokens receive `{"type": "error", "message": "..."}` and close with WS code `1008`.

### Hybrid Menu RAG & `ai_notes` ↔ Orchestrator & `/menu` UI
- `backend/app/ai/menu_rag.py`:
  - Combines NumPy subword + culinary concept vectors, BM25, and RapidFuzz via Reciprocal Rank Fusion (RRF) with a `30s` freshness TTL cache per restaurant.
  - Exposed to the AI via `search_menu` (`15` total tools in `RESTAURANT_TOOLS`, `8` active tools in `ACTIVE_VOICE_TOOLS`) while keeping the static system prompt under `1,450` chars.
  - Exposed over HTTP via `GET /api/v1/restaurants/{id}/menu/rag-search` and editable per-item `ai_notes` via `PATCH /api/v1/restaurants/{id}/menu/items/{item_id}`.

### OrderEngine ↔ Fulfillment, Delivery Fee & KDS State Persistence
- Methods: `OrderEngine.create_draft(...)`, `OrderEngine.add_item(...)`, `OrderEngine.update_fulfillment(...)`, `OrderEngine.confirm_order(...)`, `OrderEngine.list_open_kds_orders(restaurant_id)`.
- Deterministically computes `delivery_fee` from `Restaurant.default_delivery_fee` (`25.0` EGP for delivery, `0.0` for pickup), `discount_amount`, `subtotal`, `tax_amount` (`14%` VAT), and `total_amount` with `Decimal` (`ROUND_HALF_UP`).
- Persists `delivery_address` on `orders` and spoken add-on notes (`special_instructions`) on each `order_items` row, rendering both on the Live Thermal Receipt and KDS cards/print modal.
- `await self.db.commit()` runs before `publish_kds_event("ORDER_ACCEPTED", ...)` so KDS tickets land immediately in the `ACCEPTED` prep column for 1-click bump (`ACCEPTED` ➔ `READY` ➔ `COMPLETED`).

### Voice Flow ↔ Session Isolation, Reconciliation & Barge-In
- `WS /api/v1/voice/ws` allocates an isolated `AsyncSessionLocal()` per voice turn (rolling back cleanly on `barge_in`), guards disconnect cleanup (`ABANDONED` / `COMPLETED`) inside `anyio.CancelScope(shield=True)`, runs a `22s` silence watchdog, and supports Groq `whisper-large-v3-turbo` fallback for `MediaRecorder` audio chunks.
- Post-LLM reconcilers enforce empty-cart ground truth, `_reconcile_unregistered_items_after_llm` (catching any spoken dish + normalized add-on note like `"بس يزود جبنة"` ➔ `"زيادة جبنة"` missed by the LLM), mid-turn failover idempotency, and `_reconcile_confirmation_after_llm`.
- Escalation tool `escalate_to_human(reason, priority)` registers an in-app escalation ticket and responds truthfully without claiming to dial a phone.

## Code Layout
- Backend Auth & Security: `backend/app/core/security.py`, `backend/app/api/v1/auth.py`, `backend/app/core/config.py`, `backend/app/main.py`
- Backend Order Engine & Pricing: `backend/app/services/order_engine.py`, `backend/app/models/order.py`, `backend/app/models/restaurant.py`, `backend/app/schemas/order.py`
- Backend Hybrid RAG & Voice Streaming: `backend/app/api/v1/voice.py`, `backend/app/ai/menu_rag.py`, `backend/app/ai/tools.py`, `backend/app/ai/prompt_builder.py`, `backend/app/ai/orchestrator.py`, `backend/app/services/tts_service.py`, `backend/app/services/arabic_speech_normalizer.py`
- Backend KDS, Menus & POS: `backend/app/api/v1/orders.py`, `backend/app/api/v1/menus.py`, `backend/app/core/pubsub.py`, `backend/app/integrations/`
- Backend Initializer & Verification Suites: `backend/seed.py`, `backend/test_audit_remediation.py`, `backend/test_menu_rag.py`
- Frontend Layout & Context: `frontend/src/components/layout/AppShell.tsx`, `frontend/src/components/venue/VenueProvider.tsx`
- Frontend Pages: `frontend/src/app/page.tsx`, `frontend/src/app/live-calls/page.tsx`, `frontend/src/app/orders/page.tsx`, `frontend/src/app/calls/page.tsx`, `frontend/src/app/menu/page.tsx`
- Frontend API Client: `frontend/src/lib/api.ts`, `frontend/src/lib/currency.ts`
