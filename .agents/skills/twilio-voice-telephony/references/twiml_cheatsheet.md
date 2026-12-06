# Twilio Voice TwiML Cheatsheet for VoiceDine

## 1. Bi-directional Media Stream
Instructs Twilio to open a WebSocket connection to stream 8kHz mu-law audio packets in real-time.

```xml
<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Connect>
        <Stream url="wss://api.voicedine.ai/api/v1/voice/stream">
            <Parameter name="restaurant_id" value="VENUE_UUID" />
            <Parameter name="caller_phone" value="+15551234567" />
        </Stream>
    </Connect>
</Response>
```

## 2. Live Human Staff Transfer (Fallback)
Instructs Twilio to place the caller into a bridge with the restaurant's physical counter phone.

```xml
<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Say voice="Polly.Joanna-Neural">Please hold while I connect you with our front desk team.</Say>
    <Dial timeout="25" callerId="+18005550100">
        <Number>+15553334444</Number>
    </Dial>
    <!-- Fallback if front desk does not pick up -->
    <Say voice="Polly.Joanna-Neural">We are sorry, all staff members are currently assisting other guests. Please leave a voicemail after the tone.</Say>
    <Record maxLength="60" finishOnKey="#" />
</Response>
```

## 3. Play Pre-recorded Audio or Neural Voice
Use Amazon Polly Neural voices for natural telephony speech.

```xml
<Response>
    <Say voice="Polly.Joanna-Neural">Welcome to Burger Palace. All orders placed today receive free delivery.</Say>
</Response>
```

## 4. Audio Specifications
- Encoding: `audio/x-mulaw` (G.711 mu-law)
- Sample Rate: 8,000 Hz
- Channels: 1 (mono)
- Chunk Interval: 20 ms (160 bytes per packet)
- Jitter buffer: 40-60 ms recommended on receiver side.
