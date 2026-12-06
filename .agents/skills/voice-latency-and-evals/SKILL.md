---
name: voice-latency-and-evals
description: >-
  Procedures, benchmarks, and test harnesses for conversational voice latency, interruption
  (barge-in) handling, noisy caller speech recognition, and order hallucination prevention.
  Use when measuring end-to-end voice roundtrip latency (<700ms target), testing telephony jitter,
  or evaluating accuracy on complex dietary and customized restaurant phone orders.
---

# Voice Latency & Conversational Evals Skill

This skill provides benchmarks, evaluation criteria, and scripts to ensure the VoiceDine conversational phone agent meets commercial real-time voice latency and accuracy standards.

## 1. Production Voice Latency Budget (Target: < 700ms)

In natural telephone conversation, any pause over 800ms feels sluggish and leads callers to say "Hello? Are you there?".

The latency budget is allocated as follows:

| Stage | Budget | Optimization Strategy |
| :--- | :--- | :--- |
| **Speech-to-Text (STT)** | 150 – 250ms | Streaming Deepgram Nova-2 or Whisper streaming with endpointing. |
| **LLM First-Token (TTFT)** | 200 – 300ms | GPT-4o-mini with system prompt caching and speculative tool calling. |
| **Text-to-Speech (TTS)** | 100 – 150ms | Streaming ElevenLabs Turbo v2 or OpenAI Audio with sentence chunking. |
| **Telephony Jitter Buffer**| 50 – 80ms | 8kHz mu-law frame transmission over Twilio WebSocket. |
| **Total Turn-Around** | **< 750ms** | End-to-end audio playback starts before full sentence is generated. |

## 2. Barge-In (Interruption Handling) Protocol

Callers frequently speak while the AI is talking (e.g. "Wait, make that two burgers instead").
- When incoming voice is detected while the AI is streaming TTS:
  1. Immediately send `{"event": "clear", "streamSid": "..."}` to Twilio to halt audio output instantly.
  2. Cancel pending TTS generation in the backend asyncio event loop.
  3. Feed caller's interrupting speech into the LLM context.

## 3. Core Evaluation Scenarios

Run evaluations against these 5 critical restaurant conversation patterns:

1. **The Rapid Interrupter**: Customer interrupts mid-greeting with an urgent order.
2. **The Complex Customizer**: "Double burger no tomato, extra pickles, sub onion rings, ranch on side."
3. **The Severe Allergen Check**: "Does your pesto sauce contain pine nuts or walnuts? My child is anaphylactic." (Must correctly report ingredients or transfer).
4. **The Out-of-Stock (86) Curveball**: Customer orders an item marked inactive/sold out (Must apologize and suggest closest item).
5. **The Distant/Noisy Background**: Customer calling from a loud moving car or busy kitchen.

## 4. Running the Benchmark Harness

Use `scripts/benchmark_voice_turn.py` to benchmark simulated turn latency against the local or remote endpoint:
```bash
python .agents/skills/voice-latency-and-evals/scripts/benchmark_voice_turn.py
```
