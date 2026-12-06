# VoiceDine AI — Requirements Gathering & Specification Document

**Project:** VoiceDine AI — Autonomous Restaurant Voice Call Center & KDS Platform  
**Repository:** VoiceDine AI (FastAPI + Next.js 14)  
**Framework:** 7-Step Structured Requirements Gathering Process  
**Baseline Date:** `2026-11-28`

This document captures the complete business, functional, non-functional, prioritization, validation, and traceability requirements for **VoiceDine AI**, aligned with the active implementation across milestones `M1`–`M9`.

---

## 1. Identify Stakeholders

### Stakeholder Directory & Influence/Interest Map

| Stakeholder | Category | Role in VoiceDine | Influence | Interest | Primary Expectations & Potential Conflicts |
| :--- | :--- | :--- | :---: | :---: | :--- |
| **Restaurant Owner / Operator** | Internal (Business Owner) | Sponsors deployment, configures venues/menus/`ai_notes`, monitors KPIs & revenue | High | High | Wants zero missed phone orders, accurate EGP pricing (`14%` VAT + `25 EGP` delivery fee), accurate delivery addresses and spoken add-on notes on invoices, strict RBAC, and zero fake payment claims. |
| **Kitchen Staff / Line Cooks & Expo** | Internal (Operations) | Uses `/orders` KDS bump screens & thermal kitchen tickets | High | High | Needs instant `ORDER_ACCEPTED` ticket arrival in the `ACCEPTED` prep column, 1-click bumping (`ACCEPTED` ➔ `READY` ➔ `COMPLETED`), clear station routing (Grill/Fryer/Sushi/Bar), item add-on notes, prep timers, and delivery/pickup visibility. |
| **Front-Desk / Call Operator** | Internal (Support) | Handles escalated calls (`MANUAL_REVIEW`), allergen edge cases, and manual confirmation overrides | Medium | High | Needs truthful human handoff notifications and clear escalation reasons on KDS without fake phone-transfer claims. |
| **Engineering / Developer Team** | Internal (Delivery) | Maintains FastAPI backend, Hybrid Menu RAG, AIOrchestrator, Next.js frontend, and Docker/local packaging | High | High | Needs clean tenant isolation, per-turn DB session isolation, deterministic state machine, testable schema contracts, and maintainable AST/code boundaries. |
| **Restaurant Customer (Caller)** | External (End User) | Calls via `/live-calls` handset using Egyptian Arabic (`ar-EG`) or English | High | Medium | Expects natural, fast (`<700ms` target), polite Egyptian voice interaction, accurate item/modifier/add-on capture, no hallucinations, resilient STT, and responsive barge-in support. |
| **External Model & Voice Providers** | External (Vendors) | OpenAI / Groq LLM & `whisper-large-v3-turbo` STT APIs, Edge-TTS / ElevenLabs neural speech, Local POS Connector | Medium | Low | Rate limits (HTTP 429) or schema mismatches must never break active customer calls or duplicate tool writes (requires idempotent failover + deterministic fallback). |

**Alignment Conflicts Identified Early:**
- *Speed vs. Accuracy & Menu Scale*: Callers want fast voice replies (`<700ms` turn start) while menus grow with detailed preparation notes. Resolved via **Hybrid Menu RAG** (`menu_rag.py` keeping static prompt `< 1,450` chars), streaming clause chunking, `OrderedDict` LRU TTS cache + pre-warmed fillers, and server-side item/confirmation reconcilers.
- *Demo Realism vs. Financial/Telephony Honesty*: Demo showcases must feel authentic without faking live credit-card charges or real PSTN dialing. Resolved by disabling Stripe SMS links (`HTTP 400`), explicitly labeling `[SIMULATED - NO PAYMENT TAKEN]`, and registering escalations cleanly in-app.

---

## 2. Plan the Approach

### Project Objectives
1. Eliminate missed restaurant phone orders using an autonomous, honest, Egyptian Arabic (`ar-EG`) & English voice ordering assistant backed by Hybrid Menu RAG.
2. Guarantee **zero price, menu, allergen, item-registration, or confirmation hallucination** through strict backend tool calling, empty-cart ground truth, post-LLM reconcilers, and deterministic state transitions.
3. Provide a production-hardened, self-contained local demo and Docker-ready SaaS platform spanning voice ordering (`/live-calls`), live kitchen operations (`/orders`), call analytics (`/`, `/calls`), and live menu / `ai_notes` / RAG management (`/menu`).

