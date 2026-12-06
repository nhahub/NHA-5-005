# Graph Report - Call center project  (2026-12-04)

## Corpus Check
- 112 files · ~147,469 words
- Verdict: corpus is large enough that graph structure adds value.

## Summary
- 1295 nodes · 2869 edges · 106 communities (89 shown, 8 thin omitted)
- Extraction: 90% EXTRACTED · 10% INFERRED · 0% AMBIGUOUS · INFERRED: 275 edges (avg confidence: 0.94)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `3448a783`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- database.py
- ._merge_display_modifiers
- ApiClient
- test_audit_remediation.py
- synthesize_speech
- LocalPOSConnector
- AIOrchestrator
- orchestrator.py
- package.json
- orders.py
- compilerOptions
- voice.py
- create_sms_payment_link.py
- ._maybe_recover_followup_item_customization
- parse_menu_text_heuristically
- test_twilio_webhook.py
- benchmark_voice_turn.py
- .stream_message
- next.config.js
- order_engine.py
- VoiceDine AI — Requirements Gathering & Specification Document
- SecurityAndTimingMiddleware
- TTSUpstreamError
- schemas/restaurant.py
- What You Must Do When Invoked
- OrderEngine
- escalations.py
- simulate_pos_push.py
- VoiceDine AI — Autonomous Restaurant Voice Call Center
- graphify reference: extra exports and benchmark
- Restaurant POS Integrations Skill
- Twilio Voice & Telephony Skill
- tts_service.py
- VoiceDine Commercial Restaurant Voice SaaS Rules
- realtime_audio_bridge.py
- simulate_kds_events.py
- verify_tenant_isolation.py
- Stripe SMS Payment Integration Skill
- crm_lookup_simulator.py
- Caller CRM & Memory Skill
- graphify reference: query, path, explain
- Twilio Voice TwiML Cheatsheet for VoiceDine
- Voice Latency & Conversational Evals Skill
- Agent Guidelines & Always-On Directives
- AI Menu Extractor Skill
- compute_call_economics
- Call Analytics & Cost Monitoring Skill
- Docker Production Deployment Skill
- Kitchen Display System (KDS) Skill
- Multi-Tenant SaaS Security & Isolation Skill
- OpenAI Realtime Voice Skill
- deploy_check.py
- graphify reference: add a URL and watch a folder
- graphify reference: commit hook and native CLAUDE.md integration
- graphify reference: incremental update and cluster-only
- graphify reference: GitHub clone and cross-repo merge
- graphify reference: transcribe video and audio
- rules/graphify.md
- extraction-spec.md
- workflows/graphify.md
- menus.py
- ._resolve_modifiers_and_notes
- normalize_arabic_text
- arabic_speech_normalizer.py
- auth.py
- prewarm_tts_phrases
- schemas/menu.py
- layout.tsx
- redis.py
- app/page.tsx
- EscalationService
- security.py
- _LRUAudioCache
- prompt_builder.py
- CancellationEngine
- VoiceDine_Project_Proposal_1aca10e4.md
- ._augment_messages_with_rag
- VoiceDine_Project_Documentation_935a77bc.md
- analytics.py
- 4. System Analysis & Design
- serialize_order_for_kds
- orders/page.tsx
- 7. Final Reports, User Manual & Project Infographic
- 1. Project Planning & Management
- 5. Implementation (Source Code & Execution)
- .initialize
- 3. Requirements Gathering
- User
- 4.4 Data Flow & System Behavior Diagrams
- _synthesize_with_elevenlabs
- 2. Literature Review & Lecturer Review
- Settings
- 6. Testing & Quality Assurance
- .add_item
- Project: VoiceDine AI — Restaurant Voice Call Center
- MenuService
- live-calls/page.tsx

## God Nodes (most connected - your core abstractions)
1. `AIOrchestrator` - 102 edges
2. `User` - 55 edges
3. `OrderEngine` - 54 edges
4. `ApiClient` - 47 edges
5. `Restaurant` - 45 edges
6. `normalize_arabic_text()` - 43 edges
7. `MenuService` - 37 edges
8. `Order` - 34 edges
9. `GUID` - 31 edges
10. `Location` - 31 edges

## Surprising Connections (you probably didn't know these)
- `AIOrchestrator` --uses--> `MenuRAGEngine`  [INFERRED]
  backend/app/ai/orchestrator.py → backend/app/ai/menu_rag.py
- `MenuService` --uses--> `MenuRAGEngine`  [INFERRED]
  backend/app/services/menu_service.py → backend/app/ai/menu_rag.py
- `AIOrchestrator` --uses--> `CanonicalOrder`  [INFERRED]
  backend/app/ai/orchestrator.py → backend/app/integrations/base.py
- `AIOrchestrator` --uses--> `Conversation`  [INFERRED]
  backend/app/ai/orchestrator.py → backend/app/models/call.py
- `AIOrchestrator` --uses--> `Order`  [INFERRED]
  backend/app/ai/orchestrator.py → backend/app/models/order.py

