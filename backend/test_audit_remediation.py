"""Comprehensive end-to-end verification suite for Voice AI Audit Remediations (P0 & P1)."""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import sys
from collections import OrderedDict
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from uuid import UUID, uuid4

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))
os.chdir(BACKEND_DIR)

logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
logging.getLogger("aiosqlite").setLevel(logging.WARNING)
logging.getLogger("httpx").setLevel(logging.WARNING)

import httpx
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.ai.orchestrator import AIOrchestrator
from app.api.v1.voice import _serialize_order
from app.core.config import get_settings
from app.core.database import AsyncSessionLocal, init_db
from app.core.pubsub import serialize_order_for_kds
from app.core.redis import get_conversation_state, set_conversation_state
from app.core.security import create_access_token, decode_token
from app.main import app
from app.models.call import Call, CallStatus, Conversation, Escalation
from app.models.menu import MenuItem
from app.models.order import Order, OrderItem, OrderItemModifier, OrderStatus
from app.models.restaurant import Location, Restaurant
from app.models.tenant import User
from app.services import arabic_speech_normalizer, tts_normalizer, tts_service
from app.services.menu_service import MenuService
from app.services.order_engine import OrderEngine
from app.services.tts_service import VoiceProfile

TEST_SOURCE = "audit_remediation_test"


def _make_stream_chunks(content: str | None = None, tool_call: dict | None = None, delay: float = 0.0):
    """Build an async iterator mimicking OpenAI/Groq streaming ChatCompletionChunk deltas."""
    async def _gen():
        if tool_call:
            if delay > 0:
                await asyncio.sleep(delay)
            tc_obj = SimpleNamespace(
                index=0,
                id=tool_call.get("id", f"call_{uuid4().hex[:8]}"),
                function=SimpleNamespace(
                    name=tool_call["name"],
                    arguments=json.dumps(tool_call["args"], ensure_ascii=False),
                ),
            )
            delta = SimpleNamespace(content=None, tool_calls=[tc_obj])
            yield SimpleNamespace(choices=[SimpleNamespace(delta=delta)])
            return

        if content:
            tokens = content.split(" ")
            for i, tok in enumerate(tokens):
                if delay > 0:
                    await asyncio.sleep(delay)
                piece = tok if i == 0 else (" " + tok)
                delta = SimpleNamespace(content=piece, tool_calls=None)
                yield SimpleNamespace(choices=[SimpleNamespace(delta=delta)])

    return _gen()


async def _cleanup_test_artifacts() -> None:
    """Remove all test calls, conversations, escalations, and orders created by this suite."""
    async with AsyncSessionLocal() as db:
        call_ids = (
            await db.execute(select(Call.id).where(Call.call_source == TEST_SOURCE))
        ).scalars().all()

        order_ids = []
        if call_ids:
            order_ids.extend(
                (await db.execute(select(Order.id).where(Order.call_id.in_(call_ids)))).scalars().all()
            )
        extra_orders = (
            await db.execute(
                select(Order.id).where(Order.customer_name == "AUDIT_TEST_CUSTOMER")
            )
        ).scalars().all()
        order_ids = list(set(order_ids + list(extra_orders)))

        if order_ids:
            item_ids = (
                await db.execute(select(OrderItem.id).where(OrderItem.order_id.in_(order_ids)))
            ).scalars().all()
            if item_ids:
                await db.execute(delete(OrderItemModifier).where(OrderItemModifier.order_item_id.in_(item_ids)))
                await db.execute(delete(OrderItem).where(OrderItem.id.in_(item_ids)))
            await db.execute(delete(Order).where(Order.id.in_(order_ids)))

        if call_ids:
            await db.execute(delete(Escalation).where(Escalation.call_id.in_(call_ids)))
            await db.execute(delete(Conversation).where(Conversation.call_id.in_(call_ids)))
            await db.execute(delete(Call).where(Call.id.in_(call_ids)))

        await db.commit()


async def _get_default_venue() -> tuple[Restaurant, Location, list[dict]]:
    settings = get_settings()
    async with AsyncSessionLocal() as db:
        rest = (
            await db.execute(
                select(Restaurant).where(Restaurant.slug == settings.RESTAURANT_SLUG).limit(1)
            )
        ).scalar_one_or_none()
        if not rest:
            rest = (
                await db.execute(select(Restaurant).where(Restaurant.is_active == True).limit(1))
            ).scalar_one()
        loc = (
            await db.execute(select(Location).where(Location.restaurant_id == rest.id).limit(1))
        ).scalar_one()
        ms = MenuService(db)
        menu_data = await ms.get_full_menu(rest.id, rest.tenant_id)
        items = [
            it
            for m in menu_data.get("menus", [])
            for c in m.get("categories", [])
            for it in c.get("items", [])
            if it.get("is_available", True)
        ]
        return rest, loc, items


async def test_p0_3_and_p0_4_security_rbac(rest: Restaurant, items: list[dict]) -> None:
    """Verify P0-3 (/voice/caller-lookup auth + tenant check) and P0-4 (DEMO_USER RBAC lockdown)."""
    target_item_id = items[0]["id"]

    # Create a temporary draft order to test cancel RBAC
    async with AsyncSessionLocal() as db:
        loc = (await db.execute(select(Location).where(Location.restaurant_id == rest.id).limit(1))).scalar_one()
        engine = OrderEngine(db)
        temp_order = await engine.create_draft(
            tenant_id=rest.tenant_id,
            restaurant_id=rest.id,
            location_id=loc.id,
            customer_name="AUDIT_TEST_CUSTOMER",
            order_type="pickup",
        )
        temp_order_id = str(temp_order.id)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        # P0-3a: Unauthenticated caller-lookup MUST return 401 or 403
        unauth_resp = await client.post(
            "/api/v1/voice/caller-lookup",
            json={"phone": "+201012345678", "restaurant_id": str(rest.id)},
        )
        assert unauth_resp.status_code in (401, 403), (
            f"P0-3 FAIL: Unauthenticated /voice/caller-lookup returned {unauth_resp.status_code}, expected 401/403"
        )

        # Issue public DEMO_USER session token
        demo_resp = await client.post(
            "/api/v1/auth/demo-session",
            json={"restaurant_id": str(rest.id)},
        )
        assert demo_resp.status_code == 200, f"demo-session failed: {demo_resp.text}"
        demo_token = demo_resp.json()["access_token"]
        headers = {"Authorization": f"Bearer {demo_token}"}

        # P2-4 header check: Permissions-Policy allows self microphone
        perm_policy = demo_resp.headers.get("permissions-policy", "")
        assert "microphone=(self)" in perm_policy, (
            f"P2-4 FAIL: Expected microphone=(self) in Permissions-Policy, got {perm_policy!r}"
        )

        # P0-3b: Authenticated caller-lookup for matching tenant succeeds
        auth_lookup = await client.post(
            "/api/v1/voice/caller-lookup",
            json={"phone": "+201012345678", "restaurant_id": str(rest.id)},
            headers=headers,
        )
        assert auth_lookup.status_code == 200, (
            f"P0-3 FAIL: Authenticated /voice/caller-lookup returned {auth_lookup.status_code}: {auth_lookup.text}"
        )

        # P0-3c: Cross-tenant / foreign restaurant_id lookup must not leak data
        foreign_lookup = await client.post(
            "/api/v1/voice/caller-lookup",
            json={"phone": "+201012345678", "restaurant_id": str(uuid4())},
            headers=headers,
        )
        if foreign_lookup.status_code == 200:
            body = foreign_lookup.json()
            assert not body.get("recognized") and not body.get("is_returning"), (
                f"P0-3 FAIL: Foreign restaurant lookup leaked profile: {body}"
            )
        else:
            assert foreign_lookup.status_code in (401, 403, 404)

        # P0-4a: DEMO_USER CAN read menus & search RAG
        menu_get = await client.get(f"/api/v1/restaurants/{rest.id}/menu", headers=headers)
        assert menu_get.status_code == 200, f"P0-4 FAIL: DEMO_USER GET menu returned {menu_get.status_code}"

        rag_get = await client.get(
            f"/api/v1/restaurants/{rest.id}/menu/rag-search",
            params={"q": "شاورما"},
            headers=headers,
        )
        assert rag_get.status_code == 200 and rag_get.json().get("count", 0) > 0, (
            f"P0-4 FAIL: DEMO_USER RAG search failed: {rag_get.status_code} {rag_get.text}"
        )

        # P0-4b: DEMO_USER MUST get 403 Forbidden on all mutation endpoints
        patch_item = await client.patch(
            f"/api/v1/restaurants/{rest.id}/menu/items/{target_item_id}",
            json={"ai_notes": "Injected prompt"},
            headers=headers,
        )
        assert patch_item.status_code == 403, (
            f"P0-4 FAIL: DEMO_USER PATCH menu item returned {patch_item.status_code}, expected 403"
        )

        toggle_post = await client.post(
            f"/api/v1/restaurants/{rest.id}/menu/items/{target_item_id}/toggle-availability",
            headers=headers,
        )
        if toggle_post.status_code == 405:
            toggle_post = await client.patch(
                f"/api/v1/restaurants/{rest.id}/menu/items/{target_item_id}/toggle-availability",
                headers=headers,
            )
        assert toggle_post.status_code == 403, (
            f"P0-4 FAIL: DEMO_USER toggle-availability returned {toggle_post.status_code}, expected 403"
        )

        cancel_post = await client.post(
            f"/api/v1/orders/{temp_order_id}/cancel",
            json={"reason": "Unauthorized demo user cancel"},
            headers=headers,
        )
        assert cancel_post.status_code == 403, (
            f"P0-4 FAIL: DEMO_USER POST /orders/{{id}}/cancel returned {cancel_post.status_code}, expected 403"
        )

        patch_ai = await client.patch(
            f"/api/v1/restaurants/{rest.id}/ai-config",
            json={"greeting": "Hacked greeting"},
            headers=headers,
        )
        assert patch_ai.status_code == 403, (
            f"P0-4 FAIL: DEMO_USER PATCH /ai-config returned {patch_ai.status_code}, expected 403"
        )

    print("[PASS] P0-3 & P0-4: /voice/caller-lookup auth + DEMO_USER RBAC lockdown verified")