### High-Level Scope & Milestones
- **M1 — Security & Multi-Tenant Isolation:** Venue-scoped JWT authentication (`POST /api/v1/auth/demo-session`, `/login`, `/register`), WebSocket token enforcement, and HTTP security headers (`SecurityAndTimingMiddleware`).
- **M2 — Server-Side Pricing & Tax Integrity:** DB-resolved item/size/modifier prices, `Decimal` (`ROUND_HALF_UP`) math, and mandatory restaurant-level `14%` VAT in `EGP`.
- **M3 — Real-Time KDS & Streamlined Operations UI:** Redis Pub/Sub event broadcasting (`publish_kds_event`), KDS WebSocket snapshot recovery, ticket deduplication, and thermal receipt printing.
- **M4 — Bilingual Streaming Voice & Honest Persona:** WebSocket streaming (`WS /api/v1/voice/ws`), Arabic phonetic/quantity normalization, barge-in interruption, Caller CRM memory, and deterministic fallback engine.
- **M5 — Fulfillment Enforcement & Local Demo Packaging:** Mandatory pickup vs. delivery + delivery address collection prior to order confirmation, post-LLM confirmation reconciliation, and cleaned deployment artifacts.
- **M6 — Realistic Multi-Category Menu Population:** 24-item Syrian Shawarma & Grill menu (`شاورما أبو أنس السوري`) across 6 categories with size variants, 7 modifiers, allergens, and KDS stations.
- **M7 — Hybrid Menu RAG & Per-Item `ai_notes`:** NumPy subword + culinary concept vectors + BM25 + RapidFuzz via RRF (`menu_rag.py`) with 30s TTL, `search_menu` tool, compact `< 1,450`-char static prompt, `/menu` live `ai_notes` editor & RAG search bar.
- **M8 — Architectural Audit P0/P1 Production Hardening:** Per-turn isolated `AsyncSessionLocal()` with barge-in rollback, `anyio.CancelScope(shield=True)` disconnect cleanup, `22s` silence watchdog, mid-turn failover idempotency, `DEMO_USER` RBAC lockdown, deterministic `delivery_fee` (`25 EGP`) & `discount_amount`, Groq `whisper-large-v3-turbo` fallback, `OrderedDict` LRU TTS cache + Arabic `#1005`/fractional EGP normalization, and `420ms` post-`isFinal` debounce + `MediaRecorder` fallback.
- **M9 — Live Invoice Registration, Spoken Item Add-Ons & KDS `ACCEPTED` Dispatch:** Empty-cart ground truth + `_reconcile_unregistered_items_after_llm`, spoken add-on normalization (`"بس يزود جبنة"` ➔ `"زيادة جبنة"`) printed on POS receipt & KDS, `ACCEPTED` KDS prep column + `ORDER_ACCEPTED` Pub/Sub + logged-in Owner WS auth + 1-click KDS bump (`ACCEPTED` ➔ `READY` ➔ `COMPLETED`).

---

## 3. Conduct Elicitation (Business Needs & Problems Solved)

| Underlying Business Problem | Core Business Need | System Capability Required |
| :--- | :--- | :--- |
| Customers hang up when lines are busy during peak dining hours | Immediate, concurrent answering in natural Egyptian colloquial Arabic | Full-duplex WebSocket voice pipeline with neural `ar-EG` TTS, Groq STT fallback, and deterministic offline fallback |
| Full menus bloat LLM system prompts and raise latency/token costs | Retrieve only relevant dishes, allergens, and chef `ai_notes` on demand | Hybrid Menu RAG (`menu_rag.py` — NumPy + BM25 + RapidFuzz RRF, 30s TTL) + `search_menu` tool + compact `< 1,450`-char prompt |
| LLMs sometimes verbally acknowledge dishes or claim orders are confirmed without mutating DB state | 100% trustworthy live invoice & kitchen dispatch | Empty-cart ground truth, `_reconcile_unregistered_items_after_llm`, spoken add-on normalization, and `_reconcile_confirmation_after_llm` |
| Delivery drivers & kitchen lack customer fulfillment details, fees, or item add-on requests on tickets | Capture pickup vs. delivery + address, deterministic `25 EGP` delivery fee, and per-item add-on notes (`زيادة جبنة`) | Enforce fulfillment check before confirmation, compute delivery fee in `OrderEngine`, and dispatch `ORDER_ACCEPTED` directly into KDS `ACCEPTED` column |
| Concurrent WS interrupts, dropped calls, or demo-role misuse risk corrupting sessions or leaking tenant data | Strict session isolation, clean disconnect persistence, and RBAC | Per-turn `AsyncSessionLocal()` + barge-in rollback, `anyio.CancelScope(shield=True)`, `22s` watchdog, `DEMO_USER` RBAC lockdown (`require_role` + `enforce_restaurant_scope`) |

