---
name: kitchen-display-system
description: >-
  Architecture and implementation of real-time Kitchen Display Systems (KDS) and kitchen order bump bars.
  Covers WebSocket order broadcast, ticket status lifecycle (PENDING -> PREPARING -> READY -> BUMPED),
  prep time alerts (green/yellow/red timers), station routing (Grill, Fryer, Pizza Oven, Expo),
  and acoustic kitchen chimes.
---

# Kitchen Display System (KDS) Skill

This skill governs the real-time kitchen tablet and monitor screens that display live phone orders to line cooks, sushi chefs, and expeditors.

## 1. Ticket Lifecycle & State Transitions

```
[Voice Agent Confirms Order]
           │
           ▼
[Status: PENDING] ──(Auto-broadcast via WebSocket /ws/kds/{restaurant_id})
           │
           ▼
[Kitchen Cook presses "Start Prep"] ──► [Status: PREPARING] (Timer starts)
           │
           ├── Timer < 10 mins: GREEN
           ├── Timer 10-15 mins: YELLOW (Urgent)
           └── Timer > 15 mins: RED (Overdue chime)
           │
           ▼
[Cook presses "Order Ready"] ──► [Status: READY] (Sends SMS to Customer: "Your order is ready for pickup!")
           │
           ▼
[Expo presses "Bump Ticket"] ──► [Status: COMPLETED] (Archived to shift history)
```

## 2. Station Routing Architecture

When an order arrives, items are routed to appropriate stations:
- **Bar / Drink Station**: Cold beverages, cocktails, wine, draft beer.
- **Grill Station**: Steaks, burgers, grilled seafood, skewers.
- **Fryer / Appetizers**: Fries, spring rolls, tempura, calamari.
- **Pizza / Oven Station**: Neapolitan pies, calzones, focaccia.
- **Expo Screen**: Full ticket with all items aggregated for bag packing.

## 3. Real-Time WebSocket Message Schema

```json
{
  "event": "kds.new_ticket",
  "data": {
    "ticket_id": "ord_84920",
    "order_number": "#104",
    "order_type": "pickup",
    "customer_name": "Sarah Connor",
    "customer_phone": "+15551234567",
    "created_at": "2026-09-08T20:45:00Z",
    "urgency": "normal",
    "special_notes": "Customer requested cutlery and extra soy sauce",
    "items": [
      {
        "name": "Spicy Salmon Roll",
        "quantity": 2,
        "station": "sushi",
        "modifiers": ["Extra Spicy Mayo", "No Cucumber"]
      },
      {
        "name": "Chicken Karaage",
        "quantity": 1,
        "station": "fryer",
        "modifiers": ["Sweet Chili Dip"]
      }
    ]
  }
}
```