async def test_p0_5_delivery_fee_math(rest: Restaurant, loc: Location, items: list[dict]) -> None:
    """Verify P0-5: Deterministic delivery_fee math across PICKUP -> DELIVERY -> PICKUP."""
    # Pick an item without multiple required sizes if possible, or pass first size
    sample_item = items[0]
    chosen_size = None
    if sample_item.get("size_variants"):
        chosen_size = sample_item["size_variants"][0].get("size")

    async with AsyncSessionLocal() as db:
        engine = OrderEngine(db)
        order = await engine.create_draft(
            tenant_id=rest.tenant_id,
            restaurant_id=rest.id,
            location_id=loc.id,
            customer_name="AUDIT_TEST_CUSTOMER",
            order_type="pickup",
        )
        await engine.add_item(
            order_id=order.id,
            tenant_id=rest.tenant_id,
            menu_item_id=UUID(str(sample_item["id"])),
            quantity=2,
            size=chosen_size,
        )
        order = await engine.get_order(order.id, rest.tenant_id)
        pickup_fee = float(getattr(order, "delivery_fee", 0.0) or 0.0)
        pickup_total = float(order.total)
        expected_pickup = round(float(order.subtotal) + float(order.tax_amount), 2)
        assert pickup_fee == 0.0, f"P0-5 FAIL: PICKUP delivery_fee={pickup_fee}, expected 0.0"
        assert abs(pickup_total - expected_pickup) < 0.02, (
            f"P0-5 FAIL: PICKUP total={pickup_total} != {expected_pickup}"
        )

        # Switch to DELIVERY -> delivery_fee > 0 included in order.total
        await engine.update_fulfillment(
            order.id,
            rest.tenant_id,
            order_type="delivery",
            delivery_address="شارع الجمهورية، المنصورة",
        )
        order = await engine.get_order(order.id, rest.tenant_id)
        calc = await engine.calculate_total(order.id, rest.tenant_id)
        deliv_fee = float(getattr(order, "delivery_fee", 0.0) or 0.0)
        deliv_total = float(order.total)
        expected_deliv = round(float(order.subtotal) + float(order.tax_amount) + deliv_fee, 2)
        assert deliv_fee > 0.0, f"P0-5 FAIL: DELIVERY delivery_fee={deliv_fee}, expected > 0"
        assert "delivery_fee" in calc and float(calc["delivery_fee"]) == deliv_fee, (
            f"P0-5 FAIL: calculate_total missing matching delivery_fee: {calc}"
        )
        assert abs(deliv_total - expected_deliv) < 0.02, (
            f"P0-5 FAIL: DELIVERY total={deliv_total} != subtotal+tax+delivery_fee ({expected_deliv})"
        )

        # Switch DELIVERY -> PICKUP -> removes delivery_fee
        await engine.update_fulfillment(
            order.id,
            rest.tenant_id,
            order_type="pickup",
        )
        order = await engine.get_order(order.id, rest.tenant_id)
        reverted_fee = float(getattr(order, "delivery_fee", 0.0) or 0.0)
        reverted_total = float(order.total)
        assert reverted_fee == 0.0, (
            f"P0-5 FAIL: Switching DELIVERY -> PICKUP kept delivery_fee={reverted_fee}"
        )
        assert abs(reverted_total - expected_pickup) < 0.02, (
            f"P0-5 FAIL: Reverted PICKUP total={reverted_total} != {expected_pickup}"
        )

    print(f"[PASS] P0-5: Deterministic delivery_fee math verified (pickup={pickup_total}, delivery={deliv_total}, fee={deliv_fee})")


async def test_p1_1_and_p1_3_tts_and_stt() -> None:
    """Verify P1-1 (normalize_for_tts #1005 + 188.1 EGP & normalize_stt_transcript) and P1-3 (LRU OrderedDict)."""
    assert hasattr(tts_normalizer, "normalize_for_tts"), (
        "P1-1 FAIL: tts_normalizer.normalize_for_tts is missing"
    )
    tts_out = tts_normalizer.normalize_for_tts("تم تأكيد طلبكم رقم #1005 الإجمالي 188.1 جنيه")
    assert "#" not in tts_out, f"P1-1 FAIL: '#' leaked into TTS output: {tts_out!r}"
    assert "هاشتاج" not in tts_out, f"P1-1 FAIL: 'هاشتاج' leaked into TTS output: {tts_out!r}"
    assert "فاصل" not in tts_out and "فاصلة" not in tts_out, (
        f"P1-1 FAIL: 'فاصل/فاصلة' leaked into fractional EGP TTS output: {tts_out!r}"
    )
    assert "رقم" in tts_out, f"P1-1 FAIL: 'رقم' missing from order number TTS output: {tts_out!r}"
    assert "1005" not in tts_out and "188" not in tts_out, (
        f"P1-1 FAIL: Raw digits remained unexpanded in TTS output: {tts_out!r}"
    )

    assert hasattr(arabic_speech_normalizer, "normalize_stt_transcript"), (
        "P1-1 FAIL: arabic_speech_normalizer.normalize_stt_transcript is missing"
    )
    stt_out = arabic_speech_normalizer.normalize_stt_transcript(
        "عايز combo شاورما double مع توميه في شارع تورين"
    )
    for expected_word in ("كومبو", "دبل", "ثومية", "توريل"):
        assert expected_word in stt_out, (
            f"P1-1 FAIL: Expected '{expected_word}' in normalize_stt_transcript output, got {stt_out!r}"
        )

    # P1-3: Verify tts_service.audio_cache is an OrderedDict with true LRU behavior
    cache = tts_service.audio_cache
    assert isinstance(cache, OrderedDict), (
        f"P1-3 FAIL: Expected tts_service.audio_cache to be an OrderedDict, got {type(cache)}"
    )

    snapshot = list(cache.items())
    cache.clear()
    try:
        mock_profile = VoiceProfile(
            voice="ar-SA-HamedNeural",
            rate="+14%",
            pitch="+0Hz",
            volume="+0%",
            provider="edge-tts",
        )
        synth_calls = 0

        async def _fake_edge_tts(text: str, profile: VoiceProfile) -> bytes:
            nonlocal synth_calls
            synth_calls += 1
            return f"MP3:{text}".encode("utf-8")

        with patch.object(tts_service, "_synthesize_with_edge_tts", side_effect=_fake_edge_tts), \
             patch.object(tts_service, "resolve_voice_profile", return_value=mock_profile):
            await tts_service.synthesize_speech("عبارة أولى للاختبار")
            await tts_service.synthesize_speech("عبارة ثانية للاختبار")
            assert len(cache) == 2 and synth_calls == 2
            first_key = next(iter(cache.keys()))

            # Re-accessing first phrase must hit cache (0 new synth calls) AND move it to MRU end
            await tts_service.synthesize_speech("عبارة أولى للاختبار")
            assert synth_calls == 2, "P1-3 FAIL: Expected cache hit without re-synthesizing"
            last_key = next(reversed(cache.keys()))
            assert last_key == first_key, (
                "P1-3 FAIL: Accessing cached phrase did not move key to MRU end of OrderedDict"
            )
    finally:
        cache.clear()
        cache.update(snapshot)

    print(f"[PASS] P1-1 & P1-3: Pre-TTS ({tts_out!r}), STT loanwords ({stt_out!r}), and LRU OrderedDict verified")


async def test_p0_2_mid_turn_failover_idempotency(rest: Restaurant, loc: Location, items: list[dict]) -> None:
    """Verify P0-2: Mid-turn LLM stream failure AFTER Round 1 add_order_item does NOT duplicate items."""
    # Choose an item with a single size or explicit size so Round 1 adds cleanly
    sample_item = items[0]
    chosen_size = sample_item["size_variants"][0]["size"] if sample_item.get("size_variants") else None

    async with AsyncSessionLocal() as db:
        call = Call(
            tenant_id=rest.tenant_id,
            restaurant_id=rest.id,
            location_id=loc.id,
            status=CallStatus.IN_PROGRESS,
            call_source=TEST_SOURCE,
        )
        db.add(call)
        await db.commit()
        await db.refresh(call)

        orch = AIOrchestrator(db, call.id, rest.id, loc.id, rest.tenant_id)
        orch.has_real_key = True
        await orch.initialize()

        llm_round = 0

        async def _mock_llm(messages, stream=True, **kwargs):
            nonlocal llm_round
            llm_round += 1
            if llm_round == 1:
                args = {"item_name": sample_item["name"], "quantity": 1}
                if chosen_size:
                    args["size"] = chosen_size
                return _make_stream_chunks(tool_call={"name": "add_order_item", "args": args})
            raise RuntimeError("Simulated HTTP 429 Rate Limit on Round 2 follow-up stream")

        events = []
        with patch.object(orch, "_create_chat_completion", side_effect=_mock_llm):
            # Include an inquiry ("وعندكم مشروبات إيه؟") so Round 1 does NOT take the 1-round shortcut and enters Round 2!
            user_msg = f"عايز واحد {sample_item['name']}، وعندكم مشروبات إيه؟"
            async for ev in orch.stream_message(user_msg):
                events.append(ev)

        assert llm_round >= 2, f"Expected Round 2 to be attempted and fail, llm_round={llm_round}"
        assert any(e.get("type") == "done" for e in events), "Expected stream_message to recover and emit 'done'"
        assert orch.current_order_id is not None, "Expected Round 1 to have created an order"

        order = await orch.order_engine.get_order(orch.current_order_id, rest.tenant_id)
        total_qty = sum(it.quantity for it in order.items)
        assert len(order.items) == 1 and total_qty == 1, (
            f"P0-2 FAIL: Duplicate item inserted on mid-turn failover! items={len(order.items)}, total_qty={total_qty}"
        )

    print("[PASS] P0-2: Mid-turn LLM stream failover idempotency verified (zero duplicate items)")