---

## 4. Document Observations & Findings

### A. Functional Requirements (`FR`)

| ID | Category | Requirement Description |
| :--- | :--- | :--- |
| **FR-01** | Auth, RBAC & Multi-Tenancy | The system shall authenticate operators (`/auth/login`, `/register`) and issue 30-minute venue-scoped demo JWTs (`/auth/demo-session`), enforcing `require_role`, `enforce_restaurant_scope`, `DEMO_USER` RBAC lockdown, authenticated `/voice/caller-lookup`, and tenant/restaurant isolation across all APIs and WebSockets (including logged-in Owner WS auth on `/orders/kds/ws`). |
| **FR-02** | Conversational Ordering & Spoken Add-Ons | The AI orchestrator shall understand Egyptian Arabic and English requests—including quantities (*"خمسة"*, *"٥"*, *"5"*), sizes, paid add-ons, removals (*"بدون ..."*), and colloquial item add-on notes (*"بس يزود جبنة"* ➔ `"زيادة جبنة"`)—mutating orders strictly via approved tools (`15` in `RESTAURANT_TOOLS`, `8` in `ACTIVE_VOICE_TOOLS`) backed by empty-cart ground truth and `_reconcile_unregistered_items_after_llm`. |
| **FR-03** | Hybrid Menu RAG, `ai_notes` & 86'ing | `backend/app/ai/menu_rag.py` shall retrieve menu items using NumPy subword/culinary vectors + BM25 + RapidFuzz via RRF (30s TTL) for `search_menu` and `GET .../menu/rag-search`; operators shall edit `ai_notes` live (`PATCH .../menu/items/{item_id}`) and toggle availability (`ITEM_86D` broadcast) in `/menu`. |
| **FR-04** | Pricing, Delivery Fee & Tax Integrity | `OrderEngine` shall compute all item/size/modifier prices, deterministic `delivery_fee` (`Restaurant.default_delivery_fee`, `25.0` EGP for delivery), `discount_amount`, and restaurant `tax_rate` (`14%` VAT) strictly from DB records using `Decimal` (`ROUND_HALF_UP`). |
| **FR-05** | Mandatory Fulfillment & Address Capture | Before confirming any non-empty order, the AI shall ask whether the caller wants restaurant pickup (`استلام من المطعم`) or delivery (`توصيل دليفري`) and require a detailed delivery address for delivery orders (`set_order_fulfillment` / `OrderEngine.update_fulfillment`). |
| **FR-06** | Invoice & KDS Detail Display | The system shall store `delivery_address` on `Order` and normalized spoken add-on notes (`special_instructions`) on each `OrderItem`, rendering both prominently on the Live Thermal POS Receipt (`/live-calls`), KDS cards, and thermal print modal (`/orders`). |
| **FR-07** | Post-LLM Confirmation Reconciliation | If the caller explicitly requests confirmation or the LLM verbally claims confirmation while the order remains `DRAFT`, `_reconcile_confirmation_after_llm` shall either execute `confirm_and_submit_order` (when fulfillment is complete) or block and prompt for pickup/delivery address. |
| **FR-08** | Order Lifecycle & Cancellation | `OrderEngine` shall enforce `VALID_TRANSITIONS` (`DRAFT` ➔ `PENDING_CONFIRMATION` ➔ `CONFIRMED` ➔ `SENT_TO_POS` ➔ `ACCEPTED` ➔ `PREPARING` ➔ `READY` ➔ `COMPLETED`) and evaluate cancellation windows (`CancellationEngine`). |
| **FR-09** | Real-Time KDS, `ACCEPTED` Column & Snapshot Recovery | `OrderEngine` shall commit DB writes prior to publishing `ORDER_ACCEPTED` via `publish_kds_event`, route confirmed orders directly to the `ACCEPTED` prep column on `/orders` with 1-click bump (`ACCEPTED` ➔ `READY` ➔ `COMPLETED`), and support open-ticket snapshot recovery on connect or `reload`. |
| **FR-10** | Allergen Safety & Staff Escalation | When unlisted allergies or cross-contamination are asked about, or when human help is requested, the AI shall state the explicit limitation disclaimer, avoid adding dishes, and create an `Escalation` ticket (`MANUAL_REVIEW`) via `escalate_to_human`. |
| **FR-11** | Caller CRM Memory | On authenticated incoming phone lookup (`/api/v1/voice/caller-lookup` or `initialize`), the system shall look up prior tenant-scoped orders/CRM profiles to greet returning callers with favorite items and allergen alerts. |
| **FR-12** | Analytics & Call History | `/calls` and `/` shall display call logs (including accurately closed `COMPLETED` and `ABANDONED` sessions), transcripts (`/api/v1/calls/{id}/transcript`), containment rate, order volume, revenue in `EGP`, and call duration metrics (`/api/v1/analytics/dashboard`). |

