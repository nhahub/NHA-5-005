# VoiceDine Commercial Restaurant Voice SaaS Rules

These rules govern all architectural, backend, and frontend development for the VoiceDine platform.

## 1. Zero API Key Exposure in Frontend
- **NEVER** expose OpenAI, Twilio, Stripe, or any vendor API keys in the frontend UI or client-side bundles.
- Do not render API key modal dialogs, configuration screens, or inputs to restaurant users.
- All secrets and credentials must reside strictly in `backend/.env` or server-side environment variables.

## 2. Multi-Tenant Restaurant Isolation
- Every database query, order creation, menu lookup, and AI phone conversation MUST be scoped to the active `restaurant_id` and `location_id`.
- Never mix state, orders, or menu items between different restaurant venues.
- The AI voice system prompt must dynamically ingest only the active venue's menu, hours, tax rate, and address.

## 3. Telephony Safety & Graceful Human Fallback
- Voice sessions must always provide a safe, graceful path to human staff.
- If a caller asks for a manager, speaks with severe distress, or has severe allergen inquiries beyond the menu's explicit notes, the voice orchestrator must invoke the human transfer tool (`transfer_to_staff` / `<Dial>`).
- Never drop a phone call abruptly; always provide a polite closing or transfer.

## 4. Financial & Order Data Integrity
- Order totals, subtotal, and tax must be calculated strictly on the backend using the restaurant's configured tax rate.
- Prices spoken by the AI must match the catalog base price plus any active modifier surcharges.
- No raw credit card numbers should be captured or stored over audio; payment links must be delivered out-of-band (e.g. SMS checkout).

## 5. Real-Time Kitchen & Caller Operations
- Order confirmation must immediately dispatch events to the Kitchen Display System (KDS) via WebSockets.
- Line cooks interact via ticket bump bars; prep times are categorized into green (<10m), yellow (10-15m), and red (>15m).
- Inbound calls must perform a sub-50ms lookup on caller phone number to personalize greetings and check allergen profiles.

## 6. Real-Time Voice Streaming & Low Latency
- Voice streaming sessions must support server-side Voice Activity Detection (VAD) and immediate audio buffer clearing upon caller interruption (barge-in).
- Target roundtrip audio latency must remain under 700ms (ideally <400ms using OpenAI Realtime / WebRTC).