async def test_p1_4_modify_and_remove_by_item_name(rest: Restaurant, loc: Location, items: list[dict]) -> None:
    """Verify P1-4: _tool_modify_order_item updates modifiers + quantity by item_name, and _tool_remove_order_item removes by item_name."""
    assert len(items) >= 2, "Need at least 2 menu items to test name-based item resolution"
    item1 = items[0]
    # Prefer an item with modifier_groups for item2 if available
    item2 = next(
        (it for it in items[1:] if it.get("modifier_groups") and any(mg.get("options") for mg in it["modifier_groups"])),
        items[1],
    )
    size1 = item1["size_variants"][0]["size"] if item1.get("size_variants") else None
    size2 = item2["size_variants"][0]["size"] if item2.get("size_variants") else None

    priced_opt_name = None
    for mg in (item2.get("modifier_groups") or []):
        for opt in (mg.get("options") or []):
            if opt.get("is_available", True):
                priced_opt_name = opt["name"]
                break
        if priced_opt_name:
            break

    async with AsyncSessionLocal() as db:
        call = Call(
            tenant_id=rest.tenant_id,
            restaurant_id=rest.id,
            location_id=loc.id,
            status=CallStatus.IN_PROGRESS,
            call_source=TEST_SOURCE,
        )
        db.add(call)
        await db.commit()
        await db.refresh(call)

        orch = AIOrchestrator(db, call.id, rest.id, loc.id, rest.tenant_id)
        await orch.initialize()

        r1 = await orch._tool_add_order_item({"item_name": item1["name"], "quantity": 1, "size": size1})
        r2 = await orch._tool_add_order_item({"item_name": item2["name"], "quantity": 1, "size": size2})
        assert r1.get("success") and r2.get("success"), f"Add items failed: {r1} / {r2}"

        mod_list = ["بدون مخلل"]
        if priced_opt_name:
            mod_list.append(priced_opt_name)

        # Pass item_number=1 intentionally while specifying item_name=item2["name"] (which is #2!)
        mod_res = await orch._tool_modify_order_item({
            "item_number": 1,
            "item_name": item2["name"],
            "quantity": 3,
            "modifiers": mod_list,
            "special_instructions": "خبز محمص",
        })
        assert mod_res.get("success") is True, f"P1-4 FAIL: _tool_modify_order_item failed: {mod_res}"

        order = await orch.order_engine.get_order(orch.current_order_id, rest.tenant_id)
        matched_it2 = next((it for it in order.items if it.name == item2["name"]), None)
        matched_it1 = next((it for it in order.items if it.name == item1["name"]), None)
        assert matched_it2 is not None and matched_it1 is not None
        assert matched_it2.quantity == 3, f"P1-4 FAIL: Expected item2 quantity=3, got {matched_it2.quantity}"
        assert matched_it1.quantity == 1, f"P1-4 FAIL: item1 was mistakenly modified instead of item2!"
        mod_names = [m.name for m in (matched_it2.modifiers or [])]
        assert any("مخلل" in m for m in mod_names), (
            f"P1-4 FAIL: Expected removal modifier 'بدون مخلل' on modified item, got {mod_names}"
        )
        if priced_opt_name:
            assert any(priced_opt_name in m for m in mod_names), (
                f"P1-4 FAIL: Expected priced modifier {priced_opt_name!r} on modified item, got {mod_names}"
            )

        # Now remove item2 by item_name (even when item_number=1 points to item1!)
        rem_res = await orch._tool_remove_order_item(item_number=1, item_name=item2["name"])
        assert rem_res.get("success") is True, f"P1-4 FAIL: _tool_remove_order_item failed: {rem_res}"

        order_after = await orch.order_engine.get_order(orch.current_order_id, rest.tenant_id)
        remaining_names = [it.name for it in order_after.items]
        assert item2["name"] not in remaining_names and item1["name"] in remaining_names, (
            f"P1-4 FAIL: Expected {item2['name']!r} removed and {item1['name']!r} kept, remaining={remaining_names}"
        )

    print("[PASS] P1-4: _tool_modify_order_item (modifiers + quantity) & _tool_remove_order_item by item_name verified")


async def test_p1_5_premature_confirmation_suppression(rest: Restaurant, loc: Location, items: list[dict]) -> None:
    """Verify P1-5: Premature confirmation clauses are suppressed when fulfillment/address is unverified."""
    sample_item = items[0]
    chosen_size = sample_item["size_variants"][0]["size"] if sample_item.get("size_variants") else None

    async with AsyncSessionLocal() as db:
        call = Call(
            tenant_id=rest.tenant_id,
            restaurant_id=rest.id,
            location_id=loc.id,
            status=CallStatus.IN_PROGRESS,
            call_source=TEST_SOURCE,
        )
        db.add(call)
        await db.commit()
        await db.refresh(call)

        orch = AIOrchestrator(db, call.id, rest.id, loc.id, rest.tenant_id)
        orch.has_real_key = True
        await orch.initialize()

        await orch._tool_add_order_item({"item_name": sample_item["name"], "quantity": 1, "size": chosen_size})
        state = await get_conversation_state(str(call.id))
        state["current_order_id"] = str(orch.current_order_id)
        state["fulfillment_confirmed"] = False
        state["awaiting_address_verification"] = False
        await set_conversation_state(str(call.id), state, ttl=3600)

        hallucinated_text = "تم تأكيد طلبكم رقم #1099 وإرساله إلى المطبخ فوراً. الإجمالي مئة جنيه."

        async def _mock_hallucinated_confirm(messages, stream=True, **kwargs):
            return _make_stream_chunks(content=hallucinated_text)

        clauses = []
        with patch.object(orch, "_create_chat_completion", side_effect=_mock_hallucinated_confirm):
            # Combine open inquiry + confirmation intent so fast-path delegates to stream_message LLM loop
            async for ev in orch.stream_message("بكام الحساب وأكد الطلب خلاص؟"):
                if ev.get("type") == "clause" and not ev.get("is_filler"):
                    clauses.append(ev.get("text", ""))

        premature_leaks = [c for c in clauses if orch._llm_claimed_confirmation(c)]
        assert not premature_leaks, (
            f"P1-5 FAIL: Premature confirmation clause leaked to TTS while fulfillment unverified: {premature_leaks}"
        )

        order = await orch.order_engine.get_order(orch.current_order_id, rest.tenant_id)
        assert order.status == OrderStatus.DRAFT, (
            f"P1-5 FAIL: Order prematurely transitioned to {order.status} without verified fulfillment"
        )

    print(f"[PASS] P1-5: Premature confirmation clause suppressed cleanly; emitted clauses={clauses}")


async def test_p1_7_cross_caller_cancel_guard(rest: Restaurant, loc: Location, items: list[dict]) -> None:
    """Verify P1-7: _tool_cancel_order blocks cross-caller cancellation when call_id & caller_phone do not match."""
    sample_item = items[0]
    chosen_size = sample_item["size_variants"][0]["size"] if sample_item.get("size_variants") else None
    owner_phone = "+201011112222"
    attacker_phone = "+201099998888"

    async with AsyncSessionLocal() as db:
        call_owner = Call(
            tenant_id=rest.tenant_id,
            restaurant_id=rest.id,
            location_id=loc.id,
            caller_number=owner_phone,
            status=CallStatus.IN_PROGRESS,
            call_source=TEST_SOURCE,
        )
        call_attacker = Call(
            tenant_id=rest.tenant_id,
            restaurant_id=rest.id,
            location_id=loc.id,
            caller_number=attacker_phone,
            status=CallStatus.IN_PROGRESS,
            call_source=TEST_SOURCE,
        )
        db.add_all([call_owner, call_attacker])
        await db.commit()
        await db.refresh(call_owner)
        await db.refresh(call_attacker)

        orch_owner = AIOrchestrator(
            db, call_owner.id, rest.id, loc.id, rest.tenant_id, caller_phone=owner_phone
        )
        await orch_owner.initialize(caller_phone=owner_phone)
        await orch_owner._tool_add_order_item(
            {"item_name": sample_item["name"], "quantity": 1, "size": chosen_size}
        )
        state_owner = await get_conversation_state(str(call_owner.id))
        state_owner["fulfillment_confirmed"] = True
        state_owner["order_type"] = "pickup"
        confirm_res = await orch_owner._tool_confirm_and_submit(
            payment_method="PAY_AT_PICKUP", order_type="pickup", state=state_owner
        )
        assert confirm_res.get("success"), f"Setup confirm failed: {confirm_res}"
        order_number = confirm_res["order_number"]

        # Stranger on different call + different phone tries to cancel sequential order_number
        orch_attacker = AIOrchestrator(
            db, call_attacker.id, rest.id, loc.id, rest.tenant_id, caller_phone=attacker_phone
        )
        blocked_res = await orch_attacker._tool_cancel_order(order_number, "Fake cancellation")
        assert blocked_res.get("allowed") is False, (
            f"P1-7 FAIL: Cross-caller _tool_cancel_order allowed unauthorized cancellation: {blocked_res}"
        )

        order_check = await orch_owner.order_engine.get_order_by_number(
            order_number, rest.tenant_id, rest.id
        )
        assert order_check.status not in (OrderStatus.CANCELLED, OrderStatus.CANCELLED_WITH_CREDIT), (
            f"P1-7 FAIL: Order status changed to {order_check.status} after blocked cancellation"
        )

        # Returning owner calling from SAME phone on a new call_id CAN cancel within window
        orch_owner_callback = AIOrchestrator(
            db, call_attacker.id, rest.id, loc.id, rest.tenant_id, caller_phone=owner_phone
        )
        allowed_res = await orch_owner_callback._tool_cancel_order(order_number, "Owner called back")
        assert allowed_res.get("allowed") is True, (
            f"P1-7 FAIL: Legitimate caller with matching phone could not cancel: {allowed_res}"
        )

    print(f"[PASS] P1-7: Cross-caller _tool_cancel_order blocked stranger & allowed verified phone on #{order_number}")


