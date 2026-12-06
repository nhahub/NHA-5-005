# VoiceDine AI — Autonomous Restaurant Voice Call Center

An autonomous, multi-tenant AI voice call center and Kitchen Display System (KDS) SaaS platform tailored for restaurants (with first-class **Egyptian Arabic (`ar-EG`)** and English conversational support, **EGP** currency, **14% VAT**, and deterministic **25 EGP** delivery fee calculation). Connects restaurant menus via **Hybrid Menu RAG** to a real-time full-duplex AI voice receptionist that takes customized multi-item orders with spoken add-on notes, captures pickup vs. delivery fulfillment and delivery addresses, calculates database-verified totals, enforces deterministic order states, and dispatches tickets live to the POS receipt and kitchen display.

*Last synchronized: `2026-12-03`*

---

## Key Features

1. **Autonomous Bilingual Conversational Ordering (`ar-EG` / `en`) & Hybrid Menu RAG**:
   - **Hybrid Menu RAG (`backend/app/ai/menu_rag.py`)**: Combines NumPy character-ngram subword & culinary concept embeddings, BM25 lexical scoring, and RapidFuzz fuzzy matching via Reciprocal Rank Fusion (RRF) with a 30-second index freshness TTL—keeping the static system prompt compact (`< 1,450` chars) while accurately retrieving dishes and per-item `ai_notes`.
   - Understands Arabic quantities (*"خمسة شاورما"*, *"اتنين بيبسي"*), size variants, paid add-ons, removals (*"بدون بصل"*), and spoken item customization notes (*"بس يزود جبنة"* ➔ `"زيادة جبنة"`) printed directly beneath each item on the thermal POS invoice and KDS ticket.
   - **Zero-Hallucination & Strict Reconciliation**: AI invokes approved database tools (`15` tools in `RESTAURANT_TOOLS`, `8` active live-voice tools in `ACTIVE_VOICE_TOOLS`, including `search_menu`). Empty-cart ground truth, `_reconcile_unregistered_items_after_llm`, and `_reconcile_confirmation_after_llm` prevent verbal hallucinations, guarantee spoken items register into the live cart, and enforce explicit fulfillment (**استلام من المطعم** or **توصيل دليفري** + detailed delivery address) before confirmation.
2. **Sub-700ms Streaming Voice Simulator & Phone Handset (`/live-calls`)**:
   - Interactive smartphone handset UI supporting hands-free Web Speech recognition with `420ms` post-`isFinal` debounce, `MediaRecorder` + Groq `whisper-large-v3-turbo` STT fallback, server-side **barge-in interruption**, audio device switching (*Speaker / Headset*), latency telemetry, and typed fallback.
   - **Hardened Voice WebSocket Lifecycle**: Per-turn isolated `AsyncSessionLocal()` sessions with barge-in rollback, `anyio.CancelScope(shield=True)` disconnect cleanup (`ABANDONED` / `COMPLETED`), `22s` silence watchdog, and mid-turn LLM failover idempotency.
   - **Neural TTS Streaming**: Chunked Egyptian Arabic neural speech synthesis (`Edge-TTS` / `ElevenLabs`) backed by an `OrderedDict` LRU TTS cache, startup filler pre-warming, and `#1005` / fractional EGP Arabic TTS normalization.
   - **Live Thermal POS Receipt (`الفاتورة`)**: Updates line-by-line in real time with items, modifiers, spoken item add-on notes, subtotal, deterministic delivery fee (`25 EGP`), discount amount, 14% VAT, grand total in **EGP**, fulfillment type, and customer **delivery address (`عنوان التوصيل`)**.
3. **Deterministic Order Lifecycle, Pricing & RBAC Security**:
   - `DRAFT` ➔ `PENDING_CONFIRMATION` ➔ `CONFIRMED` ➔ `SENT_TO_POS` ➔ `ACCEPTED` ➔ `PREPARING` ➔ `READY` ➔ `COMPLETED` (plus controlled cancellation and `MANUAL_REVIEW`).
   - Strict `Decimal` (`ROUND_HALF_UP`) math in `OrderEngine` with restaurant-configured `tax_rate` (`14%`), `default_delivery_fee` (`25.0` EGP), and `discount_amount`.
   - Production-hardened security: `DEMO_USER` RBAC lockdown (`require_role` + `enforce_restaurant_scope`), authenticated `/voice/caller-lookup`, trusted-proxy `X-Forwarded-For` rate limiting, and `Permissions-Policy: microphone=(self)`.