### B. Non-Functional Requirements (`NFR`)

| ID | Quality Attribute | Requirement Target |
| :--- | :--- | :--- |
| **NFR-01** | Streaming Voice Latency & TTS Quality | Sub-`700ms` target to first clause/audio response via compact `< 1,450`-char static prompt, WebSocket clause chunking, `OrderedDict` LRU TTS cache, startup filler pre-warm, and Arabic `#1005`/fractional EGP TTS normalization. |
| **NFR-02** | Resilience, Idempotency & Fallbacks | Mid-turn failover idempotency preventing duplicate tool mutations; seamless fallback across OpenAI/Groq LLMs, Groq `whisper-large-v3-turbo` STT (`MediaRecorder` fallback), deterministic Arabic `_process_fallback_turn`, and FakeRedis when Redis is unavailable. |
| **NFR-03** | Security & Privacy | HTTP security headers including `Permissions-Policy: microphone=(self)`, trusted-proxy `X-Forwarded-For` IP resolution, `DEMO_USER` RBAC lockdown, rate limiting (`auth.py`, `voice.py`), zero secrets in frontend bundles or `/voice/ai-status`, and Pydantic string sanitization (`SanitizedStr`). |
| **NFR-04** | Audio UX, Barge-In & Session Lifecycle | `420ms` post-`isFinal` debounce, browser echo suppression (`isSelfEcho`), server-side `barge_in` with per-turn DB rollback, `22s` silence watchdog, and `anyio.CancelScope(shield=True)` disconnect cleanup. |
| **NFR-05** | Concurrency & Persistence | Per-turn isolated `AsyncSessionLocal()` in WS sessions; SQLite `WAL` mode (`busy_timeout=5000`) locally and PostgreSQL 16 connection pooling (`pool_size=20`, `max_overflow=10`) in Docker; idempotent draft creation, confirmation, and seeding (`seed.py`). |
| **NFR-06** | Deployment & Packaging Readiness | 1-command local demo execution (`run.ps1`), `Makefile` targets (`up`, `build`, `test`, `tsc`, `graphify`), pinned `numpy`/`rapidfuzz`/`anyio` in `backend/requirements.txt`, and Groq/OpenAI-parameterized `docker-compose.yml` (`DEBUG=false`, `ALLOW_DEMO_AUTH=false`). |

### C. Absolute Project Constraints (`CON`)

