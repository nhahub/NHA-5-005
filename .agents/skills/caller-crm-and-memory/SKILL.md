---
name: caller-crm-and-memory
description: >-
  Caller recognition, memory, and personalized restaurant CRM. Use when looking up incoming phone numbers
  (E.164 Caller ID), retrieving customer order history, recalling favorite dishes, dietary restrictions,
  and delivery addresses, and personalizing AI voice greetings to increase order conversion.
---

# Caller CRM & Memory Skill

This skill allows VoiceDine's AI receptionist to recognize returning telephone callers, remember their names, past favorite orders, delivery addresses, and allergen warnings before answering.

## 1. Zero-Latency Pre-Call Lookup

When Twilio hits `/api/v1/telephony/incoming` with `From="+15551234567"`:
1. Instantly query the tenant's `CustomerProfile` table by phone number.
2. If found, inject customer memory directly into the AI prompt:
   - **Name**: "Sarah"
   - **Order Count**: 7 past orders (VIP Regular)
   - **Favorite Items**: "Tokyo Shoyu Ramen, Extra Chashu, Spicy Mayo"
   - **Allergens**: "Severe peanut allergy"
   - **Default Address**: "742 Evergreen Terrace, Apt 4B"

## 2. Dynamic Greeting Personalization Pattern

- **New Caller**:
  *"Thank you for calling Tokyo Ramen House! My name is Bella. Are you looking to place an order for pickup or delivery today?"*

- **Returning Caller**:
  *"Welcome back to Tokyo Ramen House, Sarah! Great to hear from you. Are we doing your usual Tokyo Shoyu Ramen with extra chashu tonight, or would you like to try something new?"*

## 3. Customer Profile Schema

```json
{
  "phone": "+15551234567",
  "restaurant_id": "rest_89410",
  "name": "Sarah Connor",
  "total_orders": 8,
  "total_spend_usd": 248.50,
  "last_order_date": "2026-09-02T19:15:00Z",
  "dietary_restrictions": ["peanut_allergy"],
  "favorite_items": [
    { "name": "Tokyo Shoyu Ramen", "frequency": 6 },
    { "name": "Gyoza", "frequency": 4 }
  ],
  "delivery_addresses": [
    { "label": "Home", "address": "742 Evergreen Terrace, Apt 4B", "gate_code": "#1234" }
  ]
}
```

## 4. Privacy & Consent
- Never read out full credit card or sensitive personal data over audio.
- Comply with caller requests to delete profile or clear order history immediately.
