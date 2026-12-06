<!-- converted from VoiceDine_Project_Proposal.docx -->

PROJECT PROPOSAL
VoiceDine AI — Autonomous Egyptian Arabic Restaurant Voice Call Center & Real-Time KDS
Track: Agentic AI and Generative AI System Developer (DEPI Round 5, 2026)  |  Submission Date: December 2026

# 1. Objective
The objective of VoiceDine AI is to engineer a production-hardened, multi-tenant Agentic AI voice call center and real-time Kitchen Display System (KDS) tailored specifically for Egyptian restaurants. During peak dining hours, restaurants lose significant revenue to unanswered phone calls, high call-taker staffing costs, verbal order miscommunication, missing delivery addresses, and out-of-stock (86'd) surprises. VoiceDine AI solves this by delivering a sub-700ms streaming Egyptian Arabic (ar-EG) and English voice receptionist backed by Hybrid Menu Retrieval-Augmented Generation (RAG), deterministic database tool-calling, server-side anti-hallucination reconcilers, strict EGP/VAT/delivery-fee pricing math, and instantaneous kitchen ticket dispatch.
•  Zero Missed Calls & Instant Concurrency: Answer inbound voice orders immediately in natural colloquial Egyptian Arabic and English with barge-in interruption and <700ms target response latency.
•  Zero Price, Menu, or Order Hallucination: Ground every dish lookup in Hybrid Menu RAG (<3ms warm retrieval) and mutate carts strictly via validated backend tools (8 active live-voice tools) reinforced by post-LLM reconcilers and Decimal (ROUND_HALF_UP) pricing.
•  End-to-End Kitchen Synchronization: Capture pickup vs. delivery fulfillment, detailed delivery addresses, and spoken add-on notes ('بس يزود جبنة' -> 'زيادة جبنة'), persisting them on live thermal POS invoices and dispatching ORDER_ACCEPTED tickets straight to the real-time KDS.
•  Enterprise Multi-Tenant Security & Honesty: Enforce venue-scoped JWT + RBAC isolation (DEMO_USER mutation lockdown), zero API keys in frontend bundles, explicit allergen limitation disclaimers with human staff escalation, and PCI-safe out-of-band / cash-on-delivery boundaries.
# 2. Project Description
VoiceDine AI is an end-to-end SaaS platform unifying five operational pillars into a cohesive multi-tenant web application (Next.js 14) and asynchronous Python backend (FastAPI):
•  Interactive Real-Time Voice Handset & Live POS Receipt (/live-calls): Simulates a live restaurant phone call with hands-free Web Speech API recognition (420ms post-isFinal debounce), MediaRecorder + Groq whisper-large-v3-turbo STT fallback, server-side barge-in interruption with per-turn DB session rollback, chunked Egyptian Arabic neural TTS (Edge-TTS / ElevenLabs + OrderedDict LRU cache & startup filler pre-warming), and a live thermal POS receipt updating line-by-line with items, modifiers, spoken add-on notes, 25 EGP delivery fee, 14% VAT, and delivery address.
•  Hybrid Menu RAG & Per-Item AI Notes (/menu): Replaces bloated static menu prompts with a fast, in-memory Hybrid RAG engine (backend/app/ai/menu_rag.py) fusing NumPy subword & 14 culinary concept embeddings, BM25 lexical scoring, and RapidFuzz fuzzy matching via Reciprocal Rank Fusion (RRF) with a 30-second index freshness TTL. Keeps the static system prompt compact (<1,450 chars) while letting staff toggle instant 86'd availability (ITEM_86D broadcast), edit per-item chef ai_notes live, and test retrieval scores interactively.
•  Deterministic Order Engine & Real-Time Kitchen Display System (/orders): Enforces a strict finite state machine (DRAFT -> PENDING_CONFIRMATION -> CONFIRMED -> SENT_TO_POS -> ACCEPTED -> PREPARING -> READY -> COMPLETED, plus CANCELLED and MANUAL_REVIEW). Commits all transactions to SQLite WAL / PostgreSQL 16 prior to broadcasting ORDER_ACCEPTED events via Redis Pub/Sub (/api/v1/orders/kds/ws) with open-ticket snapshot recovery, station routing (Expo, Grill, Fryer, Sushi/Cold, Bar), urgency timers, acoustic chimes, 1-click bumping, and ESC/POS thermal ticket preview.
•  Honest AI Persona, Caller CRM & Staff Escalations (/calls): Truthfully identifies as the VoiceDine AI assistant, loads returning caller history and allergy notes via authenticated CRM lookup, prevents hallucinated confirmations or empty-cart closures, and routes allergen edge cases or human requests to visible escalation tickets.
•  Executive Telephony Analytics Dashboard (/): Tracks call containment rate, total orders, EGP revenue, average call duration, and full turn-by-turn call transcripts with tool-call audit logs.
# 3. Tools & System Design Methodology
VoiceDine AI follows a modular Layered Clean Architecture combined with Event-Driven Pub/Sub and Agentic Tool-Calling design patterns:

# 4. Technologies to Use (Verified Production Stack)

# 5. Team Members & Responsibilities


# 6. Implementation Plan & Weekly Milestone Breakdown (Weeks 1–4)
The four-week execution roadmap maps all nine verified engineering milestones (M1–M9) directly to team member responsibilities and concrete, testable deliverables.
## Week 1: Architecture, Multi-Tenant Security, Database Modeling & Core Pricing Engine (M1–M2)
Tasks & Team Member Responsibilities:
•  Fares Mohamed Awad (Team Leader): Scaffold FastAPI async backend, SQLAlchemy 2.0 multi-tenant ORM (19 tables), Alembic/auto-migrations, WebSocket voice gateway skeleton, and Graphify AST knowledge graph.
•  Mohamed Mostafa Ahmed El-Sherif: Design conversation state schemas, honest VoiceDine persona guidelines, bilingual (ar-EG / en) greeting sanitization, and Next.js 14 AppShell + VenueProvider layout.
•  Aya Shawky Mohamed Zaher: Model hierarchical menu tables (menus, menu_categories, menu_items, modifier_groups, modifier_options), seed realistic 24-item Syrian Shawarma & Grill menu (شاورما أبو أنس السوري) + Bella Napoli Pizzeria.
•  Mahmoud Mohamed Abdelaal El-Sayed: Implement venue-scoped JWT authentication (/auth/demo-session, /login, /register), RBAC lockdown (require_role, enforce_restaurant_scope), and deterministic Decimal (ROUND_HALF_UP) pricing with 14% VAT and 25 EGP delivery fee.
Key Deliverables:
•  Multi-tenant FastAPI + SQLAlchemy backend booting with SQLite WAL (local) and PostgreSQL 16 (Docker).
•  RBAC-secured JWT authentication, zero hardcoded API keys in UI, and HTTP security headers (SecurityAndTimingMiddleware).
•  Deterministic OrderEngine with database-verified prices, modifiers, 14% Egyptian VAT, and 25 EGP default delivery fee.
•  Idempotent backend/seed.py initializing 24 menu items across 6 categories, size variants, 7 modifiers, allergens, and KDS stations.
## Week 2: Hybrid Menu RAG, Streaming Voice Pipeline, Tool Calling & Live KDS Dispatch (M3–M4, M7)
Tasks & Team Member Responsibilities:
•  Fares Mohamed Awad (Team Leader): Build AIOrchestrator streaming loop, 15 RESTAURANT_TOOLS / 8 ACTIVE_VOICE_TOOLS, Edge-TTS/ElevenLabs chunked streaming with OrderedDict LRU cache, Arabic speech & #Order/EGP TTS normalizer, and /live-calls phone handset UI.
•  Mohamed Mostafa Ahmed El-Sherif: Craft compact <1,450-char Egyptian Arabic system prompt, Redis conversation state persistence (with FakeRedis fallback), and 0-LLM <60ms deterministic fast-paths.
•  Aya Shawky Mohamed Zaher: Implement Hybrid Menu RAG (NumPy subword + culinary concept vectors + BM25 + RapidFuzz RRF, 30s TTL), per-item ai_notes column, GET .../menu/rag-search, PATCH .../menu/items/{item_id}, and /menu live 86'ing & RAG UI.
•  Mahmoud Mohamed Abdelaal El-Sayed: Implement real-time Redis Pub/Sub KDS event streaming (/api/v1/orders/kds/ws), pre-broadcast DB commit guarantee, open-ticket snapshot recovery, and allergen safety / human escalation tickets (/calls & /escalations).
Key Deliverables:
•  Sub-700ms target streaming voice pipeline supporting Web Speech API (420ms post-isFinal debounce) and chunked Egyptian Arabic neural audio.
•  Hybrid Menu RAG engine achieving 1.63–3.11ms warm retrieval latency with live per-item ai_notes editing.
•  Real-time Kitchen Display System (/orders) with station filters (Expo, Grill, Fryer, Sushi/Cold, Bar), prep timers, chimes, and ESC/POS thermal receipt preview.
## Week 3: Fulfillment Address Enforcement, Spoken Add-Ons & P0/P1 Production Hardening (M5–M6, M8–M9)
Tasks & Team Member Responsibilities:
•  Fares Mohamed Awad (Team Leader): Harden /voice/ws lifecycle with per-turn isolated AsyncSessionLocal(), barge-in rollback, anyio.CancelScope(shield=True) disconnect cleanup, 22s silence watchdog, and MediaRecorder + Groq whisper-large-v3-turbo STT fallback.
•  Mohamed Mostafa Ahmed El-Sherif: Enforce mandatory pickup vs. delivery choice + detailed Egyptian street/district address capture prior to order confirmation, persisting delivery_address to orders, live thermal receipt, and KDS cards.
•  Aya Shawky Mohamed Zaher: Tune Arabic culinary concept vectors and spoken item add-on normalization ('بس يزود جبنة' -> 'زيادة جبنة') so colloquial customizations print directly beneath each item on receipts and KDS tickets.
•  Mahmoud Mohamed Abdelaal El-Sayed: Implement empty-cart ground truth, _reconcile_unregistered_items_after_llm, _reconcile_confirmation_after_llm, mid-turn LLM failover idempotency, returning caller CRM memory, contextual upselling, and ORDER_ACCEPTED KDS prep column dispatch.
Key Deliverables:
•  Zero-hallucination order reconciliation guaranteeing every spoken item and add-on note registers deterministically in the database.
•  Production-hardened concurrency & security: isolated per-turn DB sessions, DEMO_USER 403 mutation lockdown, trusted-proxy X-Forwarded-For rate limiting, and authenticated /voice/caller-lookup.
•  End-to-end ORDER_ACCEPTED Pub/Sub dispatch landing confirmed tickets directly in KDS 'In Kitchen Prep' for 1-click bumping (ACCEPTED -> READY -> COMPLETED).
## Week 4: Automated QA Testing, Packaging, Technical Documentation & Final Presentation
Tasks & Team Member Responsibilities:
•  Fares Mohamed Awad (Team Leader): Finalize 1-command local runner (run.ps1), Makefile, Docker Compose 4-container orchestration, and lead final live system demonstration & architecture defense.
•  Mohamed Mostafa Ahmed El-Sherif: Compile End-User Manual, Conversation Flow & Fulfillment UX validation, and coordinate live Arabic call demo script.
•  Aya Shawky Mohamed Zaher: Execute Hybrid Menu RAG benchmark suite (backend/test_menu_rag.py), verify 24/24 ai_notes coverage, and finalize System Analysis & ERD/RAG documentation.
•  Mahmoud Mohamed Abdelaal El-Sayed: Execute 13-suite P0/P1 automated regression suite (backend/test_audit_remediation.py), verify 0 TypeScript errors (npx tsc --noEmit), audit secret hygiene (.env.example, .gitignore), and finalize Analytics & QA reports.
Key Deliverables:
•  13/13 passing P0/P1 audit & KDS regression suites + passing Hybrid Menu RAG suite + 0 frontend TypeScript errors across 55 active FastAPI routes.
•  Complete DEPI R5 GitHub deliverables: Proposal (DOCX/PDF), 7-Chapter Technical Documentation with UML/ERD/DFD diagrams (DOCX/PDF), 16:9 Executive Presentation (PPTX/PDF), and 2560x1440 Roadmap Infographic (PNG/PDF).
•  Reproducible local demo (run.ps1) and 4-container Docker Compose deployment ready for live jury evaluation.
Expected Final Outcome:  A fully verified, locally reproducible and Docker-ready Autonomous Restaurant Voice Call Center & Real-Time KDS achieving 13/13 passing P0/P1 automated QA suites, <3ms warm Hybrid Menu RAG retrieval, 0 TypeScript compilation errors, 55 active FastAPI endpoints, and complete DEPI R5 graduation documentation, presentation, and roadmap infographic.
|  | Digital Egypt Pioneers Initiative (DEPI — Round 5)
Ministry of Communications and Information Technology (MCIT)
Graduation Project Proposal |  |
| --- | --- | --- |
| Project Attribute | Official Specification |
| --- | --- |
| Project Name | VoiceDine AI — Autonomous Egyptian Arabic Restaurant Voice Call Center & Real-Time KDS |
| Initiative & Round | Digital Egypt Pioneers Initiative (DEPI) — Round 5 (2026) |
| Technical Track | Agentic AI and Generative AI System Developer |
| Primary Domain | Autonomous Bilingual (Egyptian Arabic ar-EG & English) Restaurant Voice AI & Real-Time Kitchen Display System (KDS) |
| Team Leader | Fares Mohamed Awad |
| Team Size | 4 Engineers (Fares Mohamed Awad, Mohamed Mostafa Ahmed El-Sherif, Aya Shawky Mohamed Zaher, Mahmoud Mohamed Abdelaal El-Sayed) |
| Deployment Modes | 1-Command Local Demo (run.ps1, SQLite WAL + FakeRedis) & Production Docker Compose (PostgreSQL 16 + Redis 7) |
| Design Dimension | Architectural Pattern / Engineering Tooling |
| --- | --- |
| Software Architecture | Multi-tenant FastAPI Async Backend + Next.js 14 App Router SPA + Real-Time WebSockets (/voice/ws, /orders/kds/ws) + Redis Pub/Sub event bus + Canonical IPOSConnector (LocalPOSConnector). |
| Agentic AI & RAG Design | AIOrchestrator with 8 active live-voice tools (15 total registry), Hybrid Menu RAG (NumPy + BM25 + RapidFuzz RRF, 30s TTL), compact <1,450-char prompt, 0-LLM <60ms fast-paths, and post-LLM item/confirmation reconcilers. |
| Voice & Concurrency Design | Per-turn isolated SQLAlchemy AsyncSessionLocal() with barge-in rollback, anyio.CancelScope(shield=True) disconnect cleanup (ABANDONED/COMPLETED), 22s silence watchdog, mid-turn failover idempotency, and LRU TTS caching. |
| Database & Data Modeling | 19 normalized (3NF) multi-tenant relational tables scoped by tenant_id and restaurant_id, strict Decimal (ROUND_HALF_UP) financial columns, JSON size_variants/allergens, and immutable audit_logs. |
| Security & RBAC Design | HS256 JWT tokens (/auth/login, /auth/register, 30-min venue-scoped /auth/demo-session), require_role & enforce_restaurant_scope, DEMO_USER 403 lockdown, trusted-proxy X-Forwarded-For rate limiting, and SecurityAndTimingMiddleware. |
| Code Intelligence & QA | Graphify AST Knowledge Graph (1,224 nodes, 2,799 edges), 13-suite P0/P1 automated regression harness (test_audit_remediation.py), RAG accuracy benchmark (test_menu_rag.py), TypeScript strict checker (tsc --noEmit), Git/GitHub, and Docker Compose. |
| Layer | Verified Technologies & Exact Libraries Used |
| --- | --- |
| Backend Framework | Python 3.11, FastAPI 0.115.0, Uvicorn 0.30.6, WebSockets 12.0, Pydantic v2 (2.9.2), AnyIO 4.14.2, HTTPX 0.27.2, AIOHTTP 3.10.5 |
| Agentic AI, LLM & RAG | OpenAI SDK 1.50.0 (Groq / OpenAI compatible LLMs + deterministic Egyptian Arabic fallback), Hybrid Menu RAG (NumPy 2.4.6 + BM25 + RapidFuzz 3.14.6 + RRF), Custom Arabic Speech & TTS Normalizers |
| Voice STT & Neural TTS | Browser Web Speech API (ar-EG / en, 420ms debounce), MediaRecorder + Groq whisper-large-v3-turbo STT fallback, Edge-TTS (>=7.3.1) / ElevenLabs Neural TTS + OrderedDict LRU Audio Cache |
| Database & Caching | SQLAlchemy 2.0.35 (Async), SQLite WAL (aiosqlite 0.20.0) for local demo, PostgreSQL 16 (asyncpg 0.29.0) for Docker, Alembic 1.13.2, Redis 7 (redis 5.1.0) + FakeRedis 2.26.2 fallback |
| Security & Auth | python-jose[cryptography] 3.3.0 (JWT), passlib[bcrypt] 1.7.4, bcrypt 4.2.0, SecurityAndTimingMiddleware (Permissions-Policy: microphone=(self)) |
| Frontend Dashboard | Next.js 14.2.15 (App Router), React 18.3.1, TypeScript 5.6.2, Tailwind CSS 3.4.12, Recharts 2.12.7, Lucide React 0.446.0 |
| DevOps & Packaging | Docker & Docker Compose (4-container stack: db, redis, backend, frontend), PowerShell launcher (run.ps1), Makefile, Git / GitHub, Graphify CLI |
| Team Member | Assigned Role | Core Technical Responsibilities |
| --- | --- | --- |
| Fares Mohamed Awad
(Team Leader) | Real-Time Voice AI Pipeline & AI Call Orchestrator | Streaming WebSocket voice gateway (/voice/ws), STT (Web Speech + Groq whisper-large-v3-turbo fallback), chunked Neural TTS (Edge-TTS / ElevenLabs + OrderedDict LRU cache & filler pre-warm), Arabic speech & EGP/#Order normalization, server-side barge-in interruption, and AIOrchestrator function tool calling (8 active voice tools / 15 full registry). |
| Mohamed Mostafa Ahmed El-Sherif | Conversation Design, Dialogue State & Fulfillment Flow | Compact Egyptian Arabic (ar-EG) / English system prompt (<1,450 chars), honest VoiceDine AI persona, Redis dialogue state management, 0-LLM <60ms fast-path replies, mandatory pickup vs. delivery enforcement, Egyptian street/district address extraction & read-back verification, and live thermal receipt presentation. |
| Aya Shawky Mohamed Zaher | Hybrid Menu RAG Engine & Menu Knowledge Management | Hybrid Menu RAG (backend/app/ai/menu_rag.py) fusing NumPy subword & culinary concept embeddings, BM25 lexical scoring, and RapidFuzz fuzzy matching via Reciprocal Rank Fusion (RRF) with 30-second index freshness TTL, search_menu tool, per-item ai_notes schema & PATCH endpoint, and live /menu RAG search & 86'ing UI. |
| Mahmoud Mohamed Abdelaal El-Sayed | AI Guardrails, Caller CRM Memory & QA Analytics | Zero-hallucination post-LLM reconcilers (empty-cart ground truth, _reconcile_unregistered_items_after_llm, _reconcile_confirmation_after_llm), allergen safety & staff escalation deduplication, multi-tier LLM failover with mid-turn idempotency, returning caller CRM memory & contextual upselling, automated QA suites (13/13), and telephony analytics. |