async def test_p0_1_per_turn_session_and_barge_in_safety(
    rest: Restaurant, loc: Location, items: list[dict]
) -> None:
    """Verify P0-1: Per-turn AsyncSession isolation + WebSocket barge-in cancellation safety."""
    sample_item = items[0]
    chosen_size = sample_item["size_variants"][0]["size"] if sample_item.get("size_variants") else None

    # Part A: Concurrent / mid-turn CancelledError on per-turn AsyncSessionLocal does NOT poison subsequent turns
    async with AsyncSessionLocal() as init_s:
        call = Call(
            tenant_id=rest.tenant_id,
            restaurant_id=rest.id,
            location_id=loc.id,
            status=CallStatus.IN_PROGRESS,
            call_source=TEST_SOURCE,
        )
        init_s.add(call)
        await init_s.commit()
        await init_s.refresh(call)
        call_id = call.id

        init_orch = AIOrchestrator(init_s, call_id, rest.id, loc.id, rest.tenant_id)
        await init_orch.initialize()
        await init_s.commit()

    async def _cancelled_turn():
        async with AsyncSessionLocal() as turn_db:
            turn_orch = AIOrchestrator(turn_db, call_id, rest.id, loc.id, rest.tenant_id)
            turn_orch.has_real_key = True

            async def _slow_stream(messages, stream=True, **kwargs):
                return _make_stream_chunks(
                    content="أهلاً بكم، لدينا تشكيلة رائعة من الشاورما والمشويات الطازجة اليوم.",
                    delay=0.08,
                )

            try:
                with patch.object(turn_orch, "_create_chat_completion", side_effect=_slow_stream):
                    async for _ in turn_orch.stream_message("ما هي الأصناف المتاحة لديكم؟"):
                        await asyncio.sleep(0.02)
                await turn_db.commit()
            except asyncio.CancelledError:
                await turn_db.rollback()
                raise

    t1 = asyncio.create_task(_cancelled_turn())
    await asyncio.sleep(0.12)
    t1.cancel()
    try:
        await t1
    except asyncio.CancelledError:
        pass

    # Immediately execute Turn 2 in a fresh AsyncSessionLocal (simulating post-barge-in utterance)
    async with AsyncSessionLocal() as turn2_db:
        turn2_orch = AIOrchestrator(turn2_db, call_id, rest.id, loc.id, rest.tenant_id)
        turn2_orch.has_real_key = True

        async def _fast_add_stream(messages, stream=True, **kwargs):
            args = {"item_name": sample_item["name"], "quantity": 1}
            if chosen_size:
                args["size"] = chosen_size
            return _make_stream_chunks(tool_call={"name": "add_order_item", "args": args})

        events = []
        with patch.object(turn2_orch, "_create_chat_completion", side_effect=_fast_add_stream):
            async for ev in turn2_orch.stream_message(f"أريد واحد {sample_item['name']}"):
                events.append(ev)
        await turn2_db.commit()
        assert any(e.get("type") == "done" for e in events), "Turn 2 after cancellation failed to complete"
        order = await turn2_orch.order_engine.get_order(turn2_orch.current_order_id, rest.tenant_id)
        assert len(order.items) == 1, "Turn 2 after cancellation failed to persist order item"

    # Part B: Live /api/v1/voice/ws WebSocket test with mid-turn barge_in + follow-up turn + disconnect cleanup
    mock_profile = VoiceProfile(
        voice="ar-SA-HamedNeural", rate="+14%", pitch="+0Hz", volume="+0%", provider="edge-tts"
    )

    async def _instant_tts(text: str, *args, **kwargs):
        return b"ID3_MOCK_MP3", mock_profile

    async def _ws_mock_llm(messages, stream=True, **kwargs):
        last_user = next(
            (m.get("content", "") for m in reversed(messages) if m.get("role") == "user"),
            "",
        )
        if "الأصناف المتاحة" in last_user:
            return _make_stream_chunks(
                content="أهلاً بكم، لدينا اليوم شاورما دجاج وشاورما لحم ومشويات طازجة.",
                delay=0.06,
            )
        args = {"item_name": sample_item["name"], "quantity": 1}
        if chosen_size:
            args["size"] = chosen_size
        return _make_stream_chunks(tool_call={"name": "add_order_item", "args": args})

    ws_call_id: str | None = None
    with patch("app.api.v1.voice.synthesize_speech", side_effect=_instant_tts), \
         patch.object(AIOrchestrator, "_create_chat_completion", side_effect=_ws_mock_llm):
        with TestClient(app) as tc:
            demo_res = tc.post("/api/v1/auth/demo-session", json={"restaurant_id": str(rest.id)})
            assert demo_res.status_code == 200
            token = demo_res.json()["access_token"]

            ws_url = (
                f"/api/v1/voice/ws?token={token}&restaurant_id={rest.id}"
                f"&caller_phone=%2B201055556666"
            )
            with tc.websocket_connect(ws_url) as ws:
                greeting_msg = ws.receive_json()
                assert greeting_msg["type"] == "greeting", f"Expected greeting, got {greeting_msg}"
                ws_call_id = greeting_msg["call_id"]

                # Send Turn 1, read 1st delta so Turn 1's turn_db session is actively in-flight, then barge_in!
                ws.send_json({"type": "text", "content": "ما هي الأصناف المتاحة؟"})
                first_turn1_frame = ws.receive_json()
                assert first_turn1_frame.get("type") in ("text_delta", "audio_chunk", "barge_in_ack")
                ws.send_json({"type": "barge_in"})

                got_barge_ack = False
                for _ in range(25):
                    msg = ws.receive_json()
                    if msg.get("type") == "barge_in_ack":
                        got_barge_ack = True
                        break
                assert got_barge_ack, "P0-1 FAIL: Did not receive barge_in_ack on WebSocket"

                # Send Turn 2 after barge_in and verify clean DB item insertion + text_done
                ws.send_json({"type": "text", "content": f"أريد واحد {sample_item['name']}"})
                got_done = False
                done_order = None
                for _ in range(40):
                    msg = ws.receive_json()
                    assert msg.get("type") != "error", f"P0-1 FAIL: WebSocket emitted error after barge-in: {msg}"
                    if msg.get("type") == "text_done":
                        got_done = True
                        done_order = msg.get("order")
                        break
                assert got_done, "P0-1 FAIL: Turn 2 after WebSocket barge_in did not emit text_done"
                assert done_order and len(done_order.get("items", [])) == 1, (
                    f"P0-1 FAIL: Expected 1 item persisted in Turn 2 order after barge-in, got {done_order}"
                )
                # Exit context WITHOUT sending end_call to verify P1-6 abandoned call cleanup!

    if ws_call_id:
        async with AsyncSessionLocal() as check_db:
            ws_call = (
                await check_db.execute(select(Call).where(Call.id == UUID(ws_call_id)))
            ).scalar_one_or_none()
            if ws_call:
                ws_call.call_source = TEST_SOURCE
                await check_db.commit()
                assert ws_call.caller_number == "+201055556666", (
                    f"P1-7 FAIL: WebSocket caller_phone not saved on Call.caller_number (got {ws_call.caller_number!r})"
                )
                assert ws_call.status != CallStatus.IN_PROGRESS and ws_call.ended_at is not None, (
                    f"P1-6 FAIL: Disconnected WebSocket call remained stuck in {ws_call.status}"
                )

    print("[PASS] P0-1 (+ P1-6/P1-7 WS): Per-turn AsyncSession isolation, WS barge-in, and disconnect cleanup verified")


