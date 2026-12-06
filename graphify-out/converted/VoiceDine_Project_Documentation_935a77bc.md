<!-- converted from VoiceDine_Project_Documentation.docx -->


DIGITAL EGYPT PIONEERS INITIATIVE (DEPI — ROUND 5)
VoiceDine AI — Autonomous Egyptian Arabic Restaurant Voice Call Center & Real-Time KDS
Comprehensive Technical Documentation, System Analysis & Final Project Report
Technical Track:  Agentic AI and Generative AI System Developer   |   Baseline: 2026-11-28 (Milestones M1–M9 Verified)   |   Date: December 2026
Project Team & Engineering Responsibilities

Submitted in fulfillment of the DEPI Round 5 Graduation Requirements  •  December 2026

# Table of Contents & Deliverable Index
This technical report provides complete coverage of all seven official DEPI Round 5 documentation chapters, grounded 100% in the verified VoiceDine AI source code (55 FastAPI routes, 19 normalized ORM tables, Hybrid Menu RAG, 13/13 automated QA suites, and Next.js 14 dashboard).

## List of Embedded Engineering Figures & Diagrams
•  Figure 1.1: DEPI Round 5 Project Schedule & Visual Gantt Chart (Weeks 5–21, Milestones M1–M9)
•  Figure 4.1: UML Use Case Diagram (Actors, Multi-Tenant System Boundary & 13 Core Use Cases)
•  Figure 4.2: High-Level Software & Agentic AI Architecture Diagram
•  Figure 4.3: Database Entity-Relationship Diagram (19 Normalized 3NF Multi-Tenant Tables)
•  Figure 4.4: Data Flow Diagram (Context Level 0 & Detailed Level 1 Processes & Data Stores)
•  Figure 4.5: UML Sequence Diagram (Live Voice Turn, Hybrid RAG, KDS Pub/Sub & Barge-In Rollback)
•  Figure 4.6: UML Swimlane Activity Diagram (End-to-End Ordering, Reconciliation & KDS Fulfillment)
•  Figure 4.7: UML State Machine Diagram (OrderStatus Deterministic FSM — VALID_TRANSITIONS)
•  Figure 4.8: UML Class Diagram (AIOrchestrator, MenuRAGEngine, OrderEngine, Cancellation, Escalation & TTS)
•  Figure 4.9: Deployment & Component Diagram (Local run.ps1 Demo vs. 4-Container Docker Compose Stack)
•  Figure 7.1: VoiceDine AI Official DEPI Round 5 Executive Roadmap Infographic (2560 × 1440, 16:9)

CHAPTER 1
# 1. Project Planning & Management
## 1.1 Executive Project Proposal Summary
VoiceDine AI is an autonomous, multi-tenant AI voice call center and real-time Kitchen Display System (KDS) SaaS platform engineered specifically for Egyptian restaurant operations. Supporting fluent colloquial Egyptian Arabic (ar-EG) and English, Egyptian Pounds (EGP), mandatory 14% Egyptian VAT, and deterministic 25 EGP delivery fees, VoiceDine AI connects live restaurant menus through a Hybrid Menu RAG engine to a full-duplex streaming voice receptionist. The assistant captures customized multi-item orders—including colloquial spoken add-on notes such as "بس يزود جبنة" normalized to "زيادة جبنة"—verifies pickup vs. delivery fulfillment and detailed delivery addresses, computes database-verified totals using Decimal arithmetic, enforces deterministic order state transitions, and broadcasts confirmed tickets immediately to thermal POS receipts and live kitchen display screens.
•  Primary Business Objective: Eliminate missed peak-hour restaurant phone calls, reduce manual call-taker overhead, and eradicate verbal order, pricing, and delivery-address errors.
•  Core Technical Objective: Deliver sub-700ms target streaming voice responsiveness while guaranteeing 100% deterministic pricing, zero menu/confirmation hallucinations, and strict multi-tenant RBAC isolation.
•  Verified Project Scope (Milestones M1–M9): Full-stack FastAPI 0.115 async backend (55 active routes, 19 normalized ORM tables), Next.js 14 operator dashboard (/, /live-calls, /orders, /calls, /menu), Hybrid Menu RAG engine, hardened WebSocket voice & KDS gateways, 1-command local runner (run.ps1), and 4-container Docker Compose stack.
## 1.2 Project Plan, Gantt Timeline & Milestones (M1–M9)
The VoiceDine AI execution schedule aligns directly with the official DEPI Round 5 Project Lifecycle (Plan.png): starting at Week 5 (Team Formation & Planning), passing through Week 7 (Instructor Review), Weeks 9–10 (Requirements Gathering), Week 12 (System Analysis & Design), Weeks 13–18 (Iterative Implementation across Milestones M1–M9), Weeks 19–20 (Automated QA & Benchmarks), and concluding at Week 21 (Release, Packaging & Final Presentation).

Figure 1.1 — VoiceDine AI DEPI Round 5 Project Schedule & Gantt Chart (Weeks 5–21, Milestones M1–M9).

### Resource Allocation Summary

## 1.3 Task Assignment & Team Roles Matrix

## 1.4 Risk Assessment & Mitigation Plan

## 1.5 Key Performance Indicators (KPIs)


CHAPTER 2
# 2. Literature Review & Lecturer Review
## 2.1 Comparative Literature Review
Voice automation in hospitality has evolved across four architectural generations. Traditional Interactive Voice Response (IVR) phone trees force callers through rigid keypad hierarchies ("Press 1 for Delivery") that frustrate hungry customers and fail on custom food modifications. Second-generation rule-based and NLU-intent chatbots handle fixed slots but break down when Egyptian callers mix Arabic dialects, quantities, and mid-sentence add-ons (e.g., "عاوز اتنين صاروخ شاورما فراخ بس يزود جبنة وواحد بيبسي"). Third-generation monolithic LLM wrappers stuff entire restaurant menus into giant system prompts—driving up Time-To-First-Token (TTFT), exhausting cloud Tokens-Per-Minute (TPM) quotas, and suffering from arithmetic and order-confirmation hallucinations.
VoiceDine AI advances the fourth generation: an Agentic Hybrid-RAG + Deterministic Tool-Calling architecture specifically optimized for low-latency Egyptian Arabic telephony. By separating semantic retrieval (MenuRAGEngine), conversational orchestration (AIOrchestrator), and deterministic transactional integrity (OrderEngine + post-LLM reconcilers), VoiceDine AI combines LLM naturalness with relational database rigor.

## 2.2 Lecturer Review, Feedback & Evaluation Summary
Throughout DEPI Round 5 checkpoint reviews (starting at Week 7 Instructor Review and spanning architectural audits across Milestones M1–M9), instructors and technical reviewers highlighted key production risks that directly shaped VoiceDine AI's engineering evolution:

## 2.3 Suggested Improvements & Strategic Enhancements
•  Live PSTN Telephony Bridge: Connect the existing Voice Gateway abstraction to live Twilio Voice SIP / Bidirectional Media Streams (8kHz mu-law) so real landline and mobile callers dial directly into VoiceDine.
•  Out-of-Band PCI SMS Payments: Enable Stripe Checkout SMS payment links (checkout.session.completed webhooks) for prepaid delivery orders while maintaining CON-02 (zero credit card digits spoken over voice).
•  Cloud POS Adapter Expansion: Extend the canonical IPOSConnector beyond LocalPOSConnector to live Toast v2, Square Orders API, and ESC/POS thermal network printers.
•  Distributed Vector Indexing: Migrate in-memory NumPy RAG vectors to PostgreSQL pgvector for enterprise multi-brand chains exceeding 1,000+ SKUs per venue.
## 2.4 Alignment with DEPI Final Grading Criteria


CHAPTER 3
# 3. Requirements Gathering
## 3.1 Stakeholder Analysis
Requirements elicitation followed a structured 7-step engineering process grounded in operational restaurant workflows across Egypt (baseline documented in REQUIREMENTS.md). Six primary stakeholder groups were analyzed alongside early alignment conflicts:

Resolved Alignment Conflicts:  (1) Speed vs. Menu Scale: Resolved via Hybrid Menu RAG (<3ms warm retrieval, static prompt <1,450 chars) + clause-by-clause LRU TTS streaming. (2) Demo Realism vs. Payment/Telephony Honesty: Resolved by disabling Stripe SMS links (HTTP 400), marking payment clearly as Pay at Pickup / Cash on Delivery [SIMULATED], and registering human escalations truthfully in-app.
## 3.2 User Stories & Core Operational Scenarios

## 3.3 Functional Requirements (FR-01 to FR-15)

## 3.4 Non-Functional Requirements (NFR-01 to NFR-07)

