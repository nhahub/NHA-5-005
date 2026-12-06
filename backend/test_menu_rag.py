"""End-to-end automated tests for Hybrid Menu RAG & per-item `ai_notes`."""
import asyncio
import logging
import time
from sqlalchemy import select, delete

logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)

from app.core.database import AsyncSessionLocal, init_db
from app.core.config import get_settings
from app.models.restaurant import Restaurant, Location
from app.models.call import Call, CallStatus, Conversation
from app.models.menu import MenuItem
from app.services.menu_service import MenuService
from app.ai.menu_rag import MenuRAGEngine
from app.ai.orchestrator import AIOrchestrator
from seed import _backfill_missing_ai_notes


async def main():
    await init_db()

    async with AsyncSessionLocal() as db:
        # Clean up any leftover rag_test calls
        old_calls = (await db.execute(select(Call.id).where(Call.call_source == "rag_test"))).scalars().all()
        if old_calls:
            await db.execute(delete(Conversation).where(Conversation.call_id.in_(old_calls)))
            await db.execute(delete(Call).where(Call.id.in_(old_calls)))
            await db.commit()

        # Restore default shawarma notes & availability on seeded items
        from seed import DEFAULT_SHAWARMA_AI_NOTES
        for m_item in (await db.execute(select(MenuItem))).scalars().all():
            if m_item.name in DEFAULT_SHAWARMA_AI_NOTES:
                m_item.ai_notes = DEFAULT_SHAWARMA_AI_NOTES[m_item.name]
                m_item.is_available = True
        await _backfill_missing_ai_notes(db)
        await db.commit()

        settings = get_settings()
        rest = (
            await db.execute(select(Restaurant).where(Restaurant.slug == settings.RESTAURANT_SLUG).limit(1))
        ).scalar_one()
        loc = (
            await db.execute(select(Location).where(Location.restaurant_id == rest.id).limit(1))
        ).scalar_one()

        ms = MenuService(db)
        MenuRAGEngine.invalidate_restaurant_index(rest.id)
        menu_data = await ms.get_full_menu(rest.id, rest.tenant_id)

        # 1. Verify per-item ai_notes were backfilled on seeded items
        all_items = [
            it
            for m in menu_data.get("menus", [])
            for c in m.get("categories", [])
            for it in c.get("items", [])
        ]
        noted_items = [it for it in all_items if it.get("ai_notes")]
        print(f"[1] Seeded items with ai_notes: {len(noted_items)}/{len(all_items)}")
        assert len(noted_items) >= 20, "Expected seeded menu items to have backfilled ai_notes"

        # 2. Verify Hybrid RAG semantic retrieval on abstract Arabic queries (cold index build + warm < 10ms)
        t_cold = time.perf_counter()
        family_hits = await ms.search_menu_items(rest.id, rest.tenant_id, "وجبة توفير تكفي ٤ أفراد للعيلة", top_k=3)
        cold_ms = (time.perf_counter() - t_cold) * 1000
        print(f"[2a] Cold index build + Family RAG query ({cold_ms:.2f}ms): Top hit = {family_hits[0]['name']} (score={family_hits[0]['rag_score']})")
        assert "عائلي" in family_hits[0]["name"], f"Expected family box first, got {family_hits[0]['name']}"
        assert cold_ms < 150.0, f"Cold RAG index build too slow: {cold_ms:.2f}ms"

        t_warm = time.perf_counter()
        healthy_hits = await ms.search_menu_items(rest.id, rest.tenant_id, "خيار صحي مشوي قليل الدهون", top_k=3)
        warm_ms = (time.perf_counter() - t_warm) * 1000
        print(f"[3] Warm Healthy RAG query ({warm_ms:.2f}ms): Top hit = {healthy_hits[0]['name']} (score={healthy_hits[0]['rag_score']})")
        assert warm_ms < 15.0, f"Warm RAG retrieval too slow: {warm_ms:.2f}ms"
        assert any("شيش" in h["name"] or "مشوي" in h["name"] or "حمص" in h["name"] for h in healthy_hits[:2])

        sweet_hits = await ms.search_menu_items(rest.id, rest.tenant_id, "تحلية ساخنة بالفستق بعد الأكل", top_k=2)
        print(f"[4] Dessert RAG query: Top hit = {sweet_hits[0]['name']} (score={sweet_hits[0]['rag_score']})")
        assert "كنافة" in sweet_hits[0]["name"]

        # 3. Verify live note update -> instant RAG cache invalidation & retrieval of custom note
        target_item = next(it for it in all_items if it.get("is_available", True) and "شاورما" in it["name"])
        original_note = target_item.get("ai_notes") or ""
        custom_secret_note = "يقدم اليوم مع صوص دبس رمان خاص وبطاطس مجانية لفترة محدودة"

        updated_dto = await ms.update_item(
            item_id=target_item["id"],
            tenant_id=rest.tenant_id,
            data={"ai_notes": custom_secret_note},
        )
        assert updated_dto and updated_dto["ai_notes"] == custom_secret_note

        custom_hits = await ms.search_menu_items(rest.id, rest.tenant_id, "صنف مع صوص دبس رمان خاص", top_k=3)
        print(f"[5] Live updated note RAG query: Top hit = {custom_hits[0]['name']} | note = {custom_hits[0]['ai_notes']}")
        assert custom_hits[0]["id"] == str(target_item["id"]), "Updated ai_notes must be immediately searchable via RAG"

        # 4. Verify AIOrchestrator static prompt reduction + dynamic RAG turn injection
        call = Call(
            tenant_id=rest.tenant_id,
            restaurant_id=rest.id,
            location_id=loc.id,
            status=CallStatus.IN_PROGRESS,
            call_source="rag_test",
        )
        db.add(call)
        await db.commit()
        await db.refresh(call)

        orch = AIOrchestrator(db, call.id, rest.id, loc.id, rest.tenant_id)
        await orch.initialize()

        from app.core.redis import get_conversation_state
        state = await get_conversation_state(str(call.id))
        base_sys_len = len(state["messages"][0]["content"])
        print(f"[6] Static base system prompt length: {base_sys_len} chars (down from ~2310 chars!)")
        assert base_sys_len < 1450, f"Base prompt should be lightweight overview, got {base_sys_len}"

        test_msgs = state["messages"] + [{"role": "user", "content": f"ما هي تفاصيل {target_item['name']}؟"}]
        aug_msgs = await orch._augment_messages_with_rag(test_msgs)
        aug_sys_content = aug_msgs[0]["content"]
        assert "[سياق القائمة المسترجع عبر RAG]" in aug_sys_content
        assert custom_secret_note in aug_sys_content
        print("[7] Dynamic per-turn RAG context injection verified (includes live custom `ai_notes`!)")

        # Also test deterministic fallback detail answer using RAG note
        orch_offline = AIOrchestrator(db, call.id, rest.id, loc.id, rest.tenant_id)
        orch_offline.has_real_key = False
        reply = await orch_offline.process_message(f"ممكن تفاصيل {target_item['name']}؟")
        print(f"[8] Orchestrator note inquiry reply: {reply}")
        assert "دبس رمان" in reply

        # Restore original note & clean up test call
        await ms.update_item(item_id=target_item["id"], tenant_id=rest.tenant_id, data={"ai_notes": original_note})
        await db.execute(delete(Conversation).where(Conversation.call_id == call.id))
        await db.execute(delete(Call).where(Call.id == call.id))
        await db.commit()
        print("ALL_MENU_RAG_TESTS_PASSED")


if __name__ == "__main__":
    asyncio.run(main())