async def test_live_invoice_registration_and_recovery(rest: Restaurant, loc: Location) -> None:
    """Suite 11: Reproduce & verify fixes for the 'شاورما أبو أنس السوري' live-call 0-item invoice & STT pickup bug."""
    async with AsyncSessionLocal() as db:
        shawarma_rest = rest
        shawarma_loc = loc
        if "أبو أنس" not in (rest.name or ""):
            found_rest = (
                await db.execute(select(Restaurant).where(Restaurant.name.contains("أبو أنس")).limit(1))
            ).scalar_one_or_none()
            if found_rest:
                shawarma_rest = found_rest
                shawarma_loc = (
                    await db.execute(select(Location).where(Location.restaurant_id == found_rest.id).limit(1))
                ).scalar_one()

        # 1. STT phonetic repair for Egyptian pickup ("استلم من الفرح") & beef shawarma ("خمسه شاورما لحمه")
        stt_pickup = arabic_speech_normalizer.normalize_stt_transcript("استلم من الفرح")
        assert "استلام من الفرع" in stt_pickup, (
            f"Suite 11 FAIL: Expected 'استلام من الفرع' in normalize_stt_transcript('استلم من الفرح'), got {stt_pickup!r}"
        )
        assert "استلام من الفرع" in arabic_speech_normalizer.normalize_stt_transcript("من الفرح")
        assert "استلام من الفرع" in arabic_speech_normalizer.normalize_stt_transcript("استلم من الفرع")

        stt_beef = arabic_speech_normalizer.normalize_stt_transcript("خمسه شاورما لحمه")
        assert stt_beef == "خمسه شاورما لحم", (
            f"Suite 11 FAIL: Expected 'خمسه شاورما لحم', got {stt_beef!r}"
        )

        # 2. Empty-cart ground truth in _augment_messages_with_rag + pickup matching in _extract_fulfillment
        call_rag = Call(
            tenant_id=shawarma_rest.tenant_id,
            restaurant_id=shawarma_rest.id,
            location_id=shawarma_loc.id,
            status=CallStatus.IN_PROGRESS,
            call_source=TEST_SOURCE,
        )
        db.add(call_rag)
        await db.commit()
        await db.refresh(call_rag)

        orch_rag = AIOrchestrator(db, call_rag.id, shawarma_rest.id, shawarma_loc.id, shawarma_rest.tenant_id)
        await orch_rag.initialize()
        assert orch_rag.current_order_id is None

        for phrase in ("استلم من الفرح", "استلام من الفرع", "استلم من الفرع", "من الفرع"):
            f_type, f_addr = orch_rag._extract_fulfillment(phrase)
            assert f_type == "pickup" and f_addr is None, (
                f"Suite 11 FAIL: _extract_fulfillment({phrase!r}) returned {(f_type, f_addr)}, expected ('pickup', None)"
            )

        state_rag = await get_conversation_state(str(call_rag.id))
        aug_msgs = await orch_rag._augment_messages_with_rag(
            state_rag["messages"] + [{"role": "user", "content": "هتاخذ لها لارج"}]
        )
        assert aug_msgs and aug_msgs[0]["role"] == "system"
        assert "[السلة الحالية في الفاتورة: فارغة" in aug_msgs[0]["content"], (
            f"Suite 11 FAIL: Empty cart ground-truth missing when current_order_id is None: {aug_msgs[0]['content']!r}"
        )

        # 3. Direct _tool_add_order_item for the 3 Shawarma Abu Anas items with size variants
        call_tools = Call(
            tenant_id=shawarma_rest.tenant_id,
            restaurant_id=shawarma_rest.id,
            location_id=shawarma_loc.id,
            status=CallStatus.IN_PROGRESS,
            call_source=TEST_SOURCE,
        )
        db.add(call_tools)
        await db.commit()
        await db.refresh(call_tools)

        orch_tools = AIOrchestrator(db, call_tools.id, shawarma_rest.id, shawarma_loc.id, shawarma_rest.tenant_id)
        await orch_tools.initialize()

        res_chicken = await orch_tools._tool_add_order_item(
            {"item_name": "شاورما فراخ", "quantity": 5, "size": "لارج"}
        )
        res_beef = await orch_tools._tool_add_order_item(
            {"item_name": "شاورما لحمه", "quantity": 5, "size": "كبير"}
        )
        res_mix = await orch_tools._tool_add_order_item(
            {"item_name": "ميكس", "quantity": 3, "size": "كبير"}
        )
        for label, res_it in (("شاورما فراخ", res_chicken), ("شاورما لحمه", res_beef), ("ميكس", res_mix)):
            assert res_it.get("success") is True, f"Suite 11 FAIL: _tool_add_order_item({label}) failed: {res_it}"
            assert "كبير" in (res_it.get("size") or ""), (
                f"Suite 11 FAIL: Expected 'كبير' size variant for {label}, got {res_it.get('size')!r} (item={res_it.get('item_added')!r})"
            )
        assert "ميكس" in (res_mix.get("item_added") or ""), (
            f"Suite 11 FAIL: Expected 'ميكس' menu item, got {res_mix.get('item_added')!r}"
        )

        direct_order = await orch_tools.order_engine.get_order(orch_tools.current_order_id, shawarma_rest.tenant_id)
        assert len(direct_order.items) == 3, f"Suite 11 FAIL: Expected 3 Order.items, got {len(direct_order.items)}"
        assert sum(it.quantity for it in direct_order.items) == 13, (
            f"Suite 11 FAIL: Expected total quantity 13 (5+5+3), got {sum(it.quantity for it in direct_order.items)}"
        )
        assert all("كبير" in (it.size or "") for it in direct_order.items), (
            f"Suite 11 FAIL: Expected all 3 items to have 'كبير' size variant, got {[it.size for it in direct_order.items]}"
        )
        assert float(direct_order.subtotal) > 0 and float(direct_order.tax_amount) > 0 and float(direct_order.total) > 0, (
            f"Suite 11 FAIL: Expected non-zero subtotal/tax/total, got subtotal={direct_order.subtotal}, tax={direct_order.tax_amount}, total={direct_order.total}"
        )

        # 4A. Stream turn where LLM claims "سجلت لكم..." with 0 tool calls while cart is empty ->
        #     verify _reconcile_unregistered_items_after_llm (LLM tool_choice='required' recovery) populates DB & emits order_update!
        call_rec_llm = Call(
            tenant_id=shawarma_rest.tenant_id,
            restaurant_id=shawarma_rest.id,
            location_id=shawarma_loc.id,
            status=CallStatus.IN_PROGRESS,
            call_source=TEST_SOURCE,
        )
        db.add(call_rec_llm)
        await db.commit()
        await db.refresh(call_rec_llm)

        orch_rec_llm = AIOrchestrator(
            db, call_rec_llm.id, shawarma_rest.id, shawarma_loc.id, shawarma_rest.tenant_id
        )
        orch_rec_llm.has_real_key = True
        await orch_rec_llm.initialize()

        zero_tool_claim = (
            "سجلت لكم خمسة شاورما فراخ كبيرة وخمسة شاورما لحم كبيرة وثلاثة ميكس كبيرة. هل تودون إضافة مشروب؟"
        )
        saw_required_recovery_call = False

        async def _mock_client_create_llm_rec(**kwargs):
            nonlocal saw_required_recovery_call
            if kwargs.get("stream"):
                return _make_stream_chunks(content=zero_tool_claim)
            assert kwargs.get("tool_choice") == "required", (
                f"Suite 11 FAIL: Expected recovery call tool_choice='required', got {kwargs.get('tool_choice')!r}"
            )
            saw_required_recovery_call = True
            rec_tcs = [
                SimpleNamespace(
                    id="rec_tc_1",
                    function=SimpleNamespace(
                        name="add_order_item",
                        arguments=json.dumps({"item_name": "شاورما فراخ", "quantity": 5, "size": "لارج"}, ensure_ascii=False),
                    ),
                ),
                SimpleNamespace(
                    id="rec_tc_2",
                    function=SimpleNamespace(
                        name="add_order_item",
                        arguments=json.dumps({"item_name": "شاورما لحمه", "quantity": 5, "size": "كبير"}, ensure_ascii=False),
                    ),
                ),
                SimpleNamespace(
                    id="rec_tc_3",
                    function=SimpleNamespace(
                        name="add_order_item",
                        arguments=json.dumps({"item_name": "ميكس", "quantity": 3, "size": "كبير"}, ensure_ascii=False),
                    ),
                ),
            ]
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=None, tool_calls=rec_tcs))])

        rec_llm_events = []
        with patch.object(orch_rec_llm.client.chat.completions, "create", side_effect=_mock_client_create_llm_rec):
            async for ev in orch_rec_llm.stream_message(
                "خمسه شاورما فراخ وخمسه شاورما لحمه وثلاثه ميكس ووجبه كبيره"
            ):
                rec_llm_events.append(ev)

        assert saw_required_recovery_call, "Suite 11 FAIL: Expected non-streaming tool_choice='required' recovery call"
        assert orch_rec_llm.current_order_id is not None, "Suite 11 FAIL: Recovery did not create/populate Order in DB"
        rec_llm_order = await orch_rec_llm.order_engine.get_order(
            orch_rec_llm.current_order_id, shawarma_rest.tenant_id
        )
        assert len(rec_llm_order.items) == 3 and sum(it.quantity for it in rec_llm_order.items) == 13, (
            f"Suite 11 FAIL: Expected 3 recovered items (qty 13) in DB, got {len(rec_llm_order.items)} items"
        )
        assert float(rec_llm_order.total) > 0, f"Suite 11 FAIL: Expected recovered order total > 0, got {rec_llm_order.total}"

        order_update_events = [e for e in rec_llm_events if e.get("type") == "order_update" and e.get("order")]
        assert order_update_events, "Suite 11 FAIL: Expected order_update event after unregistered-item recovery"
        latest_order_payload = order_update_events[-1]["order"]
        assert len(latest_order_payload.get("items", [])) == 3 and float(latest_order_payload.get("total", 0)) > 0, (
            f"Suite 11 FAIL: Expected order_update with 3 items & total > 0, got {latest_order_payload}"
        )

        # 4B. Deterministic fallback recovery when 0-tool LLM claims registration AND recovery API raises
        call_rec_det = Call(
            tenant_id=shawarma_rest.tenant_id,
            restaurant_id=shawarma_rest.id,
            location_id=shawarma_loc.id,
            status=CallStatus.IN_PROGRESS,
            call_source=TEST_SOURCE,
        )
        db.add(call_rec_det)
        await db.commit()
        await db.refresh(call_rec_det)

        orch_rec_det = AIOrchestrator(
            db, call_rec_det.id, shawarma_rest.id, shawarma_loc.id, shawarma_rest.tenant_id
        )
        orch_rec_det.has_real_key = True
        await orch_rec_det.initialize()

        async def _mock_client_create_det_fallback(**kwargs):
            if kwargs.get("stream"):
                return _make_stream_chunks(content=zero_tool_claim)
            raise RuntimeError("Simulated recovery LLM timeout -> trigger deterministic recovery")

        rec_det_events = []
        with patch.object(orch_rec_det.client.chat.completions, "create", side_effect=_mock_client_create_det_fallback):
            async for ev in orch_rec_det.stream_message("هتاخذ لها لارج"):
                rec_det_events.append(ev)

        assert orch_rec_det.current_order_id is not None, "Suite 11 FAIL: Deterministic recovery did not create Order"
        rec_det_order = await orch_rec_det.order_engine.get_order(
            orch_rec_det.current_order_id, shawarma_rest.tenant_id
        )
        assert len(rec_det_order.items) == 3 and sum(it.quantity for it in rec_det_order.items) == 13, (
            f"Suite 11 FAIL: Deterministic recovery expected 3 items (qty 13), got {[(it.name, it.quantity, it.size) for it in rec_det_order.items]}"
        )
        det_updates = [e for e in rec_det_events if e.get("type") == "order_update" and e.get("order")]
        assert det_updates and len(det_updates[-1]["order"].get("items", [])) == 3 and float(det_updates[-1]["order"]["total"]) > 0, (
            f"Suite 11 FAIL: Deterministic recovery did not emit populated order_update: {det_updates}"
        )

    print(
        f"[PASS] Suite 11: Live invoice registration, STT pickup ('{stt_pickup}'), & 0-tool recovery verified "
        f"(3 items, qty=13, total={float(direct_order.total)} EGP)"
    )