4. **Real-Time Kitchen Display System (`/orders`)**:
   - Live Redis Pub/Sub WebSocket updates (`/api/v1/orders/kds/ws`) supporting both demo sessions and logged-in `RESTAURANT_OWNER` JWT auth, snapshot recovery, `ACCEPTED` KDS prep column + `ORDER_ACCEPTED` Pub/Sub dispatch, 1-click KDS bump (`ACCEPTED` ➔ `READY` ➔ `COMPLETED`), station tabs (*Expo, Grill, Fryer, Sushi/Cold, Bar*), color-coded urgency timers, acoustic kitchen chimes, spoken item notes, delivery addresses, and monospaced ESC/POS thermal ticket preview.
5. **Menu, RAG Search & Instant 86'ing Controller (`/menu`)**:
   - Live out-of-stock toggle (`ITEM_86D` broadcast to KDS), inline per-item **`ai_notes` editor** (`PATCH /api/v1/restaurants/{id}/menu/items/{item_id}`), and interactive **Hybrid RAG Search Bar** (`GET /api/v1/restaurants/{id}/menu/rag-search`) to preview exactly what the AI retrieves.
6. **Honest AI Persona, Caller CRM & Escalations (`/calls`)**:
   - Truthfully identifies as the **VoiceDine** AI voice assistant, loads returning caller CRM history/allergies, enforces strict allergen disclaimers, and logs human staff escalation tickets (`escalate_to_human`) directly to KDS/dashboard screens.

---

## Architecture Overview

```text
CUSTOMER (In-Browser Mic / MediaRecorder STT Fallback / Typed Chat)
          │
          ▼
REAL-TIME VOICE GATEWAY (WS /api/v1/voice/ws + REST /api/v1/voice/chat)
 ├── Per-turn isolated AsyncSessionLocal() + barge-in rollback
 ├── anyio.CancelScope(shield=True) disconnect cleanup + 22s silence watchdog
 └── OrderedDict LRU TTS Cache + Filler Pre-Warm + EGP/#Order TTS Normalization
          │
          ▼
AI CALL ORCHESTRATOR (OpenAI / Groq Live LLM + Deterministic Arabic Fallback)
 ├── Compact System Prompt (< 1,450 chars) + Hybrid Menu RAG (NumPy + BM25 + RapidFuzz RRF)
 ├── Arabic Speech, Quantity & Spoken Add-On Normalizer ("بس يزود جبنة" -> "زيادة جبنة")
 ├── Fulfillment & Delivery Address Extractor (Pickup vs. Delivery)
 ├── Strict Tool Router (15 RESTAURANT_TOOLS / 8 ACTIVE_VOICE_TOOLS) + Mid-Turn Failover Idempotency
 └── Post-LLM Item & Confirmation Reconcilers (_reconcile_unregistered_items / _reconcile_confirmation)
          │
    ┌─────┴──────────────────┐
    ▼                        ▼
MENU SERVICE & RAG     ORDER ENGINE (Deterministic State Machine + Decimal Pricing)
(Live 86'd + ai_notes) (14% VAT + 25 EGP Delivery Fee + Discounts)
                             │
                             ▼
                    CANONICAL POS INTERFACE ➔ LOCAL POS CONNECTOR
                             │
                             ▼
            DATABASE (SQLite WAL / PostgreSQL 16) + REDIS PUB/SUB (ORDER_ACCEPTED)
                             │
                             ▼
        NEXT.JS 14 DASHBOARD (/ , /live-calls , /orders , /calls , /menu)
```

---

## Getting Started

### Option A: Local Quick Start (Windows PowerShell)
Run both the FastAPI backend and Next.js frontend with one command from the project root:
```powershell
.\run.ps1
```
- **Interactive Phone Handset**: `http://localhost:3000/live-calls`
- **Kitchen Display System (KDS)**: `http://localhost:3000/orders`
- **Menu & RAG Manager**: `http://localhost:3000/menu`
- **Telephony Dashboard**: `http://localhost:3000`
- **FastAPI Backend API**: `http://localhost:8000` (Swagger Docs: `http://localhost:8000/docs`)
- On first startup with an empty database, `backend/app/main.py` automatically runs `backend/seed.py` to initialize the default tenant, admin account, `default_delivery_fee=25.0`, and venue menus with `ai_notes`.

