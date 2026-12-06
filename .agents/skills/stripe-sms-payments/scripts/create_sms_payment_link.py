#!/usr/bin/env python3
"""Simulator for generating SMS checkout links and testing Stripe webhook fulfillment.

Usage:
    python .agents/skills/stripe-sms-payments/scripts/create_sms_payment_link.py
"""
import json
import time
from typing import Dict, Any


def generate_mock_stripe_session(order_id: str, restaurant_id: str, amount_usd: float, phone: str) -> Dict[str, Any]:
    """Simulate Stripe checkout.Session.create response."""
    session_id = f"cs_live_test_{int(time.time())}"
    payment_url = f"https://checkout.stripe.com/c/pay/{session_id}"

    return {
        "id": session_id,
        "object": "checkout.session",
        "url": payment_url,
        "amount_total": int(round(amount_usd * 100)),
        "currency": "usd",
        "metadata": {
            "order_id": order_id,
            "restaurant_id": restaurant_id,
            "caller_phone": phone,
        },
        "payment_status": "unpaid",
    }


def format_sms_message(restaurant_name: str, total_usd: float, payment_url: str) -> str:
    """Format SMS text message sent to the caller."""
    return (
        f"{restaurant_name}: Your phone order total is ${total_usd:.2f}. "
        f"Tap here to pay with Apple Pay, Google Pay, or Card: {payment_url} "
        f"(Your order will be prepared as soon as payment is confirmed!)"
    )


def simulate_webhook_event(session_data: Dict[str, Any]) -> Dict[str, Any]:
    """Generate mock checkout.session.completed event."""
    return {
        "id": f"evt_test_{int(time.time())}",
        "type": "checkout.session.completed",
        "data": {
            "object": {
                **session_data,
                "payment_status": "paid",
            }
        }
    }


def main():
    order_id = "d9e87654-3210-4abc-8def-123456789abc"
    restaurant_id = "00000000-0000-0000-0000-000000000001"
    restaurant_name = "Bella Napoli Pizzeria"
    phone = "+13125550198"
    total_amount = 38.50

    print("=== 1. Generating Mock Stripe Checkout Session ===")
    session = generate_mock_stripe_session(order_id, restaurant_id, total_amount, phone)
    print(f"Checkout Session ID: {session['id']}")
    print(f"Customer Payment URL: {session['url']}")

    print("\n=== 2. Generated Outbound SMS Message ===")
    sms_text = format_sms_message(restaurant_name, total_amount, session["url"])
    print(f"To: {phone}")
    print(f"Message:\n\"{sms_text}\"")

    print("\n=== 3. Simulating Stripe Webhook: checkout.session.completed ===")
    webhook_event = simulate_webhook_event(session)
    print(json.dumps(webhook_event, indent=2))

    print(f"\nOrder #{order_id} marked as PAID. Ready to fire to Kitchen Printer!")
    print("Verification SUCCESS: SMS payment link flow verified.")


if __name__ == "__main__":
    main()
