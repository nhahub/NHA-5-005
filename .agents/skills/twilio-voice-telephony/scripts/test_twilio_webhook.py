#!/usr/bin/env python3
"""Test script for simulating Twilio inbound phone call webhook and TwiML response.

Usage:
    python .agents/skills/twilio-voice-telephony/scripts/test_twilio_webhook.py
"""
import urllib.parse
from xml.etree import ElementTree as ET


def generate_mock_twiml(stream_url: str, restaurant_id: str, caller_phone: str, greeting: str) -> str:
    """Generate expected TwiML response for Twilio Voice stream connection."""
    response = ET.Element("Response")
    say = ET.SubElement(response, "Say", voice="Polly.Joanna-Neural")
    say.text = greeting

    connect = ET.SubElement(response, "Connect")
    stream = ET.SubElement(connect, "Stream", url=stream_url)
    ET.SubElement(stream, "Parameter", name="restaurant_id", value=restaurant_id)
    ET.SubElement(stream, "Parameter", name="caller_phone", value=caller_phone)

    return ET.tostring(response, encoding="utf-8", xml_declaration=True).decode("utf-8")


def simulate_incoming_call():
    """Simulate parsing Twilio form-data and generating the TwiML stream payload."""
    payload = {
        "CallSid": "CA99998888777766665555444433332222",
        "AccountSid": "ACmockaccountsid1234567890abcdef",
        "From": "+13125550198",
        "To": "+18005550100",
        "CallStatus": "ringing",
        "Direction": "inbound",
    }

    print("=== 1. Simulating Inbound Twilio Call Webhook ===")
    print(f"Incoming Call from: {payload['From']} -> To: {payload['To']}")
    print(f"CallSid: {payload['CallSid']}")

    # Mock venue lookup
    restaurant_id = "00000000-0000-0000-0000-000000000001"
    stream_url = "wss://api.voicedine.ai/api/v1/voice/stream"
    greeting = "Thank you for calling. I am your automated dining assistant. How can I help you today?"

    twiml = generate_mock_twiml(stream_url, restaurant_id, payload["From"], greeting)
    print("\n=== 2. Generated TwiML Stream Response ===")
    print(twiml)

    # Validate XML
    root = ET.fromstring(twiml)
    assert root.tag == "Response", "Invalid root element"
    stream_elem = root.find(".//Stream")
    assert stream_elem is not None, "Stream element missing"
    assert stream_elem.attrib["url"] == stream_url

    print("=== 3. Verification SUCCESS: TwiML format is valid for Twilio Voice ===")


if __name__ == "__main__":
    simulate_incoming_call()