### Option B: Docker Compose Stack
From the project root (set required secrets `POSTGRES_PASSWORD`, `SECRET_KEY`, and either `LLM_API_KEY` or `GROQ_API_KEY` + optional `LLM_PROVIDER`, `LLM_MODEL`, `TTS_PROVIDER`, `TTS_VOICE_AR` in `.env`):
```bash
docker compose up --build -d
```
This launches:
- **PostgreSQL 16**: Port `5432`
- **Redis 7**: Port `6379`
- **FastAPI Backend**: Port `8000` (`DEBUG=false`, `ALLOW_DEMO_AUTH=false`, Groq/OpenAI parameterized via `.env`)
- **Next.js Frontend**: Port `3000`

### Local Verification Commands (`Makefile`)
```bash
make test      # Run backend audit remediation (13/13 suites) & Hybrid Menu RAG tests
make tsc       # Type-check Next.js frontend (npx tsc --noEmit)
make graphify  # Refresh AST knowledge graph (graphify update .)
```

Demo Credentials & Pre-Seeded Venues (`backend/seed.py`):
- **Email**: `admin@burgpalace.com`
- **Password**: `password123`
- **شاورما أبو أنس السوري** (`سوري ومشاوي` — Mansoura, `default_delivery_fee=25.0` EGP): **24 items across 6 categories** (*شاورما فراخ، شاورما لحم وميكس، كريسبي ومشويات، المقبلات والبطاطس، المشروبات والعصائر، الحلويات الشرقية*) with per-item `ai_notes`, EGP size variants, allergens, KDS station tags (`grill`, `fryer`, `sushi`, `bar`), and **7 modifiers** (*إضافة جبنة موتزاريلا، إضافة شيدر صوص، إضافة ثومية زيادة، بدون ثومية، بدون مخلل، بدون بصل، سبايسي حار*).
- **Bella Napoli Pizzeria** (`بيتزا وباستا إيطالية` — Maadi, Cairo, `default_delivery_fee=25.0` EGP): Pre-seeded Italian pizzeria venue.

---

## Testing the Voice Simulator

1. Open `http://localhost:3000/live-calls` in your browser (or explore the menu, `ai_notes`, and live Hybrid RAG search at `http://localhost:3000/menu`).
2. Click the green call button on the smartphone dialer to connect to the active venue.
3. Speak through your microphone or type in the input bar, for example:
   - *"عاوز اتنين صاروخ شاورما فراخ بس يزود جبنة وواحد بيبسي"*
   - *"وجبة فتة شاورما لحم وسط بإضافة جبنة موتزاريلا وبدون مخلل"*
   - *"توصيل لشارع الجمهورية أمام بوابة علوم"* (or *"استلام من المطعم"*)
   - *"تمام أكد الأوردر وابعته للمطبخ"*
4. Watch the AI execute tools (`search_menu`, `add_order_item`, `set_order_fulfillment`, `confirm_and_submit_order`) and verify the **Thermal POS Receipt** updates with items, spoken add-on notes (`زيادة جبنة`), 25 EGP delivery fee (when delivery), 14% VAT, delivery address (`عنوان التوصيل`), and confirmed status (`[ACCEPTED]`).
5. Open `http://localhost:3000/orders` to watch the `ORDER_ACCEPTED` ticket land directly in the `In Kitchen Prep` (`ACCEPTED`) column and bump it in 1 click (`ACCEPTED` ➔ `READY` ➔ `COMPLETED`).

---

## Project Structure