async def test_item_addons_and_notes_on_invoice(rest: Restaurant, loc: Location) -> None:
    """Suite 12: Verify spoken item add-ons, custom notes, follow-up merging, & priced modifiers on live invoice."""
    async with AsyncSessionLocal() as db:
        shawarma_rest = rest
        shawarma_loc = loc
        if "أبو أنس" not in (rest.name or ""):
            found_rest = (
                await db.execute(select(Restaurant).where(Restaurant.name.contains("أبو أنس")).limit(1))
            ).scalar_one_or_none()
            if found_rest:
                shawarma_rest = found_rest
                shawarma_loc = (
                    await db.execute(select(Location).where(Location.restaurant_id == found_rest.id).limit(1))
                ).scalar_one()

        # (a) Explicit colloquial modifier ("بس يزود جبنة") on Kunafa (no formal DB modifier_groups) ->
        #     normalizes to "زيادة جبنة", saves on OrderItem, and appears in BOTH _serialize_order(order)
        #     AND stream_message's order_update payload (modifiers without duplicates + special_instructions).
        call_a = Call(
            tenant_id=shawarma_rest.tenant_id,
            restaurant_id=shawarma_rest.id,
            location_id=shawarma_loc.id,
            status=CallStatus.IN_PROGRESS,
            call_source=TEST_SOURCE,
        )
        db.add(call_a)
        await db.commit()
        await db.refresh(call_a)

        orch_a = AIOrchestrator(db, call_a.id, shawarma_rest.id, shawarma_loc.id, shawarma_rest.tenant_id)
        orch_a.has_real_key = True
        await orch_a.initialize()

        res_a_direct = await orch_a._tool_add_order_item(
            {"item_name": "كنافة نابلسية بالجبنة", "quantity": 1, "modifiers": ["بس يزود جبنة"]}
        )
        assert res_a_direct.get("success") is True, f"Suite 12a FAIL: _tool_add_order_item failed: {res_a_direct}"
        assert res_a_direct.get("modifiers") == ["زيادة جبنة"], (
            f"Suite 12a FAIL: Expected normalized modifiers ['زيادة جبنة'], got {res_a_direct.get('modifiers')!r}"
        )
        assert res_a_direct.get("special_instructions") == "زيادة جبنة", (
            f"Suite 12a FAIL: Expected special_instructions='زيادة جبنة', got {res_a_direct.get('special_instructions')!r}"
        )

        order_a = await orch_a.order_engine.get_order(orch_a.current_order_id, shawarma_rest.tenant_id)
        assert len(order_a.items) == 1
        assert order_a.items[0].special_instructions == "زيادة جبنة", (
            f"Suite 12a FAIL: Expected OrderItem.special_instructions='زيادة جبنة', got {order_a.items[0].special_instructions!r}"
        )

        voice_ser_a = _serialize_order(order_a)
        assert voice_ser_a is not None and len(voice_ser_a.get("items", [])) == 1
        assert voice_ser_a["items"][0]["modifiers"] == ["زيادة جبنة"], (
            f"Suite 12a FAIL: _serialize_order modifiers mismatch or duplicate: {voice_ser_a['items'][0]}"
        )
        assert voice_ser_a["items"][0]["special_instructions"] == "زيادة جبنة", (
            f"Suite 12a FAIL: _serialize_order special_instructions mismatch: {voice_ser_a['items'][0]}"
        )

        kds_ser_a = serialize_order_for_kds(order_a)
        assert kds_ser_a["items"][0]["modifiers"] == ["زيادة جبنة"] and kds_ser_a["items"][0]["special_instructions"] == "زيادة جبنة", (
            f"Suite 12a FAIL: serialize_order_for_kds mismatch: {kds_ser_a['items'][0]}"
        )

        # Also verify stream_message's order_update payload end-to-end for (a)
        call_a_stream = Call(
            tenant_id=shawarma_rest.tenant_id,
            restaurant_id=shawarma_rest.id,
            location_id=shawarma_loc.id,
            status=CallStatus.IN_PROGRESS,
            call_source=TEST_SOURCE,
        )
        db.add(call_a_stream)
        await db.commit()
        await db.refresh(call_a_stream)

        orch_a_stream = AIOrchestrator(
            db, call_a_stream.id, shawarma_rest.id, shawarma_loc.id, shawarma_rest.tenant_id
        )
        orch_a_stream.has_real_key = True
        await orch_a_stream.initialize()

        async def _mock_llm_12a(messages, stream=True, **kwargs):
            return _make_stream_chunks(
                tool_call={
                    "name": "add_order_item",
                    "args": {
                        "item_name": "كنافة نابلسية بالجبنة",
                        "quantity": 1,
                        "modifiers": ["بس يزود جبنة"],
                    },
                }
            )

        events_a = []
        with patch.object(orch_a_stream, "_create_chat_completion", side_effect=_mock_llm_12a):
            async for ev in orch_a_stream.stream_message("عاوز كنافة نابلسية بالجبنة بس يزود جبنة"):
                events_a.append(ev)

        updates_a = [e["order"] for e in events_a if e.get("type") == "order_update" and e.get("order")]
        assert updates_a, f"Suite 12a FAIL: stream_message emitted no order_update events: {events_a}"
        stream_item_a = updates_a[-1]["items"][0]
        assert stream_item_a["modifiers"] == ["زيادة جبنة"], (
            f"Suite 12a FAIL: stream_message order_update modifiers mismatch/duplicate: {stream_item_a}"
        )
        assert stream_item_a["special_instructions"] == "زيادة جبنة", (
            f"Suite 12a FAIL: stream_message order_update special_instructions mismatch: {stream_item_a}"
        )

        # (b) Deterministic spoken extraction fallback when LLM calls _tool_add_order_item WITHOUT modifiers
        call_b = Call(
            tenant_id=shawarma_rest.tenant_id,
            restaurant_id=shawarma_rest.id,
            location_id=shawarma_loc.id,
            status=CallStatus.IN_PROGRESS,
            call_source=TEST_SOURCE,
        )
        db.add(call_b)
        await db.commit()
        await db.refresh(call_b)

        orch_b = AIOrchestrator(db, call_b.id, shawarma_rest.id, shawarma_loc.id, shawarma_rest.tenant_id)
        orch_b.has_real_key = True
        await orch_b.initialize()

        orch_b._active_user_utterance = "عاوز كنافة نابلسية بالجبنة بس يزود جبنة"
        res_b = await orch_b._tool_add_order_item({"item_name": "كنافة نابلسية بالجبنة", "quantity": 1})
        assert res_b.get("success") is True, f"Suite 12b FAIL: _tool_add_order_item failed: {res_b}"
        assert res_b.get("modifiers") == ["زيادة جبنة"], (
            f"Suite 12b FAIL: Expected deterministic fallback to extract ['زيادة جبنة'], got {res_b}"
        )

        msa_echo_b = orch_b._format_added_item_msa(res_b)
        assert "زيادة جبنة" in msa_echo_b, (
            f"Suite 12b FAIL: Expected 'زيادة جبنة' echoed in _format_added_item_msa, got {msa_echo_b!r}"
        )

        order_b = await orch_b.order_engine.get_order(orch_b.current_order_id, shawarma_rest.tenant_id)
        assert len(order_b.items) == 1 and order_b.items[0].special_instructions == "زيادة جبنة", (
            f"Suite 12b FAIL: Expected 'زيادة جبنة' saved on OrderItem, got {order_b.items[0].special_instructions!r}"
        )
        ser_b = _serialize_order(order_b)
        assert ser_b["items"][0]["modifiers"] == ["زيادة جبنة"], (
            f"Suite 12b FAIL: Expected ['زيادة جبنة'] in serialized modifiers, got {ser_b['items'][0]}"
        )

        # (c) Follow-up turn modification without item_number and without item_name ->
        #     targets item #2 (most recently added Kunafa) and merges "زيادة شربات" while preserving "زيادة جبنة"!
        call_c = Call(
            tenant_id=shawarma_rest.tenant_id,
            restaurant_id=shawarma_rest.id,
            location_id=shawarma_loc.id,
            status=CallStatus.IN_PROGRESS,
            call_source=TEST_SOURCE,
        )
        db.add(call_c)
        await db.commit()
        await db.refresh(call_c)

        orch_c = AIOrchestrator(db, call_c.id, shawarma_rest.id, shawarma_loc.id, shawarma_rest.tenant_id)
        await orch_c.initialize()

        res_c1 = await orch_c._tool_add_order_item({"item_name": "بيبسي", "quantity": 1})
        await asyncio.sleep(0.005)
        res_c2 = await orch_c._tool_add_order_item(
            {"item_name": "كنافة نابلسية بالجبنة", "quantity": 1, "modifiers": ["بس يزود جبنة"]}
        )
        assert res_c1.get("success") and res_c2.get("success"), f"Suite 12c setup failed: {res_c1} / {res_c2}"

        mod_c = await orch_c._tool_modify_order_item({"modifiers": ["يزود شربات"]})
        assert mod_c.get("success") is True, f"Suite 12c FAIL: _tool_modify_order_item failed: {mod_c}"
        assert "كنافة" in (mod_c.get("item_name") or ""), (
            f"Suite 12c FAIL: Expected follow-up modify without item_number to target item #2 (Kunafa), got {mod_c}"
        )

        order_c = await orch_c.order_engine.get_order(orch_c.current_order_id, shawarma_rest.tenant_id)
        ser_c = _serialize_order(order_c)
        pepsi_ser = next((it for it in ser_c["items"] if "بيبسي" in it["name"]), None)
        kunafa_ser = next((it for it in ser_c["items"] if "كنافة" in it["name"]), None)
        assert pepsi_ser is not None and kunafa_ser is not None
        assert pepsi_ser["modifiers"] == [] and not pepsi_ser["special_instructions"], (
            f"Suite 12c FAIL: Item #1 (Pepsi) was unexpectedly modified: {pepsi_ser}"
        )
        assert "زيادة جبنة" in kunafa_ser["modifiers"] and "زيادة شربات" in kunafa_ser["modifiers"], (
            f"Suite 12c FAIL: Expected both 'زيادة جبنة' and 'زيادة شربات' on Kunafa, got {kunafa_ser}"
        )
        assert len(kunafa_ser["modifiers"]) == 2, (
            f"Suite 12c FAIL: Expected exactly 2 deduplicated modifiers on Kunafa, got {kunafa_ser['modifiers']}"
        )

        # (d) Priced Shawarma modifier ("إضافة جبنة موتزاريلا" on "صاروخ شاورما فراخ سوري بالثومية")
        #     still adds +20 EGP to item_total and appears in serialized modifiers!
        call_d = Call(
            tenant_id=shawarma_rest.tenant_id,
            restaurant_id=shawarma_rest.id,
            location_id=shawarma_loc.id,
            status=CallStatus.IN_PROGRESS,
            call_source=TEST_SOURCE,
        )
        db.add(call_d)
        await db.commit()
        await db.refresh(call_d)

        orch_d = AIOrchestrator(db, call_d.id, shawarma_rest.id, shawarma_loc.id, shawarma_rest.tenant_id)
        await orch_d.initialize()

        res_d = await orch_d._tool_add_order_item(
            {
                "item_name": "صاروخ شاورما فراخ سوري بالثومية",
                "quantity": 1,
                "modifiers": ["إضافة جبنة موتزاريلا"],
            }
        )
        assert res_d.get("success") is True, f"Suite 12d FAIL: _tool_add_order_item failed: {res_d}"
        assert abs(float(res_d.get("modifier_total", 0.0)) - 20.0) < 0.01, (
            f"Suite 12d FAIL: Expected +20 EGP modifier_total, got {res_d}"
        )
        expected_item_total = round(float(res_d["unit_price"]) + 20.0, 2)
        assert abs(float(res_d["item_total"]) - expected_item_total) < 0.01, (
            f"Suite 12d FAIL: Expected item_total={expected_item_total} (unit_price + 20 EGP), got {res_d['item_total']}"
        )

        order_d = await orch_d.order_engine.get_order(orch_d.current_order_id, shawarma_rest.tenant_id)
        ser_d = _serialize_order(order_d)
        assert len(ser_d["items"]) == 1
        assert abs(float(ser_d["items"][0]["price"]) - expected_item_total) < 0.01, (
            f"Suite 12d FAIL: Serialized item price {ser_d['items'][0]['price']} != {expected_item_total}"
        )
        assert "إضافة جبنة موتزاريلا" in ser_d["items"][0]["modifiers"], (
            f"Suite 12d FAIL: Expected 'إضافة جبنة موتزاريلا' in serialized modifiers, got {ser_d['items'][0]['modifiers']}"
        )

    print(
        f"[PASS] Suite 12: Spoken add-ons ('زيادة جبنة'), deterministic fallback ('{msa_echo_b}'), "
        f"follow-up latest-item merge ({kunafa_ser['modifiers']}), & +20 EGP priced modifier verified"
    )


