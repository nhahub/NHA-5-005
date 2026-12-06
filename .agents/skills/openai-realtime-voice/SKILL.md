---
name: openai-realtime-voice
description: >-
  Implementation and operational guide for OpenAI Realtime Voice API (gpt-4o-realtime-preview)
  and WebRTC/WebSocket audio streaming. Covers server VAD, barge-in / interruption handling,
  ultra-low latency (<400ms) full-duplex conversational audio, function calling during live speech,
  and session configuration for restaurant phone orders.
---

# OpenAI Realtime Voice Skill

This skill governs full-duplex, low-latency streaming voice interactions between telephone callers and VoiceDine's conversational restaurant agent.

## 1. Realtime Architecture & Audio Pipeline

```
[Telephone Caller]
       │ (8kHz G.711 mu-law via Twilio Media Stream)
       ▼
[VoiceDine Audio Bridge]
       ├── Resample & Decode: 8kHz mu-law  ──► 24kHz PCM16
       ├── WebSocket Stream to OpenAI Realtime endpoint (`wss://api.openai.com/v1/realtime`)
       ├── Server VAD detects caller voice -> automatically halts outbound agent speech
       ├── Function Execution: updates canonical order in real-time while speaking
       └── Encode & Resample: 24kHz PCM16 ──► 8kHz mu-law ──► Twilio Caller Outbound
```

## 2. Session Configuration Payload

When initializing a session with `session.update`:

```json
{
  "type": "session.update",
  "session": {
    "modalities": ["audio", "text"],
    "voice": "alloy",
    "instructions": "You are Bella, the friendly, efficient phone receptionist for {{restaurant_name}}. Guide the caller through their order, suggest popular pairings, confirm quantities, and handle dietary preferences. Never invent menu items.",
    "input_audio_format": "pcm16",
    "output_audio_format": "pcm16",
    "turn_detection": {
      "type": "server_vad",
      "threshold": 0.5,
      "prefix_padding_ms": 300,
      "silence_duration_ms": 500
    },
    "tools": [
      {
        "type": "function",
        "name": "add_item_to_order",
        "description": "Adds a confirmed menu item with modifiers to the customer's current order.",
        "parameters": {
          "type": "object",
          "properties": {
            "item_name": { "type": "string" },
            "quantity": { "type": "integer", "default": 1 },
            "modifiers": { "type": "array", "items": { "type": "string" } },
            "special_instructions": { "type": "string" }
          },
          "required": ["item_name"]
        }
      },
      {
        "type": "function",
        "name": "transfer_to_staff",
        "description": "Transfers the call to front-desk human staff if requested or if caller is frustrated.",
        "parameters": {
          "type": "object",
          "properties": {
            "reason": { "type": "string" }
          },
          "required": ["reason"]
        }
      }
    ]
  }
}
```

## 3. Barge-in / Interruption Protocol

1. When caller begins speaking while Bella is talking:
   - OpenAI sends `input_audio_buffer.speech_started`.
   - The audio bridge MUST immediately send Twilio a `clear` event to purge all buffered outbound audio frames:
     ```json
     { "event": "clear", "streamSid": "<twilio_stream_sid>" }
     ```
   - Stop streaming audio to caller to achieve seamless human-like interruption.

2. When caller finishes speaking:
   - OpenAI sends `input_audio_buffer.speech_stopped`.
   - Server VAD triggers generation and streams response audio chunks immediately.