```text
├── backend/
│   ├── app/
│   │   ├── ai/             # AIOrchestrator, menu_rag.py (Hybrid RAG), prompt_builder, tools.py (15/8 tools)
│   │   ├── api/v1/         # FastAPI routers (auth, restaurants, menus, orders, voice, analytics, escalations)
│   │   ├── core/           # Settings, DB/migrations, Redis/PubSub, JWT, RBAC & security middleware
│   │   ├── integrations/   # IPOSConnector & LocalPOSConnector
│   │   ├── models/         # SQLAlchemy ORM models (Tenant, User, Restaurant, Menu/ai_notes, Order, Call, Audit)
│   │   ├── schemas/        # Pydantic v2 request/response schemas
│   │   └── services/       # OrderEngine, MenuService, CancellationEngine, EscalationService, TTS (LRU), Normalizer
│   ├── test_audit_remediation.py  # 13-suite P0/P1 audit & KDS/invoice regression tests
│   ├── test_menu_rag.py           # Hybrid Menu RAG accuracy, freshness TTL & Arabic query tests
│   ├── Dockerfile
│   ├── .env.example        # Safe environment variable template (zero secrets)
│   ├── requirements.txt
│   └── seed.py             # Idempotent database initializer (default_delivery_fee=25.0 + 24 items + ai_notes)
├── frontend/
│   ├── src/app/            # App Router pages (/, /live-calls, /orders, /calls, /menu)
│   ├── src/components/     # AppShell, VenueProvider
│   ├── src/lib/            # ApiClient & EGP currency formatter
│   └── Dockerfile
├── docker-compose.yml
├── Makefile
├── run.ps1
├── PROJECT.md
├── REQUIREMENTS.md
└── README.md
```

---

## API Endpoints Reference (`/api/v1`)

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `POST` | `/api/v1/auth/demo-session` | Issue short-lived venue-scoped demo JWT session token |
| `POST` | `/api/v1/auth/login` | Login with email/password and obtain RBAC JWT token |
| `POST` | `/api/v1/auth/register` | Register a new tenant, restaurant, and owner account |
| `GET` | `/api/v1/auth/me` | Return authenticated operator profile and tenant claims |
| `GET` | `/api/v1/restaurants/venues` | List active tenant venues with currency, tax rate, delivery fee, and greeting |
| `POST` | `/api/v1/restaurants/onboard` | Provision restaurant, location, AI config, and menu |
| `GET` | `/api/v1/restaurants/{id}/menu` | Get full hierarchical menu with size variants, modifiers, and `ai_notes` |
| `GET` | `/api/v1/restaurants/{id}/menu/rag-search` | Query Hybrid Menu RAG (NumPy + BM25 + RapidFuzz RRF) with ranked scores |
| `PATCH` | `/api/v1/restaurants/{id}/menu/items/{item_id}` | Update item fields including live `ai_notes`, price, or description |
| `POST` | `/api/v1/restaurants/{id}/menu/items/{item_id}/toggle-availability` | Instant 86'ing toggle (Out of Stock) + KDS broadcast |
| `GET` | `/api/v1/orders` | List orders with pagination and status filters |
| `GET` | `/api/v1/orders/kds/snapshot` | Retrieve open KDS tickets snapshot (`ACCEPTED` / `PREPARING` / `READY`) |
| `POST` | `/api/v1/orders` | Create draft order (`pickup` / `delivery` + `delivery_address`) |
| `POST` | `/api/v1/orders/{id}/items` | Add item with size, DB-verified modifiers, and spoken `special_instructions` |
| `POST` | `/api/v1/orders/{id}/confirm` | Confirm order, calculate delivery fee/VAT, and broadcast `ORDER_ACCEPTED` |
| `PATCH` | `/api/v1/orders/{id}/status` | Advance KDS ticket status (`ACCEPTED` ➔ `READY` ➔ `COMPLETED`) |
| `POST` | `/api/v1/orders/{id}/cancel` | Evaluate and execute cancellation policy |
| `WS` | `/api/v1/orders/kds/ws` | Real-time KDS WebSocket stream (demo session or logged-in Owner JWT) |
| `GET` | `/api/v1/voice/ai-status` | Check LLM model readiness and TTS voice configuration |
| `POST` | `/api/v1/voice/chat` | HTTP voice/chat turn endpoint with tool execution and reconcilers |
| `POST` | `/api/v1/voice/tts` | Synthesize Egyptian Arabic neural speech (MP3) via OrderedDict LRU cache |
| `POST` | `/api/v1/voice/caller-lookup` | Authenticated returning customer CRM lookup by phone |
| `WS` | `/api/v1/voice/ws` | Bi-directional streaming voice WebSocket with barge-in, Groq STT fallback & silence watchdog |
| `GET` | `/api/v1/calls` | List call logs and outcomes (`COMPLETED` / `ABANDONED`) |
| `GET` | `/api/v1/escalations` | List staff escalation tickets |
| `GET` | `/api/v1/analytics/dashboard` | KPI metrics (containment rate, orders, revenue, call duration) |