async def test_confirmed_order_dispatches_to_kds_end_to_end(
    rest: Restaurant, loc: Location, items: list[dict]
) -> None:
    """Suite 13: Verify Voice Order Confirm -> ACCEPTED -> KDS Snapshot + KDS WS (Demo & Owner JWT) + Bump READY/COMPLETED."""
    sample_item = next(
        (
            it
            for it in items
            if it.get("modifier_groups") and any(mg.get("options") for mg in it["modifier_groups"])
        ),
        items[0],
    )
    chosen_size = sample_item["size_variants"][0]["size"] if sample_item.get("size_variants") else None
    priced_opt_name = None
    for mg in (sample_item.get("modifier_groups") or []):
        for opt in (mg.get("options") or []):
            if opt.get("is_available", True):
                priced_opt_name = opt["name"]
                break
        if priced_opt_name:
            break

    mod_list = ["بدون مخلل"]
    if priced_opt_name:
        mod_list.append(priced_opt_name)

    # 1. Create & confirm pickup order via AIOrchestrator -> verify status == "ACCEPTED" persisted in DB
    async with AsyncSessionLocal() as db:
        owner_user = (
            await db.execute(select(User).where(User.tenant_id == rest.tenant_id, User.is_active == True).limit(1))
        ).scalar_one_or_none()
        owner_sub = str(owner_user.id) if owner_user else str(uuid4())

        call = Call(
            tenant_id=rest.tenant_id,
            restaurant_id=rest.id,
            location_id=loc.id,
            caller_number="+201022223333",
            status=CallStatus.IN_PROGRESS,
            call_source=TEST_SOURCE,
        )
        db.add(call)
        await db.commit()
        await db.refresh(call)

        orch = AIOrchestrator(
            db, call.id, rest.id, loc.id, rest.tenant_id, caller_phone="+201022223333"
        )
        await orch.initialize(caller_phone="+201022223333")
        state = await get_conversation_state(str(call.id))

        add_res = await orch._tool_add_order_item(
            {
                "item_name": sample_item["name"],
                "quantity": 2,
                "size": chosen_size,
                "modifiers": mod_list,
            }
        )
        assert add_res.get("success") is True, f"Suite 13 FAIL: _tool_add_order_item failed: {add_res}"
        assert orch.current_order_id is not None

        fulf_res = await orch._tool_set_order_fulfillment("pickup", state=state)
        assert fulf_res.get("success") is True and fulf_res.get("order_type") == "pickup", (
            f"Suite 13 FAIL: _tool_set_order_fulfillment('pickup') failed: {fulf_res}"
        )

        confirm_res = await orch._tool_confirm_and_submit(
            "PAY_AT_PICKUP", order_type="pickup", state=state
        )
        assert confirm_res.get("success") is True, (
            f"Suite 13 FAIL: _tool_confirm_and_submit failed: {confirm_res}"
        )
        assert confirm_res.get("status") == "ACCEPTED", (
            f"Suite 13 FAIL: Expected confirmed voice order status=='ACCEPTED', got {confirm_res}"
        )
        order_id = str(orch.current_order_id)
        order_number = confirm_res["order_number"]

    # Verify in a separate DB session that mark_accepted committed status == ACCEPTED
    async with AsyncSessionLocal() as verify_db:
        persisted = await OrderEngine(verify_db).get_order(UUID(order_id), rest.tenant_id)
        assert persisted is not None and persisted.status == OrderStatus.ACCEPTED, (
            f"Suite 13 FAIL: Expected committed OrderStatus.ACCEPTED in fresh session, got {getattr(persisted, 'status', None)}"
        )

    # 2. Verify GET /api/v1/orders/kds/snapshot AND GET /api/v1/orders return the ACCEPTED order with items & modifiers
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        demo_resp = await client.post(
            "/api/v1/auth/demo-session",
            json={"restaurant_id": str(rest.id)},
        )
        assert demo_resp.status_code == 200, f"Suite 13 FAIL: demo-session failed: {demo_resp.text}"
        demo_token = demo_resp.json()["access_token"]
        headers = {"Authorization": f"Bearer {demo_token}"}

        snap_resp = await client.get(
            "/api/v1/orders/kds/snapshot",
            params={"restaurant_id": str(rest.id)},
            headers=headers,
        )
        assert snap_resp.status_code == 200, (
            f"Suite 13 FAIL: GET /orders/kds/snapshot returned {snap_resp.status_code}: {snap_resp.text}"
        )
        snap_orders = snap_resp.json().get("orders", [])
        snap_match = next((o for o in snap_orders if o.get("id") == order_id), None)
        assert snap_match is not None, (
            f"Suite 13 FAIL: Confirmed ACCEPTED order {order_id} (#{order_number}) missing from /orders/kds/snapshot!"
        )
        assert snap_match.get("status") == "ACCEPTED", (
            f"Suite 13 FAIL: Snapshot order status={snap_match.get('status')!r}, expected 'ACCEPTED'"
        )
        assert len(snap_match.get("items", [])) == 1 and snap_match["items"][0].get("quantity") == 2, (
            f"Suite 13 FAIL: Snapshot order items mismatch: {snap_match.get('items')}"
        )
        snap_mods = snap_match["items"][0].get("modifiers", [])
        assert any("مخلل" in m for m in snap_mods), (
            f"Suite 13 FAIL: Expected modifier 'بدون مخلل' in KDS snapshot item modifiers, got {snap_mods}"
        )
        if priced_opt_name:
            assert any(priced_opt_name in m for m in snap_mods), (
                f"Suite 13 FAIL: Expected modifier {priced_opt_name!r} in KDS snapshot item modifiers, got {snap_mods}"
            )

        list_resp = await client.get(
            "/api/v1/orders",
            params={"restaurant_id": str(rest.id), "per_page": 50},
            headers=headers,
        )
        assert list_resp.status_code == 200, (
            f"Suite 13 FAIL: GET /orders returned {list_resp.status_code}: {list_resp.text}"
        )
        list_orders = list_resp.json().get("orders", [])
        list_match = next((o for o in list_orders if o.get("id") == order_id), None)
        assert list_match is not None, (
            f"Suite 13 FAIL: Confirmed ACCEPTED order {order_id} missing from GET /orders?restaurant_id={rest.id}"
        )
        assert list_match.get("status") == "ACCEPTED"
        assert len(list_match.get("items", [])) == 1 and list_match["items"][0].get("quantity") == 2
        list_mod_names = [m.get("name", "") for m in (list_match["items"][0].get("modifiers") or [])]
        assert any("مخلل" in m for m in list_mod_names), (
            f"Suite 13 FAIL: Expected modifier 'بدون مخلل' in GET /orders item modifiers, got {list_mod_names}"
        )
        if priced_opt_name:
            assert any(priced_opt_name in m for m in list_mod_names), (
                f"Suite 13 FAIL: Expected modifier {priced_opt_name!r} in GET /orders item modifiers, got {list_mod_names}"
            )

    # 3. Connect to KDS WebSocket with BOTH demo_token AND real RESTAURANT_OWNER JWT (with NO restaurant_id claim!)
    owner_jwt = create_access_token(
        {
            "sub": owner_sub,
            "tenant_id": str(rest.tenant_id),
            "role": "RESTAURANT_OWNER",
        }
    )
    owner_claims = decode_token(owner_jwt)
    assert "restaurant_id" not in owner_claims, "Owner JWT test setup must omit restaurant_id claim"

    with TestClient(app) as tc:
        for label, tok in (("DEMO_USER", demo_token), ("RESTAURANT_OWNER", owner_jwt)):
            ws_url = f"/api/v1/orders/kds/ws?restaurant_id={rest.id}&token={tok}"
            with tc.websocket_connect(ws_url) as kds_ws:
                init_msg = kds_ws.receive_json()
                assert init_msg.get("type") != "error", (
                    f"Suite 13 FAIL: KDS WS rejected {label} token with error: {init_msg}"
                )
                assert init_msg.get("event") == "snapshot" or init_msg.get("type") == "snapshot", (
                    f"Suite 13 FAIL: Expected initial KDS WS snapshot for {label}, got {init_msg}"
                )
                ws_orders = init_msg.get("orders", [])
                ws_match = next((o for o in ws_orders if o.get("id") == order_id), None)
                assert ws_match is not None and ws_match.get("status") == "ACCEPTED", (
                    f"Suite 13 FAIL: {label} KDS WS initial snapshot missing ACCEPTED order #{order_number}: {ws_orders}"
                )
                assert any("مخلل" in m for m in ws_match["items"][0].get("modifiers", [])), (
                    f"Suite 13 FAIL: {label} KDS WS snapshot missing item modifiers: {ws_match['items'][0]}"
                )
                kds_ws.send_json({"type": "ping"})
                pong_msg = kds_ws.receive_json()
                assert pong_msg.get("type") == "pong", (
                    f"Suite 13 FAIL: Expected pong on open KDS WS for {label}, got {pong_msg}"
                )

        # Cross-tenant RESTAURANT_OWNER token MUST still be rejected with error + WS 1008
        forged_owner_jwt = create_access_token(
            {
                "sub": str(uuid4()),
                "tenant_id": str(uuid4()),
                "role": "RESTAURANT_OWNER",
            }
        )
        with tc.websocket_connect(
            f"/api/v1/orders/kds/ws?restaurant_id={rest.id}&token={forged_owner_jwt}"
        ) as bad_ws:
            err_msg = bad_ws.receive_json()
            assert err_msg.get("type") == "error", (
                f"Suite 13 FAIL: Cross-tenant owner JWT was not rejected by KDS WS: {err_msg}"
            )

    # 4. Verify frontend/src/app/orders/page.tsx includes 'ACCEPTED' in preparingOrders filter
    orders_page_path = BACKEND_DIR.parent / "frontend" / "src" / "app" / "orders" / "page.tsx"
    orders_page_src = orders_page_path.read_text(encoding="utf-8")
    prep_block_match = re.search(
        r"const\s+preparingOrders\s*=\s*useMemo\((.*?)\[\s*filteredOrders\s*\]\s*\)",
        orders_page_src,
        flags=re.DOTALL,
    )
    assert prep_block_match is not None, "Suite 13 FAIL: Could not locate preparingOrders useMemo in orders/page.tsx"
    prep_block = prep_block_match.group(1)
    for req_status in ("'ACCEPTED'", "'PENDING_CONFIRMATION'", "'MANUAL_REVIEW'"):
        assert req_status in prep_block, (
            f"Suite 13 FAIL: orders/page.tsx preparingOrders filter missing {req_status}: {prep_block!r}"
        )
    assert "'order_accepted'" in orders_page_src, (
        "Suite 13 FAIL: orders/page.tsx WS handler missing 'order_accepted' event handling"
    )

    # 5. Bump ACCEPTED -> READY -> COMPLETED with DEMO_USER, while POST /cancel with DEMO_USER returns 403 Forbidden
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        headers = {"Authorization": f"Bearer {demo_token}"}

        cancel_before = await client.post(
            f"/api/v1/orders/{order_id}/cancel",
            json={"reason": "Unauthorized demo cancel attempt"},
            headers=headers,
        )
        assert cancel_before.status_code == 403, (
            f"Suite 13 FAIL: DEMO_USER POST /orders/{{id}}/cancel returned {cancel_before.status_code}, expected 403"
        )

        bump_ready = await client.patch(
            f"/api/v1/orders/{order_id}/status",
            params={"status": "READY"},
            headers=headers,
        )
        assert bump_ready.status_code == 200 and bump_ready.json().get("status") == "READY", (
            f"Suite 13 FAIL: Bump ACCEPTED -> READY failed ({bump_ready.status_code}): {bump_ready.text}"
        )

        bump_completed = await client.patch(
            f"/api/v1/orders/{order_id}/status",
            params={"status": "COMPLETED"},
            headers=headers,
        )
        assert bump_completed.status_code == 200 and bump_completed.json().get("status") == "COMPLETED", (
            f"Suite 13 FAIL: Bump READY -> COMPLETED failed ({bump_completed.status_code}): {bump_completed.text}"
        )

        cancel_after = await client.post(
            f"/api/v1/orders/{order_id}/cancel",
            json={"reason": "Unauthorized demo cancel attempt after completion"},
            headers=headers,
        )
        assert cancel_after.status_code == 403, (
            f"Suite 13 FAIL: DEMO_USER POST /orders/{{id}}/cancel after bump returned {cancel_after.status_code}, expected 403"
        )

        snap_after = await client.get(
            "/api/v1/orders/kds/snapshot",
            params={"restaurant_id": str(rest.id)},
            headers=headers,
        )
        assert snap_after.status_code == 200
        assert all(o.get("id") != order_id for o in snap_after.json().get("orders", [])), (
            f"Suite 13 FAIL: COMPLETED order #{order_number} still appeared in open KDS snapshot!"
        )

    print(
        f"[PASS] Suite 13: End-to-end KDS dispatch verified (#{order_number}: ACCEPTED -> Snapshot + WS [Demo & Owner JWT] -> READY -> COMPLETED; cancel=403)"
    )


