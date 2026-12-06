"""Redis Pub/Sub Event Broadcaster for Kitchen Display System (KDS).
Enables real-time event distribution across multiple KDS stations, line cooks,
and expeditors with sub-50ms latency.
"""
import json
import logging
import re
from datetime import datetime, timezone
from typing import AsyncGenerator
from uuid import UUID

from app.core.redis import get_redis
from app.services.arabic_speech_normalizer import normalize_arabic_text

logger = logging.getLogger(__name__)


def serialize_order_for_kds(order) -> dict:
    """Serialize an SQLAlchemy Order model into a clean KDS ticket payload."""
    if not order:
        return {}

    # Safely extract items without triggering SQLAlchemy async lazy-load
    raw_items = []
    if hasattr(order, "__dict__") and "items" in order.__dict__:
        raw_items = order.__dict__["items"] or []
    else:
        try:
            from sqlalchemy.orm.base import NO_VALUE
            from sqlalchemy import inspect as sa_inspect
            insp = sa_inspect(order)
            if "items" in insp.attrs and insp.attrs.items.loaded_value is not NO_VALUE:
                raw_items = insp.attrs.items.loaded_value or []
        except Exception:
            raw_items = []

    serialized_items = []
    for it in raw_items:
        raw_mods = []
        if hasattr(it, "__dict__") and "modifiers" in it.__dict__:
            raw_mods = it.__dict__["modifiers"] or []
        else:
            try:
                from sqlalchemy.orm.base import NO_VALUE
                from sqlalchemy import inspect as sa_inspect
                insp = sa_inspect(it)
                if "modifiers" in insp.attrs and insp.attrs.modifiers.loaded_value is not NO_VALUE:
                    raw_mods = insp.attrs.modifiers.loaded_value or []
            except Exception:
                raw_mods = []

        mod_names = []
        seen_mods: set[str] = set()
        for m in raw_mods:
            m_val = ""
            if isinstance(m, str):
                m_val = m
            elif hasattr(m, "name"):
                m_val = m.name
            elif isinstance(m, dict) and "name" in m:
                m_val = m["name"]
            m_clean = str(m_val or "").strip()
            if not m_clean:
                continue
            m_norm = normalize_arabic_text(m_clean) or m_clean.lower()
            if m_norm not in seen_mods:
                seen_mods.add(m_norm)
                mod_names.append(m_clean)

        spec_str = str(getattr(it, "special_instructions", None) or "").strip()
        if spec_str:
            for raw_note in re.split(r"[،,;؛]+", spec_str):
                note_clean = raw_note.strip()
                if not note_clean:
                    continue
                note_norm = normalize_arabic_text(note_clean) or note_clean.lower()
                if note_norm not in seen_mods:
                    seen_mods.add(note_norm)
                    mod_names.append(note_clean)

        serialized_items.append({
            "id": str(it.id) if hasattr(it, "id") and it.id else None,
            "name": getattr(it, "name", "Item"),
            "quantity": getattr(it, "quantity", 1),
            "qty": getattr(it, "quantity", 1),
            "size": getattr(it, "size", None),
            "unit_price": float(round(float(getattr(it, "unit_price", 0.0) or 0.0), 2)),
            "price": float(round(float(getattr(it, "item_total", 0.0) or 0.0), 2)),
            "modifiers": mod_names,
            "special_instructions": spec_str,
        })

    return {
        "id": str(order.id),
        "order_number": order.order_number,
        "restaurant_id": str(order.restaurant_id) if order.restaurant_id else None,
        "location_id": str(order.location_id) if order.location_id else None,
        "status": order.status.value if hasattr(order.status, "value") else str(order.status),
        "customer_name": order.customer_name or "Phone Caller",
        "customer_phone": order.customer_phone or "",
        "delivery_address": getattr(order, "delivery_address", None) or "",
        "order_type": order.order_type.value if hasattr(order.order_type, "value") else str(order.order_type),
        "payment_method": order.payment_method.value if hasattr(order.payment_method, "value") else str(order.payment_method),
        "subtotal": float(round(float(order.subtotal or 0.0), 2)),
        "tax_amount": float(round(float(order.tax_amount or 0.0), 2)),
        "tax": float(round(float(order.tax_amount or 0.0), 2)),
        "total": float(round(float(order.total or 0.0), 2)),
        "currency": getattr(order, "currency", "EGP"),
        "created_at": order.created_at.isoformat() if getattr(order, "created_at", None) else datetime.now(timezone.utc).isoformat(),
        "items": serialized_items,
    }



async def publish_kds_event(restaurant_id: UUID | str, event_type: str, data: dict):
    """Publish a real-time event to the restaurant's KDS channel (kds:{restaurant_id})."""
    if not restaurant_id:
        return
    channel = f"kds:{restaurant_id}"
    payload = {
        "event": event_type,
        "restaurant_id": str(restaurant_id),
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "data": data,
    }
    try:
        r = await get_redis()
        await r.publish(channel, json.dumps(payload))
        logger.debug(f"KDS Event published: {event_type} -> {channel}")
    except Exception as exc:
        logger.warning(f"Failed to publish KDS event {event_type} on channel {channel}: {exc}")


async def subscribe_kds_events(restaurant_id: UUID | str) -> AsyncGenerator[dict, None]:
    """Async generator yielding parsed events from kds:{restaurant_id} channel."""
    r = await get_redis()
    ps = r.pubsub()
    channel = f"kds:{restaurant_id}"
    await ps.subscribe(channel)
    try:
        async for message in ps.listen():
            if message.get("type") == "message":
                try:
                    raw_data = message.get("data")
                    if isinstance(raw_data, bytes):
                        raw_data = raw_data.decode("utf-8")
                    yield json.loads(raw_data)
                except Exception as parse_err:
                    logger.warning(f"Error parsing KDS pubsub payload: {parse_err}")
    finally:
        try:
            await ps.unsubscribe(channel)
            if hasattr(ps, "aclose"):
                await ps.aclose()
            else:
                await ps.close()
        except Exception:
            pass
