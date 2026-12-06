# Agent Guidelines & Always-On Directives

## 1. Always Use Graphify for Codebase & Architecture Questions
- Whenever asked about architecture, file dependencies, data flow, function references, or code relationships:
  - **ALWAYS consult the Graphify knowledge graph first**:
    - Query concepts: `.venv\Scripts\graphify.exe query "<question>"`
    - Trace relationships: `.venv\Scripts\graphify.exe path "<conceptA>" "<conceptB>"`
    - Explain nodes: `.venv\Scripts\graphify.exe explain "<symbol>"`
    - Broad architecture overview: Consult `graphify-out/GRAPH_REPORT.md`
  - **After modifying code**:
    - Run `.venv\Scripts\graphify.exe update .` to keep `graphify-out/graph.json` and `GRAPH_REPORT.md` continuously up-to-date (AST-only, instant, zero API cost).

## 2. VoiceDine Restaurant SaaS Core Rules
- **Zero API Key in UI**: Secrets (OpenAI, Twilio, Stripe) stay strictly in `backend/.env`.
- **Multi-Tenant Scoping**: All database queries, orders, and voice sessions are isolated to the active `restaurant_id`.
- **Graceful Telephony Fallback**: Telephony sessions must offer clean human staff handoff (`<Dial>`) whenever requested.
- **Out-of-Band Payments**: Never take credit cards over voice; dispatch PCI-compliant Stripe SMS payment links.

## 3. Always-On Production Skills Suite
When working on features, reference the registered skills in `.agents/skills/`:
1. `graphify`: AST codebase knowledge graph & architecture queries.
2. `openai-realtime-voice`: Full-duplex WebRTC/WebSocket streaming, server VAD, and barge-in audio interruption.
3. `twilio-voice-telephony`: Inbound TwiML, 8kHz bidirectional media streams, and front-desk call routing.
4. `kitchen-display-system`: Real-time WebSocket KDS bump screens, prep timers (green/yellow/red), and station routing.
5. `restaurant-pos-integrations`: Toast v2 & Square Orders API mapping and ESC/POS thermal kitchen printer tickets.
6. `caller-crm-and-memory`: Caller ID pre-call memory lookup, past order recommendations, allergen alerts.
7. `stripe-sms-payments`: 1-click mobile SMS checkout links and `checkout.session.completed` webhooks.
8. `multitenant-saas-security`: Tenant isolation, JWT claims with `restaurant_id`, and role-based access control.
9. `voice-latency-and-evals`: Sub-700ms roundtrip latency benchmarking and conversational speech eval tests.
10. `ai-menu-extractor`: Heuristic and OCR menu parsing for rapid multi-venue onboarding.
11. `call-analytics-and-cost-monitoring`: Telephony unit economics, Twilio/AI cost tracking, and restaurant labor ROI.
12. `docker-production-deployment`: Multi-container Docker orchestration, PostgreSQL, Redis, and Caddy automated SSL.