## 3.5 Absolute Project Constraints & MoSCoW Prioritization
•  CON-01 (Zero API Keys in Frontend): OpenAI, Groq, ElevenLabs, and JWT secrets remain strictly inside backend/.env; no credential modals exist in the UI.
•  CON-02 (Zero Payment Card Capture Over Voice): PCI-compliant boundary: payment methods are strictly PAY_AT_PICKUP, CASH, or CARD_ON_DELIVERY; /orders/{id}/send-payment-link returns HTTP 400.
•  CON-03 (Honest AI Identity): Prompt builder strictly forbids human impersonation; AI truthfully introduces itself as the VoiceDine AI assistant.
•  CON-04 (Address Immutability Post-Confirmation): Once an order advances beyond DRAFT/PENDING_CONFIRMATION, subsequent conversational chatter cannot overwrite order_type or delivery_address.
•  CON-05 (Egyptian Localization Standard): Default demo venue metrics, menus, and receipts use EGP currency, 14% VAT, and 25.0 EGP default_delivery_fee from DB.


CHAPTER 4
# 4. System Analysis & Design
## 4.1 Problem Statement, Objectives & Use Case Analysis
High-volume casual restaurants in Egypt rely heavily on inbound telephone calls for pickup and delivery orders. During peak meal windows, busy staff miss up to 25–35% of calls, mishear spoken customizations or delivery addresses over noisy kitchen backgrounds, and fail to communicate live out-of-stock (86'd) items—resulting in lost revenue, incorrect kitchen tickets, and costly remakes. VoiceDine AI addresses this problem by deploying an autonomous bilingual Agentic AI call center tightly coupled to a live Kitchen Display System and Menu RAG controller.

Figure 4.1 — VoiceDine AI System Use Case Diagram (Actors, System Boundary & 13 Core Use Cases).

## 4.2 High-Level Software & AI Architecture
VoiceDine AI implements a Layered, Multi-Tenant, Event-Driven Agentic Architecture. The Presentation Layer (Next.js 14 App Router) communicates exclusively over authenticated REST (/api/v1/*) and bidirectional WebSockets (/voice/ws and /orders/kds/ws) with the FastAPI Async Gateway. Inside the backend, AIOrchestrator decouples stochastic LLM reasoning from deterministic business execution: MenuRAGEngine injects top-ranked dishes and chef ai_notes in <3ms, while every state-mutating tool routes strictly through OrderEngine, CancellationEngine, and EscalationService before committing to SQLite WAL / PostgreSQL 16 and broadcasting events over Redis Pub/Sub.

Figure 4.2 — High-Level Software & Agentic AI Architecture (Client, Voice Gateway, AIOrchestrator, Hybrid RAG, OrderEngine & Data Tiers).
## 4.3 Database Design & Data Modeling (ERD + 3NF Schema)
The VoiceDine AI relational schema comprises 19 normalized (Third Normal Form — 3NF) SQLAlchemy 2.0 Async ORM tables spanning four cohesive domains: Multi-Tenant Identity & Audit, Venue & AI Configuration, Hierarchical Menu & RAG Knowledge, and Transactional Orders & Voice Telemetry. Every table includes an indexed tenant_id foreign key for strict SaaS isolation and portable GUID() primary keys supporting both SQLite WAL (local demo) and PostgreSQL 16 (Docker).

Figure 4.3 — Database Entity-Relationship Diagram (All 19 Multi-Tenant ORM Tables, PKs, FKs & Cardinalities).
### Logical & Physical Schema Specification (19 ORM Tables)

## 4.4 Data Flow & System Behavior Diagrams
### 4.4.1 Data Flow Diagram (DFD Context Level 0 & Level 1)

Figure 4.4 — Data Flow Diagram (Context Level 0 & Detailed Level 1 Processes and Data Stores D1–D4).
### 4.4.2 Sequence Diagram (Live Voice Turn, Tool Execution & Barge-In)

Figure 4.5 — Sequence Diagram of a Streaming Voice Order Turn, Hybrid RAG, KDS Pub/Sub & Barge-In Rollback.
### 4.4.3 Activity Diagram (End-to-End Ordering & Confirmation Workflow)

Figure 4.6 — Swimlane Activity Diagram from Inbound Call Initialization through Fulfillment Guard to KDS Completion.
### 4.4.4 State Diagram (OrderStatus Deterministic Finite State Machine)

Figure 4.7 — OrderStatus Deterministic Finite State Machine (Exact VALID_TRANSITIONS from backend/app/models/order.py).
### 4.4.5 UML Class Diagram (Core AI & Domain Services)

Figure 4.8 — UML Class Diagram of AIOrchestrator, MenuRAGEngine, OrderEngine, CancellationEngine, EscalationService & TTSService.
## 4.5 UI/UX Design Guidelines & Operator Screens
The Next.js 14 operator interface adheres to an executive, high-contrast operational design system crafted for fast-paced restaurant kitchens and bilingual (Arabic RTL / English LTR) workflows:
•  Color Palette & Visual Hierarchy: Primary Deep Blue (#1E3A8A) & Slate (#0F172A) navigation chrome, Emerald (#059669) for confirmed/ready kitchen statuses, Amber (#D97706) & Red (#DC2626) urgency prep timers, and soft neutral surfaces (#F8FAFC) maximizing readability under bright kitchen lighting.
•  Typography & Bilingual Support: Clean sans-serif UI paired with crisp Arabic glyph rendering for menu items, add-ons ('زيادة جبنة'), and Egyptian street addresses, plus monospaced thermal receipt typography for POS/KDS printouts.
•  Accessibility & Transparency: Visible '[SIMULATED - NO PAYMENT TAKEN]' badges on demo payments/escalations, keyboard/typed fallback alongside hands-free mic controls, audio output device selector, and live <700ms latency SLA telemetry pill.

## 4.6 System Deployment & Component Architecture

Figure 4.9 — Deployment & Component Diagram (Local 1-Command Demo Mode vs. 4-Container Docker Compose Stack).
## 4.7 Complete API & AI Tooling Specification
FastAPI exposes 55 total registered routes (49 under /api/v1 plus health/docs/metrics endpoints). Below is the verified reference of core REST, WebSocket, and AI function-calling interfaces:

### Active LLM Function Tools Registry (8 Active Live-Voice Tools / 15 Full Registry)
To minimize prompt token overhead and stay comfortably within cloud TPM quotas, ACTIVE_VOICE_TOOLS exposes a compact 8-tool subset during live calls: search_menu, add_order_item, remove_order_item, modify_order_item, set_order_fulfillment, confirm_and_submit_order, request_order_cancellation, and escalate_to_human. The full 15-tool RESTAURANT_TOOLS registry additionally retains get_restaurant_info, get_restaurant_hours, get_menu, check_availability, create_order_draft, calculate_order_total, and get_order_status for backward compatibility.

CHAPTER 5
# 5. Implementation (Source Code & Execution)
## 5.1 Modular Codebase Structure & Knowledge Graph
The repository cleanly separates the asynchronous Python backend (backend/), the Next.js 14 TypeScript frontend (frontend/), container/automation configs (docker-compose.yml, Makefile, run.ps1), and the continuously synchronized Graphify AST Knowledge Graph (graphify-out/: 1,224 nodes, 2,799 edges, 92 communities, 0 API token cost).
Call center project/
├── backend/
│   ├── app/
│   │   ├── ai/            # AIOrchestrator, menu_rag.py (Hybrid RAG), prompt_builder.py, tools.py
│   │   ├── api/v1/        # FastAPI routers: auth, restaurants, menus, orders, voice, analytics, escalations
│   │   ├── core/          # config.py, database.py (WAL/PG), redis.py, pubsub.py, security.py (JWT/RBAC)
│   │   ├── integrations/  # IPOSConnector & LocalPOSConnector
│   │   ├── models/        # 19 SQLAlchemy 2.0 ORM tables (tenant, restaurant, menu/ai_notes, order, call, audit)
│   │   ├── schemas/       # Pydantic v2 validation schemas + SanitizedStr
│   │   └── services/      # OrderEngine, MenuService, CancellationEngine, EscalationService, TTS (LRU), Normalizer
│   ├── seed.py                    # Idempotent DB seeder (24 Syrian Shawarma items + ai_notes + 25 EGP fee)
│   ├── test_audit_remediation.py  # 13-suite P0/P1 automated regression harness
│   ├── test_menu_rag.py           # Hybrid Menu RAG accuracy, latency & 30s TTL tests
│   ├── .env.example               # Safe environment template (zero live secrets)
│   ├── Dockerfile & requirements.txt
├── frontend/
│   ├── src/app/           # Next.js 14 App Router: /, /live-calls, /orders, /calls, /menu
│   ├── src/components/    # AppShell.tsx, VenueProvider.tsx
│   ├── src/lib/           # api.ts (ApiClient), currency.ts (EGP formatter)
│   └── Dockerfile & package.json
├── docs/                  # Proposal & 7-Chapter Documentation (DOCX + PDF)
├── presentation/          # 14-Slide Executive Presentation (PPTX + PDF)
├── infographic/           # 2560x1440 DEPI Roadmap Infographic (PNG + PDF)
├── graphify-out/          # AST Knowledge Graph (1,224 nodes, 2,799 edges)
├── docker-compose.yml     # 4-container stack (PostgreSQL 16, Redis 7, FastAPI, Next.js)
├── Makefile & run.ps1     # Local 1-command startup & verification automation
## 5.2 Coding Standards, Security & Concurrency Hardening
•  Strict Multi-Tenant RBAC (backend/app/core/security.py): Every protected endpoint enforces HS256 JWT verification, require_role(...), and enforce_restaurant_scope(...). The DEMO_USER role is explicitly restricted from mutating restaurant/menu/admin endpoints (HTTP 403), and /api/v1/voice/caller-lookup requires valid authentication.
•  Per-Turn Isolated DB Sessions & Barge-In Safety (backend/app/api/v1/voice.py): Rather than sharing one AsyncSession across concurrent WebSocket frames, each voice turn acquires a fresh AsyncSessionLocal(). If the caller interrupts (barge_in), the in-flight task cancels cleanly and invokes turn_db.rollback() without poisoning subsequent turns.
•  Shielded Disconnect Cleanup & Silence Watchdog: When a client socket drops unexpectedly, call termination logic executes inside anyio.CancelScope(shield=True) so calls accurately persist as ABANDONED or COMPLETED instead of leaking as permanent IN_PROGRESS rows. A 22-second silence watchdog politely re-engages stalled callers.
•  Trusted-Proxy Rate Limiting & Browser Security Headers (backend/app/main.py): SecurityAndTimingMiddleware injects X-Content-Type-Options, X-Frame-Options, Referrer-Policy, and Permissions-Policy: microphone=(self). Rate limiters resolve client IPs safely via trusted-proxy X-Forwarded-For checks.
•  Zero Secrets in Frontend & Decimal Financial Math: All provider keys live strictly in backend/.env. OrderEngine calculates all monetary values using Python decimal.Decimal with ROUND_HALF_UP—never floating-point guesses or LLM-generated numbers.
•  Mid-Turn LLM Failover Idempotency: If the primary cloud LLM fails midway after invoking add_order_item, the orchestrator tracks executed tool signatures so fallback providers never duplicate items onto the live invoice.
## 5.3 Version Control & GitHub Collaboration Strategy
Source code and DEPI deliverables are hosted on GitHub under the Skills Dynamix Organization repository using a clean Feature-Branching workflow:
•  Branch Isolation by Domain: Team members developed independently across feature branches (feat/voice-pipeline, feat/prompt-fulfillment, feat/hybrid-menu-rag, feat/guardrails-kds-qa) aligned with Milestones M1–M9.
•  Secret Hygiene Gate: .gitignore strictly excludes .env, backend/.env, frontend/.env.local, .venv/, node_modules/, frontend/.next/, and __pycache__/ while tracking backend/.env.example, docs/, presentation/, and infographic/.
•  Pre-Merge Verification Gates: Every milestone merge required passing backend/test_audit_remediation.py (13/13), backend/test_menu_rag.py, frontend npx tsc --noEmit (0 errors), and graphify update .
## 5.4 Installation, Configuration & Execution Guide
### System Requirements
•  Local Demo Mode: Windows 10/11 (or Linux/macOS), Python 3.11+, Node.js 20+, Modern Chromium/Edge browser with microphone access.
•  Docker Mode: Docker Engine 24+ and Docker Compose v2 with at least 4 GB free RAM.
### Configuration (backend/.env from backend/.env.example)
# Copy backend/.env.example -> backend/.env and supply your own keys:
APP_ENV=development
DEBUG=false
SECRET_KEY=<generate-strong-random-hex-key>
ALLOW_DEMO_AUTH=true          # Set false in hosted/Docker production
LLM_PROVIDER=groq             # groq | openai
LLM_MODEL=llama-3.3-70b-versatile
GROQ_API_KEY=<your-groq-key>  # Optional: deterministic Arabic fallback works offline
TTS_PROVIDER=edge-tts
TTS_VOICE_AR=ar-EG-SalmaNeural
### Option A — 1-Command Local Execution (Windows PowerShell)
.\run.ps1
# Launches FastAPI (:8000, auto-seeding backend/seed.py on empty DB) + Next.js (:3000)
# Handset: http://localhost:3000/live-calls | KDS: http://localhost:3000/orders | Menu RAG: http://localhost:3000/menu
### Option B — Production 4-Container Docker Compose
docker compose up --build -d
# Launches PostgreSQL 16 (:5432), Redis 7 (:6379), Hardened FastAPI (:8000), and Next.js (:3000)
# Automated Verification:
make test      # Run 13/13 audit suites + Hybrid Menu RAG tests
make tsc       # Run frontend TypeScript strict type-check (0 errors)
make graphify  # Synchronize Graphify AST Knowledge Graph

CHAPTER 6
# 6. Testing & Quality Assurance
## 6.1 Test Plan & Comprehensive Test Cases
VoiceDine AI's quality assurance strategy combines automated asynchronous Python backend suites, Hybrid RAG retrieval accuracy and latency benchmarks, strict frontend TypeScript compilation, and live end-to-end voice-to-KDS walkthrough validation.

## 6.2 Automated Verification Results Summary
Verified Green QA Sign-Off:  13/13 regression suites passed in backend/test_audit_remediation.py  |  100% pass in backend/test_menu_rag.py (1.63–3.11ms warm retrieval, 24/24 ai_notes)  |  0 errors in npx tsc --noEmit  |  55 active FastAPI routes verified  |  Graphify AST updated cleanly (1,224 nodes, 2,799 edges).
## 6.3 Real Bug Reports & Engineering Resolutions Log
During architectural auditing (Milestones M8–M9), six high-impact production defects were uncovered, reproduced with automated regression tests, and permanently resolved:


CHAPTER 7
# 7. Final Reports, User Manual & Project Infographic
## 7.1 End-User Operational Manual
### A. Guide for Customers / Live Demo Evaluators (/live-calls)
•  Step 1 — Launch & Connect: Open http://localhost:3000/live-calls. Confirm the active venue banner (default: شاورما أبو أنس السوري, EGP, 14% VAT). Click the green Call button on the smartphone handset to connect via WebSocket and hear the Egyptian Arabic greeting.
•  Step 2 — Place a Customized Order (Voice or Text): Speak naturally via your microphone (or type in the fallback input bar), e.g., "عاوز اتنين صاروخ شاورما فراخ بس يزود جبنة وواحد بيبسي". Watch the Live Thermal Receipt on the right populate items, prices, and "زيادة جبنة" directly underneath the dish.
•  Step 3 — Specify Pickup or Delivery & Confirm: State "توصيل لشارع الجمهورية أمام بوابة علوم" (adds deterministic 25 EGP delivery fee + 14% VAT) or "استلام من المطعم" (0 EGP delivery fee). Confirm with "تمام أكد الأوردر" to lock the receipt at [ACCEPTED] and dispatch immediately to the kitchen.
•  Step 4 — Interrupt (Barge-In) or Escalate: Speak over the AI at any time to trigger instant server-side barge-in, or ask about unlisted allergies / request a human manager to observe the honest safety disclaimer and escalation ticket.
### B. Guide for Kitchen Staff & Expo Cooks (/orders — Real-Time KDS)
•  Step 1 — Monitor Live Ticket Arrival: Open http://localhost:3000/orders. Confirmed orders arrive automatically via WebSocket (ORDER_ACCEPTED) into the 'In Kitchen Prep' (ACCEPTED) column accompanied by an acoustic kitchen chime.
•  Step 2 — Filter by Station & Read Add-On Notes: Switch across Expo, Grill, Fryer, Sushi/Cold, or Bar tabs. Inspect color-coded prep urgency timers, delivery address badges, and per-item spoken add-on notes printed under each line item.
•  Step 3 — Bump & Print Thermal Ticket: Click the 1-click bump button to advance tickets cleanly (ACCEPTED -> READY -> COMPLETED) or click Print to open the monospaced ESC/POS thermal receipt preview modal.
### C. Guide for Restaurant Owners & Managers (/menu, /calls, /)
•  Live Menu, ai_notes & 86'ing (/menu): Toggle any dish Out-of-Stock to immediately stop AI orders and broadcast ITEM_86D to KDS. Edit per-item ai_notes inline (e.g., bread type, spice warnings) and test live Hybrid RAG scores in the built-in RAG Search Bar.
•  Calls, Escalations & Analytics (/calls & /): Review historical call logs (COMPLETED / ABANDONED), inspect full turn-by-turn transcripts and tool-call latency, resolve open MANUAL_REVIEW escalations, and track EGP revenue and containment rate.
## 7.2 Project Roadmap Infographic (DEPI Round 5)
In compliance with the official DEPI Round 5 documentation and presentation guidelines, Figure 7.1 presents the unified 16:9 executive roadmap infographic summarizing VoiceDine AI's business problem, proposed solution, layered architecture, connected AI components, verified technology stack, development timeline (W5–W21), and final project outcomes at a glance.

Figure 7.1 — VoiceDine AI Official DEPI Round 5 Executive Roadmap Infographic (2560 × 1440, 16:9 Landscape).
## 7.3 Future Enhancements & Commercial Scaling Roadmap

## 7.4 Conclusion & Deliverable Sign-Off
VoiceDine AI demonstrates how modern Agentic AI systems can move beyond fragile chatbot prototypes into production-grade, deterministic hospitality software. By fusing sub-3ms Hybrid Menu RAG, bilingual Egyptian Arabic streaming voice orchestration, server-side anti-hallucination reconcilers, strict Decimal financial integrity, hardened WebSocket concurrency, and live Redis Pub/Sub KDS synchronization, the VoiceDine AI team has delivered a fully verified, reproducible graduation system ready for real-world restaurant deployment.
DEPI Round 5 Team Sign-Off (December 2026):  Fares Mohamed Awad (Team Leader)  •  Mohamed Mostafa Ahmed El-Sherif  •  Aya Shawky Mohamed Zaher  •  Mahmoud Mohamed Abdelaal El-Sayed  |  Track: Agentic AI and Generative AI System Developer.
|  | Digital Egypt Pioneers Initiative (DEPI — Round 5, 2026)
Ministry of Communications and Information Technology (MCIT)
Official Graduation Project Documentation |  |
| --- | --- | --- |
| # | Team Member (English Name) | Role | Primary Technical Ownership |
| --- | --- | --- | --- |
| 1 | Fares Mohamed Awad (Team Leader) | Voice AI Pipeline & AI Orchestrator | Real-Time Voice AI Pipeline (STT, Neural TTS + LRU cache, Arabic speech & EGP/#Order normalization, server-side barge-in) & AIOrchestrator / Function Tool Calling (8 active voice tools / 15 registry). |
| 2 | Mohamed Mostafa Ahmed El-Sherif | Conversation Design & Dialogue State | Egyptian Arabic (ar-EG) / English prompt engineering (<1,450 chars), honest VoiceDine persona, Redis dialogue state management, 0-LLM <60ms fast-paths & Pickup/Delivery address flow. |
| 3 | Aya Shawky Mohamed Zaher | Hybrid Menu RAG & Menu Knowledge | Hybrid Menu RAG Engine (NumPy subword + 14 culinary concept vectors + BM25 + RapidFuzz + RRF, 30s TTL), per-item ai_notes schema & live /menu RAG search and 86'ing UI. |
| 4 | Mahmoud Mohamed Abdelaal El-Sayed | AI Guardrails, CRM Memory & QA | Anti-hallucination post-LLM reconcilers, allergen safety & staff escalation deduplication, multi-model failover idempotency, returning caller CRM & upselling, 13/13 QA suites & analytics. |
| Chapter | Title & Major Deliverables Included | Diagrams / Artifacts |
| --- | --- | --- |
| Chapter 1 | Project Planning & Management — Proposal Summary, Gantt Plan (W5–W21), Milestones M1–M9, Team Roles Matrix, Risk Assessment & KPIs | Figure 1.1 (Gantt Chart) |
| Chapter 2 | Literature Review & Lecturer Review — Comparative Voice AI Analysis, Iterative Architectural Feedback, Improvements & DEPI Grading Criteria | Comparative Matrix & Rubric |
| Chapter 3 | Requirements Gathering — Stakeholder Analysis, 7 User Stories, FR-01..FR-15, NFR-01..NFR-07, Constraints CON-01..CON-05 & MoSCoW | Traceability & MoSCoW |
| Chapter 4 | System Analysis & Design — Problem Statement, Use Cases, Architecture, 19-Table 3NF ERD, DFD L0/L1, Sequence, Activity, FSM State, Class, UI/UX, Deployment & API Docs | Figures 4.1–4.9 (9 Diagrams) |
| Chapter 5 | Implementation (Source Code & Execution) — Modular Structure (1,224 AST Nodes), Security/Concurrency Standards, GitHub Workflow, Local & Docker Runbooks | Code Layout & CLI Runbooks |
| Chapter 6 | Testing & Quality Assurance — Test Plan (TC-01..TC-14), Automated Results (13/13 Audit, RAG 1.63–3.11ms, 0 TSC Errors) & Real Bug Log | 6 Resolved P0/P1 Bugs |
| Chapter 7 | Final Reports, User Manual & Project Infographic — End-User Manual (Caller, Kitchen, Owner), Executive Roadmap Infographic & Future Roadmap | Figure 7.1 (2560x1440 Infographic) |
| Milestone | Phase & Technical Scope | Primary Modules Delivered | Status |
| --- | --- | --- | --- |
| M1 | Demo Session Security & Deployment Protection | security.py, config.py, auth.py, voice.py, orders.py, docker-compose.yml | DONE |
| M2 | Server-Side Price, Modifier & 14% VAT Integrity | order_engine.py, menu.py, order.py, tools.py | DONE |
| M3 | Real-Time KDS Persistence, Snapshot & Streamlined UI | order_engine.py, orders.py, orders/page.tsx, api.ts | DONE |
| M4 | Bilingual Voice Flow, Fallback, Honest Escalation & AppShell | prompt_builder.py, orchestrator.py, voice.py, AppShell.tsx, live-calls/page.tsx | DONE |
| M5 | Mandatory Fulfillment Address Guard & Post-LLM Reconciliation | order.py, database.py, order_engine.py, orchestrator.py, seed.py | DONE |
| M6 | Realistic 24-Item Syrian Shawarma & Grill Menu Population | backend/seed.py (شاورما أبو أنس السوري + Bella Napoli), restaurant_ai.db | DONE |
| M7 | Hybrid Menu RAG (NumPy+BM25+RapidFuzz RRF) & Per-Item ai_notes | menu_rag.py, tools.py, prompt_builder.py, menus.py, menu/page.tsx, test_menu_rag.py | DONE |
| M8 | Architectural Audit P0/P1 Production Hardening | voice.py, orchestrator.py, security.py, main.py, tts_service.py, test_audit_remediation.py | DONE |
| M9 | Live Invoice Registration, Spoken Add-Ons & KDS ACCEPTED Dispatch | orchestrator.py, arabic_speech_normalizer.py, order_engine.py, orders.py, orders/page.tsx | DONE |
| Resource Category | Specification & Allocation |
| --- | --- |
| Human Resources | 4 DEPI Round 5 Track Engineers (Fares Mohamed Awad [Leader], Mohamed Mostafa Ahmed El-Sherif, Aya Shawky Mohamed Zaher, Mahmoud Mohamed Abdelaal El-Sayed) working in parallel feature tracks with daily integration reviews. |
| Compute & Runtime | Local Windows 11 development workstations (Python 3.11 venv, Node.js 22, SQLite WAL, FakeRedis) and Docker Engine running 4-container orchestration (PostgreSQL 16, Redis 7, FastAPI, Next.js). |
| External AI APIs | Groq Cloud API (fast tool-calling LLMs & whisper-large-v3-turbo STT), OpenAI-compatible LLM failover, Microsoft Edge-TTS (zero-cost neural Arabic TTS) / optional ElevenLabs. |
| Code Intelligence & QA | Graphify AST Knowledge Graph (1,224 nodes, zero API token cost), GitHub Organization Repository, custom Python async regression harnesses, and TypeScript compiler. |
| Team Member | Functional Domain | Exact Owned Repository Files & Components |
| --- | --- | --- |
| Fares Mohamed Awad (Team Leader) | Real-Time Voice Pipeline & AI Orchestrator | backend/app/api/v1/voice.py, backend/app/ai/orchestrator.py, backend/app/ai/tools.py, backend/app/services/tts_service.py, backend/app/services/tts_normalizer.py, backend/app/services/arabic_speech_normalizer.py, frontend/src/app/live-calls/page.tsx, run.ps1, docker-compose.yml |
| Mohamed Mostafa Ahmed El-Sherif | Conversation Design, Redis State & Fulfillment | backend/app/ai/prompt_builder.py, backend/app/core/redis.py, backend/app/core/pubsub.py, fulfillment & address extraction in orchestrator.py, frontend/src/components/layout/AppShell.tsx, frontend/src/components/venue/VenueProvider.tsx |
| Aya Shawky Mohamed Zaher | Hybrid Menu RAG Engine & Menu Knowledge | backend/app/ai/menu_rag.py, backend/app/models/menu.py, backend/app/services/menu_service.py, backend/app/api/v1/menus.py, backend/seed.py, backend/test_menu_rag.py, frontend/src/app/menu/page.tsx |
| Mahmoud Mohamed Abdelaal El-Sayed | AI Guardrails, Security, CRM Memory & QA | backend/app/services/order_engine.py, backend/app/services/cancellation_engine.py, backend/app/services/escalation_service.py, backend/app/core/security.py, backend/app/api/v1/orders.py, backend/app/api/v1/analytics.py, backend/test_audit_remediation.py, frontend/src/app/orders/page.tsx, frontend/src/app/calls/page.tsx, frontend/src/app/page.tsx |
| Risk ID | Identified Risk | Severity | Concrete Mitigation Implemented in VoiceDine AI |
| --- | --- | --- | --- |
| RSK-01 | Cloud LLM HTTP 429 Rate Limits / Outages | High | Multi-tier LLM failover (Primary Groq/OpenAI -> Secondary model -> deterministic Egyptian Arabic _process_fallback_turn) with mid-turn failover idempotency so tool mutations never double-add items. |
| RSK-02 | LLM Price, Cart, or Confirmation Hallucinations | Critical | Zero prices accepted from LLM arguments; OrderEngine resolves all base prices, size variants, modifiers, 14% VAT, and 25 EGP delivery fees strictly from DB. Empty-cart ground truth + _reconcile_unregistered_items_after_llm + _reconcile_confirmation_after_llm enforce DB sync. |
| RSK-03 | Concurrent WebSocket DB Session Races on Barge-In | High | Replaced shared session with per-turn isolated AsyncSessionLocal() in /voice/ws; barge_in aborts the active turn cleanly with turn_db.rollback(); disconnect cleanup is shielded via anyio.CancelScope(shield=True). |
| RSK-04 | Egyptian Arabic Dialect & STT Mishearings | High | Custom Arabic speech normalizer (arabic_speech_normalizer.py), RapidFuzz + NumPy subword/culinary concept Hybrid RAG, MediaRecorder + Groq whisper-large-v3-turbo fallback, and 420ms post-isFinal speech debounce. |
| RSK-05 | RBAC / Demo Token Privilege Escalation | Critical | Purged legacy 'demo-token' bypasses; locked DEMO_USER out of mutating/admin routes with HTTP 403 (require_role + enforce_restaurant_scope); authenticated /voice/caller-lookup; disabled demo auth in Docker (ALLOW_DEMO_AUTH=false). |
| RSK-06 | Browser Acoustic Echo Loops (AI Hearing Itself) | Medium | Client-side acoustic echo shield (isSelfEcho filtering), explicit server-side barge_in protocol, Audio Device switching (Speaker/Headset), and Permissions-Policy: microphone=(self). |
| KPI Metric | Target SLA | Verified Measurement / Status | Measurement Method |
| --- | --- | --- | --- |
| End-to-End Voice Latency | < 700 ms first audio | Sub-700ms target; 420ms post-isFinal debounce + 0ms pre-warmed fillers + <60ms 0-LLM fast-paths | Browser performance.now() SLA pill in /live-calls + SecurityAndTimingMiddleware |
| Warm Hybrid Menu RAG | < 3.0 ms retrieval | 1.63–3.11 ms warm query latency (30s TTL in-memory index) | backend/test_menu_rag.py benchmark harness |
| Deterministic Pricing Accuracy | 100% exact EGP | 100% (Decimal ROUND_HALF_UP; 14% VAT + 25 EGP delivery fee) | test_p0_5_delivery_fee_math in test_audit_remediation.py |
| Automated QA Pass Rate | 100% suites green | 13/13 audit suites + RAG suite + 0 TypeScript errors (55 routes) | make test & make tsc verification gates |
| Static Prompt Token Budget | < 1,450 chars | < 1,450 chars static prompt + compact 8 ACTIVE_VOICE_TOOLS | prompt_builder.py + test_menu_rag.py assertion |
| Call Containment & KDS Sync | > 85% autonomous | Real-time ORDER_ACCEPTED commit-before-broadcast + snapshot recovery | Analytics /api/v1/analytics/dashboard & KDS WS test |
| Evaluation Dimension | Traditional DTMF IVR | Rule-Based NLU Bot | Monolithic Full-Prompt LLM | VoiceDine AI (Hybrid RAG + Deterministic Tools) |
| --- | --- | --- | --- | --- |
| Colloquial ar-EG Fluency | None (keypad only) | Brittle regex / fixed intents | Good, but slow & verbose | Native ar-EG + custom normalizer & spoken add-on extraction |
| Menu Scalability & Cost | Static recordings | Manual entity retraining | Prompt bloat (>10k tokens), high HTTP 429 risk | Hybrid RAG (NumPy+BM25+RapidFuzz RRF, <3ms), prompt <1,450 chars |
| Pricing & Math Reliability | N/A (human transfer) | Hardcoded tables | Prone to LLM arithmetic / tax hallucinations | 100% DB-resolved Decimal math (14% VAT + 25 EGP delivery fee) |
| Order & Cart Ground Truth | None | Fragile slot filling | Can verbally confirm empty/unwritten carts | 8 active tools + empty-cart truth + post-LLM item/confirm reconcilers |
| Barge-In & Concurrency | DTMF interrupt only | Turn-locked | No DB session isolation on cancel | Server barge_in + per-turn AsyncSessionLocal() rollback + CancelScope |
| Live Kitchen Integration | None | Manual webhook | Unordered async writes | Commit-before-broadcast Redis Pub/Sub (ORDER_ACCEPTED) + KDS snapshot |
| Review Checkpoint | Lecturer / Architectural Feedback | Engineering Remediation Executed in VoiceDine AI |
| --- | --- | --- |
| Week 7–10 Scope & Security Audit (M1–M2) | Eliminate hardcoded 'demo-token' auth shortcuts, never trust LLM-supplied item prices, and avoid fake payment claims during live demonstrations. | Implemented venue-scoped 30-min JWTs (/auth/demo-session), locked DEMO_USER with HTTP 403 on mutations, enforced DB-only Decimal pricing (14% VAT), and explicitly disabled fake Stripe SMS links (HTTP 400). |
| Week 14–16 Prompt Bloat & Menu Notes Review (M6–M7) | Injecting 24+ Arabic dishes into every LLM turn inflates latency and token spend; chefs also need per-dish instructions (spice level, bread type) visible to the AI. | Built Hybrid Menu RAG (menu_rag.py: NumPy + BM25 + RapidFuzz RRF, 30s TTL), reduced static prompt to <1,450 chars, added menu_items.ai_notes, and built live /menu ai_notes editor + RAG search preview. |
| Week 17–18 Concurrency & Reliability Audit (M8) | Shared SQLAlchemy sessions across WebSocket barge-in interrupts risk corrupt transactions; LLM failover mid-turn can double-add items; dropped calls stay stuck IN_PROGRESS. | Refactored /voice/ws to per-turn isolated AsyncSessionLocal() with barge-in rollback, shielded disconnect cleanup in anyio.CancelScope(shield=True) marking ABANDONED, added mid-turn failover idempotency, and added 22s silence watchdog. |
| Week 18–19 Live Demo & KDS Usability Audit (M9) | Colloquial add-on notes ('بس يزود جبنة') must print directly beneath the dish on thermal receipts, and confirmed orders must appear instantly on KDS without manual refresh. | Added spoken add-on normalization ('زيادة جبنة') to order_items.special_instructions, implemented post-LLM item registration recovery, and routed ORDER_ACCEPTED directly to KDS ACCEPTED column with logged-in Owner WS auth. |
| Grading Pillar | DEPI Evaluation Expectation | VoiceDine AI Evidence & Verification |
| --- | --- | --- |
| Documentation (25%) | Complete 7-chapter technical report, proposal, UML/ERD/DFD diagrams, API docs, user manual, and 16:9 roadmap infographic uploaded to GitHub. | Delivered VoiceDine_Project_Proposal (DOCX/PDF), VoiceDine_Project_Documentation (DOCX/PDF with 10 crisp diagrams + embedded infographic), README.md, PROJECT.md, and REQUIREMENTS.md. |
| Implementation (35%) | Clean, modular, secure, reproducible source code solving a real-world Agentic AI problem with zero fabricated tech. | 55 live FastAPI routes, 19-table 3NF ORM, Hybrid Menu RAG, Next.js 14 dashboard, 1,224-node Graphify AST map, RBAC lockdown, run.ps1, and 4-container Docker Compose. |
| Testing & QA (20%) | Structured test plan, automated test scripts, latency benchmarks, and documented bug fixes. | 13/13 passing P0/P1 suites (test_audit_remediation.py), RAG accuracy & 1.63–3.11ms benchmark (test_menu_rag.py), 0 TypeScript errors, and 6 documented P0/P1 bug resolutions. |
| Presentation & Team Accountability (20%) | Clear 16:9 executive slide deck, live demo readiness, and explicit English attribution of every team member's contribution. | 14-slide VoiceDine_Final_Presentation (PPTX/PDF), 2560x1440 VoiceDine_DEPI_Infographic (PNG/PDF), and explicit module-level ownership for all 4 engineers. |
| Stakeholder | Category | Influence / Interest | Primary Expectations & Operational Needs |
| --- | --- | --- | --- |
| Restaurant Owner / Operator | Internal (Sponsor) | High / High | Zero missed phone orders, 100% accurate EGP pricing (14% VAT + 25 EGP delivery fee), live menu & ai_notes control, strict RBAC, and truthful payment reporting. |
| Kitchen Staff (Cooks & Expo) | Internal (Ops) | High / High | Instant ORDER_ACCEPTED ticket arrival in ACCEPTED prep column, 1-click bumping (ACCEPTED -> READY -> COMPLETED), station tabs (Grill/Fryer/Sushi/Bar), item add-on notes, and urgency timers. |
| Front-Desk / Call Operator | Internal (Support) | Medium / High | Truthful human escalation alerts (MANUAL_REVIEW) with conversation context and allergen flags without misleading phone-transfer claims. |
| Engineering Team | Internal (Delivery) | High / High | Clean multi-tenant isolation, per-turn DB session safety, deterministic state transitions, automated regression tests, and Graphify AST visibility. |
| Restaurant Customer (Caller) | External (End User) | High / Medium | Natural, polite Egyptian Arabic (ar-EG) / English voice ordering (<700ms target), accurate multi-item & add-on capture, barge-in support, and clear read-back confirmation. |
| External AI & Voice Providers | External (Vendors) | Medium / Low | Groq/OpenAI LLMs, Groq whisper-large-v3-turbo STT, and Edge-TTS/ElevenLabs must degrade gracefully on HTTP 429 or outages via idempotent failover and deterministic fallback. |
| ID | Actor | User Story & Acceptance Scenario |
| --- | --- | --- |
| US-01 | Caller | As a hungry customer speaking Egyptian Arabic, I want to order multiple dishes with sizes and quantities in one sentence ('عاوز اتنين صاروخ شاورما فراخ وواحد بيبسي') so the live receipt updates immediately with exact EGP totals. |
| US-02 | Caller | As a caller requesting custom food prep ('بس يزود جبنة' or 'بدون مخلل'), I want my spoken add-on normalized ('زيادة جبنة') and printed directly under that item on both the thermal invoice and kitchen ticket. |
| US-03 | Caller | As a delivery customer, I want the AI to confirm pickup vs. delivery, collect my full Egyptian street/district address ('شارع الجمهورية أمام بوابة علوم'), add the 25 EGP delivery fee + 14% VAT, and read back the total before submitting. |
| US-04 | Restaurant Manager | As a manager during peak rush, I want to 86 an out-of-stock dish or edit its chef ai_notes in /menu so the Hybrid Menu RAG immediately stops selling it and notifies active KDS screens (ITEM_86D). |
| US-05 | Caller / Operator | As a caller with a severe peanut or gluten allergy, I want the AI to check database allergens, issue an explicit safety disclaimer when cross-contamination is uncertain, avoid adding unsafe items, and log an escalation ticket. |
| US-06 | Kitchen Cook | As a grill or expo cook on /orders, I want confirmed voice orders to land immediately in 'In Kitchen Prep' (ACCEPTED) with an acoustic chime so I can bump them in 1 click (ACCEPTED -> READY -> COMPLETED). |
| US-07 | Returning Caller | As a repeat customer, I want the AI to recognize my phone number via authenticated CRM lookup, recall my favorite shawarma order and allergen alerts, and offer relevant sides or drinks. |
| Req ID | Category | Functional Requirement Specification |
| --- | --- | --- |
| FR-01 | Auth, RBAC & Multi-Tenancy | Authenticate operators (/auth/login, /register) and issue 30-min venue-scoped demo JWTs (/auth/demo-session); enforce require_role, enforce_restaurant_scope, DEMO_USER 403 lockdown, authenticated /voice/caller-lookup, and Owner/Demo WS auth on /orders/kds/ws. |
| FR-02 | Bilingual Ordering & Spoken Add-Ons | Parse Egyptian Arabic & English orders including quantities ('خمسة', '٥', '5'), sizes, modifiers, removals ('بدون بصل'), and spoken add-on notes ('بس يزود جبنة' -> 'زيادة جبنة') via 8 active live-voice tools backed by empty-cart ground truth and _reconcile_unregistered_items_after_llm. |
| FR-03 | Hybrid Menu RAG & ai_notes | Retrieve relevant menu dishes using NumPy subword/culinary vectors + BM25 + RapidFuzz via RRF (30s TTL) for search_menu and GET .../menu/rag-search; expose live ai_notes editing via PATCH .../menu/items/{item_id}. |
| FR-04 | Pricing, Delivery Fee & 14% VAT | Compute item, size variant, modifier, deterministic delivery_fee (Restaurant.default_delivery_fee = 25.0 EGP for delivery, 0.0 for pickup), discount_amount, and 14% VAT strictly from DB using Decimal (ROUND_HALF_UP). |
| FR-05 | Mandatory Fulfillment & Address | Require explicit pickup ('استلام من المطعم') vs. delivery ('توصيل دليفري') choice and detailed street/district address before confirmation via set_order_fulfillment / OrderEngine.update_fulfillment. |
| FR-06 | Thermal Receipt & KDS Rendering | Persist delivery_address on orders and normalized special_instructions on order_items, displaying both on the Live Thermal POS Receipt (/live-calls), KDS cards, and ESC/POS print modal (/orders). |
| FR-07 | Post-LLM Confirmation Reconciliation | Execute _reconcile_confirmation_after_llm whenever the caller confirms or the LLM verbally claims confirmation while the order stays DRAFT—submitting if fulfillment is complete or blocking to request missing address details. |
| FR-08 | Deterministic Order FSM | Enforce VALID_TRANSITIONS (DRAFT -> PENDING_CONFIRMATION -> CONFIRMED -> SENT_TO_POS -> ACCEPTED -> PREPARING -> READY -> COMPLETED + CANCELLED/FAILED/MANUAL_REVIEW) and reject illegal transitions. |
| FR-09 | Real-Time KDS & Snapshot Recovery | Commit DB writes prior to publish_kds_event('ORDER_ACCEPTED'), route confirmed orders directly to the ACCEPTED prep column with 1-click bump (ACCEPTED -> READY -> COMPLETED), deduplicate tickets, and support WS/HTTP snapshot recovery. |
| FR-10 | Allergen Safety & Staff Escalation | Check DB allergens strictly; on unlisted allergens or human-agent requests, state explicit safety disclaimer, avoid adding unsafe dishes, and log a deduplicated Escalation ticket (MANUAL_REVIEW) via escalate_to_human. |
| FR-11 | Caller CRM & Contextual Upselling | Look up returning caller orders and dietary/allergy profiles on authenticated lookup/initialize to personalize greetings and offer non-intrusive bucket-aware upsells (drinks/sides/desserts). |
| FR-12 | Analytics & Call Transcripts | Track call logs with accurate COMPLETED/ABANDONED outcomes, turn-by-turn transcripts (/api/v1/calls/{id}/transcript), containment rate, order volume, EGP revenue, and average duration (/api/v1/analytics/dashboard). |
| FR-13 | Instant 86'ing (Out-of-Stock) | Toggle item availability via POST .../menu/items/{item_id}/toggle-availability, immediately invalidating MenuRAGEngine cache and broadcasting ITEM_86D over Redis Pub/Sub. |
| FR-14 | Cancellation Policy Engine | Evaluate 15-minute cancellation window, prep-state rules, and caller phone ownership (preventing cross-caller cancellations) via CancellationEngine. |
| FR-15 | Multi-Venue Onboarding & Audit Logs | Support full venue onboarding (POST /api/v1/restaurants/onboard), live venue switching (VenueProvider), and immutable tenant-scoped AuditLog records. |
| NFR ID | Quality Attribute | Verified Engineering Target |
| --- | --- | --- |
| NFR-01 | Voice Latency & TTS Quality | Sub-700ms target to first spoken clause via <1,450-char static prompt, clause-chunked Edge-TTS/ElevenLabs streaming, OrderedDict LRU TTS cache, startup filler pre-warming, and Arabic #1005/fractional EGP normalization. |
| NFR-02 | Resilience & Failover Idempotency | Mid-turn failover idempotency preventing duplicate item writes across Groq/OpenAI retries; seamless fallback to Groq whisper-large-v3-turbo STT, deterministic Arabic _process_fallback_turn, and FakeRedis. |
| NFR-03 | Security & Privacy | SecurityAndTimingMiddleware with Permissions-Policy: microphone=(self), trusted-proxy X-Forwarded-For rate limiting, DEMO_USER RBAC lockdown, zero API keys in UI or /voice/ai-status, and Pydantic SanitizedStr. |
| NFR-04 | Audio UX & Session Lifecycle | 420ms post-isFinal speech debounce, client acoustic echo suppression (isSelfEcho), server-side barge_in with per-turn DB rollback, 22s silence watchdog, and anyio.CancelScope(shield=True) disconnect cleanup. |
| NFR-05 | Concurrency & Persistence | Per-turn isolated AsyncSessionLocal() in /voice/ws; SQLite WAL mode (busy_timeout=5000ms) locally and PostgreSQL 16 pooling (pool_size=20, max_overflow=10) in Docker; idempotent seeding and draft creation. |
| NFR-06 | Packaging & Reproducibility | 1-command Windows local runner (run.ps1), Makefile verification targets (test, tsc, graphify), pinned requirements.txt, and hardened Docker Compose (DEBUG=false, ALLOW_DEMO_AUTH=false). |
| NFR-07 | Maintainability & Observability | Typed Python/TypeScript codebases (0 tsc errors), structured timing headers, and continuously synchronized Graphify AST Knowledge Graph (1,224 nodes, 2,799 edges). |
| Priority | Classification | Mapped Requirements | Delivery Status |
| --- | --- | --- | --- |
| M | Must Have | FR-01..FR-10, FR-13..FR-14; NFR-02..NFR-05; CON-01..CON-05 | Implemented & Verified |
| S | Should Have | FR-11 (Caller CRM), FR-12 (Analytics), FR-15 (Onboarding/Audit), NFR-01, NFR-04 | Implemented & Verified |
| C | Could Have | NFR-06 (4-Container Docker Compose), NFR-07 (Graphify AST Sync) | Prepared & Synchronized |
| W | Won't Have (Demo Scope) | Live Stripe SMS Checkout charges, live Twilio PSTN SIP trunking, external Toast/Square writes | Intentionally Deferred (Future Roadmap) |
| Use Case | Primary Actor | Preconditions & Core System Interaction |
| --- | --- | --- |
| UC-01 Place Voice Order | Customer / Caller | Authenticated /live-calls WS session. Caller speaks/types Arabic or English dishes, quantities, sizes, and spoken add-ons; AI retrieves via Hybrid RAG (UC-08) and invokes add_order_item. |
| UC-02 Set Fulfillment & Address | Customer / Caller | Non-empty DRAFT order. AI prompts for pickup vs. delivery, validates detailed street/district address, applies 25 EGP fee if delivery, and updates live receipt. |
| UC-03 Confirm & Submit Order | Customer / Caller | Complete fulfillment details. AI invokes confirm_and_submit_order; OrderEngine locks Decimal totals (14% VAT), commits DB, and publishes ORDER_ACCEPTED. |
| UC-05 Allergen / Human Help | Customer / Operator | Unlisted allergen inquiry or explicit human request. AI states safety disclaimer, avoids adding risky dishes, and creates a deduplicated Escalation ticket (UC-11). |
| UC-06 / UC-07 KDS Bump & Print | Kitchen Staff | Authenticated KDS WS (/orders/kds/ws). Receives ORDER_ACCEPTED ticket in ACCEPTED column, views spoken add-on notes & station tags, prints ESC/POS modal, and bumps to READY -> COMPLETED. |
| UC-12 Manage Menu & RAG | Restaurant Owner | Authenticated Owner JWT. Edits per-item ai_notes, toggles instant 86'd availability (ITEM_86D), and tests live Hybrid RAG ranking via /menu. |
| Table Name | Primary Key & Foreign Keys | Critical Physical Columns & Normalization Notes |
| --- | --- | --- |
| tenants | PK: id (GUID) | name, slug (UNIQUE), subscription_tier (ENUM), is_active. Root SaaS isolation anchor. |
| users | PK: id | FK: tenant_id, restaurant_id | email (UNIQUE), hashed_password (bcrypt), full_name, role (UserRole: PLATFORM_ADMIN, RESTAURANT_OWNER, MANAGER, STAFF, DEMO_USER). |
| restaurants | PK: id | FK: tenant_id | name, slug, cuisine_type, tax_rate (FLOAT default 0.14 VAT), default_delivery_fee (FLOAT default 25.0 EGP), currency ('EGP'). |
| locations | PK: id | FK: restaurant_id, tenant_id | name, address_line1, city, phone, timezone ('Africa/Cairo'), operating_hours (JSON), holiday_hours (JSON), is_accepting_orders. |
| phone_numbers | PK: id | FK: location_id, tenant_id | number (VARCHAR(20) UNIQUE), label, is_active, after_hours_message. |
| integrations | PK: id | FK: location_id, tenant_id | provider (IntegrationProvider: local_pos, open_pos, tasty_igniter, square_sandbox), config (JSON), sync_status. |
| ai_configs | PK: id | FK: restaurant_id (UNIQUE 1:1), tenant_id | ai_name, voice_id, language, greeting, upselling_enabled, confirmation_required, cancellation_window_minutes (15), allow_cancellation_if_preparing. |
| menus | PK: id | FK: restaurant_id, tenant_id | name, description, is_active, display_order. Root of hierarchical restaurant menu. |
| menu_categories | PK: id | FK: menu_id, tenant_id | name, description, station ('grill'|'fryer'|'sushi'|'bar'), display_order, is_active. |
| menu_items | PK: id | FK: category_id, tenant_id | name, description, ai_notes (TEXT — indexed in Hybrid Menu RAG), base_price (NUMERIC 10,2), size_variants (JSON), station, is_available (86'd flag), allergens (JSON), dietary_tags (JSON). |
| modifier_groups | PK: id | FK: menu_item_id, tenant_id | name ('إضافات وتعديلات'), is_required, min_selections, max_selections, display_order. |
| modifier_options | PK: id | FK: group_id, tenant_id | name ('إضافة جبنة موتزاريلا', 'بدون مخلل'), price_adjustment (NUMERIC 10,2), is_available, is_default. |
| orders | PK: id | FK: tenant_id, restaurant_id, location_id, call_id | order_number (UniqueConstraint per restaurant_id), order_type (pickup|delivery|dine_in), delivery_address (TEXT), status (OrderStatus FSM), subtotal, tax_amount, tax_rate, delivery_fee, discount_amount, total (NUMERIC 10,2), payment_method, external_order_id. |
| order_items | PK: id | FK: order_id, menu_item_id, tenant_id | name (snapshot), quantity, size, unit_price, modifier_total, item_total (NUMERIC 10,2), special_instructions (TEXT — stores normalized spoken add-ons e.g. 'زيادة جبنة'). |
| order_item_modifiers | PK: id | FK: order_item_id, modifier_option_id, tenant_id | name (snapshot), price_adjustment (NUMERIC 10,2), is_removal (BOOLEAN). Preserves historical invoice immutability. |
| calls | PK: id | FK: tenant_id, restaurant_id, location_id | caller_number, caller_name, status (CallStatus: RINGING, IN_PROGRESS, COMPLETED, FAILED, ESCALATED, ABANDONED), call_source, duration_seconds, ai_resolution, total_tool_calls, transcript (JSON). |
| conversations | PK: id | FK: call_id, tenant_id | turn_index, role (customer|assistant|system|tool), content, tool_name, tool_args (JSON), tool_result (JSON), latency_ms. |
| escalations | PK: id | FK: call_id, tenant_id, restaurant_id, location_id, assigned_to | reason (EscalationReason e.g. ALLERGY_ALERT, CUSTOMER_REQUEST), priority (LOW..URGENT), description, ai_context (JSON), status (open|assigned|resolved|closed). |
| audit_logs | PK: id | FK: tenant_id | actor_id, actor_type (user|system|ai|webhook), event, resource_type, resource_id, before_state (JSON), after_state (JSON), metadata_extra (JSON). |
| Route / Screen | Target Persona | Key Interactive Components & Live Capabilities |
| --- | --- | --- |
| /live-calls | Customer / Demo Evaluator | Interactive smartphone handset, Web Speech hands-free mic (420ms debounce), MediaRecorder Groq STT fallback, barge-in stop button, speaker/headset selector, live <700ms SLA badge, and real-time Thermal POS Receipt (items, spoken add-on notes, 25 EGP delivery fee, 14% VAT, delivery address). |
| /orders (KDS) | Kitchen Staff & Expo | Real-time Redis Pub/Sub ticket board, 'In Kitchen Prep' (ACCEPTED) column + READY/COMPLETED lanes, station filters (Expo, Grill, Fryer, Sushi/Cold, Bar), color-coded urgency timers, acoustic chime toggle, 1-click bump button, and ESC/POS thermal print preview modal. |
| /menu | Restaurant Owner / Manager | Hierarchical 6-category menu viewer, instant 86'ing Out-of-Stock toggle (ITEM_86D broadcast), inline per-item ai_notes editor (PATCH .../items/{id}), and interactive Hybrid Menu RAG search bar showing ranked cosine/BM25/RRF scores. |
| /calls | Front-Desk Operator | Historical call log with accurate COMPLETED / ABANDONED badges, duration, tool-call count, full turn-by-turn transcript viewer, and active staff escalation ticket queue (MANUAL_REVIEW). |
| / (Dashboard) | Restaurant Owner | Executive KPI cards (containment rate, total orders, EGP revenue, average call duration), Recharts visualizations, and VenueProvider switcher across seeded venues (شاورما أبو أنس السوري & Bella Napoli Pizzeria). |
| Method | Endpoint Path | Auth / Scope | Verified Functionality |
| --- | --- | --- | --- |
| POST | /api/v1/auth/demo-session | Public (Dev) | Issues 30-min venue-scoped DEMO_USER JWT token for active restaurant. |
| POST | /api/v1/auth/login | Public | Authenticates operator credentials (bcrypt) and returns RBAC JWT. |
| POST | /api/v1/auth/register | Public | Registers a new tenant, restaurant, and RESTAURANT_OWNER user. |
| GET | /api/v1/auth/me | JWT | Returns authenticated operator profile, role, and tenant claims. |
| GET | /api/v1/restaurants/venues | JWT | Lists active tenant venues with currency (EGP), tax_rate, default_delivery_fee, and greeting. |
| POST | /api/v1/restaurants/onboard | Owner JWT | Provisions restaurant, location, AI config, and initial menu. |
| GET | /api/v1/restaurants/{id}/menu | JWT | Returns full hierarchical menu with size_variants, modifiers, allergens, and ai_notes. |
| GET | /api/v1/restaurants/{id}/menu/rag-search | JWT | Executes Hybrid Menu RAG (NumPy + BM25 + RapidFuzz RRF) and returns ranked items. |
| PATCH | /api/v1/restaurants/{id}/menu/items/{item_id} | Owner JWT | Updates item price, description, or live ai_notes and invalidates RAG cache. |
| POST | /api/v1/restaurants/{id}/menu/items/{item_id}/toggle-availability | Owner JWT | Instant 86'ing Out-of-Stock toggle + ITEM_86D Redis Pub/Sub broadcast. |
| GET | /api/v1/orders | JWT | Lists paginated tenant-scoped orders with status and search filters. |
| GET | /api/v1/orders/kds/snapshot | JWT | Returns open KDS tickets (ACCEPTED, PREPARING, READY) for instant reconnect recovery. |
| POST | /api/v1/orders | JWT | Creates a DRAFT order with pickup/delivery type and optional delivery_address. |
| POST | /api/v1/orders/{id}/items | JWT | Adds DB-verified item, size, modifiers, and spoken special_instructions. |
| POST | /api/v1/orders/{id}/confirm | JWT | Locks Decimal pricing (14% VAT + 25 EGP fee), commits DB, and publishes ORDER_ACCEPTED. |
| PATCH | /api/v1/orders/{id}/status | Staff/Owner | Advances KDS ticket state strictly via VALID_TRANSITIONS (ACCEPTED -> READY -> COMPLETED). |
| POST | /api/v1/orders/{id}/cancel | JWT | Evaluates 15-min cancellation policy and executes cancellation or MANUAL_REVIEW. |
| WS | /api/v1/orders/kds/ws | Demo/Owner | Real-time KDS WebSocket stream delivering snapshots, ORDER_ACCEPTED, and ITEM_86D. |
| GET | /api/v1/voice/ai-status | JWT | Reports truthful LLM readiness and TTS voice config without leaking API keys. |
| POST | /api/v1/voice/chat | JWT | HTTP voice/chat turn endpoint executing AIOrchestrator and post-LLM reconcilers. |
| POST | /api/v1/voice/tts | JWT | Synthesizes Egyptian Arabic MP3 speech via OrderedDict LRU TTS cache. |
| POST | /api/v1/voice/caller-lookup | JWT (Locked) | Authenticated returning customer CRM lookup by phone number. |
| WS | /api/v1/voice/ws | JWT | Bidirectional streaming voice WS with per-turn DB isolation, barge_in, Groq STT & 22s watchdog. |
| GET | /api/v1/calls & /escalations | JWT | Lists call records, turn transcripts, and staff escalation tickets. |
| GET | /api/v1/analytics/dashboard | JWT | Computes containment rate, order totals, EGP revenue, and average call duration. |
| Test ID | Automated Suite / Verification Script | Scenario Tested & Expected Outcome | Result |
| --- | --- | --- | --- |
| TC-01 | test_p0_3_and_p0_4_security_rbac | DEMO_USER receives HTTP 403 on menu/admin mutations; unauthenticated /voice/caller-lookup rejected (401); trusted-proxy XFF & Permissions-Policy headers enforced. | PASS |
| TC-02 | test_p0_5_delivery_fee_math | Delivery order adds 25.0 EGP delivery_fee + 14% VAT via Decimal ROUND_HALF_UP; pickup sets delivery_fee = 0.0; discount_amount applies cleanly. | PASS |
| TC-03 | test_p1_1_and_p1_3_tts_and_stt | OrderedDict LRU TTS cache evicts oldest entry cleanly; Arabic #1005 & fractional EGP TTS normalizer formats cleanly; Groq Whisper STT fallback decodes audio. | PASS |
| TC-04 | test_p0_2_mid_turn_failover_idempotency | Simulated primary LLM crash after add_order_item triggers fallback without duplicating item quantity on live invoice. | PASS |
| TC-05 | test_p1_4_modify_and_remove_by_item_name | Caller modifies quantity or removes dish by Arabic item_name without requiring 1-based numeric index. | PASS |
| TC-06 | test_p1_5_premature_confirmation_suppression | LLM attempting to confirm an incomplete or missing-address order is blocked by _reconcile_confirmation_after_llm. | PASS |
| TC-07 | test_p1_7_cross_caller_cancel_guard | Caller A cannot cancel an order belonging to Caller B even if guessing a 4-digit order_number. | PASS |
| TC-08 | test_p0_1_per_turn_session_and_barge_in_safety | Simulated WS barge_in cancels active turn and rolls back isolated AsyncSessionLocal() cleanly; disconnect persists ABANDONED via shielded CancelScope. | PASS |
| TC-09 | test_live_invoice_registration_and_recovery | Empty-cart ground truth & _reconcile_unregistered_items_after_llm recover spoken dishes missed by LLM tool calling. | PASS |
| TC-10 | test_item_addons_and_notes_on_invoice | Colloquial spoken add-ons ('بس يزود جبنة') normalize to 'زيادة جبنة' and persist on order_items.special_instructions for receipt & KDS. | PASS |
| TC-11 | test_confirmed_order_dispatches_to_kds_end_to_end | Confirmed order commits DB before publishing ORDER_ACCEPTED, appears in list_open_kds_orders (ACCEPTED), accepts Owner WS JWT, and bumps to READY -> COMPLETED. | PASS |
| TC-12 | backend/test_menu_rag.py | 24/24 seeded items carry ai_notes; warm Hybrid RAG runs in 1.63–3.11ms; colloquial Arabic queries rank exact dishes #1; 30s TTL & cache invalidation pass; static prompt <1,450 chars. | PASS |
| TC-13 | npx tsc --noEmit (Frontend) | Full Next.js 14 / React 18 / TypeScript 5.6 strict compilation across all pages and API client modules. | 0 Errors |
| TC-14 | FastAPI App Boot & Route Audit | Backend boots cleanly, auto-seeds 2 venues (24 items + 7 modifiers), and registers all 55 active routes (49 under /api/v1). | 55 Routes |
| Bug ID | Severity | Observed Failure & Root Cause | Permanent Engineering Resolution |
| --- | --- | --- | --- |
| BUG-01 | P0 Critical | Shared SQLAlchemy AsyncSession across /voice/ws frames threw InvalidRequestError / corrupted state when caller barge-in aborted a mid-flight turn. | Replaced shared WS session with per-turn isolated AsyncSessionLocal() + explicit turn_db.rollback() on barge_in and shielded disconnect cleanup (anyio.CancelScope(shield=True)). |
| BUG-02 | P0 Critical | Mid-turn LLM provider failover (e.g., HTTP 429 on second completion step) re-executed add_order_item, doubling customer cart quantities. | Added mid-turn tool-execution idempotency ledger inside AIOrchestrator so retried/fallback completions never replay already-committed cart mutations. |
| BUG-03 | P0 Critical | DEMO_USER tokens could invoke menu/item mutation routes and /voice/caller-lookup lacked strict auth enforcement. | Implemented require_role & enforce_restaurant_scope RBAC guards locking DEMO_USER out of admin mutations (HTTP 403) and requiring valid JWT auth on /voice/caller-lookup. |
| BUG-04 | P1 High | LLM occasionally verbally acknowledged a dish or claimed an order was confirmed while the underlying DB cart stayed empty or DRAFT. | Engineered empty-cart ground truth injection, _reconcile_unregistered_items_after_llm, and _reconcile_confirmation_after_llm to guarantee 100% DB-to-speech truth. |
| BUG-05 | P1 High | Spoken Arabic item customizations ('بس يزود جبنة') were dropped or stored only in free chat rather than printed beneath the dish on thermal invoices. | Enhanced arabic_speech_normalizer.py and deterministic utterance extraction to normalize spoken add-ons ('زيادة جبنة') directly into order_items.special_instructions. |
| BUG-06 | P1 High | Confirmed orders marked ACCEPTED did not appear in KDS 'In Kitchen Prep' filter, and logged-in RESTAURANT_OWNER JWTs were rejected by /orders/kds/ws. | Updated list_open_kds_orders & /orders UI to include ACCEPTED tickets, published ORDER_ACCEPTED post-commit, enabled Owner JWT auth on KDS WS, and added 1-click ACCEPTED -> READY -> COMPLETED bump. |
| Enhancement Track | Technical Scope | Commercial Value for Egyptian & Regional Chains |
| --- | --- | --- |
| Live PSTN / SIP Telephony | Integrate Twilio Voice TwiML & Bidirectional 8kHz mu-law Media Streams with front-desk <Dial> warm handoff. | Enables real landline/mobile customers to call restaurant hotlines directly without a web browser. |
| PCI Stripe SMS Checkout | Activate out-of-band Stripe Checkout 1-click mobile SMS payment links with checkout.session.completed webhooks. | Captures prepaid digital payments securely while strictly preserving CON-02 (zero card numbers spoken over voice). |
| Cloud POS Connectors | Implement Toast POS v2, Square Orders API, Clover REST API, and LAN ESC/POS thermal printer adapters behind IPOSConnector. | Drops VoiceDine seamlessly into existing restaurant POS hardware without manual re-keying. |
| Multi-Branch pgvector & Caddy SSL | Scale Menu RAG to PostgreSQL pgvector with Caddy automated Let's Encrypt HTTPS/WSS reverse proxy and multi-branch routing. | Supports 50+ franchise branches and 1,000+ SKU catalogs with automatic TLS termination. |