## Import Cycles
- None detected.

## Communities (106 total, 8 thin omitted)

### Community 0 - "database.py"
Cohesion: 0.13
Nodes (21): MenuRAGEngine, Singleton manager maintaining per-restaurant Hybrid RAG indices with instant…, get_settings(), init_db(), Async SQLAlchemy database engine and session management., Create all tables on startup and ensure new columns and indexes exist on legacy…, set_sqlite_pragma(), close_redis() (+13 more)

### Community 1 - "._merge_display_modifiers"
Cohesion: 0.15
Nodes (7): Build a crisp MSA reply directly from verified tool outputs with modifier read-…, Merge OrderItemModifier names and comma-split special_instructions without…, Serialize an OrderItem including deduplicated modifiers and…, Keep a natural Arabic spoken name by stripping English parentheticals and slash…, Classify a menu item into mains, sides, drinks, or desserts (category-first,…, Generate a concise, menu-grounded upsell question based on what is missing from…, Format an added order item in crisp MSA including quantity, size, and modifiers.

### Community 2 - "ApiClient"
Cohesion: 0.11
Nodes (3): MenuManagementPage(), ApiClient, getWsBase()

### Community 3 - "test_audit_remediation.py"
Cohesion: 0.13
Nodes (35): Call, CallStatus, Call, Conversation, Escalation ORM models for voice session tracking., Location, Restaurant, normalize_stt_transcript(), Repair common Egyptian restaurant STT misrecognitions, English food loanwords,…, VoiceProfile (+27 more)

### Community 4 - "synthesize_speech"
Cohesion: 0.22
Nodes (9): Request, Synthesize an agent reply with the Egyptian Arabic customer-service neural…, text_to_speech(), prepare_text_for_speech(), Return MP3 audio bytes for ``text`` and the voice profile used., Normalize raw LLM text into natural spoken Egyptian colloquial Arabic., synthesize_speech(), main() (+1 more)

### Community 5 - "LocalPOSConnector"
Cohesion: 0.09
Nodes (22): ABC, CanonicalOrder, ConnectionStatus, IPOSConnector, POSOrderResponse, POSOrderStatus, IPOSConnector: Abstract base class defining the canonical POS interface. All…, Canonical POS interface. Implementations must map external APIs to this… (+14 more)

### Community 6 - "AIOrchestrator"
Cohesion: 0.17
Nodes (8): AIOrchestrator, Orchestrates conversations, tool calling, and order state., Strip conversational/delivery wrappers and reject non-location phrases or food…, Return 'complete' for street/landmark/number addresses, or 'partial' for vague…, Deterministic tool-calling fallback in Modern Standard Arabic., Execute an AI tool call against backend services., Record pickup vs. delivery choice and delivery address on state and Order., CanonicalOrderItem

### Community 7 - "orchestrator.py"
Cohesion: 0.29
Nodes (4): AI Call Orchestrator: Manages the conversation flow, tool execution, and…, AI Tool Definitions: Strict schema definitions for LLM function calling.…, Conversation, Individual message turns within a call.

### Community 8 - "package.json"
Cohesion: 0.06
Nodes (33): dependencies, lucide-react, next, react, react-dom, recharts, devDependencies, autoprefixer (+25 more)

### Community 9 - "orders.py"
Cohesion: 0.11
Nodes (40): add_item(), cancel_order(), confirm_order(), create_order(), get_kds_snapshot(), get_order(), _handle_kds_ws(), kds_websocket_alias() (+32 more)

### Community 10 - "compilerOptions"
Cohesion: 0.11
Nodes (17): compilerOptions, allowJs, esModuleInterop, incremental, isolatedModules, jsx, lib, module (+9 more)

### Community 11 - "voice.py"
Cohesion: 0.11
Nodes (31): CallerLookupRequest, _evaluate_openai_readiness(), get_ai_status(), get_call_transcript(), list_calls(), lookup_caller(), _normalize_stt_text(), AsyncSession (+23 more)

### Community 12 - "create_sms_payment_link.py"
Cohesion: 0.29
Nodes (9): format_sms_message(), generate_mock_stripe_session(), main(), Any, Simulate Stripe checkout.Session.create response., Simulator for generating SMS checkout links and testing Stripe webhook…, Format SMS text message sent to the caller., Generate mock checkout.session.completed event. (+1 more)

### Community 13 - "._maybe_recover_followup_item_customization"
Cohesion: 0.13
Nodes (12): _coerce_positive_qty(), Safely coerce tool quantity arguments (int, float, digit str, or Arabic word)…, Normalize Arabic food text, unifying 'لحمه'/'لحمة' -> 'لحم' for Shawarma/meat…, Extract canonical size cue ('كبير', 'وسط', 'صغير', 'دبل', 'سنجل') from an…, Fallback deterministic multi-item extractor across customer turns (and…, Resolve item name in English or Arabic to an actual menu item using fast in-…, Ensure active restaurant menu tree, flat items, and RAG index are cached in…, Normalize colloquial/English sizes (e.g. 'single', 'double', 'large') to… (+4 more)

### Community 14 - "parse_menu_text_heuristically"
Cohesion: 0.40
Nodes (5): main(), parse_menu_text_heuristically(), Any, Parse common restaurant menu line formats using robust regex patterns. Handles…, Menu text extraction tool that converts unstructured menu text into VoiceDine…

### Community 15 - "test_twilio_webhook.py"
Cohesion: 0.40
Nodes (5): generate_mock_twiml(), Generate expected TwiML response for Twilio Voice stream connection., Test script for simulating Twilio inbound phone call webhook and TwiML…, Simulate parsing Twilio form-data and generating the TwiML stream payload., simulate_incoming_call()

### Community 16 - "benchmark_voice_turn.py"
Cohesion: 0.50
Nodes (4): Calculate pipeline stage metrics., Benchmark voice response latency and evaluation simulator for VoiceDine. Usage:…, run_benchmark(), simulate_turn_latency()

### Community 17 - ".stream_message"
Cohesion: 0.12
Nodes (13): Process a customer message and return the AI response., Streaming version of process_message with real-time clause chunking and tool…, Persist extracted pickup/delivery mode and address verification flags to state…, Return True if the assistant text claims the order was already confirmed/sent…, Return True if any user message in conversation history mentions a dish or food…, Auto-recover unregistered order items when DB cart has 0 items but LLM claimed…, Enforce server-side order confirmation if caller requested or LLM claimed…, Log a conversation turn to the database using in-memory state/turn_index. (+5 more)

### Community 19 - "order_engine.py"
Cohesion: 0.15
Nodes (15): OrderItem, OrderItemModifier, OrderStatus, OrderType, PaymentMethod, str, Order, OrderItem, OrderItemModifier ORM models with deterministic state machine., AuditService (+7 more)

### Community 21 - "VoiceDine AI — Requirements Gathering & Specification Document"
Cohesion: 0.11
Nodes (17): 1. Identify Stakeholders, 2. Plan the Approach, 3. Conduct Elicitation (Business Needs & Problems Solved), 4. Document Observations & Findings, 5. Analyze and Prioritize (MoSCoW Framework), 6. Verify and Validate, 7. Manage Changes, A. Functional Requirements (`FR`) (+9 more)

### Community 27 - "SecurityAndTimingMiddleware"
Cohesion: 0.40
Nodes (4): Request, HTTP middleware to: 1. Measure total request execution time and inject…, SecurityAndTimingMiddleware, BaseHTTPMiddleware

### Community 28 - "TTSUpstreamError"
Cohesion: 0.29
Nodes (7): Synthesize via Edge TTS (Azure Neural voices) keeping crisp MSA voices first., Base error for speech synthesis., The neural voice service failed or returned no audio., _synthesize_with_edge_tts(), TTSError, TTSUpstreamError, Exception

### Community 31 - "schemas/restaurant.py"
Cohesion: 0.17
Nodes (17): AIConfigResponse, AIConfigUpdate, LocationCreate, LocationResponse, LocationUpdate, LoginRequest, OnboardCategory, OnboardMenuItem (+9 more)

### Community 32 - "What You Must Do When Invoked"
Cohesion: 0.07
Nodes (26): For /graphify add and --watch, For /graphify query, For the commit hook and native CLAUDE.md integration, For --update and --cluster-only, /graphify, Honesty Rules, Interpreter guard for subcommands, Part A - Structural extraction for code files (+18 more)

### Community 33 - "OrderEngine"
Cohesion: 0.15
Nodes (16): Order, OrderEngine, UUID, Remove an item from the order by its index (0-based)., Modify an existing order item (quantity, size, modifiers)., Calculate and return the order total breakdown including delivery_fee and…, Update order fulfillment type (pickup/delivery) and delivery address on the…, Move from DRAFT → PENDING_CONFIRMATION → CONFIRMED. Idempotent: If already… (+8 more)

### Community 34 - "escalations.py"
Cohesion: 0.13
Nodes (18): API Router: aggregates all v1 route modules., EscalationListResponse, EscalationResponse, list_escalations(), AsyncSession, BaseModel, get, patch (+10 more)

### Community 35 - "simulate_pos_push.py"
Cohesion: 0.33
Nodes (10): CanonicalOrder, CanonicalOrderItem, format_thermal_ticket(), main(), Simulation script for converting VoiceDine canonical orders into Toast, Square,…, Map canonical order to Toast v2 bulk orders payload., Map canonical order to Square Orders v2 payload., Format ESC/POS kitchen print string. (+2 more)

### Community 36 - "VoiceDine AI — Autonomous Restaurant Voice Call Center"
Cohesion: 0.18
Nodes (10): API Endpoints Reference (`/api/v1`), Architecture Overview, Getting Started, Key Features, Local Verification Commands (`Makefile`), Option A: Local Quick Start (Windows PowerShell), Option B: Docker Compose Stack, Project Structure (+2 more)

### Community 37 - "graphify reference: extra exports and benchmark"
Cohesion: 0.22
Nodes (8): graphify reference: extra exports and benchmark, Step 6b - Wiki (only if --wiki flag), Step 7 - Neo4j export (only if --neo4j or --neo4j-push flag), Step 7a - FalkorDB export (only if --falkordb or --falkordb-push flag), Step 7b - SVG export (only if --svg flag), Step 7c - GraphML export (only if --graphml flag), Step 7d - MCP server (only if --mcp flag), Step 8 - Token reduction benchmark (only if total_words > 5000)

### Community 38 - "Restaurant POS Integrations Skill"
Cohesion: 0.22
Nodes (8): 1. Canonical POS Interface (`IPOSConnector`), 2. Toast POS v2 Integration, 3. Square POS Integration, 4. Kitchen Thermal Receipt Printer (ESC/POS), 5. Testing & Verification, Mapping Principles:, Mapping Principles:, Restaurant POS Integrations Skill

### Community 39 - "Twilio Voice & Telephony Skill"
Cohesion: 0.22
Nodes (8): 1. Architecture Overview, 2. Inbound Webhook Handling, 3. WebSocket Media Stream Protocol, 4. Live Staff Transfer (Human Handoff), 5. Testing & Verification, Messages Received from Twilio:, Messages Sent to Twilio:, Twilio Voice & Telephony Skill

### Community 40 - "tts_service.py"
Cohesion: 0.23
Nodes (11): close_tts_http_session(), _coerce_prosody_sign(), Neural Text-to-Speech service (Microsoft Azure Neural voices via edge-tts &…, Cleanly close the shared module-level TTS HTTP session during app shutdown., Input text, voice, or prosody configuration is invalid., Choose voice + prosody for Modern Standard Arabic., resolve_voice_profile(), TTSValidationError (+3 more)

### Community 41 - "VoiceDine Commercial Restaurant Voice SaaS Rules"
Cohesion: 0.25
Nodes (7): 1. Zero API Key Exposure in Frontend, 2. Multi-Tenant Restaurant Isolation, 3. Telephony Safety & Graceful Human Fallback, 4. Financial & Order Data Integrity, 5. Real-Time Kitchen & Caller Operations, 6. Real-Time Voice Streaming & Low Latency, VoiceDine Commercial Restaurant Voice SaaS Rules

### Community 42 - "realtime_audio_bridge.py"
Cohesion: 0.25
Nodes (7): format_twilio_clear_message(), mulaw_to_pcm16_24k(), pcm16_24k_to_mulaw(), OpenAI Realtime Audio Bridge Simulation. Demonstrates bi-directional G.711 mu-…, Convert 8kHz G.711 mu-law from Twilio into 24kHz PCM16 for OpenAI Realtime., Convert 24kHz PCM16 from OpenAI into 8kHz G.711 mu-law for Twilio phone stream., Twilio instruction to immediately dump buffered audio on caller interruption.

### Community 43 - "simulate_kds_events.py"
Cohesion: 0.29
Nodes (6): calculate_ticket_urgency(), Any, Kitchen Display System (KDS) Event Simulator. Demonstrates ticket splitting by…, Splits a canonical order ticket into individual station screens., Calculates color tier for KDS ticket header based on elapsed prep time., route_ticket_by_station()

### Community 44 - "verify_tenant_isolation.py"
Cohesion: 0.38
Nodes (5): assert_tenant_access(), Multi-Tenant Isolation Audit Script. Validates that simulated user requests…, Verifies that the user context has explicit rights to access…, self_or_list(), TenantContext

### Community 45 - "Stripe SMS Payment Integration Skill"
Cohesion: 0.29
Nodes (6): 1. End-to-End Payment Flow, 2. Stripe Checkout Session Configuration, 3. Twilio SMS Dispatch, 4. Webhook Handler (`checkout.session.completed`), 5. Testing & Verification, Stripe SMS Payment Integration Skill

### Community 46 - "crm_lookup_simulator.py"
Cohesion: 0.33
Nodes (5): generate_personalized_greeting(), inject_allergy_guardrails(), Customer CRM Lookup & Prompt Personalization Simulator. Demonstrates caller…, Generates customized voice prompt greeting based on phone number history., Generates prompt constraint if customer has known allergies.

### Community 47 - "Caller CRM & Memory Skill"
Cohesion: 0.33
Nodes (5): 1. Zero-Latency Pre-Call Lookup, 2. Dynamic Greeting Personalization Pattern, 3. Customer Profile Schema, 4. Privacy & Consent, Caller CRM & Memory Skill

### Community 48 - "graphify reference: query, path, explain"
Cohesion: 0.33
Nodes (5): For /graphify explain, For /graphify path, graphify reference: query, path, explain, Step 0 — Constrained query expansion (REQUIRED before traversal), Step 1 — Traversal

### Community 49 - "Twilio Voice TwiML Cheatsheet for VoiceDine"
Cohesion: 0.33
Nodes (5): 1. Bi-directional Media Stream, 2. Live Human Staff Transfer (Fallback), 3. Play Pre-recorded Audio or Neural Voice, 4. Audio Specifications, Twilio Voice TwiML Cheatsheet for VoiceDine

### Community 50 - "Voice Latency & Conversational Evals Skill"
Cohesion: 0.33
Nodes (5): 1. Production Voice Latency Budget (Target: < 700ms), 2. Barge-In (Interruption Handling) Protocol, 3. Core Evaluation Scenarios, 4. Running the Benchmark Harness, Voice Latency & Conversational Evals Skill

### Community 51 - "Agent Guidelines & Always-On Directives"
Cohesion: 0.40
Nodes (4): 1. Always Use Graphify for Codebase & Architecture Questions, 2. VoiceDine Restaurant SaaS Core Rules, 3. Always-On Production Skills Suite, Agent Guidelines & Always-On Directives

### Community 52 - "AI Menu Extractor Skill"
Cohesion: 0.40
Nodes (4): 1. Target Schema (`RestaurantOnboardRequest`), 2. LLM Extraction Prompt, 3. Python Extraction Tool, AI Menu Extractor Skill

### Community 53 - "compute_call_economics"
Cohesion: 0.40
Nodes (4): compute_call_economics(), Any, Voice Call Unit Economics and ROI Calculator. Demonstrates telecommunication…, Calculates granular call costs and net restaurant savings.

### Community 54 - "Call Analytics & Cost Monitoring Skill"
Cohesion: 0.40
Nodes (4): 1. Unit Economics Formula, 2. Business KPI Metrics, 3. Real-Time Sentiment & Frustration Detection, Call Analytics & Cost Monitoring Skill

### Community 55 - "Docker Production Deployment Skill"
Cohesion: 0.40
Nodes (4): 1. Multi-Container Orchestration (`docker-compose.prod.yml`), 2. Caddyfile Configuration (Zero-Config SSL & WSS), 3. Pre-Flight Deployment Checklist, Docker Production Deployment Skill

### Community 56 - "Kitchen Display System (KDS) Skill"
Cohesion: 0.40
Nodes (4): 1. Ticket Lifecycle & State Transitions, 2. Station Routing Architecture, 3. Real-Time WebSocket Message Schema, Kitchen Display System (KDS) Skill

### Community 57 - "Multi-Tenant SaaS Security & Isolation Skill"
Cohesion: 0.40
Nodes (4): 1. Multi-Tenant Role Hierarchy, 2. Strict Tenant Scoping in FastAPI, 3. Database Query Isolation Rule, Multi-Tenant SaaS Security & Isolation Skill

### Community 58 - "OpenAI Realtime Voice Skill"
Cohesion: 0.40
Nodes (4): 1. Realtime Architecture & Audio Pipeline, 2. Session Configuration Payload, 3. Barge-in / Interruption Protocol, OpenAI Realtime Voice Skill

### Community 59 - "deploy_check.py"
Cohesion: 0.50
Nodes (3): check_deployment_readiness(), Pre-flight Production Deployment Checker. Verifies essential environment…, Audits environment configuration for cloud readiness.

### Community 60 - "graphify reference: add a URL and watch a folder"
Cohesion: 0.50
Nodes (3): For /graphify add, For --watch, graphify reference: add a URL and watch a folder

### Community 61 - "graphify reference: commit hook and native CLAUDE.md integration"
Cohesion: 0.50
Nodes (3): For git commit hook, For native CLAUDE.md integration, graphify reference: commit hook and native CLAUDE.md integration

### Community 62 - "graphify reference: incremental update and cluster-only"
Cohesion: 0.50
Nodes (3): For --cluster-only, For --update (incremental re-extraction), graphify reference: incremental update and cluster-only

### Community 68 - "menus.py"
Cohesion: 0.26
Nodes (18): create_category(), create_menu(), create_menu_item(), get_full_menu(), AsyncSession, get, patch, post (+10 more)

### Community 69 - "._resolve_modifiers_and_notes"
Cohesion: 0.33
Nodes (3): Resolve a spoken/requested modifier name against menu_item['modifier_groups']…, Normalize colloquial Arabic add-on/removal/reduction phrases into clean POS…, Resolve requested modifiers & special instructions against…

### Community 70 - "normalize_arabic_text"
Cohesion: 0.10
Nodes (15): _extract_quantity_from_text(), Detect pickup/delivery choice, clean delivery address, and return (type, addr,…, Detect pickup vs. delivery choice and extract delivery address from caller…, Alias for pickup/delivery fulfillment extraction., Return True only when caller explicitly commands final order submission in this…, Return True if the caller explicitly asked to confirm/submit the order., Extract ('add'|'remove'|'reduce'|'note', normalized_core_topic) for conflict…, Return True if the caller also asked a menu/price/policy question or requested… (+7 more)

### Community 71 - "arabic_speech_normalizer.py"
Cohesion: 0.07
Nodes (38): _encode_dense_vector(), MenuRAGDocument, UUID, Multi-Tenant Hybrid Menu RAG Engine for VoiceDine. Combines: 1. Dense…, Encode weighted text fields into an L2-normalized float32 vector (subword…, In-memory hybrid Vector + BM25 + Fuzzy index for a single restaurant's menu., Return [(doc_idx, hybrid_score, vec_score, bm25_score)] sorted descending., Retrieve top_k relevant menu items using multi-clause Hybrid Vector + BM25 RRF. (+30 more)

### Community 72 - "auth.py"
Cohesion: 0.17
Nodes (20): create_demo_session(), DemoSessionRequest, DemoSessionResponse, get_me(), login(), AsyncSession, BaseModel, get (+12 more)

### Community 73 - "prewarm_tts_phrases"
Cohesion: 0.50
Nodes (4): prewarm_tts_phrases(), Pre-synthesize a list of phrases into the LRU audio cache., Pre-synthesize common conversational fillers into the LRU audio cache on…, warmup_filler_cache()

### Community 74 - "schemas/menu.py"
Cohesion: 0.17
Nodes (17): Common Pydantic types, validators, and sanitization schemas for VoiceDine., Sanitize input string by removing dangerous HTML/JS tags, scripts, and event…, sanitize_html(), MenuCategoryCreate, MenuCategoryResponse, MenuCreate, MenuItemCreate, MenuItemResponse (+9 more)

### Community 75 - "layout.tsx"
Cohesion: 0.40
Nodes (3): metadata, VenueProvider(), next

### Community 76 - "redis.py"
Cohesion: 0.18
Nodes (16): UUID, Redis Pub/Sub Event Broadcaster for Kitchen Display System (KDS). Enables real-…, Async generator yielding parsed events from kds:{restaurant_id} channel., subscribe_kds_events(), cache_menu(), check_rate_limit(), get_cached_menu(), get_conversation_state() (+8 more)

### Community 77 - "app/page.tsx"
Cohesion: 0.14
Nodes (22): CallsPage(), dateTime(), duration(), TranscriptTurn, View, MenuItem, useDebounce(), DashboardMetrics (+14 more)

### Community 78 - "EscalationService"
Cohesion: 0.23
Nodes (11): publish_kds_event(), Publish a real-time event to the restaurant's KDS channel (kds:{restaurant_id})., Escalation, EscalationPriority, EscalationReason, str, EscalationService, AsyncSession (+3 more)

### Community 79 - "security.py"
Cohesion: 0.13
Nodes (20): _check_memory_rate_limit(), enforce_rate_limit(), get_client_ip(), get_current_user(), _is_trusted_proxy(), _normalize_role_name(), AsyncSession, Request (+12 more)

### Community 80 - "_LRUAudioCache"
Cohesion: 0.24
Nodes (3): _LRUAudioCache, True OrderedDict-backed LRU cache so repeated phrases (greetings, fillers,…, OrderedDict

### Community 81 - "prompt_builder.py"
Cohesion: 0.20
Nodes (11): build_menu_overview(), build_menu_summary(), build_system_prompt(), _modifier_signature(), Prompt Builder: Constructs the AI system prompt with live restaurant context.…, Return a canonical signature for an item's modifier groups to enable…, Sanitize greeting string to ensure truthful AI identity and clear MSA phrasing., Convert menu data into a deduplicated, token-minimal summary for fast LLM calls. (+3 more)

### Community 82 - "CancellationEngine"
Cohesion: 0.22
Nodes (7): AsyncSession, UUID, CancellationEngine, AsyncSession, UUID, Evaluate whether an order can be cancelled based on restaurant policies.…, Execute the cancellation after policy evaluation using OrderEngine._transition.

### Community 83 - "VoiceDine_Project_Proposal_1aca10e4.md"
Cohesion: 0.18
Nodes (10): 1. Objective, 2. Project Description, 3. Tools & System Design Methodology, 4. Technologies to Use (Verified Production Stack), 5. Team Members & Responsibilities, 6. Implementation Plan & Weekly Milestone Breakdown (Weeks 1–4), Week 1: Architecture, Multi-Tenant Security, Database Modeling & Core Pricing Engine (M1–M2), Week 2: Hybrid Menu RAG, Streaming Voice Pipeline, Tool Calling & Live KDS Dispatch (M3–M4, M7) (+2 more)

### Community 84 - "._augment_messages_with_rag"
Cohesion: 0.20
Nodes (5): Retrieve top_k relevant items via Hybrid RAG and optionally pin active cart…, Format retrieved RAG chunks (including `ai_notes`, prices, modifiers, and…, Load Order with populate_existing=True so Order.items/modifiers stay fresh when…, Retrieve relevant menu items + `ai_notes` via Hybrid RAG for the latest caller…, Keep system message + most recent non-orphaned conversation turns to stay well…

### Community 85 - "VoiceDine_Project_Documentation_935a77bc.md"
Cohesion: 0.20
Nodes (9): Automated Verification:, Copy backend/.env.example -> backend/.env and supply your own keys:, Handset: http://localhost:3000/live-calls | KDS: http://localhost:3000/orders | Menu RAG: http://localhost:3000/menu, Launches FastAPI (:8000, auto-seeding backend/seed.py on empty DB) + Next.js (:3000), Launches PostgreSQL 16 (:5432), Redis 7 (:6379), Hardened FastAPI (:8000), and Next.js (:3000), List of Embedded Engineering Figures & Diagrams, Option A — 1-Command Local Execution (Windows PowerShell), Option B — Production 4-Container Docker Compose (+1 more)

### Community 86 - "analytics.py"
Cohesion: 0.33
Nodes (8): get_dashboard_kpis(), get_orders_by_status(), AsyncSession, get, UUID, Analytics API: KPIs, charts, and operational metrics for the dashboard., Get order count grouped by status., Get high-level KPIs for the dashboard with 15s Redis caching.

### Community 87 - "4. System Analysis & Design"
Cohesion: 0.22
Nodes (9): 4.1 Problem Statement, Objectives & Use Case Analysis, 4.2 High-Level Software & AI Architecture, 4.3 Database Design & Data Modeling (ERD + 3NF Schema), 4.5 UI/UX Design Guidelines & Operator Screens, 4.6 System Deployment & Component Architecture, 4.7 Complete API & AI Tooling Specification, 4. System Analysis & Design, Active LLM Function Tools Registry (8 Active Live-Voice Tools / 15 Full Registry) (+1 more)

### Community 89 - "serialize_order_for_kds"
Cohesion: 0.25
Nodes (6): Serialize an SQLAlchemy Order model into a clean KDS ticket payload., serialize_order_for_kds(), generate_order_number(), Create a new order in DRAFT state. Idempotent: returns existing draft/active…, Generate a 4-digit human-friendly order number., Generate a collision-proof order number using a daily Redis atomic counter…

### Community 90 - "orders/page.tsx"
Cohesion: 0.17
Nodes (11): KdsNotification, KitchenDisplaySystemPage(), mergeOrderItemModifiersAndNotes(), OrderItem, OrderRecord, StationFilter, ThermalTicketModal(), TicketCard() (+3 more)

### Community 91 - "7. Final Reports, User Manual & Project Infographic"
Cohesion: 0.25
Nodes (8): 7.1 End-User Operational Manual, 7.2 Project Roadmap Infographic (DEPI Round 5), 7.3 Future Enhancements & Commercial Scaling Roadmap, 7.4 Conclusion & Deliverable Sign-Off, 7. Final Reports, User Manual & Project Infographic, A. Guide for Customers / Live Demo Evaluators (/live-calls), B. Guide for Kitchen Staff & Expo Cooks (/orders — Real-Time KDS), C. Guide for Restaurant Owners & Managers (/menu, /calls, /)

### Community 92 - "1. Project Planning & Management"
Cohesion: 0.29
Nodes (7): 1.1 Executive Project Proposal Summary, 1.2 Project Plan, Gantt Timeline & Milestones (M1–M9), 1.3 Task Assignment & Team Roles Matrix, 1.4 Risk Assessment & Mitigation Plan, 1.5 Key Performance Indicators (KPIs), 1. Project Planning & Management, Resource Allocation Summary

### Community 93 - "5. Implementation (Source Code & Execution)"
Cohesion: 0.29
Nodes (7): 5.1 Modular Codebase Structure & Knowledge Graph, 5.2 Coding Standards, Security & Concurrency Hardening, 5.3 Version Control & GitHub Collaboration Strategy, 5.4 Installation, Configuration & Execution Guide, 5. Implementation (Source Code & Execution), Configuration (backend/.env from backend/.env.example), System Requirements

### Community 95 - "3. Requirements Gathering"
Cohesion: 0.33
Nodes (6): 3.1 Stakeholder Analysis, 3.2 User Stories & Core Operational Scenarios, 3.3 Functional Requirements (FR-01 to FR-15), 3.4 Non-Functional Requirements (NFR-01 to NFR-07), 3.5 Absolute Project Constraints & MoSCoW Prioritization, 3. Requirements Gathering

### Community 96 - "User"
Cohesion: 0.27
Nodes (20): create_location(), create_restaurant(), get_ai_config(), get_restaurant(), list_locations(), list_restaurants(), list_venues(), onboard_restaurant() (+12 more)

### Community 97 - "4.4 Data Flow & System Behavior Diagrams"
Cohesion: 0.33
Nodes (6): 4.4.1 Data Flow Diagram (DFD Context Level 0 & Level 1), 4.4.2 Sequence Diagram (Live Voice Turn, Tool Execution & Barge-In), 4.4.3 Activity Diagram (End-to-End Ordering & Confirmation Workflow), 4.4.4 State Diagram (OrderStatus Deterministic Finite State Machine), 4.4.5 UML Class Diagram (Core AI & Domain Services), 4.4 Data Flow & System Behavior Diagrams

### Community 98 - "_synthesize_with_elevenlabs"
Cohesion: 0.40
Nodes (5): _get_tts_http_session(), Return a reusable module-level aiohttp.ClientSession for low-latency TTS HTTP…, Synthesize via ElevenLabs API reusing a persistent module-level HTTP session., _synthesize_with_elevenlabs(), ClientSession

### Community 99 - "2. Literature Review & Lecturer Review"
Cohesion: 0.40
Nodes (5): 2.1 Comparative Literature Review, 2.2 Lecturer Review, Feedback & Evaluation Summary, 2.3 Suggested Improvements & Strategic Enhancements, 2.4 Alignment with DEPI Final Grading Criteria, 2. Literature Review & Lecturer Review

### Community 100 - "Settings"
Cohesion: 0.15
Nodes (10): Config, field_validator, Validate critical security settings in demo, hosted_demo, and production…, Resolve active OpenAI, Groq, or LLM API key., Resolve active AI provider (auto-detects Groq if key starts with gsk_)., Resolve OpenAI-compatible API base URL., Resolve model name appropriate for the active provider., Settings (+2 more)

### Community 101 - "6. Testing & Quality Assurance"
Cohesion: 0.50
Nodes (4): 6.1 Test Plan & Comprehensive Test Cases, 6.2 Automated Verification Results Summary, 6.3 Real Bug Reports & Engineering Resolutions Log, 6. Testing & Quality Assurance

### Community 106 - "Project: VoiceDine AI — Restaurant Voice Call Center"
Cohesion: 0.18
Nodes (10): Architecture, Code Layout, Demo Session & Owner Auth ↔ Voice & KDS WebSockets, Feature Inventory, Hybrid Menu RAG & `ai_notes` ↔ Orchestrator & `/menu` UI, Interface Contracts, Milestones, OrderEngine ↔ Fulfillment, Delivery Fee & KDS State Persistence (+2 more)

### Community 112 - "MenuService"
Cohesion: 0.07
Nodes (44): Invalidate cached RAG index when menu items, notes, or 86'd statuses change., Base, invalidate_menu_cache(), GUID, Portable UUID column type that works on both PostgreSQL and SQLite., Platform-independent UUID type. Uses PostgreSQL's native UUID type when…, AuditLog, AuditLog model for immutable event tracking across all tenant actions. (+36 more)

### Community 150 - "live-calls/page.tsx"
Cohesion: 0.25
Nodes (12): arrayBufferToBase64(), createEmptyOrderDraft(), DraftItem, isSelfEcho(), LivePhoneCallingPage(), mapOrderPayloadToDraft(), mergeItemModifiersAndNotes(), Message (+4 more)

## Knowledge Gaps
- **246 isolated node(s):** `Config`, `nextConfig`, `name`, `version`, `private` (+241 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 613 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **8 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `AIOrchestrator` connect `AIOrchestrator` to `database.py`, `._merge_display_modifiers`, `OrderEngine`, `test_audit_remediation.py`, `._resolve_modifiers_and_notes`, `normalize_arabic_text`, `orchestrator.py`, `LocalPOSConnector`, `voice.py`, `redis.py`, `._maybe_recover_followup_item_customization`, `EscalationService`, `MenuService`, `.stream_message`, `CancellationEngine`, `order_engine.py`, `._augment_messages_with_rag`, `.initialize`?**
  _High betweenness centrality (0.116) - this node is a cross-community bridge._
- **Why does `OrderEngine` connect `OrderEngine` to `test_audit_remediation.py`, `AIOrchestrator`, `orchestrator.py`, `.add_item`, `orders.py`, `MenuService`, `CancellationEngine`, `order_engine.py`, `serialize_order_for_kds`?**
  _High betweenness centrality (0.038) - this node is a cross-community bridge._
- **Why does `MenuService` connect `MenuService` to `database.py`, `test_audit_remediation.py`, `menus.py`, `AIOrchestrator`, `orchestrator.py`, `CancellationEngine`?**
  _High betweenness centrality (0.030) - this node is a cross-community bridge._
- **Are the 17 inferred relationships involving `AIOrchestrator` (e.g. with `MenuRAGEngine` and `CanonicalOrder`) actually correct?**
  _`AIOrchestrator` has 17 INFERRED edges - model-reasoned connections that need verification._
- **Are the 40 inferred relationships involving `User` (e.g. with `get_dashboard_kpis()` and `get_orders_by_status()`) actually correct?**
  _`User` has 40 INFERRED edges - model-reasoned connections that need verification._
- **Are the 22 inferred relationships involving `OrderEngine` (e.g. with `AIOrchestrator` and `add_item()`) actually correct?**
  _`OrderEngine` has 22 INFERRED edges - model-reasoned connections that need verification._
- **Are the 29 inferred relationships involving `Restaurant` (e.g. with `AIOrchestrator` and `create_demo_session()`) actually correct?**
  _`Restaurant` has 29 INFERRED edges - model-reasoned connections that need verification._