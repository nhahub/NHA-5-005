---
name: twilio-voice-telephony
description: >-
  Provides end-to-end guidance for integrating Twilio Voice, TwiML, and bidirectional
  media streams with VoiceDine. Use when handling inbound telephone calls, routing phone numbers
  per restaurant venue, streaming raw 8kHz PCM/mu-law audio over WebSockets, or implementing
  live call transfer to restaurant front desk staff.
---

# Twilio Voice & Telephony Skill

This skill guides the implementation, testing, and production deployment of real telephone calling for VoiceDine restaurants using Twilio Programmable Voice.

## 1. Architecture Overview

```
Caller (Cell/Landline)
       │
       ▼
Twilio Voice Gateway (+1-800-XXX-XXXX or Restaurant Forwarded Number)
       │
       ├── 1. POST /api/v1/telephony/incoming (Webhook with CallerID & CalledNumber)
       │      Server responds with TwiML: <Connect><Stream url="wss://domain/api/v1/voice/stream" />
       │
       ▼
FastAPI WebSocket Media Stream (`/api/v1/voice/stream`)
       │
       ├── Bidirectional 8kHz mu-law audio packets (base64 JSON frames)
       ├── Conversational AI Orchestrator (STT -> LLM -> TTS)
       │
       ▼
Fallback / Escalation:
       └── If transfer requested: send TwiML <Dial> to restaurant front desk phone.
```

## 2. Inbound Webhook Handling

When an incoming call arrives, Twilio sends an HTTP POST request to `/api/v1/telephony/incoming` with form-encoded data:
- `From`: Caller's phone number (e.g. `+15551234567`)
- `To`: Twilio number assigned to the restaurant (e.g. `+15559876543`)
- `CallSid`: Unique call identifier (e.g. `CA1234567890abcdef`)

The server must:
1. Lookup the `Restaurant` associated with the `To` phone number.
2. Initialize a `Call` record in the database with `status="in_progress"`.
3. Respond with TwiML XML instructing Twilio to establish a WebSocket stream:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Say voice="Polly.Joanna-Neural">Thank you for calling Bella Napoli. Connecting you to our virtual assistant...</Say>
    <Connect>
        <Stream url="wss://api.yourdomain.com/api/v1/voice/stream">
            <Parameter name="restaurant_id" value="RESTAURANT_UUID_HERE" />
            <Parameter name="caller_phone" value="+15551234567" />
        </Stream>
    </Connect>
</Response>
```

## 3. WebSocket Media Stream Protocol

Twilio Media Streams send and receive JSON messages over WebSocket:

### Messages Received from Twilio:
- **`connected`**: WebSocket connection established.
- **`start`**: Metadata about the stream (streamSid, callSid, custom parameters).
- **`media`**: 8000Hz, 8-bit mu-law audio encoded as base64 in 20ms chunks (160 bytes raw):
  ```json
  {
    "event": "media",
    "sequenceNumber": "1",
    "media": {
      "track": "inbound",
      "chunk": "1",
      "timestamp": "20",
      "payload": "base64_mu_law_audio_data"
    },
    "streamSid": "MZ123..."
  }
  ```
- **`stop`**: Caller hung up.

### Messages Sent to Twilio:
- **`media`**: Stream synthesized voice back to the caller:
  ```json
  {
    "event": "media",
    "streamSid": "MZ123...",
    "media": {
      "payload": "base64_mu_law_audio_data"
    }
  }
  ```
- **`clear`**: Clear buffered audio if caller interrupts (barge-in):
  ```json
  {
    "event": "clear",
    "streamSid": "MZ123..."
  }
  ```

## 4. Live Staff Transfer (Human Handoff)

When caller asks for a human or has complex allergy concerns:
1. AI orchestrator executes tool `transfer_to_staff`.
2. Server issues Twilio REST API update to redirect the call (`client.calls(call_sid).update(twiml='<Response><Dial>+15553334444</Dial></Response>')`).
3. Caller is bridged directly to the restaurant's physical counter phone.

## 5. Testing & Verification

Run the helper test script to verify inbound webhook and TwiML generation without spending Twilio credits:
```bash
python .agents/skills/twilio-voice-telephony/scripts/test_twilio_webhook.py
```