| ID | Constraint | Enforcement in Project |
| :--- | :--- | :--- |
| **CON-01** | Zero API Keys in Frontend | OpenAI, Groq, ElevenLabs, and JWT secrets remain strictly in `backend/.env`; no credential input modals exist in the UI. |
| **CON-02** | Zero Payment Card Capture Over Voice | PCI-compliant boundary: payment methods are strictly `PAY_AT_PICKUP`, `CASH`, or `CARD_ON_DELIVERY`; `/orders/{id}/send-payment-link` returns `HTTP 400`. |
| **CON-03** | Honest AI Identity | Prompt builder (`sanitize_voice_greeting`, `build_system_prompt`) strictly forbids human impersonation (e.g., legacy *"معاك محمد"* claims). |
| **CON-04** | No Unsolicited Address Mutation After Confirmation | Once an order leaves `DRAFT`/`PENDING_CONFIRMATION`, conversational chatter must never overwrite its saved `order_type` or `delivery_address`. |
| **CON-05** | Local Currency, Delivery Fee & Tax Standard | Default demo venue metrics and receipts use Egyptian Pounds (`EGP`), `14%` VAT, and `25.0 EGP` `default_delivery_fee` from DB. |

---

## 5. Analyze and Prioritize (MoSCoW Framework)

| Priority | Classification | Mapped Requirements | Technical Feasibility & Dependencies |
| :---: | :--- | :--- | :--- |
| **M** | **Must Have** | FR-01–FR-10; NFR-02–NFR-05; CON-01–05 | Core production-hardened runtime: RBAC, Hybrid Menu RAG, per-turn isolated DB sessions, empty-cart/item/confirmation reconcilers, `OrderEngine` delivery fees & VAT, and `ORDER_ACCEPTED` KDS dispatch. **Implemented & Verified.** |
| **S** | **Should Have** | FR-11 (Caller CRM), FR-12 (Analytics/Transcripts), NFR-01 (`<700ms` streaming + LRU TTS cache), NFR-04 (`420ms` debounce + `MediaRecorder` Groq STT fallback) | Enhances voice naturalness, reliability across browsers, and operator observability. **Implemented & Verified.** |
| **C** | **Could Have** | NFR-06 (Docker Compose multi-container deployment with PostgreSQL/Redis + parameterized Groq/OpenAI env) | Included via `docker-compose.yml`, `Dockerfile`, `.dockerignore`, `requirements.txt`, and `Makefile`. **Prepared & Synchronized.** |
| **W** | **Won't Have (Current Demo Scope)** | Live Stripe SMS payment links, live Twilio PSTN SIP trunking, external Toast/Square POS webhook writes | Intentionally excluded/stubbed (`HTTP 400` / `[SIMULATED]`) for safe local demo deployment; reference guides retained in `.agents/skills/`. |

---

## 6. Verify and Validate

### Validation Methods Applied
1. **Walkthrough & End-to-End Prototype Reviews:** Verified live Arabic voice & typed chat ordering on `http://localhost:3000/live-calls`, Hybrid RAG + `ai_notes` editing on `http://localhost:3000/menu`, and real-time KDS dispatch on `http://localhost:3000/orders`, including:
   - Hybrid RAG retrieval for colloquial Arabic queries and chef `ai_notes`.
   - Spoken item add-on extraction (*"بس يزود جبنة"* ➔ `"زيادة جبنة"`) rendered under the item on both POS receipt and KDS ticket.
   - Pre-confirmation fulfillment & delivery address capture with `25 EGP` delivery fee + `14%` VAT calculation.
   - Instant `ORDER_ACCEPTED` arrival in the KDS `ACCEPTED` prep column and 1-click bump (`ACCEPTED` ➔ `READY` ➔ `COMPLETED`).
2. **Automated Test & Static Verification Sign-Off:**
   - **`backend/test_audit_remediation.py`**: **`13/13` suites passed** verifying P0/P1 remediations (per-turn DB isolation, barge-in rollback, shielded disconnect cleanup, `DEMO_USER` RBAC lockdown, authenticated `/voice/caller-lookup`, trusted-proxy IP handling, `Permissions-Policy`, deterministic delivery fee & discounts, LRU TTS cache & Arabic normalization, empty-cart ground truth, spoken add-on reconciliation, and `ORDER_ACCEPTED` KDS dispatch + Owner WS auth).
   - **`backend/test_menu_rag.py`**: Passed verifying NumPy + BM25 + RapidFuzz RRF accuracy, `ai_notes` retrieval, 30s freshness TTL invalidation, and `< 1,450`-char static prompt budget.
   - **Frontend TypeScript compilation (`npx tsc --noEmit`)**: Passed with **0 errors**.
   - **Knowledge Graph Sync (`graphify update .`)**: Executed cleanly after code changes; FastAPI boots with **55 total routes** (`49` under `/api/v1`) and idempotent `seed.py` populates all 24 items + `ai_notes` + `default_delivery_fee=25.0`.