async def main() -> None:
    await init_db()
    await _cleanup_test_artifacts()
    try:
        rest, loc, items = await _get_default_venue()
        assert items, "Seeded restaurant has no available menu items!"

        await test_p1_1_and_p1_3_tts_and_stt()
        await test_p0_3_and_p0_4_security_rbac(rest, items)
        await test_p0_5_delivery_fee_math(rest, loc, items)
        await test_p0_2_mid_turn_failover_idempotency(rest, loc, items)
        await test_p1_4_modify_and_remove_by_item_name(rest, loc, items)
        await test_p1_5_premature_confirmation_suppression(rest, loc, items)
        await test_p1_7_cross_caller_cancel_guard(rest, loc, items)
        await test_p0_1_per_turn_session_and_barge_in_safety(rest, loc, items)
        await test_live_invoice_registration_and_recovery(rest, loc)
        await test_item_addons_and_notes_on_invoice(rest, loc)
        await test_confirmed_order_dispatches_to_kds_end_to_end(rest, loc, items)

        print("\n========================================================")
        print("ALL_AUDIT_REMEDIATION_TESTS_PASSED (13/13 suites green!)")
        print("========================================================")
    finally:
        await _cleanup_test_artifacts()


if __name__ == "__main__":
    asyncio.run(main())
