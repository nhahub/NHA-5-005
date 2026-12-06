---
name: stripe-sms-payments
description: >-
  Procedures, architectures, and scripts for generating PCI-compliant SMS payment links
  using Stripe Checkout and Twilio SMS. Use when an AI phone order is confirmed and total calculated,
  sending a mobile 1-click payment link to the caller, and listening to webhook events
  (checkout.session.completed) to mark the order paid and trigger kitchen printing.
---

# Stripe SMS Payment Integration Skill

This skill governs the generation, dispatch, and automated fulfillment of secure SMS payment links for VoiceDine phone callers, avoiding credit card data over audio calls.

## 1. End-to-End Payment Flow

```
1. Caller confirms order over voice
   │
   ▼
2. AI Orchestrator calculates final total ($38.50)
   │
   ├── Generates Stripe Checkout Session / Payment Link with line items and order_id in metadata
   ├── Dispatches Twilio SMS to caller's mobile number:
   │   "Thank you for ordering with Bella Napoli! Tap to complete payment: https://buy.stripe.com/..."
   │
   ▼
3. Caller taps link on their smartphone and pays via Apple Pay / Google Pay / Card
   │
   ▼
4. Stripe Webhook: `checkout.session.completed`
   │
   ├── Backend updates Order.status = "paid"
   └── Backend pushes ticket to Kitchen POS / Thermal Receipt Printer
```

## 2. Stripe Checkout Session Configuration

When creating the payment link on the backend:

```python
import stripe

session = stripe.checkout.Session.create(
    payment_method_types=["card"],
    mode="payment",
    line_items=[
        {
            "price_data": {
                "currency": "usd",
                "product_data": {"name": item["name"]},
                "unit_amount": int(round(item["price"] * 100)),
            },
            "quantity": item["quantity"],
        }
        for item in order_items
    ],
    metadata={
        "order_id": str(order.id),
        "restaurant_id": str(order.restaurant_id),
        "caller_phone": order.customer_phone,
    },
    success_url="https://voicedine.ai/orders/success?session_id={CHECKOUT_SESSION_ID}",
    cancel_url="https://voicedine.ai/orders/cancelled",
)
payment_url = session.url
```

## 3. Twilio SMS Dispatch

Once the payment link is generated:

```python
from twilio.rest import Client

client = Client(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN)
message = client.messages.create(
    body=f"Bella Napoli: Your order total is ${order.total:.2f}. Tap here to pay and send your ticket to the kitchen: {payment_url}",
    from_=RESTAURANT_TWILIO_NUMBER,
    to=CALLER_PHONE_NUMBER,
)
```

## 4. Webhook Handler (`checkout.session.completed`)

When Stripe posts to `/api/v1/payments/webhook`:
1. Verify the signature using `stripe.Webhook.construct_event(payload, sig_header, endpoint_secret)`.
2. Extract `order_id = event['data']['object']['metadata']['order_id']`.
3. Update `Order` in database: `status = "paid"`, `payment_method = "stripe_sms"`.
4. Fire `IPOSConnector.create_order(order)` or print thermal kitchen receipt.

## 5. Testing & Verification

Run the SMS payment link simulator:
```bash
python .agents/skills/stripe-sms-payments/scripts/create_sms_payment_link.py
```