3. **Baseline Sign-Off Record:**
   - Verified and synchronized against repository state on **`2026-11-28`**.

---

## 7. Manage Changes

### Baseline Traceability Matrix (Requirements ➔ Implementation)

| Req ID | Primary Backend Modules | Primary Frontend Modules |
| :--- | :--- | :--- |
| **FR-01** | `backend/app/core/security.py`, `backend/app/api/v1/auth.py`, `backend/app/main.py` | `frontend/src/lib/api.ts`, `frontend/src/components/venue/VenueProvider.tsx` |
| **FR-02** | `backend/app/ai/orchestrator.py`, `backend/app/ai/tools.py`, `backend/app/services/arabic_speech_normalizer.py` | `frontend/src/app/live-calls/page.tsx` |
| **FR-03** | `backend/app/ai/menu_rag.py`, `backend/app/api/v1/menus.py`, `backend/app/services/menu_service.py`, `backend/app/models/menu.py` | `frontend/src/app/menu/page.tsx` |
| **FR-04 / FR-08** | `backend/app/services/order_engine.py`, `backend/app/services/cancellation_engine.py`, `backend/app/models/order.py`, `backend/app/models/restaurant.py` | `frontend/src/lib/currency.ts` |
| **FR-05 / FR-06 / FR-07** | `backend/app/ai/prompt_builder.py`, `backend/app/ai/orchestrator.py`, `backend/app/schemas/order.py`, `backend/app/core/database.py` | `frontend/src/app/live-calls/page.tsx`, `frontend/src/app/orders/page.tsx` |
| **FR-09** | `backend/app/core/pubsub.py`, `backend/app/api/v1/orders.py`, `backend/app/services/order_engine.py` | `frontend/src/app/orders/page.tsx` |
| **FR-10** | `backend/app/services/escalation_service.py`, `backend/app/api/v1/escalations.py` | `frontend/src/app/orders/page.tsx`, `frontend/src/app/calls/page.tsx` |
| **FR-11 / FR-12** | `backend/app/ai/orchestrator.py` (`_lookup_caller_crm`), `backend/app/api/v1/voice.py`, `backend/app/api/v1/analytics.py` | `frontend/src/app/page.tsx`, `frontend/src/app/calls/page.tsx`, `frontend/src/app/live-calls/page.tsx` |
| **NFR-01 / NFR-02 / NFR-04** | `backend/app/api/v1/voice.py`, `backend/app/services/tts_service.py`, `backend/app/ai/orchestrator.py`, `backend/app/core/redis.py` | `frontend/src/app/live-calls/page.tsx` |
| **NFR-03 / NFR-05 / NFR-06** | `backend/app/main.py`, `backend/app/core/config.py`, `backend/seed.py`, `backend/requirements.txt`, `backend/Dockerfile`, `backend/.dockerignore` | `frontend/next.config.js`, `frontend/Dockerfile`, `frontend/.dockerignore`, `run.ps1`, `docker-compose.yml`, `Makefile` |

### Formal Change-Control Process & Change Log
All future scope or behavior modifications must follow: **Change Request ➔ Impact Analysis (via Graphify `graphify query/path/explain` + Traceability Matrix) ➔ Implementation ➔ Validation (`make test` + `make tsc`) ➔ Baseline Doc & Graphify Update (`make graphify`)**.

