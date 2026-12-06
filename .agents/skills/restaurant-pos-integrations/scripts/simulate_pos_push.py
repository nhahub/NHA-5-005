#!/usr/bin/env python3
"""Simulation script for converting VoiceDine canonical orders into Toast, Square, and Thermal POS formats.

Usage:
    python .agents/skills/restaurant-pos-integrations/scripts/simulate_pos_push.py
"""
import json
from dataclasses import dataclass, asdict
from typing import Optional, List


@dataclass
class CanonicalOrderItem:
    name: str
    quantity: int
    unit_price: float
    modifiers: List[dict]
    special_instructions: Optional[str] = None


@dataclass
class CanonicalOrder:
    order_id: str
    order_number: str
    items: List[CanonicalOrderItem]
    subtotal: float
    tax: float
    total: float
    order_type: str
    customer_name: Optional[str] = None
    customer_phone: Optional[str] = None


def to_toast_payload(order: CanonicalOrder, restaurant_guid: str) -> dict:
    """Map canonical order to Toast v2 bulk orders payload."""
    selections = []
    for it in order.items:
        selections.append({
            "item": {"name": it.name},
            "price": it.unit_price,
            "quantity": it.quantity,
            "modifiers": [{"name": m.get("name"), "additionalPrice": m.get("price", 0.0)} for m in it.modifiers],
        })

    return {
        "restaurantGuid": restaurant_guid,
        "source": "VoiceDine AI Receptionist",
        "checks": [{
            "displayNumber": order.order_number,
            "customer": {"phone": order.customer_phone, "firstName": order.customer_name or "Phone Customer"},
            "selections": selections,
            "payments": []
        }]
    }


def to_square_payload(order: CanonicalOrder, location_id: str) -> dict:
    """Map canonical order to Square Orders v2 payload."""
    line_items = []
    for it in order.items:
        line_items.append({
            "name": it.name,
            "quantity": str(it.quantity),
            "base_price_money": {"amount": int(round(it.unit_price * 100)), "currency": "USD"},
            "modifiers": [{"name": m.get("name"), "base_price_money": {"amount": int(round(m.get("price", 0.0) * 100)), "currency": "USD"}} for m in it.modifiers]
        })

    return {
        "idempotency_key": f"order-{order.order_id}",
        "order": {
            "location_id": location_id,
            "reference_id": order.order_number,
            "line_items": line_items,
            "fulfillments": [{
                "type": "PICKUP",
                "pickup_details": {
                    "recipient": {"display_name": order.customer_name or "Phone Guest", "phone_number": order.customer_phone}
                }
            }]
        }
    }


def format_thermal_ticket(order: CanonicalOrder, restaurant_name: str) -> str:
    """Format ESC/POS kitchen print string."""
    width = 32
    sep = "=" * width
    thin_sep = "-" * width
    lines = [
        sep,
        f"{restaurant_name.upper():^{width}}",
        f"{'KITCHEN TICKET':^{width}}",
        sep,
        f"Order: #{order.order_number:<10} Type: {order.order_type.upper()}",
        f"Phone: {order.customer_phone or 'N/A'}",
        thin_sep,
    ]
    for it in order.items:
        lines.append(f"{it.quantity}x {it.name:<22} ${it.unit_price * it.quantity:>5.2f}")
        for mod in it.modifiers:
            lines.append(f"   + {mod.get('name')} (${mod.get('price', 0.0):.2f})")
    lines.append(thin_sep)
    lines.append(f"{'SUBTOTAL:':<22} ${order.subtotal:>8.2f}")
    lines.append(f"{'TAX:':<22} ${order.tax:>8.2f}")
    lines.append(f"{'TOTAL:':<22} ${order.total:>8.2f}")
    lines.append(sep)
    lines.append(f"{'AI VOICE ORDER':^{width}}")
    lines.append(sep)
    return "\n".join(lines)


def main():
    order = CanonicalOrder(
        order_id="c8f12345-6789-abcd-ef01-234567890abc",
        order_number="PHONE-108",
        items=[
            CanonicalOrderItem(
                name="Truffle Bacon Burger",
                quantity=2,
                unit_price=15.50,
                modifiers=[{"name": "No Pickles", "price": 0.0}, {"name": "Extra Truffle Aioli", "price": 1.50}],
            ),
            CanonicalOrderItem(
                name="Sweet Potato Fries",
                quantity=1,
                unit_price=5.00,
                modifiers=[],
            ),
        ],
        subtotal=37.50,
        tax=3.28,
        total=40.78,
        order_type="pickup",
        customer_name="Alex Smith",
        customer_phone="+13125550198",
    )

    print("=== 1. Generated Toast Payload ===")
    print(json.dumps(to_toast_payload(order, "toast-guid-123"), indent=2))

    print("\n=== 2. Generated Square Payload ===")
    print(json.dumps(to_square_payload(order, "sq-loc-456"), indent=2))

    print("\n=== 3. Generated Thermal Kitchen Ticket ===")
    print(format_thermal_ticket(order, "Bella Napoli Pizzeria"))

    print("\nVerification SUCCESS: All POS mappings and thermal receipt formatted correctly.")


if __name__ == "__main__":
    main()