| Change ID | Date | Description of Baseline Change | Affected Files |
| :--- | :--- | :--- | :--- |
| **CR-01** | 2026-11-13 | Streamlined UI & localization: removed Burger Palace branding, US phone numbers, unused pages, and unused code paths. | `frontend/src/app/*`, `backend/app/ai/*`, `backend/restaurant_ai.db` |
| **CR-02** | 2026-11-16 | Enforced pre-confirmation pickup vs. delivery choice and detailed `delivery_address` persistence & rendering on thermal invoices and KDS. | `order.py`, `database.py`, `order_engine.py`, `tools.py`, `prompt_builder.py`, `orchestrator.py`, `live-calls/page.tsx`, `orders/page.tsx` |
| **CR-03** | 2026-11-17 | Added post-LLM server-side confirmation reconciliation (`_reconcile_confirmation_after_llm`) and word-boundary address regex fixes so confirmed orders never stall in `DRAFT` or get overwritten. | `backend/app/ai/orchestrator.py` |
| **CR-04** | 2026-11-17 | Packaged for local demo deployment: removed `backend/tests/`, `populate_realistic_menus.py`, caches; made `seed.py` self-contained; added `.dockerignore` and updated `README.md`, `PROJECT.md`, `Makefile`. | `README.md`, `PROJECT.md`, `Makefile`, `seed.py`, `backend/requirements.txt`, `backend/Dockerfile`, `.dockerignore` |
| **CR-05** | 2026-11-17 | Populated realistic 24-item Syrian Shawarma & Grill menu (6 categories, EGP prices, size variants, `إضافات وتعديلات` 7-option modifier group, allergens, KDS stations) for **شاورما أبو أنس السوري** and synchronized `seed.py` and project docs. | `backend/seed.py`, `backend/restaurant_ai.db`, `README.md`, `PROJECT.md`, `REQUIREMENTS.md` |
| **CR-06** | 2026-11-28 | Implemented **Hybrid Menu RAG** (`menu_rag.py`: NumPy subword/culinary vectors + BM25 + RapidFuzz via RRF with 30s TTL) and per-item `ai_notes`, adding `search_menu` (`15` `RESTAURANT_TOOLS` / `8` `ACTIVE_VOICE_TOOLS`), `< 1,450`-char static prompt, `GET .../menu/rag-search`, `PATCH .../menu/items/{item_id}`, and live `/menu` `ai_notes` editor + RAG search bar. | `menu_rag.py`, `tools.py`, `prompt_builder.py`, `orchestrator.py`, `menus.py`, `menu.py`, `seed.py`, `menu/page.tsx`, `test_menu_rag.py` |
| **CR-07** | 2026-11-28 | Completed **Architectural Audit P0/P1 Production Hardening**: per-turn isolated `AsyncSessionLocal()` with barge-in rollback, `anyio.CancelScope(shield=True)` disconnect cleanup (`ABANDONED`/`COMPLETED`), `22s` silence watchdog, mid-turn failover idempotency, `DEMO_USER` RBAC lockdown (`require_role` + `enforce_restaurant_scope`), authenticated `/voice/caller-lookup`, trusted-proxy `X-Forwarded-For`, `Permissions-Policy: microphone=(self)`, deterministic `delivery_fee` (`25 EGP`) & `discount_amount`, Groq `whisper-large-v3-turbo` fallback, `OrderedDict` LRU TTS cache + filler pre-warm + `#1005`/fractional EGP normalization, and `420ms` post-`isFinal` debounce + server-side `barge_in` + `MediaRecorder` fallback. | `voice.py`, `orchestrator.py`, `security.py`, `main.py`, `order_engine.py`, `restaurant.py`, `tts_service.py`, `live-calls/page.tsx`, `test_audit_remediation.py` |
| **CR-08** | 2026-11-28 | Added **Live Invoice Registration, Spoken Item Add-Ons & KDS `ACCEPTED` Dispatch** (empty-cart ground truth, `_reconcile_unregistered_items_after_llm`, `"بس يزود جبنة"` ➔ `"زيادة جبنة"` extraction on POS receipt & KDS, `ACCEPTED` KDS prep column + `ORDER_ACCEPTED` Pub/Sub + Owner WS auth + 1-click KDS bump) and synchronized packaging/docs (`requirements.txt`, `seed.py`, `docker-compose.yml`, `Makefile`, `run.ps1`, `README.md`, `PROJECT.md`, `REQUIREMENTS.md`). | `orchestrator.py`, `arabic_speech_normalizer.py`, `order_engine.py`, `orders.py`, `live-calls/page.tsx`, `orders/page.tsx`, `requirements.txt`, `seed.py`, `docker-compose.yml`, `Makefile`, `run.ps1`, `README.md`, `PROJECT.md`, `REQUIREMENTS.md` |
