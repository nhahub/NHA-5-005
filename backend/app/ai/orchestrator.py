"""AI Call Orchestrator: Manages the conversation flow, tool execution,
and confidence-based decision making for each active call."""
import json
import os
import re
import time
import random
import logging
from uuid import UUID, uuid4
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

# pyrefly: ignore [missing-import]
import httpx
from openai import AsyncOpenAI

from app.core.config import get_settings
from app.core.redis import get_conversation_state, set_conversation_state
from app.models.restaurant import Restaurant, Location, AIConfig
from app.models.call import Call, Conversation
from app.models.order import Order, OrderItem, OrderStatus
from app.services.menu_service import MenuService
from app.services.order_engine import OrderEngine
from app.services.cancellation_engine import CancellationEngine
from app.services.escalation_service import EscalationService
from app.services import arabic_speech_normalizer
from app.services.arabic_speech_normalizer import (
    normalize_arabic_text,
    number_to_egyptian_words,
    sanitize_spoken_text,
)
from app.ai.tools import ACTIVE_VOICE_TOOLS, RESTAURANT_TOOLS
from app.ai.menu_rag import MenuRAGEngine
from app.ai.prompt_builder import (
    build_system_prompt,
    build_menu_overview,
    build_menu_summary,
    sanitize_voice_greeting,
)
from app.integrations.factory import create_pos_connector
from app.integrations.base import CanonicalOrder, CanonicalOrderItem

logger = logging.getLogger(__name__)
settings = get_settings()

_ARABIC_DIGITS_MAP = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
_QTY_PHRASES = (
    ("نص دسته", 6),
    ("نصف دسته", 6),
    ("دسته", 12),
    ("درزن", 12),
    ("double order", 2),
)
_QTY_WORDS = {
    "اتنين": 2, "اثنين": 2, "اتنان": 2, "تنين": 2, "جوز": 2, "two": 2,
    "تلاته": 3, "ثلاثه": 3, "تلات": 3, "ثلاث": 3, "تلت": 3, "three": 3,
    "اربعه": 4, "اربع": 4, "four": 4,
    "خمسه": 5, "خمس": 5, "five": 5,
    "سته": 6, "ست": 6, "six": 6,
    "سبعه": 7, "سبع": 7, "seven": 7,
    "تمانيه": 8, "ثمانيه": 8, "تمن": 8, "ثمان": 8, "eight": 8,
    "تسعه": 9, "تسع": 9, "nine": 9,
    "عشره": 10, "عشر": 10, "ten": 10,
    "حداشر": 11, "احداشر": 11,
    "اتناشر": 12,
    "تلاتاشر": 13,
    "اربعتاشر": 14,
    "خمستاشر": 15,
    "عشرين": 20,
}
_UNIT_NUMBER_RE = re.compile(r"(?<!\d)(\d{1,2})(?!\d)(?!\s*(?:جم|جرام|جنيه|مل|لتر|egp|g|ml)\b)", re.IGNORECASE)
_FALLBACK_COMMON_ITEMS = (
    (("burger", "cheese", "برجر"), "برجر كلاسيك"),
    (("chicken", "دجاج", "فراخ"), "برجر فراخ كريسبي"),
    (("special", "سبيشال"), "سبيشال"),
    (("fries", "بطاطس", "فرايز"), "بطاطس محمرة"),
    (("coke", "soda", "drink", "بيبسي", "كولا", "مشروب", "عصير"), "بيبسي"),
)


def _extract_quantity_from_text(text: str) -> int:
    """Extract an integer item quantity (1..50) from Arabic/English digits or colloquial number words."""
    if not text:
        return 1
    ascii_text = text.translate(_ARABIC_DIGITS_MAP)
    for match in _UNIT_NUMBER_RE.finditer(ascii_text):
        val = int(match.group(1))
        if 1 <= val <= 50:
            return val
    norm = normalize_arabic_text(ascii_text)
    for phrase, qty in _QTY_PHRASES:
        if phrase in norm:
            return qty
    for token in norm.split():
        if token in _QTY_WORDS:
            return _QTY_WORDS[token]
    return 1


def _coerce_positive_qty(raw_qty) -> int:
    """Safely coerce tool quantity arguments (int, float, digit str, or Arabic word) to >= 1."""
    if raw_qty is None or isinstance(raw_qty, bool):
        return 1
    if isinstance(raw_qty, (int, float)):
        return max(1, min(50, int(raw_qty)))
    text = str(raw_qty).strip().translate(_ARABIC_DIGITS_MAP)
    try:
        return max(1, min(50, int(float(text))))
    except (ValueError, TypeError):
        return _extract_quantity_from_text(text)


CALLER_CRM_CACHE = {
    "+201012345678": {
        "name": "سارة محمود",
        "phone": "+201012345678",
        "order_count": 8,
        "favorite_item": "شاورما عربي",
        "allergens": ["peanut"],
        "allergy": "حساسية شديدة من الفول السوداني",
        "last_address": "شارع الجمهورية، المنصورة",
    },
    "+201098765432": {
        "name": "أحمد حسن",
        "phone": "+201098765432",
        "order_count": 14,
        "favorite_item": "فتة شاورما فراخ",
        "allergens": ["gluten"],
        "allergy": "يفضل أكل خالي من الجلوتين",
        "last_address": "شارع المشاية السفلية، المنصورة",
    },
    "+201088299011": {
        "name": "كريم طارق",
        "phone": "+201088299011",
        "order_count": 5,
        "favorite_item": "وجبة شاورما ميكس",
        "allergens": [],
        "allergy": "None",
        "last_address": "حي الجامعة، المنصورة",
    },
}


ARABIC_MENU_TRANSLATIONS = {
    "مارغريتا": "margherita",
    "مارجريتا": "margherita",
    "ديافولا": "diavola",
    "بيبيروني": "diavola",
    "تيراميسو": "tiramisu",
    "كلاسيك برجر": "classic burger",
    "برجر كلاسيك": "classic burger",
    "تشيز برجر": "cheeseburger",
    "شيزبرجر": "cheeseburger",
    "برجر دجاج": "chicken burger",
    "تشيكن برجر": "chicken burger",
    "برجر نباتي": "veggie burger",
    "فيجي برجر": "veggie burger",
    "برجر": "burger",
    "بطاطس": "french fries",
    "بطاطا": "french fries",
    "فرايز": "french fries",
    "حلقات بصل": "onion rings",
    "اصابع موزاريلا": "mozzarella sticks",
    "كولا": "coca-cola",
    "كوكاكولا": "coca-cola",
    "بيبسي": "coca-cola",
    "دايت كولا": "diet coke",
    "سبرايت": "sprite",
    "شاي مثلج": "iced tea",
    "ليموناضة": "lemonade",
    "ليمون": "lemonade",
    "شيك": "milkshake",
    "ميلك شيك": "milkshake",
    "فطيرة تفاح": "apple pie",
    "شاورما": "shawarma",
    "رامن": "ramen",
    "سوشي": "roll",
    "ادامامي": "edamame",
    "شوربة ميسو": "miso soup",
    "ميسو": "miso soup",
    "شاي اخضر": "green tea",
}


class AIOrchestrator:
    """Orchestrates conversations, tool calling, and order state."""

    def __init__(
        self,
        db: AsyncSession,
        call_id: UUID,
        restaurant_id: UUID,
        location_id: UUID,
        tenant_id: UUID,
        api_key: Optional[str] = None,
        caller_phone: Optional[str] = None,
    ):
        self.db = db
        self.call_id = call_id
        self.restaurant_id = restaurant_id
        self.location_id = location_id
        self.tenant_id = tenant_id
        self.caller_phone = caller_phone
        self.caller_context: Optional[dict] = None
        self.menu_service = MenuService(db)
        self.order_engine = OrderEngine(db)
        self.cancellation_engine = CancellationEngine(db)
        self.escalation_service = EscalationService(db)
        self.current_order_id: Optional[UUID] = None
        self.turn_index = 0
        self.last_tool_calls: list = []
        self.last_latency_ms: int = 0
        self._last_rag_ms: float = 0.0
        self._active_user_utterance: str = ""
        self._cached_menu_data: Optional[dict] = None
        self._cached_menu_items: Optional[list[dict]] = None

        # Initialize OpenAI / Groq client with active or provided key
        resolved_key = api_key or settings.active_api_key()
        self.api_key = resolved_key
        self.has_real_key = bool(resolved_key and not resolved_key.startswith("change") and not resolved_key.startswith("not-needed"))

        self.client = AsyncOpenAI(
            api_key=resolved_key or "not-needed",
            base_url=settings.active_base_url(),
            timeout=httpx.Timeout(6.5, connect=3.0),
            max_retries=0,
        )

    async def _lookup_caller_crm(self, phone: Optional[str]) -> Optional[dict]:
        """Lookup caller history from DB (scoped to tenant & restaurant) or fallback CRM cache."""
        if not phone:
            return None

        # 1. Check past orders in DB first (strictly scoped to active tenant and restaurant)
        try:
            res = await self.db.execute(
                select(Order)
                .where(
                    Order.tenant_id == self.tenant_id,
                    Order.restaurant_id == self.restaurant_id,
                    Order.customer_phone == phone,
                )
                .options(selectinload(Order.items))
                .order_by(Order.created_at.desc())
                .limit(5)
            )
            orders = res.scalars().all()
            if isinstance(orders, (list, tuple)) and len(orders) > 0:
                cust_name = orders[0].customer_name or "Valued Caller"
                fav_name = "your usual order"
                if orders[0].items:
                    fav_name = orders[0].items[0].name
                return {
                    "name": cust_name,
                    "phone": phone,
                    "order_count": len(orders),
                    "favorite_item": fav_name,
                    "allergens": [],
                    "allergy": "None recorded",
                    "last_address": getattr(orders[0], "delivery_address", None) or "On file",
                }
        except Exception as e:
            logger.debug(f"CRM DB lookup exception: {e}")

        # 2. Fallback to static demo CRM cache (disabled in production)
        app_env = str(
            getattr(settings, "APP_ENV", None)
            or os.environ.get("APP_ENV")
            or getattr(settings, "ENVIRONMENT", "development")
            or ""
        ).strip().lower()
        if app_env in ("production", "prod") or bool(getattr(settings, "is_production", False)):
            return None

        if phone in CALLER_CRM_CACHE:
            return CALLER_CRM_CACHE[phone]

        clean_phone = "".join(c for c in phone if c.isdigit() or c == "+")
        for k, v in CALLER_CRM_CACHE.items():
            k_clean = "".join(c for c in k if c.isdigit() or c == "+")
            if k_clean == clean_phone or (len(k_clean) >= 10 and clean_phone.endswith(k_clean[-10:])):
                return v

        return None

    async def initialize(self, caller_phone: Optional[str] = None) -> str:
        """Initialize the conversation and return the personalized greeting."""
        phone = caller_phone or self.caller_phone
        self.caller_context = await self._lookup_caller_crm(phone)

        # Load restaurant context & build Menu RAG index for this venue
        restaurant_data = await self._get_restaurant_data()
        ai_config = await self._get_ai_config()
        menu_data = await self.menu_service.get_full_menu(self.restaurant_id, self.tenant_id)
        self._cached_menu_data = menu_data
        self._cached_menu_items = [
            {**it, "_category_name": c.get("name", "")}
            for m in menu_data.get("menus", [])
            for c in m.get("categories", [])
            for it in c.get("items", [])
        ]
        MenuRAGEngine.get_or_build_index(self.restaurant_id, self.tenant_id, menu_data)
        menu_overview = build_menu_overview(menu_data)

        # Build lightweight system prompt (menu items + ai_notes are retrieved per turn via Menu RAG)
        system_prompt = build_system_prompt(
            restaurant_data, ai_config, menu_overview, caller_context=self.caller_context
        )

        # Build personalized greeting (Modern Standard Arabic exclusively)
        r_name = restaurant_data.get("name", "مطعمنا")
        if self.caller_context and self.caller_context.get("name"):
            c_name = self.caller_context.get("name")
            fav = self.caller_context.get("favorite_item", "")
            if fav and fav not in ("Not specified", "your usual order"):
                greeting = f"أهلاً بكم يا {c_name} مجدداً في {r_name}! هل تودون طلب وجبتكم المعتادة {fav} أم صنفاً آخر؟"
            else:
                greeting = f"أهلاً بكم يا {c_name} مجدداً في {r_name}! معكم المساعد الصوتي الذكي من فويس داين، تفضلوا بطلبكم."
        else:
            greeting = sanitize_voice_greeting(ai_config.get("greeting"), restaurant_name=r_name)

        # Store initial conversation state in Redis (including the spoken greeting)
        state = {
            "call_id": str(self.call_id),
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "assistant", "content": greeting},
            ],
            "current_order_id": None,
            "turn_index": 0,
            "clarification_count": 0,
            "order_type": "pickup",
            "delivery_address": None,
            "fulfillment_confirmed": False,
            "awaiting_fulfillment_for_confirm": False,
            "awaiting_delivery_address": False,
            "address_confirmed_by_user": False,
            "awaiting_address_verification": False,
            "pending_partial_address": None,
            "upselling_enabled": ai_config.get("upselling_enabled", True),
            "upsell_count": 0,
            "upsell_categories_offered": [],
            "awaiting_upsell_response": False,
            "declined_upsell": False,
            "restaurant_id": str(self.restaurant_id),
            "location_id": str(self.location_id),
            "tenant_id": str(self.tenant_id),
            "caller_phone": phone,
            "caller_context": self.caller_context,
        }
        await set_conversation_state(str(self.call_id), state, ttl=3600)

        return greeting

    async def _ensure_menu_cache(self) -> list[dict]:
        """Ensure active restaurant menu tree, flat items, and RAG index are cached in memory."""
        if self._cached_menu_items is None or self._cached_menu_data is None:
            menu_tree = await self.menu_service.get_full_menu(self.restaurant_id, self.tenant_id)
            self._cached_menu_data = menu_tree
            all_items = []
            for m in menu_tree.get("menus", []):
                for c in m.get("categories", []):
                    cat_name = c.get("name", "")
                    for it in c.get("items", []):
                        item_copy = dict(it)
                        item_copy["_category_name"] = cat_name
                        all_items.append(item_copy)
            self._cached_menu_items = all_items
            MenuRAGEngine.get_or_build_index(self.restaurant_id, self.tenant_id, menu_tree)
        return self._cached_menu_items

    async def _refresh_order_in_session(self, order_id: Optional[UUID] = None):
        """Load Order with populate_existing=True so Order.items/modifiers stay fresh when expire_on_commit=False."""
        oid = order_id or self.current_order_id
        if not oid:
            return None
        try:
            res = await self.db.execute(
                select(Order)
                .where(Order.id == oid, Order.tenant_id == self.tenant_id)
                .options(selectinload(Order.items).selectinload(OrderItem.modifiers))
                .execution_options(populate_existing=True)
            )
            if hasattr(res, "scalar_one_or_none"):
                cand = res.scalar_one_or_none()
                if isinstance(cand, Order):
                    return cand
        except Exception:
            pass
        return await self.order_engine.get_order(oid, self.tenant_id)

    async def _augment_messages_with_rag(self, messages: list, max_recent: int = 6) -> list:
        """Retrieve relevant menu items + `ai_notes` via Hybrid RAG for the latest caller utterance."""
        rag_t0 = time.perf_counter()
        trimmed = self._trimmed_messages(messages, max_recent=max_recent)
        if not trimmed:
            return trimmed

        latest_user_query = ""
        for msg in reversed(trimmed):
            if msg.get("role") == "user" and msg.get("content"):
                latest_user_query = str(msg["content"])
                break

        await self._ensure_menu_cache()

        cart_names: list[str] = []
        cart_summary_line = ""
        deliv_fee = 0.0
        if self.current_order_id:
            try:
                cur_ord = await self._refresh_order_in_session(self.current_order_id)
                if cur_ord:
                    deliv_fee = float(getattr(cur_ord, "delivery_fee", 0.0) or 0.0)
                if cur_ord and getattr(cur_ord, "items", None):
                    ordered_items = sorted(
                        list(cur_ord.items),
                        key=lambda x: (getattr(x, "created_at", None) is None, getattr(x, "created_at", None)),
                    )
                    cart_names = [it.name for it in ordered_items if getattr(it, "name", None)]
                    cart_parts = []
                    for idx_1, it in enumerate(ordered_items, start=1):
                        sz = f" ({it.size})" if getattr(it, "size", None) else ""
                        mods = self._merge_display_modifiers(
                            [getattr(m, "name", str(m)) for m in (getattr(it, "modifiers", None) or [])],
                            getattr(it, "special_instructions", None),
                        )
                        mod_s = f" [{', '.join(mods)}]" if mods else ""
                        cart_parts.append(f"#{idx_1} {it.name} x{it.quantity}{sz}{mod_s}")
                    if deliv_fee <= 0:
                        rest_d = await self._get_restaurant_data()
                        deliv_fee = float(rest_d.get("delivery_fee", 25.0) or 25.0)
                    cart_summary_line = f"[السلة الحالية: {'، '.join(cart_parts)} | التوصيل: {deliv_fee:g}ج]"
            except Exception:
                pass

        if not cart_summary_line:
            if deliv_fee <= 0:
                try:
                    rest_d = await self._get_restaurant_data()
                    deliv_fee = float(rest_d.get("delivery_fee", 25.0) or 25.0)
                except Exception:
                    deliv_fee = 25.0
            cart_summary_line = (
                f"[السلة الحالية في الفاتورة: فارغة (0 أصناف مسجلة) — تنبيه: لم يُسجل أي صنف فعلياً بعد! "
                f"استدعِ add_order_item لكل صنف طلبه العميل ولا تقل سجلت/أضفت بدون الأداة | التوصيل: {deliv_fee:g}ج]"
            )

        rag_block = ""
        if self._cached_menu_data:
            retrieved = MenuRAGEngine.retrieve_from_menu_data(
                restaurant_id=self.restaurant_id,
                tenant_id=self.tenant_id,
                menu_data=self._cached_menu_data,
                query=latest_user_query,
                top_k=8,
                include_unavailable=False,
                extra_item_names=cart_names,
            )
            rag_block = MenuRAGEngine.format_retrieved_context(retrieved)
        rag_block = f"{rag_block}\n{cart_summary_line}" if rag_block else cart_summary_line
        self._last_rag_ms = round((time.perf_counter() - rag_t0) * 1000, 2)

        augmented = list(trimmed)
        if augmented[0].get("role") == "system":
            augmented[0] = {
                "role": "system",
                "content": f"{augmented[0]['content']}\n\n{rag_block}",
            }
        else:
            augmented.insert(0, {"role": "system", "content": rag_block})
        return augmented

    def _trimmed_messages(self, messages: list, max_recent: int = 6) -> list:
        """Keep system message + most recent non-orphaned conversation turns to stay well below TPM limits."""
        if not messages or len(messages) <= max_recent + 1:
            return messages
        head = [messages[0]] if messages[0].get("role") == "system" else []
        tail = messages[len(messages) - max_recent:]
        # Never start tail with an orphaned 'tool' response
        while tail and tail[0].get("role") == "tool":
            tail = tail[1:]
        return head + tail

    @staticmethod
    def _compact_tool_result_for_llm(tool_result: dict) -> str:
        """Keep tool history payloads compact so subsequent turns don't bloat prompt tokens."""
        if not isinstance(tool_result, dict):
            return json.dumps(tool_result, ensure_ascii=False)
        if "results" in tool_result and isinstance(tool_result["results"], list):
            slim_hits = [
                {
                    "name": r.get("name"),
                    "category": r.get("category") or r.get("_category_name"),
                    "price": r.get("base_price"),
                    "sizes": r.get("size_variants") or [],
                    "ai_notes": r.get("ai_notes") or "",
                    "description": r.get("description") or "",
                    "allergens": r.get("allergens") or [],
                    "rag_score": r.get("rag_score"),
                }
                for r in tool_result["results"][:6]
                if isinstance(r, dict)
            ]
            return json.dumps({"results": slim_hits, "count": len(slim_hits)}, ensure_ascii=False)
        keep_keys = (
            "success", "error", "item_added", "item_name", "item_number", "quantity", "size", "modifiers",
            "special_instructions", "ai_notes", "order_subtotal", "order_tax", "order_delivery_fee", "order_total",
            "subtotal", "tax", "tax_amount", "delivery_fee", "discount_amount", "total",
            "order_number", "order_type", "delivery_address", "status",
            "needs_delivery_address", "needs_fulfillment_info", "needs_address_confirmation", "already_confirmed",
        )
        compact = {k: tool_result[k] for k in keep_keys if k in tool_result and tool_result[k] not in (None, [], "")}
        if not compact:
            return json.dumps(tool_result, ensure_ascii=False)[:320]
        return json.dumps(compact, ensure_ascii=False)

    @staticmethod
    def _dedup_spoken_sentences(text: str) -> str:
        """Remove consecutive or exact duplicate spoken sentences inside a single reply."""
        if not text:
            return text
        parts = re.split(r"(?<=[.!?؟])\s+", text.strip())
        if len(parts) <= 1:
            return text.strip()
        seen: set[str] = set()
        kept: list[str] = []
        for p in parts:
            norm = normalize_arabic_text(p).strip()
            if not norm or norm in seen:
                continue
            seen.add(norm)
            kept.append(p.strip())
        return " ".join(kept)

    def _llm_kwargs(self, active_model: str, provider_name: str, prepared_messages: list, stream: bool = False) -> dict:
        """Build OpenAI/Groq chat.completions.create kwargs with RAG-augmented messages and compact tools."""
        capped_tokens = min(int(settings.LLM_MAX_TOKENS or 180), 180)
        kwargs = {
            "model": active_model,
            "messages": prepared_messages,
            "tools": ACTIVE_VOICE_TOOLS,
            "tool_choice": "auto",
            "temperature": settings.LLM_TEMPERATURE,
            "max_tokens": capped_tokens,
            "frequency_penalty": 0.35,
            "presence_penalty": 0.25,
        }
        if stream:
            kwargs["stream"] = True
        effort = (getattr(settings, "LLM_REASONING_EFFORT", "") or "").strip().lower()
        if provider_name == "groq" and "gpt-oss" in active_model.lower() and effort in ("low", "medium", "high"):
            kwargs["extra_body"] = {"reasoning_effort": effort}
        return kwargs

    async def _create_chat_completion(self, messages: list, stream: bool = False):
        """Augment turn with Hybrid Menu RAG context and invoke active LLM with instant failover."""
        active_model = settings.active_model()
        provider_name = settings.active_provider()
        rag_messages = await self._augment_messages_with_rag(messages)
        try:
            return await self.client.chat.completions.create(
                **self._llm_kwargs(active_model, provider_name, rag_messages, stream=stream)
            )
        except Exception as primary_err:
            fallback_model = "openai/gpt-oss-20b"
            if provider_name == "groq" and active_model != fallback_model:
                logger.warning(f"Primary model {active_model} failed ({primary_err}); failing over instantly to {fallback_model}")
                return await self.client.chat.completions.create(
                    **self._llm_kwargs(fallback_model, provider_name, rag_messages, stream=stream)
                )
            raise

    def _get_conversational_filler(self, tool_names: list[str]) -> Optional[str]:
        """Generate a brief, natural Modern Standard Arabic transition phrase while background tools run."""
        if not tool_names:
            return None

        if "confirm_and_submit_order" in tool_names:
            return "لحظة من فضلك، جاري تأكيد الطلب وإرساله إلى المطبخ."

        if "escalate_to_human" in tool_names:
            return "لحظة من فضلك، أحول طلبكم إلى مسؤول الصالة."

        if "request_order_cancellation" in tool_names:
            return "لحظة واحدة، أراجع حالة إلغاء الطلب."

        if "set_order_fulfillment" in tool_names:
            return "حاضر، جاري تسجيل بيانات الاستلام."

        if any(t in tool_names for t in ("add_order_item", "create_order_draft", "modify_order_item", "remove_order_item")):
            return "لحظة من فضلك، جاري تسجيل طلبكم."

        if "calculate_order_total" in tool_names:
            return "لحظة واحدة، أحسب لكم الإجمالي."

        if "get_order_status" in tool_names:
            return "لحظة واحدة، أتحقق من حالة الطلب."

        if any(t in tool_names for t in ("get_menu", "search_menu", "check_availability")):
            return "لحظة واحدة، أراجع القائمة."

        return "لحظة من فضلك."

    def _has_open_inquiry_or_food_intent(
        self,
        user_message: str,
        fulfillment_detected: bool,
        f_type: Optional[str],
        f_addr: Optional[str],
    ) -> bool:
        """Return True if the caller also asked a menu/price/policy question or requested food items."""
        text = (user_message or "").strip()
        if not text:
            return False
        if "?" in text or "؟" in text:
            return True
        norm = normalize_arabic_text(text.lower())
        inquiry_markers = (
            "ما هي", "ماذا", "عندكم", "لديكم", "مشروبات", "مقبلات", "حلويات",
            "كم السعر", "كم الحساب", "بكام", "السعر", "منيو", "قائمة", "قائمه",
            "ترشح", "تنصح", "مواعيد", "ساعات العمل", "عنوانكم", "موقعكم",
            "حساسيه", "حساسية", "موظف", "مدير", "الغاء", "الغي", "تعديل", "احذف", "شيل",
        )
        if any(m in norm for m in inquiry_markers):
            return True

        food_text = text
        if fulfillment_detected and f_addr:
            food_text = text.replace(f_addr, " ").strip()
        elif fulfillment_detected and f_type == "pickup":
            # Keep only words outside known pickup & confirm phrases
            food_text = re.sub(
                r"(?:استلام|استلم|أستلم|إستلم|هستلمه?|هاستلمه?|من المطعم|من الفرع|من الفرح|تيك اواي|واكد|أكد|اكد|تأكيد|الاوردر|الأوردر|الطلب|نعم|تمام|و)",
                " ",
                food_text,
                flags=re.IGNORECASE,
            ).strip()

        food_norm = normalize_arabic_text(food_text.lower())
        if any(
            v in food_norm
            for v in (
                "اريد", "أريد", "عايز", "عاوز", "اطلب", "أطلب", "هات", "ضيف", "أضف", "اضف",
                "زود", "يزود", "كتر", "اكسترا", "بدون", "من غير", "بلاش", "قلل", "خفف", "شربات",
            )
        ):
            # Pure delivery/address phrasing without food items is handled by fulfillment extractor/fast-path
            if fulfillment_detected or any(dw in food_norm for dw in ("توصيل", "دليفري", "ديليفري", "عنوان")):
                # Only treat as food intent if a concrete menu item matches outside fulfillment tokens
                pass
            else:
                return True
        if self._cached_menu_items and len(food_norm) >= 3:
            food_tokens = {w for w in food_norm.split() if len(w) >= 3}
            for it in self._cached_menu_items:
                it_norm = normalize_arabic_text(it.get("name", ""))
                if not it_norm:
                    continue
                if it_norm in food_norm:
                    return True
                it_tokens = {w for w in it_norm.split() if len(w) >= 4 and w not in ("سوري", "مشوي", "مشوية")}
                if food_tokens & it_tokens:
                    return True
        return False

    @staticmethod
    def _clean_upsell_display_name(raw_name: str) -> str:
        """Keep a natural Arabic spoken name by stripping English parentheticals and slash alternatives."""
        if not raw_name:
            return ""
        cleaned = re.sub(r"\s*\([^)]*[A-Za-z][^)]*\)", "", raw_name).strip()
        if "/" in cleaned:
            cleaned = cleaned.split("/", 1)[0].strip()
        return cleaned or raw_name.strip()

    @staticmethod
    def _classify_menu_bucket(cat_name: str, item_name: str) -> str:
        """Classify a menu item into mains, sides, drinks, or desserts (category-first, immune to sauce words in mains)."""
        cat_norm = normalize_arabic_text((cat_name or "").lower())
        item_norm = normalize_arabic_text((item_name or "").lower())
        combined = f"{cat_norm} {item_norm}".strip()

        if any(k in cat_norm for k in ("حلويات", "تحليه", "dessert")) or any(
            k in item_norm for k in ("كنافه", "بسبوسه", "تيراميسو", "بانا كوتا", "مولتن", "بقلاوه", "sundae", "apple pie")
        ):
            return "desserts"
        if any(k in cat_norm for k in ("مشروبات", "عصائر", "قهوه", "drink")) or any(
            k in item_norm for k in ("بيبسي", "كولا", "سفن", "ميرندا", "عصير", "ليموناضه", "مياه", "اسبريسو", "كابتشينو", "lemonade", "milkshake", "sprite", "coke", "iced tea")
        ):
            return "drinks"
        if any(k in cat_norm for k in ("مقبلات", "سلطات", "side", "starter")):
            return "sides"
        if any(k in combined for k in ("شاورما", "صاروخ", "ساندوتش", "وجبه", "فته", "بوكس", "برجر", "بيتزا", "باستا", "مشوي", "مشويه", "كفته", "فرخه", "زنجر", "شيش", "roll", "burger", "pizza")):
            return "mains"
        if any(k in item_norm for k in ("بطاطس", "علبه ثوميه", "ثوميه", "توميه", "حمص", "موتزاريلا", "خبز", "بروسكيتا", "سلطه", "حلقات بصل", "fries", "coleslaw")):
            return "sides"
        return "mains"

    async def _build_contextual_upsell_prompt(self, state: dict) -> Optional[str]:
        """Generate a concise, menu-grounded upsell question based on what is missing from the draft order."""
        if not state.get("upselling_enabled", True):
            return None
        if state.get("declined_upsell"):
            return None
        upsell_count = int(state.get("upsell_count", 0) or 0)
        if upsell_count >= 2 or not self.current_order_id:
            return None

        cur_ord = await self.order_engine.get_order(self.current_order_id, self.tenant_id)
        if not cur_ord or not getattr(cur_ord, "items", None):
            return None

        menu_items = await self._ensure_menu_cache()
        if not menu_items:
            return None

        synthetic_prefixes = ("adversarial ", "montecarlo ", "penny loss ", "empirical drift ", "complex fractional ")
        cat_by_name: dict[str, str] = {}
        buckets: dict[str, list[str]] = {"mains": [], "sides": [], "drinks": [], "desserts": []}
        seen_names: set[str] = set()

        for it in menu_items:
            if not it.get("is_available", True):
                continue
            raw_n = (it.get("name") or "").strip()
            if not raw_n or raw_n.lower().startswith(synthetic_prefixes):
                continue
            cat_n = it.get("_category_name", "")
            cat_by_name[normalize_arabic_text(raw_n.lower())] = cat_n
            bucket = self._classify_menu_bucket(cat_n, raw_n)
            disp = self._clean_upsell_display_name(raw_n)
            if disp and disp not in seen_names:
                seen_names.add(disp)
                buckets[bucket].append(disp)

        order_buckets: set[str] = set()
        order_item_norms: set[str] = set()
        for oit in cur_ord.items:
            oname = (getattr(oit, "name", "") or "").strip()
            onorm = normalize_arabic_text(oname.lower())
            order_item_norms.add(onorm)
            order_buckets.add(self._classify_menu_bucket(cat_by_name.get(onorm, ""), oname))

        def _pick(bucket_key: str, limit: int = 2) -> list[str]:
            picks = []
            for cand in buckets.get(bucket_key, []):
                cnorm = normalize_arabic_text(cand.lower())
                if any(cnorm in o or o in cnorm for o in order_item_norms):
                    continue
                picks.append(cand)
                if len(picks) >= limit:
                    break
            return picks

        offered_cats = list(state.get("upsell_categories_offered") or [])
        prompt_text: Optional[str] = None
        next_step = (
            "أم نؤكد الطلب؟"
            if state.get("fulfillment_confirmed") and (state.get("order_type") == "pickup" or state.get("address_confirmed_by_user"))
            else "أم ننتقل لتحديد الاستلام أو التوصيل؟"
        )

        if upsell_count == 0:
            if "mains" in order_buckets:
                sides_pick = _pick("sides", 1)
                drinks_pick = _pick("drinks", 2)
                if "sides" not in order_buckets and "drinks" not in order_buckets and sides_pick and drinks_pick:
                    prompt_text = f"هل ترغبون في إضافة مقبلات أو مشروب مع الطلب مثل {sides_pick[0]} أو {drinks_pick[0]}، أم تودون زيادة أي صنف آخر؟"
                    offered_cats.extend(["sides", "drinks"])
                elif "drinks" not in order_buckets and drinks_pick:
                    pair = " أو ".join(drinks_pick[:2])
                    prompt_text = f"هل ترغبون في إضافة مشروب بارد مع الطلب مثل {pair}، أم تودون زيادة أي صنف آخر؟"
                    offered_cats.append("drinks")
                elif "sides" not in order_buckets and sides_pick:
                    prompt_text = f"هل ترغبون في إضافة مقبلات مع الطلب مثل {sides_pick[0]}، أم تودون زيادة أي صنف آخر؟"
                    offered_cats.append("sides")
            elif "mains" not in order_buckets:
                mains_pick = _pick("mains", 2)
                if mains_pick:
                    pair = " أو ".join(mains_pick[:2])
                    prompt_text = f"هل ترغبون في إضافة طبق رئيسي مثل {pair} مع الطلب، أم تودون زيادة شيء آخر؟"
                    offered_cats.append("mains")
        elif upsell_count == 1:
            if "drinks" not in order_buckets and "drinks" not in offered_cats:
                drinks_pick = _pick("drinks", 1)
                if drinks_pick:
                    prompt_text = f"هل تحبون إضافة مشروب مع الطلب مثل {drinks_pick[0]}، {next_step}"
                    offered_cats.append("drinks")
            if not prompt_text and "desserts" not in order_buckets and "desserts" not in offered_cats:
                desserts_pick = _pick("desserts", 1)
                if desserts_pick:
                    prompt_text = f"هل ترغبون في تحلية مع الطلب مثل {desserts_pick[0]}، {next_step}"
                    offered_cats.append("desserts")

        if prompt_text:
            state["upsell_count"] = upsell_count + 1
            state["upsell_categories_offered"] = offered_cats
            state["awaiting_upsell_response"] = True
            return prompt_text

        return None

    def _format_added_item_msa(self, res: dict) -> str:
        """Format an added order item in crisp MSA including quantity, size, and modifiers."""
        q = int(res.get("quantity", 1) or 1)
        item_label = res.get("item_added", "الصنف")
        size_label = f" حجم {res['size']}" if res.get("size") else ""
        base = f"{number_to_egyptian_words(q)} {item_label}{size_label}" if q > 1 else f"{item_label}{size_label}"
        details: list[str] = []
        merged_labels = self._merge_display_modifiers(
            res.get("modifiers") or [],
            res.get("special_instructions"),
        )
        for m in merged_labels:
            norm_m = normalize_arabic_text(m)
            if norm_m.startswith(("بدون ", "من غير ", "بلا ", "no ", "without ")):
                details.append(m)
            else:
                details.append(f"مع {m}")
        if details:
            return f"{base} {' و'.join(details)}"
        return base

    def _is_addon_decline_message(self, user_message: str, state: dict) -> bool:
        """Return True when the caller declines an upsell / extra item prompt."""
        lower = (user_message or "").strip().lower()
        if not lower:
            return False
        norm = normalize_arabic_text(lower)
        clean = re.sub(r"[^\w\s\u0600-\u06FF]", " ", norm).strip()
        decline_phrases = (
            "لا شكرا", "لا تسلم", "تسلم شكرا", "لا خلاص", "خلاص شكرا",
            "لا كفايه", "كفايه كده", "بس كده", "لا مش عاوز", "لا مش عايز",
            "مش عاوز حاجه", "مش عايز حاجه", "مش عاوز اضافات", "لا اريد اضافات",
            "لا ارغب", "لا اود", "اكتفي بهذا", "يكفي هذا", "لا احتاج",
            "مفيش حاجه تاني", "لا مش محتاج", "no thanks", "no thank you",
            "nothing else", "that is all", "that's all",
        )
        if any(p in norm for p in decline_phrases):
            return True
        if clean in ("لا", "كفايه") and state.get("awaiting_upsell_response") and not state.get("awaiting_address_verification") and not state.get("awaiting_delivery_address"):
            return True
        return False

    @staticmethod
    def _is_address_affirmative(user_message: str) -> bool:
        """Return True if the caller affirms a read-back delivery address."""
        lower = (user_message or "").strip().lower()
        norm = normalize_arabic_text(lower)
        clean_words = set(re.sub(r"[^\w\s\u0600-\u06FF]", " ", norm).split())
        affirm_words = {"نعم", "ايوه", "اه", "أه", "صحيح", "صح", "مظبوط", "مضبوط", "تمام", "اوكي", "ok", "yes", "correct"}
        reject_words = {"لا", "غلط", "خطا", "مش"}
        if clean_words & {"غلط", "خطا"}:
            return False
        if "مش صح" in norm or "مش صحيح" in norm or "مش مظبوط" in norm:
            return False
        if bool(clean_words & reject_words) and not (clean_words & {"صحيح", "صح", "مظبوط", "مضبوط", "نعم", "ايوه"}):
            return False
        return bool(clean_words & affirm_words) or any(
            p in norm for p in ("العنوان صحيح", "هو ده العنوان", "هذا هو العنوان", "نفسه")
        )

    @staticmethod
    def _is_address_rejection(user_message: str) -> bool:
        """Return True if the caller rejects the read-back delivery address without giving a replacement."""
        lower = (user_message or "").strip().lower()
        norm = normalize_arabic_text(lower)
        clean = re.sub(r"[^\w\s\u0600-\u06FF]", " ", norm).strip()
        reject_phrases = (
            "غلط", "خطا", "مش صح", "مش صحيح", "مش مظبوط", "مش ده",
            "مش عنواني", "عنوان غلط", "عدل العنوان", "غير العنوان",
        )
        if any(p in norm for p in reject_phrases):
            return True
        if clean in ("لا", "لا مش صح", "لا غلط"):
            return True
        return False

    async def _try_fast_fulfillment_or_confirm(
        self,
        user_message: str,
        fulfillment_detected: bool,
        f_type: Optional[str],
        f_addr: Optional[str],
        state: dict,
    ) -> Optional[str]:
        """Execute pure fulfillment, address verification, upsell decline, or confirmation on server (< 60ms)."""
        if not self.current_order_id:
            return None

        norm_msg = normalize_arabic_text((user_message or "").lower())
        has_open_or_food = self._has_open_inquiry_or_food_intent(
            user_message, fulfillment_detected, f_type, f_addr
        )

        # 1. If caller confirms address AND also asks to add food/inquire in the same breath, mark verified and pass to LLM
        if state.get("awaiting_address_verification") and has_open_or_food:
            if self._is_address_affirmative(user_message) and not self._is_address_rejection(user_message):
                state["address_confirmed_by_user"] = True
                state["awaiting_address_verification"] = False
            return None

        # 2. Let LLM handle food additions or open menu/price/policy questions
        if has_open_or_food:
            return None

        # 3. Handle explicit rejection of a read-back address (when no replacement address was just captured)
        if state.get("awaiting_address_verification") and not fulfillment_detected and self._is_address_rejection(user_message):
            state["delivery_address"] = None
            state["fulfillment_confirmed"] = False
            state["awaiting_delivery_address"] = True
            state["awaiting_address_verification"] = False
            state["address_confirmed_by_user"] = False
            state["pending_partial_address"] = None
            await self.order_engine.update_fulfillment(
                self.current_order_id,
                self.tenant_id,
                order_type="delivery",
                delivery_address="",
            )
            return "عفواً، تم إلغاء العنوان المسجل. ما هو عنوان التوصيل الصحيح بالتفصيل، شاملاً المنطقة واسم الشارع وأقرب علامة مميزة؟"

        # 4. Partial / ambiguous location clarification
        if state.pop("just_captured_partial", False) and state.get("pending_partial_address"):
            partial = state["pending_partial_address"]
            return (
                f"هل تقصدون أن عنوان التوصيل في {partial}؟ "
                "يرجى تزويدي باسم الشارع ورقم العقار أو أقرب علامة مميزة لتأكيد العنوان بدقة."
            )

        # 5. Complete delivery address just captured -> read it back explicitly for confirmation
        if state.pop("just_captured_address", False) and state.get("awaiting_address_verification") and state.get("delivery_address"):
            saved_addr = state["delivery_address"]
            self.last_tool_calls.append({
                "name": "set_order_fulfillment",
                "args": {"order_type": "delivery", "delivery_address": saved_addr},
                "result": {"success": True, "order_type": "delivery", "delivery_address": saved_addr},
            })
            return (
                f"للتأكيد، سجلت عنوان التوصيل: {saved_addr}. "
                "هل هذا العنوان صحيح، وهل ترغبون في إضافة أي صنف آخر أم نؤكد الطلب؟"
            )

        if fulfillment_detected:
            self.last_tool_calls.append({
                "name": "set_order_fulfillment",
                "args": {"order_type": f_type, "delivery_address": f_addr},
                "result": {"success": True, "order_type": f_type, "delivery_address": f_addr or ""},
            })

        # 6. Caller confirms a read-back delivery address -> verify and submit immediately if confirmed/ready
        if state.get("awaiting_address_verification") and state.get("delivery_address") and self._is_address_affirmative(user_message):
            state["address_confirmed_by_user"] = True
            state["awaiting_address_verification"] = False
            state["awaiting_upsell_response"] = False
            cur_ord = await self.order_engine.get_order(self.current_order_id, self.tenant_id)
            if not cur_ord or not getattr(cur_ord, "items", None):
                if self._conversation_has_customer_food_items(state.get("messages", [])):
                    return None
                return f"تم تأكيد عنوان التوصيل في {state['delivery_address']}. ماذا تودون طلبه من القائمة؟"
            args = {
                "payment_method": "PAY_AT_PICKUP",
                "order_type": state.get("order_type"),
                "delivery_address": state.get("delivery_address"),
            }
            res = await self._tool_confirm_and_submit(
                "PAY_AT_PICKUP",
                order_type=args["order_type"],
                delivery_address=args["delivery_address"],
                state=state,
            )
            self.last_tool_calls.append({"name": "confirm_and_submit_order", "args": args, "result": res})
            await self._log_turn("tool", str(res), tool_name="confirm_and_submit_order", tool_args=args, tool_result=res, state=state)
            if res.get("success"):
                state["awaiting_fulfillment_for_confirm"] = False
                state["awaiting_delivery_address"] = False
                order_num = res.get("order_number", "")
                total = float(res.get("total", 0.0) or 0.0)
                deliv_fee = float(res.get("delivery_fee", 0.0) or 0.0)
                deliv_note = f" شاملة رسوم التوصيل {deliv_fee:g} جنيه" if deliv_fee > 0 else ""
                return (
                    f"تم تأكيد عنوان التوصيل في {state['delivery_address']}، وتأكيد طلبكم رقم #{order_num} وإرساله إلى المطبخ. "
                    f"الإجمالي {total:g} جنيه{deliv_note} والدفع عند الاستلام. بالعافية والهناء!"
                )
            return None

        # 7. Handle add-on / upsell decline gracefully
        is_decline = self._is_addon_decline_message(user_message, state)
        if is_decline and not fulfillment_detected:
            state["declined_upsell"] = True
            state["awaiting_upsell_response"] = False
            if state.get("order_type") == "delivery" and state.get("awaiting_delivery_address"):
                return "حسناً، بكل سرور. ما هو عنوان التوصيل بالتفصيل، شاملاً المنطقة واسم الشارع وأقرب علامة مميزة؟"
            if not state.get("fulfillment_confirmed"):
                return "حسناً، بكل سرور. هل تفضلون استلام الطلب من المطعم أم خدمة التوصيل؟"
            # If fulfillment is already confirmed & caller explicitly closed out ("بس كده"/"كفاية كده"), submit below
            if not any(k in norm_msg for k in ("كفايه كده", "بس كده", "اكد", "تأكيد", "تاكيد", "خلاص")):
                return "حسناً، هل نؤكد الطلب ونرسله إلى المطبخ الآن؟"

        explicit_confirm = self._is_explicit_confirm_message(user_message, fulfillment_detected)
        if not fulfillment_detected and not explicit_confirm:
            return None

        wants_confirm = explicit_confirm or (
            fulfillment_detected and bool(state.get("awaiting_fulfillment_for_confirm"))
        )
        if wants_confirm:
            cur_ord = await self.order_engine.get_order(self.current_order_id, self.tenant_id)
            if not cur_ord or not getattr(cur_ord, "items", None):
                if self._conversation_has_customer_food_items(state.get("messages", [])):
                    return None
                return "عذراً، لم يتم إضافة أي أصناف إلى الطلب بعد لتأكيده. ماذا تودون طلبه من القائمة؟"
            if state.get("order_type") == "delivery" and not state.get("delivery_address"):
                state["awaiting_delivery_address"] = True
                state["awaiting_fulfillment_for_confirm"] = True
                return "بكل سرور، تم تسجيل الطلب توصيلاً. ما هو عنوان التوصيل بالتفصيل، شاملاً المنطقة واسم الشارع وأقرب علامة مميزة؟"
            if not state.get("fulfillment_confirmed"):
                state["awaiting_fulfillment_for_confirm"] = True
                return "بكل سرور، ولكن قبل إرسال الطلب إلى المطبخ، هل تفضلون الاستلام من المطعم أم التوصيل؟ وإذا كان توصيلاً، يرجى ذكر العنوان بالتفصيل."

            args = {
                "payment_method": "PAY_AT_PICKUP",
                "order_type": state.get("order_type"),
                "delivery_address": state.get("delivery_address"),
            }
            res = await self._tool_confirm_and_submit(
                "PAY_AT_PICKUP",
                order_type=args["order_type"],
                delivery_address=args["delivery_address"],
                state=state,
            )
            self.last_tool_calls.append({"name": "confirm_and_submit_order", "args": args, "result": res})
            await self._log_turn("tool", str(res), tool_name="confirm_and_submit_order", tool_args=args, tool_result=res, state=state)

            if res.get("success"):
                state["awaiting_fulfillment_for_confirm"] = False
                state["awaiting_delivery_address"] = False
                state["awaiting_address_verification"] = False
                state["address_confirmed_by_user"] = True
                order_num = res.get("order_number", "")
                total = float(res.get("total", 0.0) or 0.0)
                if state.get("order_type") == "delivery" and state.get("delivery_address"):
                    deliv_fee = float(res.get("delivery_fee", 0.0) or 0.0)
                    deliv_note = f" شاملة رسوم التوصيل {deliv_fee:g} جنيه" if deliv_fee > 0 else ""
                    return (
                        f"تم تسجيل عنوان التوصيل في {state['delivery_address']}، وتأكيد طلبكم رقم #{order_num} وإرساله إلى المطبخ. "
                        f"الإجمالي {total:g} جنيه{deliv_note} والدفع عند الاستلام. بالعافية والهناء!"
                    )
                return (
                    f"تم تسجيل الطلب استلاماً من المطعم، وتأكيده برقم #{order_num} وإرساله إلى المطبخ. "
                    f"الإجمالي {total:g} جنيه والدفع عند الاستلام. بالعافية والهناء!"
                )
            if res.get("needs_address_confirmation"):
                addr = res.get("delivery_address", state.get("delivery_address", ""))
                return f"للتأكيد قبل إرسال الطلب، عنوان التوصيل هو: {addr}. هل العنوان صحيح؟"
            return None

        # Pure fulfillment update without confirmation yet
        if f_type == "delivery" and f_addr:
            return f"للتأكيد، سجلت عنوان التوصيل: {f_addr}. هل هذا العنوان صحيح، وهل ترغبون في إضافة أي صنف آخر أم نؤكد الطلب؟"
        if f_type == "delivery":
            return "بكل سرور، تم اختيار خدمة التوصيل. ما هو عنوان التوصيل بالتفصيل، شاملاً المنطقة واسم الشارع وأقرب علامة مميزة؟"
        return "تم تسجيل الطلب استلاماً من المطعم. هل تودون إضافة أي صنف آخر أم نؤكد الطلب؟"

    async def _build_direct_msa_tool_reply(
        self,
        user_message: str,
        executed_tools: list[tuple[str, dict]],
        state: dict,
    ) -> Optional[str]:
        """Build a crisp MSA reply directly from verified tool outputs with modifier read-back & upselling."""
        if not executed_tools:
            return None
        allowed_fast_tools = {
            "add_order_item",
            "modify_order_item",
            "remove_order_item",
            "set_order_fulfillment",
            "confirm_and_submit_order",
            "calculate_order_total",
            "create_order_draft",
        }
        if any(name not in allowed_fast_tools for name, _ in executed_tools):
            return None
        if any("error" in res for _, res in executed_tools if isinstance(res, dict)):
            return None

        text = (user_message or "").strip()
        norm = normalize_arabic_text(text.lower())
        inquiry_markers = (
            "؟", "?", "ما هي", "ماذا", "عندكم", "لديكم", "مشروبات", "مقبلات", "حلويات",
            "كم السعر", "بكام", "منيو", "قائمة", "قائمه", "ترشح", "تنصح", "مواعيد",
            "عنوانكم", "موقعكم", "حساسية", "حساسيه", "موظف", "مدير",
        )
        if any(m in norm or m in text for m in inquiry_markers):
            return None

        # Handle confirmation tool result first
        for name, res in reversed(executed_tools):
            if name == "confirm_and_submit_order" and isinstance(res, dict):
                if res.get("success"):
                    order_num = res.get("order_number", "")
                    total = float(res.get("total", 0.0) or 0.0)
                    if res.get("order_type") == "delivery" and res.get("delivery_address"):
                        deliv_fee = float(res.get("delivery_fee", 0.0) or 0.0)
                        deliv_note = f" شاملة رسوم التوصيل {deliv_fee:g} جنيه" if deliv_fee > 0 else ""
                        return (
                            f"تم تسجيل عنوان التوصيل في {res['delivery_address']}، وتأكيد طلبكم رقم #{order_num} وإرساله إلى المطبخ. "
                            f"الإجمالي {total:g} جنيه{deliv_note} عند الاستلام، بالعافية والهناء!"
                        )
                    return (
                        f"تم تأكيد طلبكم رقم #{order_num} استلاماً من المطعم وإرساله إلى المطبخ. "
                        f"الإجمالي {total:g} جنيه عند الاستلام، بالعافية والهناء!"
                    )
                if res.get("needs_address_confirmation"):
                    addr = res.get("delivery_address", state.get("delivery_address", ""))
                    return f"للتأكيد، عنوان التوصيل المسجل هو: {addr}. هل هذا العنوان صحيح، وهل تودون إضافة أي صنف آخر؟"
                if res.get("needs_delivery_address"):
                    return "بكل سرور، ما هو عنوان التوصيل بالتفصيل، شاملاً المنطقة واسم الشارع وأقرب علامة مميزة؟"
                if res.get("needs_fulfillment_info"):
                    return "بكل سرور، قبل تأكيد الطلب، هل تفضلون الاستلام من المطعم أم التوصيل؟"
                return None

        added_parts: list[str] = []
        latest_total: Optional[float] = None
        modified_label: Optional[str] = None
        removed_label: Optional[str] = None
        fulfillment_only_res: Optional[dict] = None

        for name, res in executed_tools:
            if not isinstance(res, dict):
                continue
            if name == "add_order_item" and res.get("success"):
                added_parts.append(self._format_added_item_msa(res))
                if "order_total" in res:
                    latest_total = float(res["order_total"])
            elif name == "modify_order_item" and res.get("success"):
                base_mod_name = res.get("item_name") or "الصنف"
                mod_notes = self._merge_display_modifiers(
                    res.get("modifiers") or [],
                    res.get("special_instructions"),
                )
                modified_label = f"{base_mod_name} ({'، '.join(mod_notes)})" if mod_notes else base_mod_name
            elif name == "remove_order_item" and res.get("success"):
                removed_label = res.get("item_name") or "الصنف"
            elif name == "calculate_order_total" and "total" in res:
                latest_total = float(res["total"])
            elif name == "set_order_fulfillment" and res.get("success"):
                fulfillment_only_res = res

        if latest_total is None and self.current_order_id and (modified_label or removed_label):
            tot_res = await self._tool_calculate_total()
            if "total" in tot_res:
                latest_total = float(tot_res["total"])

        if added_parts:
            items_joined = " و".join(added_parts)
            total_phrase = f" الإجمالي حتى الآن {latest_total:g} جنيه." if latest_total is not None else ""
            state.pop("just_captured_address", None)
            state.pop("just_captured_partial", None)
            upsell_question = await self._build_contextual_upsell_prompt(state)
            if upsell_question:
                return f"تمت إضافة {items_joined} إلى طلبكم.{total_phrase} {upsell_question}"
            if state.get("awaiting_address_verification") and state.get("delivery_address"):
                return (
                    f"تمت إضافة {items_joined} إلى طلبكم.{total_phrase} "
                    f"للتأكيد، عنوان التوصيل المسجل هو: {state['delivery_address']}. هل العنوان صحيح أم نؤكد الطلب؟"
                )
            if state.get("pending_partial_address"):
                return (
                    f"تمت إضافة {items_joined} إلى طلبكم.{total_phrase} "
                    f"بخصوص التوصيل في {state['pending_partial_address']}، يرجى ذكر اسم الشارع وأقرب علامة مميزة."
                )
            if state.get("fulfillment_confirmed"):
                return f"تمت إضافة {items_joined} إلى طلبكم.{total_phrase} هل تودون إضافة أي صنف آخر أم نؤكد الطلب؟"
            if state.get("awaiting_delivery_address"):
                return f"تمت إضافة {items_joined} إلى طلبكم.{total_phrase} ما هو عنوان التوصيل بالتفصيل، شاملاً المنطقة واسم الشارع؟"
            return f"تمت إضافة {items_joined} إلى طلبكم.{total_phrase} هل تفضلون الاستلام من المطعم أم خدمة التوصيل؟"

        if modified_label or removed_label:
            action_phrase = f"تعديل {modified_label}" if modified_label else f"حذف {removed_label}"
            total_phrase = f" الإجمالي الآن {latest_total:g} جنيه." if latest_total is not None else ""
            if state.get("fulfillment_confirmed"):
                return f"تم {action_phrase} في طلبكم.{total_phrase} هل تودون إضافة أي صنف آخر أم نؤكد الطلب؟"
            if state.get("awaiting_delivery_address"):
                return f"تم {action_phrase} في طلبكم.{total_phrase} يرجى ذكر عنوان التوصيل بالتفصيل."
            return f"تم {action_phrase} في طلبكم.{total_phrase} هل تفضلون الاستلام من المطعم أم خدمة التوصيل؟"

        if fulfillment_only_res:
            if state.get("pending_partial_address"):
                return (
                    f"هل تقصدون أن عنوان التوصيل في {state['pending_partial_address']}؟ "
                    "يرجى تزويدي باسم الشارع ورقم العقار أو أقرب علامة مميزة لتأكيد العنوان بدقة."
                )
            addr = fulfillment_only_res.get("delivery_address")
            if addr:
                return f"للتأكيد، سجلت عنوان التوصيل: {addr}. هل هذا العنوان صحيح، وهل ترغبون في إضافة أي صنف آخر أم نؤكد الطلب؟"
            if fulfillment_only_res.get("order_type") == "delivery":
                return "بكل سرور، تم اختيار خدمة التوصيل. ما هو عنوان التوصيل بالتفصيل، شاملاً المنطقة واسم الشارع وأقرب علامة مميزة؟"
            return "تم تسجيل الطلب استلاماً من المطعم. هل تودون إضافة أي صنف آخر أم نؤكد الطلب؟"

        return None

    async def process_message(self, user_message: str) -> str:
        """Process a customer message and return the AI response."""
        start_time = time.time()
        self._last_rag_ms = 0.0
        stt_norm_fn = getattr(arabic_speech_normalizer, "normalize_stt_transcript", None)
        if callable(stt_norm_fn) and user_message:
            try:
                user_message = stt_norm_fn(user_message)
            except Exception:
                pass
        self._active_user_utterance = user_message or ""

        # Load conversation state
        state = await get_conversation_state(str(self.call_id))
        if not state:
            return "عذراً، حدث انقطاع مؤقت في الاتصال، يرجى إعادة الاتصال والمحاولة مجدداً."

        messages = state["messages"]
        self.current_order_id = UUID(state["current_order_id"]) if state.get("current_order_id") else None
        self.turn_index = state.get("turn_index", 0)
        if not self.caller_phone and state.get("caller_phone"):
            self.caller_phone = state.get("caller_phone")
        if not self.caller_context and state.get("caller_context"):
            self.caller_context = state.get("caller_context")

        self.last_tool_calls = []


        # Add user message
        messages.append({"role": "user", "content": user_message})

        # Log the user turn using in-memory state
        await self._log_turn("customer", user_message, state=state)

        # If no OpenAI key is configured yet, handle via deterministic fallback with live tools
        if not self.has_real_key:
            return await self._process_fallback_turn(user_message, state, messages, start_time)

        await self._ensure_menu_cache()
        detected_fulfillment, f_type, f_addr = await self._apply_extracted_fulfillment(user_message, state)

        # 0-LLM Fast-Path for pure pickup/delivery/confirm turns (< 60ms)
        fast_reply = await self._try_fast_fulfillment_or_confirm(
            user_message, detected_fulfillment, f_type, f_addr, state
        )
        if fast_reply:
            fast_reply = self._dedup_spoken_sentences(sanitize_spoken_text(fast_reply))
            messages.append({"role": "assistant", "content": fast_reply})
            self.last_latency_ms = int((time.time() - start_time) * 1000)
            await self._log_turn("assistant", fast_reply, latency_ms=self.last_latency_ms, state=state)
            state["messages"] = messages
            state["current_order_id"] = str(self.current_order_id) if self.current_order_id else None
            state["turn_index"] = state.get("turn_index", 0) + 1
            self.turn_index = state["turn_index"]
            await set_conversation_state(str(self.call_id), state, ttl=3600)
            return fast_reply

        # Call real LLM (Groq / OpenAI) with instant failover and zero sleep retries
        try:
            response = await self._create_chat_completion(messages, stream=False)
        except Exception as e:
            logger.warning(f"Live LLM call failed via {settings.active_provider()} ({e}). Falling back to deterministic tool engine.")
            return await self._process_fallback_turn(user_message, state, messages, start_time)

        response_message = response.choices[0].message
        applied_filler = None
        direct_tool_reply: Optional[str] = None

        # Process tool calls if any (guarded against infinite loops)
        tool_rounds = 0
        while response_message.tool_calls and tool_rounds < 4:
            tool_rounds += 1
            tool_names = [tc.function.name for tc in response_message.tool_calls]
            if not applied_filler:
                applied_filler = self._get_conversational_filler(tool_names)

            assistant_msg = {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments,
                        },
                    }
                    for tc in response_message.tool_calls
                ],
            }
            messages.append(assistant_msg)

            round_executed_tools: list[tuple[str, dict]] = []
            for tool_call in response_message.tool_calls:
                tool_name = tool_call.function.name
                try:
                    tool_args = json.loads(tool_call.function.arguments)
                except json.JSONDecodeError:
                    tool_args = {}

                logger.info(f"Tool call: {tool_name}({tool_args})")

                # Execute the tool
                tool_result = await self._execute_tool(tool_name, tool_args, state)
                self.last_tool_calls.append({
                    "name": tool_name,
                    "args": tool_args,
                    "result": tool_result,
                })
                round_executed_tools.append((tool_name, tool_result))

                # Log tool call using in-memory state
                await self._log_turn(
                    "tool",
                    str(tool_result),
                    tool_name=tool_name,
                    tool_args=tool_args,
                    tool_result=tool_result,
                    state=state,
                )

                messages.append({
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": self._compact_tool_result_for_llm(tool_result),
                })

            # Single-roundtrip shortcut: synthesize crisp MSA reply from DB tool outputs if no open inquiry
            direct_tool_reply = await self._build_direct_msa_tool_reply(
                user_message, round_executed_tools, state
            )
            if direct_tool_reply:
                break

            # Get next LLM response after tool results
            try:
                response = await self._create_chat_completion(messages, stream=False)
                response_message = response.choices[0].message
            except Exception as e:
                logger.error(f"LLM follow-up call failed via {settings.active_provider()}: {e}")
                if self.last_tool_calls:
                    direct_tool_reply = (
                        await self._build_direct_msa_tool_reply(
                            "", [(tc["name"], tc.get("result", {})) for tc in self.last_tool_calls], state
                        )
                        or "تم تسجيل طلبكم بنجاح. هل تودون إضافة أي صنف آخر أم نؤكد الطلب؟"
                    )
                break

        # Extract final text response
        raw_final = direct_tool_reply or response_message.content or "عذراً، هل يمكنكم تكرار الطلب؟ الصوت لم يكن واضحاً."
        clean_raw_final = self._dedup_spoken_sentences(sanitize_spoken_text(raw_final))

        recovered_items = await self._reconcile_unregistered_items_after_llm(
            user_message, clean_raw_final, messages, state
        )
        for rec_entry in recovered_items:
            if rec_entry.get("override_reply"):
                clean_raw_final = rec_entry["override_reply"]
                applied_filler = None

        followup_mod = await self._maybe_recover_followup_item_customization(
            user_message, messages, state
        )
        if followup_mod and followup_mod.get("override_reply") and not response_message.content:
            clean_raw_final = followup_mod["override_reply"]

        reconciled = await self._reconcile_confirmation_after_llm(
            user_message, clean_raw_final, detected_fulfillment, state
        )
        if reconciled:
            if reconciled["status"] == "needs_fulfillment":
                clean_raw_final = reconciled["override_reply"]
                applied_filler = None
            elif reconciled["status"] == "confirmed" and not self._llm_claimed_confirmation(clean_raw_final):
                res_data = reconciled["result"]
                confirm_line = f"تم تأكيد طلبكم رقم #{res_data.get('order_number')} وإرساله إلى المطبخ."
                clean_raw_final = f"{clean_raw_final} {confirm_line}".strip()

        ai_response = f"{applied_filler} {clean_raw_final}" if (applied_filler and applied_filler not in clean_raw_final) else clean_raw_final
        ai_response = self._dedup_spoken_sentences(sanitize_spoken_text(ai_response))
        messages.append({"role": "assistant", "content": clean_raw_final})

        # Calculate latency
        self.last_latency_ms = int((time.time() - start_time) * 1000)

        # Log AI response using in-memory state
        await self._log_turn("assistant", ai_response, latency_ms=self.last_latency_ms, state=state)

        # Update conversation state
        state["messages"] = messages
        state["current_order_id"] = str(self.current_order_id) if self.current_order_id else None
        state["turn_index"] = state.get("turn_index", 0) + 1
        self.turn_index = state["turn_index"]
        await set_conversation_state(str(self.call_id), state, ttl=3600)
        logger.info(
            "voice_turn_metrics",
            extra={
                "call_id": str(self.call_id),
                "turn_index": self.turn_index,
                "rag_ms": self._last_rag_ms,
                "turn_ms": self.last_latency_ms,
                "tool_count": len(self.last_tool_calls),
            },
        )

        return ai_response

    async def stream_message(self, user_message: str):
        """Streaming version of process_message with real-time clause chunking and tool calling.
        Yields:
        - {"type": "text_delta", "delta": token}
        - {"type": "clause", "text": clause_text}
        - {"type": "tool_start", "name": tool_name, "args": args}
        - {"type": "tool_result", "name": tool_name, "args": args, "result": result}
        - {"type": "order_update", "order": order_data}
        - {"type": "done", "response": full_text, "latency_ms": latency, "order": order_data, "tool_calls": [...]}
        """
        start_time = time.time()
        self._last_rag_ms = 0.0
        stt_norm_fn = getattr(arabic_speech_normalizer, "normalize_stt_transcript", None)
        if callable(stt_norm_fn) and user_message:
            try:
                user_message = stt_norm_fn(user_message)
            except Exception:
                pass
        self._active_user_utterance = user_message or ""

        # Load conversation state
        state = await get_conversation_state(str(self.call_id))
        if not state:
            err_msg = "عذراً، حدث انقطاع في الاتصال، يرجى إعادة المحاولة."
            yield {"type": "clause", "text": err_msg}
            yield {"type": "done", "response": err_msg, "latency_ms": 0, "order": None, "tool_calls": []}
            return

        messages = state["messages"]
        self.current_order_id = UUID(state["current_order_id"]) if state.get("current_order_id") else None
        self.turn_index = state.get("turn_index", 0)
        if not self.caller_phone and state.get("caller_phone"):
            self.caller_phone = state.get("caller_phone")
        if not self.caller_context and state.get("caller_context"):
            self.caller_context = state.get("caller_context")

        self.last_tool_calls = []

        # Add user message
        messages.append({"role": "user", "content": user_message})

        # Log the user turn using in-memory state
        await self._log_turn("customer", user_message, state=state)

        async def _fetch_order_data():
            if not self.current_order_id:
                return None
            try:
                raw_order = await self._refresh_order_in_session(self.current_order_id)
                if not raw_order:
                    return None
                return {
                    "id": str(raw_order.id),
                    "order_number": raw_order.order_number,
                    "status": raw_order.status.value if hasattr(raw_order.status, "value") else str(raw_order.status),
                    "customer_name": raw_order.customer_name or "Phone Caller",
                    "delivery_address": getattr(raw_order, "delivery_address", None) or "",
                    "order_type": raw_order.order_type.value if hasattr(raw_order.order_type, "value") else str(raw_order.order_type),
                    "payment_method": raw_order.payment_method.value if hasattr(raw_order.payment_method, "value") else str(raw_order.payment_method),
                    "subtotal": float(round(float(raw_order.subtotal or 0.0), 2)),
                    "tax": float(round(float(raw_order.tax_amount or 0.0), 2)),
                    "delivery_fee": float(round(float(getattr(raw_order, "delivery_fee", 0.0) or 0.0), 2)),
                    "total": float(round(float(raw_order.total or 0.0), 2)),
                    "items": [
                        self._serialize_order_item(it)
                        for it in (getattr(raw_order, "items", []) or [])
                    ],
                }
            except Exception:
                return None

        sentence_delimiters = (".", "!", "?", "؟", "\n", "؛")

        # If no OpenAI key is configured yet, handle via deterministic fallback
        if not self.has_real_key:
            fallback_response = await self._process_fallback_turn(user_message, state, messages, start_time)
            for tc in self.last_tool_calls:
                yield {"type": "tool_start", "name": tc["name"], "args": tc.get("args", {})}
                yield {"type": "tool_result", "name": tc["name"], "args": tc.get("args", {}), "result": tc.get("result")}

            order_data = await _fetch_order_data()
            if order_data:
                yield {"type": "order_update", "order": order_data}

            words = fallback_response.split(" ")
            curr_clause = []
            for w in words:
                yield {"type": "text_delta", "delta": w + " "}
                curr_clause.append(w)
                joined = " ".join(curr_clause)
                is_sentence_end = any(w.endswith(d) for d in sentence_delimiters) and len(joined) >= 14
                is_long_breath = w.endswith("،") and len(joined) >= 60
                if is_sentence_end or is_long_breath:
                    yield {"type": "clause", "text": joined.strip()}
                    curr_clause = []
            if curr_clause:
                yield {"type": "clause", "text": " ".join(curr_clause).strip()}

            yield {
                "type": "done",
                "response": fallback_response,
                "latency_ms": self.last_latency_ms,
                "order": order_data,
                "tool_calls": self.last_tool_calls,
            }
            return

        active_model = settings.active_model()
        provider_name = settings.active_provider()
        full_assistant_reply = ""
        filler_uttered = False
        tool_rounds = 0
        seen_clauses: set[str] = set()

        def _should_emit_clause(clause_text: str) -> bool:
            norm = normalize_arabic_text(clause_text).strip()
            if not norm or norm in seen_clauses:
                return False
            seen_clauses.add(norm)
            return True

        try:
            await self._ensure_menu_cache()
            detected_fulfillment, f_type, f_addr = await self._apply_extracted_fulfillment(user_message, state)
            if detected_fulfillment:
                order_data = await _fetch_order_data()
                if order_data:
                    yield {"type": "order_update", "order": order_data}

            # 0-LLM Server Fast-Path for pure fulfillment or confirmation turns (< 60ms)
            fast_reply = await self._try_fast_fulfillment_or_confirm(
                user_message, detected_fulfillment, f_type, f_addr, state
            )
            if fast_reply:
                for tc in self.last_tool_calls:
                    yield {"type": "tool_start", "name": tc["name"], "args": tc.get("args", {})}
                    yield {"type": "tool_result", "name": tc["name"], "args": tc.get("args", {}), "result": tc.get("result")}
                order_data = await _fetch_order_data()
                if order_data:
                    yield {"type": "order_update", "order": order_data}

                clean_fast = self._dedup_spoken_sentences(sanitize_spoken_text(fast_reply))
                yield {"type": "text_delta", "delta": clean_fast}
                if _should_emit_clause(clean_fast):
                    yield {"type": "clause", "text": clean_fast}

                messages.append({"role": "assistant", "content": clean_fast})
                self.last_latency_ms = int((time.time() - start_time) * 1000)
                await self._log_turn("assistant", clean_fast, latency_ms=self.last_latency_ms, state=state)
                state["messages"] = messages
                state["current_order_id"] = str(self.current_order_id) if self.current_order_id else None
                state["turn_index"] = state.get("turn_index", 0) + 1
                self.turn_index = state["turn_index"]
                await set_conversation_state(str(self.call_id), state, ttl=3600)

                yield {
                    "type": "done",
                    "response": clean_fast,
                    "latency_ms": self.last_latency_ms,
                    "order": order_data,
                    "tool_calls": self.last_tool_calls,
                }
                return

            suppress_empty_confirm_error = False
            while True:
                stream = await self._create_chat_completion(messages, stream=True)

                turn_text = ""
                raw_stream_text = ""
                emitted_visible_len = 0
                clause_buffer = ""
                tool_calls_buffer = {}

                async for chunk in stream:
                    if not chunk.choices:
                        continue
                    delta = chunk.choices[0].delta
                    if delta.content:
                        raw_stream_text += delta.content
                        # Strip completed <think>...</think> blocks and hold back any in-progress <think>... block
                        visible_so_far = re.sub(r"<think>[\s\S]*?</think>", "", raw_stream_text, flags=re.IGNORECASE)
                        open_think_idx = visible_so_far.lower().find("<think")
                        if open_think_idx != -1:
                            visible_so_far = visible_so_far[:open_think_idx]

                        if len(visible_so_far) <= emitted_visible_len:
                            continue
                        token = visible_so_far[emitted_visible_len:]
                        emitted_visible_len = len(visible_so_far)

                        turn_text += token
                        if suppress_empty_confirm_error:
                            continue
                        full_assistant_reply += token
                        # Filter out raw markdown formatting tokens from UI streaming deltas
                        clean_token = re.sub(r"[\*_~`#]", "", token)
                        if clean_token:
                            yield {"type": "text_delta", "delta": clean_token}

                        clause_buffer += token
                        # Sentence-first streaming: split cleanly on full sentence endings (., !, ?, ؟, \n, ؛)
                        # so TTS preserves natural sentence-level Egyptian prosody instead of chopping every comma.
                        # Only split on an Arabic comma '،' when the clause buffer is long (>= 65 chars).
                        while True:
                            earliest_pos = -1
                            matched_delim = None
                            for delim in sentence_delimiters:
                                pos = clause_buffer.find(delim)
                                if pos != -1 and (earliest_pos == -1 or pos < earliest_pos):
                                    earliest_pos = pos
                                    matched_delim = delim

                            split_pos = -1
                            if earliest_pos != -1 and (earliest_pos >= 10 or matched_delim in ("\n", "؛")):
                                split_pos = earliest_pos
                            elif len(clause_buffer) >= 65:
                                comma_pos = clause_buffer.find("،", 35)
                                if comma_pos != -1:
                                    split_pos = comma_pos

                            if split_pos != -1:
                                clause = clause_buffer[:split_pos + 1].strip()
                                clause_buffer = clause_buffer[split_pos + 1:].lstrip()
                                clean_clause = sanitize_spoken_text(clause)
                                if clean_clause:
                                    unverified = (not state.get("fulfillment_confirmed")) or bool(
                                        state.get("awaiting_address_verification")
                                    )
                                    if unverified and self._llm_claimed_confirmation(clean_clause):
                                        logger.warning(
                                            "Suppressed premature confirmation clause prior to reconciliation: %s",
                                            clean_clause,
                                        )
                                    elif _should_emit_clause(clean_clause):
                                        yield {"type": "clause", "text": clean_clause}
                            else:
                                break

                    if delta.tool_calls:
                        for tc_delta in delta.tool_calls:
                            idx = tc_delta.index
                            if idx not in tool_calls_buffer:
                                tool_calls_buffer[idx] = {
                                    "id": tc_delta.id or f"call_{idx}_{uuid4().hex[:8]}",
                                    "name": (tc_delta.function.name if tc_delta.function else "") or "",
                                    "arguments": (tc_delta.function.arguments if tc_delta.function else "") or "",
                                }
                            else:
                                if tc_delta.id:
                                    tool_calls_buffer[idx]["id"] += tc_delta.id
                                if tc_delta.function and tc_delta.function.name:
                                    tool_calls_buffer[idx]["name"] += tc_delta.function.name
                                if tc_delta.function and tc_delta.function.arguments:
                                    tool_calls_buffer[idx]["arguments"] += tc_delta.function.arguments

                        # EARLY CONVERSATIONAL FILLER TRIGGER:
                        # As soon as the first tool name is recognized in the streaming deltas, fire the audio filler immediately
                        # so neural TTS starts speaking to the caller while JSON arguments stream and background tools run.
                        if not filler_uttered and not full_assistant_reply.strip():
                            detected_names = [b["name"] for b in tool_calls_buffer.values() if b.get("name")]
                            if detected_names:
                                filler_phrase = self._get_conversational_filler(detected_names)
                                if filler_phrase:
                                    filler_uttered = True
                                    full_assistant_reply += filler_phrase + " "
                                    yield {"type": "text_delta", "delta": filler_phrase + " "}
                                    yield {"type": "clause", "text": filler_phrase, "is_filler": True}

                # Process any buffered tool calls
                if tool_calls_buffer:
                    tool_rounds += 1
                    if tool_rounds > 4:
                        logger.warning("Exceeded max streaming tool rounds (4); breaking loop to answer caller cleanly.")
                        tool_calls_buffer = {}
                if tool_calls_buffer:
                    if clause_buffer.strip():
                        clean_clause = sanitize_spoken_text(clause_buffer.strip())
                        if clean_clause:
                            unverified = (not state.get("fulfillment_confirmed")) or bool(
                                state.get("awaiting_address_verification")
                            )
                            if unverified and self._llm_claimed_confirmation(clean_clause):
                                logger.warning(
                                    "Suppressed premature confirmation clause before tool execution: %s",
                                    clean_clause,
                                )
                            elif _should_emit_clause(clean_clause):
                                yield {"type": "clause", "text": clean_clause}
                        clause_buffer = ""

                    sorted_tool_calls = [
                        tool_calls_buffer[i] for i in sorted(tool_calls_buffer.keys())
                    ]

                    # Emit immediate conversational filler phrase AT MOST ONCE per user turn
                    if not filler_uttered and not full_assistant_reply.strip():
                        tool_names = [tc.get("name", "") for tc in sorted_tool_calls]
                        filler_phrase = self._get_conversational_filler(tool_names)
                        if filler_phrase:
                            filler_uttered = True
                            full_assistant_reply += filler_phrase + " "
                            yield {"type": "text_delta", "delta": filler_phrase + " "}
                            yield {"type": "clause", "text": filler_phrase, "is_filler": True}

                    # Standard OpenAI function calling spec: assistant message with tool_calls must have content=None
                    messages.append({
                        "role": "assistant",
                        "content": None,
                        "tool_calls": [
                            {
                                "id": tc["id"],
                                "type": "function",
                                "function": {
                                    "name": tc["name"],
                                    "arguments": tc["arguments"],
                                },
                            }
                            for tc in sorted_tool_calls
                        ],
                    })

                    round_executed_tools: list[tuple[str, dict]] = []
                    for tc in sorted_tool_calls:
                        tool_name = tc["name"]
                        try:
                            tool_args = json.loads(tc["arguments"])
                        except Exception:
                            tool_args = {}

                        yield {"type": "tool_start", "name": tool_name, "args": tool_args}
                        tool_result = await self._execute_tool(tool_name, tool_args, state)
                        self.last_tool_calls.append({
                            "name": tool_name,
                            "args": tool_args,
                            "result": tool_result,
                        })
                        round_executed_tools.append((tool_name, tool_result))
                        await self._log_turn(
                            "tool",
                            str(tool_result),
                            tool_name=tool_name,
                            tool_args=tool_args,
                            tool_result=tool_result,
                            state=state,
                        )
                        yield {"type": "tool_result", "name": tool_name, "args": tool_args, "result": tool_result}

                        messages.append({
                            "role": "tool",
                            "tool_call_id": tc["id"],
                            "content": self._compact_tool_result_for_llm(tool_result),
                        })

                    # Persist state after tool execution in case of subsequent barge-in
                    state["messages"] = messages
                    state["current_order_id"] = str(self.current_order_id) if self.current_order_id else None
                    await set_conversation_state(str(self.call_id), state, ttl=3600)

                    order_data = await _fetch_order_data()
                    if order_data:
                        yield {"type": "order_update", "order": order_data}

                    if any(
                        name == "confirm_and_submit_order"
                        and isinstance(res, dict)
                        and str(res.get("error", "")) in ("No active order to confirm", "Cannot confirm an empty order")
                        for name, res in round_executed_tools
                    ) and self._conversation_has_customer_food_items(messages):
                        suppress_empty_confirm_error = True

                    # Single-roundtrip shortcut: synthesize crisp MSA reply from DB outputs if no open question
                    direct_reply = await self._build_direct_msa_tool_reply(
                        user_message, round_executed_tools, state
                    )
                    if direct_reply:
                        clean_direct = self._dedup_spoken_sentences(sanitize_spoken_text(direct_reply))
                        full_reply = self._dedup_spoken_sentences(
                            sanitize_spoken_text(f"{full_assistant_reply} {clean_direct}".strip() if full_assistant_reply else clean_direct)
                        )
                        yield {"type": "text_delta", "delta": clean_direct}
                        if _should_emit_clause(clean_direct):
                            yield {"type": "clause", "text": clean_direct}

                        messages.append({"role": "assistant", "content": clean_direct})
                        self.last_latency_ms = int((time.time() - start_time) * 1000)
                        await self._log_turn("assistant", full_reply, latency_ms=self.last_latency_ms, state=state)
                        state["messages"] = messages
                        state["current_order_id"] = str(self.current_order_id) if self.current_order_id else None
                        state["turn_index"] = state.get("turn_index", 0) + 1
                        self.turn_index = state["turn_index"]
                        await set_conversation_state(str(self.call_id), state, ttl=3600)

                        yield {
                            "type": "done",
                            "response": full_reply,
                            "latency_ms": self.last_latency_ms,
                            "order": order_data,
                            "tool_calls": self.last_tool_calls,
                        }
                        break

                    # Loop continues for next LLM turn after tool execution
                    continue

                # No tool calls: final text chunk
                suppressed_premature_confirm = False
                if clause_buffer.strip():
                    clean_clause = sanitize_spoken_text(clause_buffer.strip())
                    if clean_clause:
                        unverified = (not state.get("fulfillment_confirmed")) or bool(
                            state.get("awaiting_address_verification")
                        )
                        if unverified and self._llm_claimed_confirmation(clean_clause):
                            logger.warning(
                                "Suppressed premature final confirmation clause prior to reconciliation: %s",
                                clean_clause,
                            )
                            suppressed_premature_confirm = True
                        elif _should_emit_clause(clean_clause):
                            yield {"type": "clause", "text": clean_clause}
                    clause_buffer = ""

                final_text = turn_text or "عذراً، هل يمكنكم تكرار الطلب؟ الصوت لم يكن واضحاً."
                clean_final_text = self._dedup_spoken_sentences(sanitize_spoken_text(final_text))
                clean_full_reply = self._dedup_spoken_sentences(
                    sanitize_spoken_text(
                        (f"{full_assistant_reply} {clean_final_text}".strip() if suppress_empty_confirm_error else (full_assistant_reply or final_text))
                    )
                )

                recovered_items = await self._reconcile_unregistered_items_after_llm(
                    user_message, clean_final_text, messages, state
                )
                if recovered_items:
                    override_from_recovery = None
                    for rc in recovered_items:
                        yield {"type": "tool_start", "name": rc["name"], "args": rc["args"]}
                        yield {"type": "tool_result", "name": rc["name"], "args": rc["args"], "result": rc["result"]}
                        if rc.get("override_reply"):
                            override_from_recovery = rc["override_reply"]
                    updated_order = await _fetch_order_data()
                    if updated_order:
                        yield {"type": "order_update", "order": updated_order}
                    if override_from_recovery:
                        clean_final_text = sanitize_spoken_text(override_from_recovery)
                        clean_full_reply = self._dedup_spoken_sentences(
                            sanitize_spoken_text(f"{full_assistant_reply} {clean_final_text}".strip() if full_assistant_reply else clean_final_text)
                        )
                        yield {"type": "text_delta", "delta": (" " if full_assistant_reply.strip() else "") + clean_final_text}
                        if _should_emit_clause(clean_final_text):
                            yield {"type": "clause", "text": clean_final_text}
                    elif suppress_empty_confirm_error:
                        yield {"type": "text_delta", "delta": (" " if full_assistant_reply.strip() else "") + clean_final_text}
                        if _should_emit_clause(clean_final_text):
                            yield {"type": "clause", "text": clean_final_text}
                elif suppress_empty_confirm_error:
                    yield {"type": "text_delta", "delta": (" " if full_assistant_reply.strip() else "") + clean_final_text}
                    if _should_emit_clause(clean_final_text):
                        yield {"type": "clause", "text": clean_final_text}

                followup_mod = await self._maybe_recover_followup_item_customization(
                    user_message, messages, state
                )
                if followup_mod:
                    yield {"type": "tool_start", "name": "modify_order_item", "args": followup_mod["args"]}
                    yield {
                        "type": "tool_result",
                        "name": "modify_order_item",
                        "args": followup_mod["args"],
                        "result": followup_mod["result"],
                    }
                    updated_order = await _fetch_order_data()
                    if updated_order:
                        yield {"type": "order_update", "order": updated_order}

                reconciled = await self._reconcile_confirmation_after_llm(
                    user_message, clean_final_text, detected_fulfillment, state
                )
                if reconciled:
                    yield {"type": "tool_start", "name": "confirm_and_submit_order", "args": reconciled["args"]}
                    yield {"type": "tool_result", "name": "confirm_and_submit_order", "args": reconciled["args"], "result": reconciled["result"]}
                    updated_order = await _fetch_order_data()
                    if updated_order:
                        yield {"type": "order_update", "order": updated_order}
                    if reconciled["status"] == "needs_fulfillment":
                        override_msg = reconciled["override_reply"]
                        clean_final_text = override_msg
                        clean_full_reply = override_msg
                        yield {"type": "text_delta", "delta": " " + override_msg}
                        if _should_emit_clause(override_msg):
                            yield {"type": "clause", "text": override_msg}
                    elif reconciled["status"] == "confirmed":
                        res_data = reconciled["result"]
                        confirm_line = f"تم تأكيد طلبكم رقم #{res_data.get('order_number')} وإرساله إلى المطبخ."
                        if not self._llm_claimed_confirmation(clean_final_text):
                            clean_final_text = f"{clean_final_text} {confirm_line}".strip()
                            clean_full_reply = f"{clean_full_reply} {confirm_line}".strip()
                            yield {"type": "text_delta", "delta": " " + confirm_line}
                        if _should_emit_clause(confirm_line):
                            yield {"type": "clause", "text": confirm_line}
                elif (suppressed_premature_confirm or not seen_clauses) and self._llm_claimed_confirmation(clean_final_text):
                    safe_clarification = "عذراً، قبل تأكيد الطلب، يرجى تحديد الأصناف وطريقة الاستلام من المطعم أو التوصيل."
                    clean_final_text = safe_clarification
                    clean_full_reply = safe_clarification
                    if _should_emit_clause(safe_clarification):
                        yield {"type": "clause", "text": safe_clarification}

                messages.append({"role": "assistant", "content": clean_final_text})
                self.last_latency_ms = int((time.time() - start_time) * 1000)
                await self._log_turn("assistant", clean_full_reply, latency_ms=self.last_latency_ms, state=state)

                state["messages"] = messages
                state["current_order_id"] = str(self.current_order_id) if self.current_order_id else None
                state["turn_index"] = state.get("turn_index", 0) + 1
                self.turn_index = state["turn_index"]
                await set_conversation_state(str(self.call_id), state, ttl=3600)
                logger.info(
                    "voice_turn_metrics",
                    extra={
                        "call_id": str(self.call_id),
                        "turn_index": self.turn_index,
                        "rag_ms": self._last_rag_ms,
                        "turn_ms": self.last_latency_ms,
                        "tool_count": len(self.last_tool_calls),
                    },
                )

                order_data = await _fetch_order_data()
                yield {
                    "type": "done",
                    "response": clean_full_reply,
                    "latency_ms": self.last_latency_ms,
                    "order": order_data,
                    "tool_calls": self.last_tool_calls,
                }
                break

        except Exception as e:
            if self.last_tool_calls:
                logger.warning(
                    "Live LLM follow-up stream failed after %d executed tool(s) (%s); synthesizing idempotent reply without re-running fallback.",
                    len(self.last_tool_calls),
                    e,
                )
                executed_pairs = [(tc["name"], tc.get("result", {})) for tc in self.last_tool_calls]
                synthesized = await self._build_direct_msa_tool_reply("", executed_pairs, state)
                if not synthesized:
                    if any(name == "escalate_to_human" for name, _ in executed_pairs):
                        synthesized = "تم تحويل طلبكم إلى مسؤول الصالة وسيتابع معكم فوراً."
                    else:
                        synthesized = "تم تسجيل طلبكم بنجاح. هل تودون إضافة أي صنف آخر أم نؤكد الطلب؟"
                clean_synth = self._dedup_spoken_sentences(sanitize_spoken_text(synthesized))
                full_reply = self._dedup_spoken_sentences(
                    sanitize_spoken_text(f"{full_assistant_reply} {clean_synth}".strip() if full_assistant_reply else clean_synth)
                )

                order_data = await _fetch_order_data()
                if order_data:
                    yield {"type": "order_update", "order": order_data}

                yield {"type": "text_delta", "delta": clean_synth}
                if _should_emit_clause(clean_synth):
                    yield {"type": "clause", "text": clean_synth}

                messages.append({"role": "assistant", "content": clean_synth})
                self.last_latency_ms = int((time.time() - start_time) * 1000)
                await self._log_turn("assistant", full_reply, latency_ms=self.last_latency_ms, state=state)
                state["messages"] = messages
                state["current_order_id"] = str(self.current_order_id) if self.current_order_id else None
                state["turn_index"] = state.get("turn_index", 0) + 1
                self.turn_index = state["turn_index"]
                await set_conversation_state(str(self.call_id), state, ttl=3600)
                logger.info(
                    "voice_turn_metrics",
                    extra={
                        "call_id": str(self.call_id),
                        "turn_index": self.turn_index,
                        "rag_ms": self._last_rag_ms,
                        "turn_ms": self.last_latency_ms,
                        "tool_count": len(self.last_tool_calls),
                    },
                )

                yield {
                    "type": "done",
                    "response": full_reply,
                    "latency_ms": self.last_latency_ms,
                    "order": order_data,
                    "tool_calls": self.last_tool_calls,
                }
                return

            logger.warning(f"Live LLM stream failed ({e}). Falling back to deterministic tool engine.")
            fallback_response = await self._process_fallback_turn(user_message, state, messages, start_time)
            for tc in self.last_tool_calls:
                yield {"type": "tool_start", "name": tc["name"], "args": tc.get("args", {})}
                yield {"type": "tool_result", "name": tc["name"], "args": tc.get("args", {}), "result": tc.get("result")}

            order_data = await _fetch_order_data()
            if order_data:
                yield {"type": "order_update", "order": order_data}

            words = fallback_response.split(" ")
            curr_clause = []
            for w in words:
                yield {"type": "text_delta", "delta": w + " "}
                curr_clause.append(w)
                joined = " ".join(curr_clause)
                is_sentence_end = any(w.endswith(d) for d in sentence_delimiters) and len(joined) >= 14
                is_long_breath = w.endswith("،") and len(joined) >= 60
                if is_sentence_end or is_long_breath:
                    yield {"type": "clause", "text": joined.strip()}
                    curr_clause = []
            if curr_clause:
                yield {"type": "clause", "text": " ".join(curr_clause).strip()}

            yield {
                "type": "done",
                "response": fallback_response,
                "latency_ms": self.last_latency_ms,
                "order": order_data,
                "tool_calls": self.last_tool_calls,
            }

    def _clean_extracted_address(self, raw_addr: str) -> Optional[str]:
        """Strip conversational/delivery wrappers and reject non-location phrases or food items."""
        if not raw_addr:
            return None
        addr = raw_addr.strip(" \t\r\n:：-–—،,.!؟?")
        addr_noun_prefix_re = (
            r"^ل(?=(?:شارع|حي|منطق|ميدان|برج|عماره|عمارة|عقار|توريل|المشاي|الجمهور|جيهان|قناه|قناة|طلخا|تقسيم|شقه|شقة|دور|المنصور))"
        )
        addr = re.sub(addr_noun_prefix_re, "", addr).strip()

        # Repeatedly strip leading conversational, pronoun, desire, delivery, and preposition wrappers
        lead_pattern = re.compile(
            r"^(?:أنا|انا|إحنا|احنا|نحن|حضرتك|يا\s*فندم|لو\s*سمحت|من\s*فضلك|بعد\s*[إا]ذنك|"
            r"طب|طيب|أوكي|اوكي|تمام|خلاص|نعم|آه|أه|اه|أيوه|ايوه|حاضر|لا|لأ|بل|أقصد|اقصد|قصدي|"
            r"أريد|اريد|نريد|أود|اود|أرغب|ارغب|عايز[هة]?|عاوز[هة]?|عايزين|عاوزين|محتاج(?:ين)?|حابب|ياريت|يا\s*ريت|ممكن|"
            r"خليه|خليها|اعمله|اعملها|سجله|سجلها|اكتبه|اكتبها|ابعته|ابعتوه|وصلوه|وصله|هاتوه|هاته|يكون|تكون|"
            r"طلب|الطلب|أوردر|اوردر|الأوردر|الاوردر|خدمة\s*التوصيل|التوصيل|توصيل|دليفري|ديليفري|delivery|"
            r"للمنزل|للبيت|ع\s*البيت|عل[ىي]\s*البيت|البيت|المنزل|"
            r"عنوان\s*التوصيل|عنواني|العنوان|للعنوان|عنوان|"
            r"هو|هي|إن|ان|إنه|انه|عل[ىي]|إلى|الى|لـ|في|عند|من|بـ|[:：\-،,])+\s*",
            re.IGNORECASE,
        )
        for _ in range(6):
            updated = lead_pattern.sub("", addr).strip(" \t\r\n:：-–—،,.!؟?")
            updated = re.sub(addr_noun_prefix_re, "", updated).strip()
            if updated == addr:
                break
            addr = updated

        # Strip trailing polite/confirmation/home fillers
        trail_pattern = re.compile(
            r"[،,\s]*(?:و?\s*(?:تمام\s*كده|كده\s*تمام|تمام|أكد\s*الطلب|اكد\s*الطلب|أكد\s*الأوردر|اكد\s*الاوردر|أكد|اكد|تأكيد|"
            r"ابعتوه\s*للمطبخ|ابعته\s*للمطبخ|للمطبخ|للمنزل|للبيت|ع\s*البيت|عل[ىي]\s*البيت|"
            r"لو\s*سمحت|من\s*فضلك|يا\s*فندم|شكراً|شكرا|خلاص|بس\s*كده|كفاي[هة]\s*كده))+$",
            re.IGNORECASE,
        )
        for _ in range(4):
            updated = trail_pattern.sub("", addr).strip(" \t\r\n:：-–—،,.!؟?")
            if updated == addr:
                break
            addr = updated

        norm_addr = normalize_arabic_text(addr.lower())
        non_address_tokens = {
            "نعم", "اه", "أه", "ايوه", "لا", "لأ", "تمام", "اوكي", "ok", "yes", "no",
            "حاضر", "طيب", "طب", "ماشي", "سلام", "مرحبا", "اهلا", "الو", "ثانيه", "لحظه", "دقيقه", "انتظر",
            "مش", "عارف", "متاكد", "غلط", "خطا", "صح", "صحيح", "مظبوط", "مضبوط",
            "دليفري", "ديليفري", "توصيل", "delivery", "استلام", "المطعم", "الفرع", "البيت", "المنزل", "هنا", "هناك",
            "أكد", "اكد", "تأكيد", "تاكيد", "المطبخ", "شكرا", "تسلم", "كفايه", "خلاص", "بس",
            "الطلب", "الاوردر", "اوردر", "طلب", "انا", "انت", "حضرتك", "فندم",
            "عاوز", "عايز", "اريد", "نريد", "محتاج", "حابب", "ممكن", "ازيك",
            "اي", "ايه", "فين", "ليه", "امتي", "ازاي", "مين", "كم", "كام",
        }
        if not norm_addr or len(addr) < 3 or norm_addr in non_address_tokens:
            return None

        words = norm_addr.split()
        if all(w in non_address_tokens for w in words):
            return None

        structural_markers = (
            "شارع", "عماره", "برج", "ميدان", "عقار", "شقه", "تقسيم", "منطقه", "street", "road", "building", "apt", "floor"
        )
        has_structural = any(m in norm_addr for m in structural_markers) or bool(re.search(r"(?:^|\s)حي\s+", norm_addr))
        food_inquiry_triggers = (
            "شاورما", "صاروخ", "فته", "فتة", "برجر", "بيتزا", "بطاطس", "بيبسي", "كولا", "سفن", "ميرندا",
            "عصير", "ليموناضه", "كنافه", "بسبوسه", "ثوميه", "توميه", "حمص", "موتزاريلا", "زنجر", "كفته",
            "فرخه", "شيش", "سلطه", "مياه", "زود", "ازود", "ضيف", "اضف", "شيل", "احذف",
            "بكام", "سعر", "منيو", "قائمه", "موظف", "مدير", "حساسيه",
        )
        if not has_structural and any(t in norm_addr for t in food_inquiry_triggers):
            return None

        if not has_structural and self._cached_menu_items:
            word_set = {w for w in words if len(w) >= 4}
            for it in self._cached_menu_items:
                it_norm = normalize_arabic_text((it.get("name") or "").lower())
                if not it_norm:
                    continue
                if it_norm in norm_addr:
                    return None
                it_tokens = {w for w in it_norm.split() if len(w) >= 4 and w not in ("سوري", "مشوي", "مشوية")}
                if word_set & it_tokens:
                    return None

        return addr

    @staticmethod
    def _classify_address_completeness(cleaned_addr: str) -> str:
        """Return 'complete' for street/landmark/number addresses, or 'partial' for vague city/area names."""
        if not cleaned_addr:
            return "none"
        norm = normalize_arabic_text(cleaned_addr.lower())
        words = norm.split()
        has_digit = any(ch.isdigit() for ch in cleaned_addr)
        structural_markers = (
            "شارع", "منطقه", "ميدان", "برج", "عماره", "عقار",
            "بجوار", "جانب", "امام", "قدام", "خلف", "وراء",
            "ناصيه", "تقاطع", "بوابه", "شقه", "دور", "طابق", "رقم",
            "كمبوند", "تقسيم", "مساكن", "كورنيش", "موقف", "كوبري",
            "مستشفي", "مسجد", "جامعه", "نادي", "بنك", "صيدليه", "مول",
            "street", "road", "building", "apt", "floor",
        )
        has_marker = any(m in norm for m in structural_markers) or bool(
            re.search(r"(?:^|\s)(?:ش\.?|حي|st|ave)(?:\s|$)", norm)
        )
        if (has_marker and (len(words) >= 3 or has_digit)) or len(words) >= 4:
            return "complete"
        return "partial"

    def _extract_fulfillment_details(self, user_message: str, state: dict) -> tuple[Optional[str], Optional[str], str]:
        """Detect pickup/delivery choice, clean delivery address, and return (type, addr, addr_status)."""
        if not user_message or not user_message.strip():
            return None, None, "none"

        msg = user_message.strip()
        lower = msg.lower()
        norm = normalize_arabic_text(lower)

        # Ignore restaurant location / hours inquiries
        venue_inquiry_phrases = (
            "عنوانكم", "عنوان المطعم", "مكانكم", "موقعكم", "فين في ", "مواعيد",
            "ساعات العمل", "بتفتحوا", "شغالين لحد", "where are you",
            "restaurant address", "your address", "your location", "opening hours",
        )
        if any(p in norm for p in venue_inquiry_phrases):
            return None, None, "none"

        delivery_keywords = (
            "توصيل", "دليفري", "ديليفري", "delivery", "هاتوه", "هاته",
            "ابعتوه علي", "ابعته علي", "وصلوه", "وصله", "للعنوان", "عنواني", "العنوان", "عنوان التوصيل",
            "ع البيت", "علي البيت", "للبيت", "للمنزل",
        )
        address_markers = (
            "شارع", "منطقه", "ميدان", "عماره", "عقار", "بوابه",
            "بجوار", "ناصيه", "تقاطع", "توريل", "المشايه", "الجمهوريه",
            "جيهان", "قناه السويس", "طلخا", "الدور", "شقه", "تقسيم", "المنصوره",
            "street", "road", "building", "apt", "floor",
        )
        word_boundary_addr_patterns = (
            r"(?:^|\s)ش\.?(?:\s|$)",
            r"(?:^|\s)حي\s+",
            r"(?:^|\s)برج\s+",
            r"(?:^|\s)(?:امام|قدام|خلف|بجوار|جانب)\s+",
            r"(?:^|\s)(?:st|ave)\s+",
        )
        pickup_phrases = (
            "استلام من المطعم", "استلم من المطعم", "هستلمه من المطعم", "هستلم من المطعم",
            "هاخده من المطعم", "هخده من المطعم", "استلام من الفرع", "استلم من الفرع",
            "استلام من الفرح", "استلم من الفرح", "من الفرح",
            "هستلمه من الفرع", "هستلم من الفرع", "من الفرع", "من المطعم", "هاجي اخده",
            "هاجي استلمه", "هستلمه بنفسي", "تيك اواي", "سفري",
            "pickup", "pick up", "takeaway", "take away",
        )

        has_delivery_kw = any(k in norm for k in delivery_keywords)
        has_addr_marker = any(m in norm for m in address_markers) or any(
            re.search(p, norm) for p in word_boundary_addr_patterns
        )

        if (
            any(p in norm for p in pickup_phrases)
            or (
                state.get("awaiting_fulfillment_for_confirm")
                and any(w in norm for w in ("استلام", "استلم", "هستلم", "هستلمه", "هاخده", "هخده", "المطعم", "الفرع", "الفرح", "تيك اواي"))
                and not has_delivery_kw
                and not has_addr_marker
            )
        ) and not (has_delivery_kw and has_addr_marker):
            return "pickup", None, "none"

        # Returning caller referencing saved CRM address
        if any(p in norm for p in ("نفس العنوان", "عنواني المسجل", "العنوان المسجل", "نفس المكان")):
            caller_ctx = state.get("caller_context") or {}
            saved_addr = caller_ctx.get("last_address")
            if saved_addr and saved_addr not in ("On file", ""):
                return "delivery", saved_addr, "crm_saved"

        pending_partial = state.get("pending_partial_address")

        def _finalize_address_candidate(raw_cand: Optional[str]) -> tuple[Optional[str], str]:
            if not raw_cand:
                return None, "none"
            if pending_partial and normalize_arabic_text(pending_partial.lower()) not in normalize_arabic_text(raw_cand.lower()):
                merged = f"{pending_partial}، {raw_cand}"
            else:
                merged = raw_cand
            return merged, self._classify_address_completeness(merged)

        # If orchestrator asked to clarify a partial location and caller simply confirmed it
        if pending_partial and not has_addr_marker and not has_delivery_kw and self._is_address_affirmative(msg):
            if not self._has_open_inquiry_or_food_intent(msg, False, None, None):
                return "delivery", pending_partial, "complete"

        # Check explicit delivery keyword or address marker
        if has_delivery_kw or has_addr_marker:
            # Extract text strictly AFTER explicit delivery/address introducer when present
            split_match = re.search(
                r"(?:عنوان\s*التوصيل|عنواني|العنوان|للعنوان|عنوان|توصيل|دليفري|ديليفري|delivery|وصلوه|وصله|ابعتوه|ابعته|هاتوه|هاته)\s*(?:دليفري|ديليفري|توصيل)?\s*(?:هو|هي|:|：|-|لـ|إلى|الى|على|علي|في|عند)?\s*(.+)",
                msg,
                re.IGNORECASE,
            )
            extracted: Optional[str] = None
            if split_match:
                extracted = self._clean_extracted_address(split_match.group(1))
            if not extracted and has_addr_marker:
                extracted = self._clean_extracted_address(msg)
            final_addr, status = _finalize_address_candidate(extracted)
            return "delivery", final_addr, status

        # If orchestrator explicitly asked for delivery address/fulfillment and user gave free-form location
        if state.get("awaiting_delivery_address") or state.get("awaiting_fulfillment_for_confirm"):
            non_addr_triggers = (
                "منيو", "قائمه", "حساب", "سعر", "اجمالي", "كام", "موظف", "مدير",
                "حساسيه", "الغي", "الغاء", "عايز ", "عاوز ", "اريد ", "أريد ", "هات ", "ضيف ", "زود ",
                "menu", "total", "price", "cancel", "human", "manager",
            )
            if (
                not any(t in norm for t in non_addr_triggers)
                and not self._is_addon_decline_message(msg, state)
                and "?" not in msg
                and "؟" not in msg
            ):
                extracted = self._clean_extracted_address(msg)
                if extracted:
                    final_addr, status = _finalize_address_candidate(extracted)
                    return "delivery", final_addr, status

        return None, None, "none"

    def _extract_fulfillment_from_text(self, user_message: str, state: dict) -> tuple[Optional[str], Optional[str]]:
        """Detect pickup vs. delivery choice and extract delivery address from caller utterance."""
        f_type, f_addr, _ = self._extract_fulfillment_details(user_message, state)
        return f_type, f_addr

    def _extract_fulfillment(self, user_message: str, state: Optional[dict] = None) -> tuple[Optional[str], Optional[str]]:
        """Alias for pickup/delivery fulfillment extraction."""
        f_type, f_addr, _ = self._extract_fulfillment_details(user_message, state or {})
        return f_type, f_addr

    async def _apply_extracted_fulfillment(self, user_message: str, state: dict) -> tuple[bool, Optional[str], Optional[str]]:
        """Persist extracted pickup/delivery mode and address verification flags to state and DB order."""
        # Do not alter order_type or delivery_address once the order is already confirmed/completed
        if self.current_order_id:
            try:
                cur_ord = await self.order_engine.get_order(self.current_order_id, self.tenant_id)
                if (
                    cur_ord
                    and hasattr(cur_ord, "status")
                    and isinstance(cur_ord.status, OrderStatus)
                    and cur_ord.status not in (OrderStatus.DRAFT, OrderStatus.PENDING_CONFIRMATION)
                ):
                    return False, None, None
            except Exception:
                pass

        f_type, f_addr, addr_status = self._extract_fulfillment_details(user_message, state)
        if not f_type:
            return False, None, None

        state["order_type"] = f_type
        state["just_captured_address"] = False
        state["just_captured_partial"] = False
        state["awaiting_upsell_response"] = False

        if f_type == "pickup":
            state["delivery_address"] = None
            state["fulfillment_confirmed"] = True
            state["awaiting_delivery_address"] = False
            state["awaiting_address_verification"] = False
            state["address_confirmed_by_user"] = True
            state["pending_partial_address"] = None
        else:
            if f_addr and addr_status in ("complete", "crm_saved"):
                strong_confirm = self._is_strong_confirm_message(user_message)
                state["delivery_address"] = f_addr
                state["fulfillment_confirmed"] = True
                state["awaiting_delivery_address"] = False
                state["pending_partial_address"] = None
                state["address_confirmed_by_user"] = strong_confirm
                state["awaiting_address_verification"] = not strong_confirm
                state["just_captured_address"] = not strong_confirm
            elif f_addr and addr_status == "partial":
                state["delivery_address"] = None
                state["fulfillment_confirmed"] = False
                state["awaiting_delivery_address"] = True
                state["awaiting_address_verification"] = False
                state["address_confirmed_by_user"] = False
                state["pending_partial_address"] = f_addr
                state["just_captured_partial"] = True
            else:
                state["delivery_address"] = None
                state["fulfillment_confirmed"] = False
                state["awaiting_delivery_address"] = True
                state["awaiting_address_verification"] = False
                state["address_confirmed_by_user"] = False
                state["pending_partial_address"] = None

        if self.current_order_id:
            await self.order_engine.update_fulfillment(
                self.current_order_id,
                self.tenant_id,
                order_type=f_type,
                delivery_address=state.get("delivery_address") if state.get("delivery_address") else "",
            )

        return True, f_type, state.get("delivery_address")

    @staticmethod
    def _is_strong_confirm_message(user_message: str) -> bool:
        """Return True only when caller explicitly commands final order submission in this utterance."""
        lower = (user_message or "").lower()
        norm = normalize_arabic_text(lower)
        strong_phrases = (
            "confirm", "place order", "send to kitchen", "submit",
            "تأكيد", "تاكيد", "أكد الطلب", "اكد الطلب", "أكد الأوردر", "اكد الاوردر",
            "نأكد الطلب", "ناكد الطلب", "ارسل الطلب", "ابعت الطلب",
            "ابعته للمطبخ", "ابعتوه للمطبخ", "ابعت للمطبخ", "ابعتو للمطبخ",
        )
        return any(p in lower or p in norm for p in strong_phrases)

    def _is_explicit_confirm_message(self, user_message: str, fulfillment_detected: bool = False) -> bool:
        """Return True if the caller explicitly asked to confirm/submit the order."""
        lower = (user_message or "").lower()
        clean = re.sub(r"[^\w\s\u0600-\u06FF]", " ", lower).strip()
        clean_words = set(clean.split())
        norm = normalize_arabic_text(lower)
        confirm_phrases = (
            "confirm", "place order", "send to kitchen", "submit",
            "that is all", "that's all", "nothing else",
            "تأكيد", "تاكيد", "أكد", "اكد", "أأكده", "اأكده",
            "ناكد", "ناكده", "نأكد", "نأكده",
            "ارسل الطلب", "ابعت الطلب",
            "ابعته للمطبخ", "ابعتوه للمطبخ", "ابعته المطبخ", "ابعتوه المطبخ",
            "ابعت للمطبخ", "ابعتو للمطبخ",
            "تمام كده", "كده تمام", "خلاص كده", "كفايه كده", "كفاية كده",
        )
        bare_confirm_words = {"yes", "تمام", "خلاص", "نعم", "ايوه", "أيوه"}
        has_order_verb = any(v in norm for v in ("عايز", "عاوز", "حابب", "ممكن", "هات", "ضيف", "أضف", "اضف", "زود"))
        return any(p in lower or p in norm for p in confirm_phrases) or (
            bool(clean_words & bare_confirm_words) and not has_order_verb and not fulfillment_detected
        )

    @staticmethod
    def _llm_claimed_confirmation(text: str) -> bool:
        """Return True if the assistant text claims the order was already confirmed/sent to kitchen."""
        if not text:
            return False
        norm = normalize_arabic_text(text.lower())
        if text.strip().endswith(("؟", "?")) and not any(
            k in norm for k in ("تم تاكيد طلب", "تم تاكيد الطلب", "تم ارسال الطلب", "وارساله الي المطبخ")
        ):
            return False
        claimed_phrases = (
            "الاوردر اتاكد", "تم تاكيد", "اتاكد واتبعت", "اتبعت للمطبخ",
            "اتبعث للمطبخ", "تم ارسال الطلب للمطبخ", "تم ارسال الطلب الي المطبخ",
            "تم ارسال طلبكم الي المطبخ", "وارساله الي المطبخ", "تم تسجيل تاكيد",
            "اكدتلك الطلب", "اكدت الطلب", "order has been confirmed",
            "order is confirmed", "sent to the kitchen", "submitted to the kitchen",
        )
        return any(p in norm for p in claimed_phrases)

    @staticmethod
    def _normalize_dish_matching_text(text: str) -> str:
        """Normalize Arabic food text, unifying 'لحمه'/'لحمة' -> 'لحم' for Shawarma/meat item matching."""
        norm = normalize_arabic_text(text or "")
        if not norm:
            return ""
        return re.sub(r"(?<![\u0600-\u06FF])(ال)?لحمه(?![\u0600-\u06FF])", r"\1لحم", norm)

    @staticmethod
    def _extract_size_hint_from_phrase(text: str) -> Optional[str]:
        """Extract canonical size cue ('كبير', 'وسط', 'صغير', 'دبل', 'سنجل') from an Arabic/English phrase."""
        if not text:
            return None
        norm = normalize_arabic_text(text.lower())
        tokens = set(norm.split())
        if tokens & {"كبير", "كبيره", "لارج", "large", "عائلي", "عائليه"}:
            return "كبير"
        if tokens & {"وسط", "متوسط", "متوسطه", "ميديم", "medium"}:
            return "وسط"
        if tokens & {"صغير", "صغيره", "سمول", "small"}:
            return "صغير"
        if tokens & {"دبل", "دوبل", "double"}:
            return "دبل"
        if tokens & {"سنجل", "سينجل", "single"}:
            return "سنجل"
        return None

    def _conversation_has_customer_food_items(self, messages: list) -> bool:
        """Return True if any user message in conversation history mentions a dish or food item."""
        if not messages:
            return False
        food_cues = (
            "شاورما", "صاروخ", "فته", "ميكس", "زنجر", "شيش", "فرخه", "كفته",
            "بطاطس", "موتزاريلا", "ثوميه", "حمص", "بيبسي", "كولا", "سفن", "ميرندا",
            "عصير", "ليموناضه", "مياه", "كنافه", "بسبوسه", "برجر", "بيتزا", "سوشي", "رامن",
        )
        menu_norms = [
            self._normalize_dish_matching_text(it.get("name", ""))
            for it in (self._cached_menu_items or [])
            if it.get("name")
        ]
        for msg in messages:
            if msg.get("role") != "user" or not msg.get("content"):
                continue
            raw = str(msg["content"])
            if "?" in raw or "؟" in raw:
                continue
            norm = self._normalize_dish_matching_text(raw)
            if any(cue in norm for cue in food_cues):
                return True
            if any(mn and mn in norm for mn in menu_norms):
                return True
        return False

    async def _extract_unregistered_items_deterministically(
        self, messages: list, assistant_reply: str = ""
    ) -> list[dict]:
        """Fallback deterministic multi-item extractor across customer turns (and declarative assistant summary if needed)."""
        await self._ensure_menu_cache()
        stt_norm_fn = getattr(arabic_speech_normalizer, "normalize_stt_transcript", None)

        split_conj_re = re.compile(
            r"[،,;؛.\n]+|\s+و\s*(?=(?:واحد[ةه]?|اتنين|اثنين|تلات[ةه]?|ثلاث[ةه]?|اربع[ةه]?|أربع[ةه]?|"
            r"خمس[ةه]?|ست[ةه]?|سبع[ةه]?|تمان|ثمان|تسع[ةه]?|عشر[ةه]?|\d+|"
            r"شاورما|صاروخ|ساندوتش|وجب[ةه]|فت[ةه]|بوكس|برجر|بيتزا|بطاطس|بيبسي|كولا|سفن|ميرندا|"
            r"عصير|ليموناض[ةه]|مياه|كناف[ةه]|بسبوس[ةه]|علب[ةه]|حمص|زنجر|شيش|نصف|ربع|ميكس|كومبو|فانتا|شويبس|سبرايت))"
        )
        filler_tokens = {
            "انا", "احنا", "عاوز", "عايز", "عاوزه", "عايزه", "اريد", "نريد", "محتاج", "حابب",
            "ممكن", "لو", "سمحت", "من", "فضلك", "هات", "اعطني", "ضيف", "اضف", "زود",
            "سجلت", "لكم", "لك", "تم", "تسجيل", "تمت", "اضافه", "اضفت", "طلبكم", "هو", "اوكد",
            "واحد", "واحده", "اتنين", "اثنين", "اتنان", "تنين", "جوز",
            "تلاته", "ثلاثه", "تلات", "ثلاث", "تلت",
            "اربعه", "اربع", "خمسه", "خمس", "سته", "ست", "سبعه", "سبع",
            "تمانيه", "ثمانيه", "تمن", "ثمان", "تسعه", "تسع", "عشره", "عشر",
            "وجبه", "وجبات", "ساندوتش", "ساندوتشات", "طلب", "الطلب", "اوردر", "الاوردر",
            "حجم", "مقاس", "كبير", "كبيره", "وسط", "متوسط", "متوسطه", "صغير", "صغيره",
            "لارج", "ميديم", "سمول", "large", "medium", "small", "دبل", "سنجل",
            "هاخذ", "هتاخذ", "هاخد", "هناخد", "لها", "ليها", "لهم", "ليهم", "كلهم", "خليهم", "الكل",
            "استلام", "استلم", "الفرع", "المطعم", "توصيل", "دليفري", "ديليفري",
            "نعم", "ايوه", "تمام", "اه", "اكد", "تاكيد", "خلاص", "شكرا", "لا",
        }

        def _parse_utterance(raw_text: str) -> tuple[list[dict], Optional[str]]:
            repaired = stt_norm_fn(raw_text) if callable(stt_norm_fn) else raw_text
            utterance_size = self._extract_size_hint_from_phrase(repaired)
            parsed_clauses: list[dict] = []
            for raw_chunk in split_conj_re.split(repaired):
                chunk = raw_chunk.strip()
                if not chunk or "?" in chunk or "؟" in chunk:
                    continue
                norm_chunk = self._normalize_dish_matching_text(chunk)
                if not norm_chunk or norm_chunk.startswith(("هل ", "ام ", "ما هي", "كم ")):
                    continue
                if any(q in norm_chunk for q in ("بكام", "كم سعر", "عندكم ايه", "هل تودون", "هل ترغبون", "هل تفضلون")):
                    continue
                chunk_size = self._extract_size_hint_from_phrase(chunk)
                if chunk_size and not utterance_size:
                    utterance_size = chunk_size
                core_words = [
                    w for w in norm_chunk.translate(_ARABIC_DIGITS_MAP).split()
                    if w not in filler_tokens and not w.isdigit()
                ]
                if not core_words:
                    continue
                qty = _extract_quantity_from_text(chunk)
                parsed_clauses.append({
                    "core_query": " ".join(core_words),
                    "raw_chunk": chunk,
                    "qty": qty,
                    "size": chunk_size,
                })
            return parsed_clauses, utterance_size

        user_texts = [
            str(m["content"])
            for m in messages
            if m.get("role") == "user" and m.get("content")
        ]

        global_size_hint: Optional[str] = None
        turn_clauses: list[tuple[list[dict], Optional[str]]] = []
        for ut in user_texts:
            clauses, u_size = _parse_utterance(ut)
            if u_size and not clauses:
                global_size_hint = u_size
            turn_clauses.append((clauses, u_size))

        # Also pick up explicit size stated in declarative assistant summary when caller gave global size
        if not global_size_hint and assistant_reply:
            decl_parts = [
                p.strip()
                for p in re.split(r"[.!?؟\n؛]+", assistant_reply)
                if p.strip() and "؟" not in p and "?" not in p and not normalize_arabic_text(p).startswith("هل ")
            ]
            if decl_parts:
                global_size_hint = self._extract_size_hint_from_phrase(decl_parts[0])

        flat_candidates: list[dict] = []
        for clauses, u_size in turn_clauses:
            for cl in clauses:
                flat_candidates.append({
                    "query": cl["core_query"],
                    "raw_chunk": cl.get("raw_chunk", ""),
                    "qty": cl["qty"],
                    "size": cl["size"] or u_size or global_size_hint,
                })

        # If customer turns yielded 0 items (e.g. synthetic single-turn stream test), parse non-question assistant summary
        if not flat_candidates and assistant_reply:
            for sent in re.split(r"[.!?؟\n؛]+", assistant_reply):
                sent_s = sent.strip()
                if not sent_s or "؟" in sent_s or "?" in sent_s:
                    continue
                norm_s = normalize_arabic_text(sent_s)
                if norm_s.startswith(("هل ", "ام ")):
                    continue
                clauses, u_size = _parse_utterance(sent_s)
                for cl in clauses:
                    flat_candidates.append({
                        "query": cl["core_query"],
                        "qty": cl["qty"],
                        "size": cl["size"] or u_size or global_size_hint,
                    })

        # Drop ambiguous Turn-0 bare "شاورما" if specific shawarma varieties ("شاورما فراخ"/"شاورما لحم"/"ميكس") follow
        has_specific_shawarma = any(
            c["query"] != "شاورما" and ("شاورما" in c["query"] or "ميكس" in c["query"])
            for c in flat_candidates
        )
        if has_specific_shawarma:
            flat_candidates = [c for c in flat_candidates if c["query"] != "شاورما"]

        resolved_by_id: dict[str, dict] = {}
        ordered_ids: list[str] = []
        for cand in flat_candidates:
            menu_it = await self._resolve_menu_item(cand["query"], requested_size=cand["size"])
            if not menu_it or not menu_it.get("is_available", True):
                continue
            mid = str(menu_it["id"])
            resolved_sz = self._resolve_size_variant(cand["size"], menu_it.get("size_variants")) if cand["size"] else None
            entry: dict = {
                "item_name": menu_it["name"],
                "quantity": max(1, int(cand["qty"] or 1)),
            }
            if resolved_sz:
                entry["size"] = resolved_sz
            chunk_notes = self._extract_spoken_item_notes(cand.get("raw_chunk", ""), item_name=menu_it["name"])
            if chunk_notes:
                entry["modifiers"] = chunk_notes
            if mid not in resolved_by_id:
                ordered_ids.append(mid)
            resolved_by_id[mid] = entry

        return [resolved_by_id[mid] for mid in ordered_ids]

    async def _reconcile_unregistered_items_after_llm(
        self,
        user_message: str,
        assistant_reply: str,
        messages: list,
        state: dict,
    ) -> list[dict]:
        """Auto-recover unregistered order items when DB cart has 0 items but LLM claimed registration or empty confirm failed."""
        has_db_items = False
        if self.current_order_id:
            try:
                cur_ord = await self._refresh_order_in_session(self.current_order_id)
                has_db_items = bool(cur_ord and getattr(cur_ord, "items", None) and len(cur_ord.items) > 0)
            except Exception:
                has_db_items = False
        if has_db_items:
            return []

        if any(tc.get("name") in ("escalate_to_human", "request_order_cancellation") for tc in self.last_tool_calls):
            return []

        ran_add_item = any(
            tc.get("name") == "add_order_item"
            and isinstance(tc.get("result"), dict)
            and tc["result"].get("success")
            for tc in self.last_tool_calls
        )
        confirm_failed_empty = any(
            tc.get("name") == "confirm_and_submit_order"
            and isinstance(tc.get("result"), dict)
            and str(tc["result"].get("error", "")) in ("No active order to confirm", "Cannot confirm an empty order")
            for tc in self.last_tool_calls
        )

        has_history_food = self._conversation_has_customer_food_items(messages)
        norm_reply = normalize_arabic_text((assistant_reply or "").lower())
        norm_for_claim = norm_reply
        if not has_history_food:
            for non_item_phrase in (
                "سجلت عنوان التوصيل",
                "تم تسجيل الطلب استلاما",
                "تم تسجيل الطلب توصيلا",
                "تم تسجيل طلبكم لتحويل",
            ):
                norm_for_claim = norm_for_claim.replace(non_item_phrase, "")

        claim_keywords = tuple(
            normalize_arabic_text(k)
            for k in (
                "سجلت",
                "تم تسجيل",
                "تمت إضافة",
                "أضفت",
                "أؤكد لكم الطلب",
                "طلبكم هو",
                "الإجمالي",
            )
        )
        # Also include literal hamza-on-waw spelling in case a caller/test checks pre-transliteration
        trigger_a = (not ran_add_item) and (
            any(k in norm_for_claim for k in claim_keywords) or "اؤكد لكم الطلب" in (assistant_reply or "")
        )
        trigger_b = confirm_failed_empty and has_history_food

        if not (trigger_a or trigger_b):
            return []

        logger.warning(
            "Unregistered items detected (trigger_a=%s, trigger_b=%s) with 0 DB items on call %s; running auto-recovery.",
            trigger_a,
            trigger_b,
            self.call_id,
        )

        recovery_tools = [
            t
            for t in ACTIVE_VOICE_TOOLS
            if t.get("function", {}).get("name") in ("add_order_item", "set_order_fulfillment")
        ]
        recovery_alert = {
            "role": "system",
            "content": (
                "تنبيه النظام: الفاتورة الفعلية فارغة حالياً (0 أصناف)! "
                "استدعِ add_order_item الآن لكل صنف محدد وكميته ومقاسه ذكره العميل في المحادثة لتسجيله في الفاتورة فوراً."
            ),
        }

        recovered_raw_calls: list[dict] = []
        if self.has_real_key and recovery_tools:
            try:
                ctx_source = list(messages)
                if assistant_reply and not confirm_failed_empty:
                    ctx_source = ctx_source + [{"role": "assistant", "content": assistant_reply}]
                rag_messages = await self._augment_messages_with_rag(ctx_source, max_recent=16)
                rec_messages = rag_messages + [recovery_alert]
                active_model = settings.active_model()
                provider_name = settings.active_provider()
                rec_kwargs = {
                    "model": active_model,
                    "messages": rec_messages,
                    "tools": recovery_tools,
                    "tool_choice": "required",
                    "temperature": 0.0,
                    "max_tokens": 240,
                    "stream": False,
                }
                try:
                    rec_resp = await self.client.chat.completions.create(**rec_kwargs)
                except Exception as primary_err:
                    fallback_model = "openai/gpt-oss-20b"
                    if provider_name == "groq" and active_model != fallback_model:
                        logger.warning(
                            "Recovery model %s failed (%s); failing over to %s",
                            active_model,
                            primary_err,
                            fallback_model,
                        )
                        rec_kwargs["model"] = fallback_model
                        rec_resp = await self.client.chat.completions.create(**rec_kwargs)
                    else:
                        raise
                rec_msg = rec_resp.choices[0].message if rec_resp and getattr(rec_resp, "choices", None) else None
                if rec_msg and getattr(rec_msg, "tool_calls", None):
                    for tc in rec_msg.tool_calls:
                        fn_name = getattr(tc.function, "name", "")
                        if fn_name not in ("add_order_item", "set_order_fulfillment"):
                            continue
                        try:
                            fn_args = json.loads(tc.function.arguments or "{}")
                        except Exception:
                            fn_args = {}
                        recovered_raw_calls.append({
                            "id": getattr(tc, "id", None) or f"rec_{uuid4().hex[:8]}",
                            "name": fn_name,
                            "args": fn_args,
                        })
            except Exception as rec_err:
                logger.warning("LLM tool-recovery call failed (%s); falling back to deterministic item recovery.", rec_err)

        if not any(c["name"] == "add_order_item" for c in recovered_raw_calls):
            det_items = await self._extract_unregistered_items_deterministically(messages, assistant_reply)
            for det_args in det_items:
                recovered_raw_calls.append({
                    "id": f"det_{uuid4().hex[:8]}",
                    "name": "add_order_item",
                    "args": det_args,
                })

        executed_records: list[dict] = []

        async def _run_and_record_batch(batch: list[dict]) -> int:
            if not batch:
                return 0
            messages.append({
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": rc["id"],
                        "type": "function",
                        "function": {
                            "name": rc["name"],
                            "arguments": json.dumps(rc["args"], ensure_ascii=False),
                        },
                    }
                    for rc in batch
                ],
            })
            added_ok = 0
            for rc in batch:
                t_name = rc["name"]
                t_args = rc["args"]
                t_res = await self._execute_tool(t_name, t_args, state)
                if t_name == "add_order_item" and isinstance(t_res, dict) and t_res.get("success"):
                    added_ok += 1
                entry = {"name": t_name, "args": t_args, "result": t_res}
                self.last_tool_calls.append(entry)
                executed_records.append(entry)
                await self._log_turn(
                    "tool",
                    str(t_res),
                    tool_name=t_name,
                    tool_args=t_args,
                    tool_result=t_res,
                    state=state,
                )
                messages.append({
                    "role": "tool",
                    "tool_call_id": rc["id"],
                    "content": self._compact_tool_result_for_llm(t_res),
                })
            return added_ok

        added_count = await _run_and_record_batch(recovered_raw_calls)
        if added_count == 0 and any(c["id"].startswith("rec_") for c in recovered_raw_calls):
            # LLM recovery returned unresolvable item names -> run deterministic fallback
            det_items = await self._extract_unregistered_items_deterministically(messages, assistant_reply)
            det_batch = [
                {"id": f"det_{uuid4().hex[:8]}", "name": "add_order_item", "args": det_args}
                for det_args in det_items
            ]
            added_count += await _run_and_record_batch(det_batch)

        if self.current_order_id:
            state["current_order_id"] = str(self.current_order_id)
            # Recover pickup/delivery from earlier user turns if fulfillment wasn't marked yet
            if not state.get("fulfillment_confirmed"):
                stt_norm_fn = getattr(arabic_speech_normalizer, "normalize_stt_transcript", None)
                for m in messages:
                    if m.get("role") == "user" and m.get("content"):
                        u_txt = str(m["content"])
                        if callable(stt_norm_fn):
                            u_txt = stt_norm_fn(u_txt)
                        await self._apply_extracted_fulfillment(u_txt, state)
            elif state.get("order_type") in ("pickup", "delivery"):
                try:
                    await self.order_engine.update_fulfillment(
                        self.current_order_id,
                        self.tenant_id,
                        order_type=state["order_type"],
                        delivery_address=state.get("delivery_address") or "",
                    )
                except Exception:
                    pass

        # Case (b): If confirm_and_submit_order had failed only because cart was empty, re-run confirmation immediately!
        if trigger_b and added_count > 0 and self.current_order_id:
            fulfillment_ready = bool(state.get("fulfillment_confirmed")) and (
                state.get("order_type") == "pickup"
                or (
                    bool(state.get("delivery_address"))
                    and bool(state.get("address_confirmed_by_user"))
                    and not bool(state.get("awaiting_address_verification"))
                )
            )
            if fulfillment_ready:
                c_args = {
                    "payment_method": "PAY_AT_PICKUP",
                    "order_type": state.get("order_type") or "pickup",
                    "delivery_address": state.get("delivery_address"),
                }
                c_id = f"rec_confirm_{uuid4().hex[:8]}"
                c_res = await self._tool_confirm_and_submit(
                    "PAY_AT_PICKUP",
                    order_type=c_args["order_type"],
                    delivery_address=c_args["delivery_address"],
                    state=state,
                )
                messages.append({
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [
                        {
                            "id": c_id,
                            "type": "function",
                            "function": {
                                "name": "confirm_and_submit_order",
                                "arguments": json.dumps(c_args, ensure_ascii=False),
                            },
                        }
                    ],
                })
                messages.append({
                    "role": "tool",
                    "tool_call_id": c_id,
                    "content": self._compact_tool_result_for_llm(c_res),
                })
                c_entry: dict = {"name": "confirm_and_submit_order", "args": c_args, "result": c_res}
                if c_res.get("success"):
                    order_num = c_res.get("order_number", "")
                    total_val = float(c_res.get("total", 0.0) or 0.0)
                    deliv_fee = float(c_res.get("delivery_fee", 0.0) or 0.0)
                    deliv_note = (
                        f" شاملة رسوم التوصيل {deliv_fee:g} جنيه"
                        if c_res.get("order_type") == "delivery" and deliv_fee > 0
                        else ""
                    )
                    c_entry["override_reply"] = (
                        f"تم تأكيد طلبكم رقم #{order_num} وإرساله إلى المطبخ. "
                        f"الإجمالي {total_val:g} جنيه{deliv_note} والدفع عند الاستلام. بالعافية والهناء!"
                    )
                self.last_tool_calls.append(c_entry)
                executed_records.append(c_entry)
                await self._log_turn(
                    "tool",
                    str(c_res),
                    tool_name="confirm_and_submit_order",
                    tool_args=c_args,
                    tool_result=c_res,
                    state=state,
                )
            elif executed_records:
                executed_records[-1]["override_reply"] = (
                    "تم تسجيل أصناف طلبكم في الفاتورة. قبل إرسال الطلب إلى المطبخ، هل تفضلون الاستلام من المطعم أم خدمة التوصيل؟"
                )

        return executed_records

    async def _reconcile_confirmation_after_llm(
        self,
        user_message: str,
        reply_text: str,
        fulfillment_detected: bool,
        state: dict,
    ) -> Optional[dict]:
        """Enforce server-side order confirmation if caller requested or LLM claimed confirmation while still DRAFT."""
        if not self.current_order_id:
            return None
        if any(tc.get("name") in ("request_order_cancellation", "escalate_to_human") for tc in self.last_tool_calls):
            return None
        if self._is_addon_decline_message(user_message, state) and not state.get("fulfillment_confirmed"):
            return None

        try:
            cur_order = await self.order_engine.get_order(self.current_order_id, self.tenant_id)
        except Exception:
            return None

        if not cur_order or not hasattr(cur_order, "status") or not isinstance(cur_order.status, OrderStatus):
            return None
        if cur_order.status not in (OrderStatus.DRAFT, OrderStatus.PENDING_CONFIRMATION):
            return None
        if not getattr(cur_order, "items", None):
            return None

        wants_confirm = (
            self._is_explicit_confirm_message(user_message, fulfillment_detected)
            or self._llm_claimed_confirmation(reply_text)
            or (fulfillment_detected and bool(state.get("awaiting_fulfillment_for_confirm")))
        )
        if not wants_confirm:
            return None

        args = {
            "payment_method": "PAY_AT_PICKUP",
            "order_type": state.get("order_type") if state.get("fulfillment_confirmed") else None,
            "delivery_address": state.get("delivery_address") if state.get("fulfillment_confirmed") else None,
        }
        res = await self._tool_confirm_and_submit(
            "PAY_AT_PICKUP",
            order_type=args["order_type"],
            delivery_address=args["delivery_address"],
            state=state,
        )
        self.last_tool_calls.append({"name": "confirm_and_submit_order", "args": args, "result": res})
        await self._log_turn("tool", str(res), tool_name="confirm_and_submit_order", tool_args=args, tool_result=res, state=state)

        if res.get("success"):
            state["awaiting_fulfillment_for_confirm"] = False
            state["awaiting_delivery_address"] = False
            state["awaiting_address_verification"] = False
            state["address_confirmed_by_user"] = True
            return {"status": "confirmed", "args": args, "result": res}

        if res.get("needs_address_confirmation"):
            addr = res.get("delivery_address", state.get("delivery_address", ""))
            override = f"للتأكيد قبل إرسال الطلب، عنوان التوصيل المسجل هو: {addr}. هل هذا العنوان صحيح؟"
            return {"status": "needs_fulfillment", "args": args, "result": res, "override_reply": override}

        if res.get("needs_delivery_address"):
            override = "بكل سرور، قبل تأكيد الطلب وإرساله إلى المطبخ، ما هو عنوان التوصيل بالتفصيل، شاملاً المنطقة واسم الشارع وأقرب علامة مميزة؟"
            return {"status": "needs_fulfillment", "args": args, "result": res, "override_reply": override}

        if res.get("needs_fulfillment_info"):
            override = "بكل سرور، ولكن قبل إرسال الطلب إلى المطبخ، هل تفضلون الاستلام من المطعم أم التوصيل؟ وإذا كان توصيلاً، يرجى ذكر العنوان بالتفصيل."
            return {"status": "needs_fulfillment", "args": args, "result": res, "override_reply": override}

        return None

    async def _process_fallback_turn(self, user_message: str, state: dict, messages: list, start_time: float) -> str:
        """Deterministic tool-calling fallback in Modern Standard Arabic."""
        lower = user_message.lower()
        clean = re.sub(r'[^\w\s\u0600-\u06FF]', ' ', lower).strip()
        clean_words = set(clean.split())
        ai_response = ""

        # Check if draft exists
        if not self.current_order_id:
            draft_res = await self._tool_create_order_draft(customer_name="Phone Caller", order_type="pickup", state=state)
            self.last_tool_calls.append({"name": "create_order_draft", "args": {"order_type": "pickup"}, "result": draft_res})

        await self._ensure_menu_cache()
        fulfillment_detected, f_type, f_addr = await self._apply_extracted_fulfillment(user_message, state)
        if fulfillment_detected:
            self.last_tool_calls.append({
                "name": "set_order_fulfillment",
                "args": {"order_type": f_type, "delivery_address": f_addr},
                "result": {"success": True, "order_type": f_type, "delivery_address": f_addr or ""},
            })

        explicit_confirm = self._is_explicit_confirm_message(user_message, fulfillment_detected)
        is_addon_decline = self._is_addon_decline_message(user_message, state)
        is_addr_pending = bool(
            state.get("awaiting_address_verification")
            or state.get("pending_partial_address")
            or state.get("just_captured_partial")
            or state.get("just_captured_address")
        )

        # 1. Human escalation / staff handoff (checked first so greetings like 'ألو عايز موظف' escalate properly)
        rest_info = await self._get_restaurant_data()
        r_name = rest_info.get("name", "مطعمنا")

        if bool(clean_words & {"human", "manager", "operator", "staff", "supervisor", "agent", "مدير", "المدير", "موظف", "الموظف", "حد"}) or any(w in lower for w in ["real person", "speak to someone", "speak with someone", "شخص حقيقي", "حد بجد", "عايز بني ادم", "موظف", "مدير", "human"]):
            esc_res = await self._tool_escalate(reason=user_message, priority="HIGH")
            self.last_tool_calls.append({
                "name": "escalate_to_human",
                "args": {"reason": user_message, "priority": "HIGH"},
                "result": esc_res,
            })
            ai_response = "حاضر، تم تسجيل طلبكم لتحويل المتابعة إلى مسؤول الصالة وسيتواصل معكم فوراً."

        # 2. Greetings and pleasantries
        elif any(w in lower or w in clean for w in ["how are you", "how's it going", "hows it going", "how are you doing", "ازيك", "ازي حضرتك", "عامل ايه", "اخبارك", "كيفك", "شخبارك", "كيف حالك"]):
            ai_response = f"بخير والحمد لله، شكراً لسؤالكم! معكم المساعد الصوتي الذكي من فويس داين في {r_name}، تفضلوا بطلبكم."

        elif any(w in lower or w in clean for w in ["who are you", "what is your name", "what's your name", "who am i speaking", "what are you", "اسمك ايه", "مين معايا", "مين بيكلمني", "انت مين", "من انت", "مين معي", "شو اسمك"]):
            ai_response = f"أنا المساعد الصوتي الذكي من فويس داين في {r_name}! أساعدكم في تسجيل طلباتكم للاستلام أو التوصيل والإجابة عن القائمة والأسعار. بماذا تودون البدء؟"

        elif bool(clean_words & {"hi", "hello", "hey", "howdy", "الو", "ألو", "مرحبا", "سلام", "هلا", "اهلين", "صباحو"}) or any(w in lower for w in ["good morning", "good evening", "good afternoon", "السلام عليكم", "صباح الخير", "مساء الخير"]):
            ai_response = f"أهلاً بكم في {r_name}! يسعدني خدمتكم اليوم، تفضلوا بطلبكم."

        elif not is_addon_decline and (bool(clean_words & {"thanks", "thank"}) or any(w in lower for w in ["thank you", "appreciate it", "شكرا", "تسلم", "يعطيك العافية", "ربنا يخليك", "كتر خيرك", "شكراً"])):
            ai_response = "عفواً، يسعدني دائماً خدمتكم! هل تودون إضافة أي صنف آخر أم نؤكد الطلب؟"

        # 3. Unclear / single syllable noise
        elif not fulfillment_detected and not explicit_confirm and not is_addon_decline and not is_addr_pending and (
            len(lower.strip()) <= 3 or lower.strip() in ["she", "see", "um", "uh", "hmm", "huh", "pardon", "what?", "ايه", "ها", "شو", "ايش"]
        ):
            ai_response = "عذراً، الصوت لم يكن واضحاً. هل يمكنكم إعادة ما تودون طلبه أو ترشيح أشهر الأطباق لكم؟"

        # 3.1 Reorder Returning Customer's Usual
        elif any(w in lower for w in ["my usual", "the usual", "order my usual", "نفس العادة", "طلبي المعتاد", "الأوردر المعتاد", "زي كل مرة"]):
            caller_ctx = state.get("caller_context")
            fav = caller_ctx.get("favorite_item") if caller_ctx else None
            if fav:
                add_res = await self._tool_add_order_item({"item_name": fav, "quantity": 1})
                self.last_tool_calls.append({"name": "add_order_item", "args": {"item_name": fav, "quantity": 1}, "result": add_res})
                if state.get("fulfillment_confirmed"):
                    ai_response = f"بكل سرور، تمت إضافة وجبتكم المعتادة {fav} إلى الطلب. هل تودون إضافة أي صنف آخر أم نؤكد الطلب؟"
                else:
                    ai_response = f"بكل سرور، تمت إضافة وجبتكم المعتادة {fav} إلى الطلب. هل تفضلون الاستلام من المطعم أم التوصيل؟"
            else:
                ai_response = "بكل سرور، يرجى ذكر اسم الصنف المعتاد الذي تودون طلبه اليوم."

        # 3.5 Allergen & ingredient inquiry (Grounding & Limitation Disclaimer - Feature 19)
        elif any(w in lower for w in [
            "حساسية", "حساسيه", "حساس", "allergy", "allergic", "allergens",
            "سمسم", "مكسرات", "فول سوداني", "سوداني", "جلوتين", "ألبان", "البان",
            "لاكتوز", "بيض", "سمك", "جمبري", "sesame", "nuts", "gluten", "peanut", "dairy"
        ]) or any(k in lower for k in ["عندي حساسية", "فيه حساسية", "مسببات الحساسية"]):
            esc_res = await self._tool_escalate(reason=f"Allergen inquiry: {user_message}", priority="HIGH")
            self.last_tool_calls.append({
                "name": "escalate_to_human",
                "args": {"reason": user_message, "priority": "HIGH"},
                "result": esc_res,
            })

            resolved_item = None
            try:
                menu_data = await self.menu_service.get_full_menu(self.restaurant_id, self.tenant_id)
                all_menu_items = []
                for m in menu_data.get("menus", []):
                    for cat in m.get("categories", []):
                        for it in cat.get("items", []):
                            all_menu_items.append(it)

                for it in all_menu_items:
                    it_name_lower = it["name"].lower()
                    if it_name_lower in lower or any(kw in lower for kw in it_name_lower.split() if len(kw) >= 4):
                        resolved_item = it
                        break
            except Exception:
                pass

            AR_ALLERGENS = {
                "gluten": "الجلوتين",
                "dairy": "منتجات الألبان",
                "nuts": "المكسرات",
                "peanuts": "الفول السوداني",
                "sesame": "السمسم",
                "eggs": "البيض",
                "soy": "الصويا",
                "fish": "الأسماك",
                "shellfish": "القشريات",
            }

            if resolved_item:
                item_name = resolved_item["name"]
                item_allergens = resolved_item.get("allergens", []) or []
                if item_allergens:
                    allergens_str = " و".join(AR_ALLERGENS.get(a.lower(), a) for a in item_allergens)
                    ai_response = (
                        f"بخصوص {item_name}، يوضح النظام أنه يحتوي على {allergens_str}. "
                        "وحفاظاً على سلامتكم، لا يضمن النظام خلو الوجبة تماماً من أي آثار أخرى غير مسجلة أو التلوث التبادلي؛ "
                        "لذا حولت استفساركم فوراً إلى مسؤول الصالة لمراجعته."
                    )
                else:
                    ai_response = (
                        f"بخصوص {item_name}، لا توجد مسببات حساسية مسجلة له في النظام، ولكن حفاظاً على سلامتكم "
                        "لا نضمن خلوه تماماً من أي آثار أخرى غير مسجلة في المطبخ؛ حولت استفساركم فوراً إلى مسؤول الصالة لمراجعته."
                    )
            else:
                ai_response = (
                    "حفاظاً على سلامتكم، يوضح النظام مسببات الحساسية الأساسية المسجلة فقط ولا نضمن خلو الوجبة تماماً "
                    "من أي آثار أخرى في المطبخ؛ سأحول استفساركم فوراً إلى مسؤول الصالة لمراجعته."
                )

        # 3.9 Fast-path fulfillment, address read-back/verification, partial clarification, & upsell decline
        elif (
            is_addr_pending
            or is_addon_decline
            or fulfillment_detected
        ) and not self._has_open_inquiry_or_food_intent(user_message, fulfillment_detected, f_type, f_addr):
            fast_fallback = await self._try_fast_fulfillment_or_confirm(
                user_message, fulfillment_detected, f_type, f_addr, state
            )
            if fast_fallback:
                ai_response = fast_fallback
            else:
                ai_response = "بكل سرور، هل تفضلون استلام الطلب من المطعم أم خدمة التوصيل؟"

        # 4. Check for order confirmation (enforces pickup vs delivery + verified address before confirming)
        elif explicit_confirm or (fulfillment_detected and state.get("awaiting_fulfillment_for_confirm")):
            has_items = False
            if self.current_order_id:
                cur_ord = await self.order_engine.get_order(self.current_order_id, self.tenant_id)
                has_items = bool(cur_ord and getattr(cur_ord, "items", None))

            if not has_items:
                ai_response = "عذراً، لم يتم إضافة أي أصناف إلى الطلب بعد لتأكيده. ماذا تودون طلبه من القائمة؟"
            elif state.get("order_type") == "delivery" and not state.get("delivery_address"):
                state["awaiting_delivery_address"] = True
                state["awaiting_fulfillment_for_confirm"] = True
                ai_response = "حاضر، تم تسجيل الطلب توصيلاً. يرجى ذكر عنوان التوصيل بالتفصيل لكتابته في الفاتورة قبل تأكيد الطلب."
            elif not state.get("fulfillment_confirmed"):
                state["awaiting_fulfillment_for_confirm"] = True
                ai_response = "بكل سرور، ولكن قبل إرسال الطلب إلى المطبخ، هل تفضلون الاستلام من المطعم أم التوصيل؟ وإذا كان توصيلاً، يرجى ذكر العنوان بالتفصيل."
            else:
                res = await self._tool_confirm_and_submit(
                    "PAY_AT_PICKUP",
                    order_type=state.get("order_type"),
                    delivery_address=state.get("delivery_address"),
                    state=state,
                )
                self.last_tool_calls.append({
                    "name": "confirm_and_submit_order",
                    "args": {
                        "payment_method": "PAY_AT_PICKUP",
                        "order_type": state.get("order_type"),
                        "delivery_address": state.get("delivery_address"),
                    },
                    "result": res,
                })
                if res.get("success"):
                    state["awaiting_fulfillment_for_confirm"] = False
                    state["awaiting_delivery_address"] = False
                    order_num = res["order_number"]
                    total = res.get("total", 0.0)
                    if state.get("order_type") == "delivery" and state.get("delivery_address"):
                        ai_response = (
                            f"تم تسجيل عنوان التوصيل في {state['delivery_address']}، "
                            f"وتأكيد طلبكم رقم #{order_num} وإرساله إلى المطبخ. الإجمالي {total:g} جنيه عند الاستلام، بالعافية والهناء!"
                        )
                    else:
                        ai_response = (
                            f"تم تسجيل الطلب استلاماً من المطعم، "
                            f"وتأكيده برقم #{order_num} وإرساله إلى المطبخ. الإجمالي {total:g} جنيه عند الاستلام، بالعافية والهناء!"
                        )
                else:
                    ai_response = "عذراً، لم يتم إضافة أي أصناف إلى الطلب بعد لتأكيده. ماذا تودون طلبه من القائمة؟"

        # 5. Check for menu recommendations, item details/notes, or semantic food inquiries via Menu RAG
        elif any(w in lower for w in [
            "recommend", "popular", "special", "what do you have", "what's good", "tell me the menu",
            "what can i order", "options", "menu", "details", "ingredients",
            "المنيو", "قائمة", "شو عندكم", "عندكم ايه", "إيه المنيو", "ايه المنيو",
            "احسن حاجة", "بترشح", "ترشح", "تنصح", "مشروبات", "مقبلات", "حلويات",
            "تفاصيل", "مكونات", "عبارة عن", "عباره عن", "يكفي", "تكفي", "بتتقدم", "يقدم مع",
        ]):
            rag_hits = await self.menu_service.search_menu_items(
                self.restaurant_id, self.tenant_id, user_message, top_k=3
            )
            self.last_tool_calls.append({
                "name": "search_menu",
                "args": {"query": user_message},
                "result": {"results": rag_hits, "count": len(rag_hits)},
            })
            if rag_hits:
                top_hit = rag_hits[0]
                is_specific_detail = any(
                    k in lower for k in ("تفاصيل", "مكونات", "عبارة عن", "عباره عن", "يكفي", "تكفي", "بتتقدم", "يقدم مع")
                )
                if is_specific_detail and (top_hit.get("ai_notes") or top_hit.get("description")):
                    note_txt = top_hit.get("ai_notes") or top_hit.get("description")
                    ai_response = (
                        f"بخصوص {top_hit['name']} بسعر {float(top_hit.get('base_price', 0.0)):g} جنيه: "
                        f"{note_txt} هل تودون إضافته إلى طلبكم؟"
                    )
                else:
                    parts = []
                    for it in rag_hits[:3]:
                        note_part = f" ({it['ai_notes']})" if it.get("ai_notes") else ""
                        parts.append(f"{it['name']} بسعر {float(it.get('base_price', 0.0)):g} جنيه{note_part}")
                    recs = "، و".join(parts)
                    ai_response = sanitize_spoken_text(f"نرشح لكم من قائمة {r_name}: {recs}. ماذا تودون طلبه؟")
            else:
                ai_response = "لدينا تشكيلة متميزة من الشاورما والمشويات والمقبلات والمشروبات، ماذا تودون طلبه؟"

        # 6. Check for totals / how much
        elif any(w in lower for w in ["how much", "total", "check total", "price", "كم الحساب", "المجموع", "كم السعر", "السعر", "الحساب كام", "كام الحساب", "الإجمالي كام"]):
            tot_res = await self._tool_calculate_total()
            self.last_tool_calls.append({"name": "calculate_order_total", "args": {}, "result": tot_res})
            sub = float(tot_res.get("subtotal", 0.0) or 0.0)
            tax = float(tot_res.get("tax_amount", tot_res.get("tax", 0.0)) or 0.0)
            deliv = float(tot_res.get("delivery_fee", 0.0) or 0.0)
            tot = float(tot_res.get("total", 0.0) or 0.0)
            deliv_part = f" ورسوم التوصيل {deliv:g} جنيه" if state.get("order_type") == "delivery" and deliv > 0 else ""
            if state.get("fulfillment_confirmed"):
                ai_response = f"قيمة الأصناف {sub:g} جنيه والضريبة {tax:g} جنيه{deliv_part}، ليكون الإجمالي {tot:g} جنيه. هل نؤكد الطلب الآن؟"
            else:
                ai_response = f"قيمة الأصناف {sub:g} جنيه والضريبة {tax:g} جنيه{deliv_part}، ليكون الإجمالي {tot:g} جنيه. هل تفضلون الاستلام من المطعم أم التوصيل؟"

        # 7. Check for hours / address
        elif any(w in lower for w in ["hours", "open", "close", "time", "مواعيد", "ساعات العمل", "متى تفتحون", "بتفتحوا امتى", "شغالين لحد امتى"]):
            hrs_res = await self._tool_get_restaurant_hours()
            self.last_tool_calls.append({"name": "get_restaurant_hours", "args": {}, "result": hrs_res})
            ai_response = f"يعمل {r_name} يومياً من الساعة الحادية عشرة صباحاً حتى العاشرة مساءً للاستلام والتوصيل. ماذا تودون طلبه؟"

        elif any(w in lower for w in ["address", "location", "where", "عنوانكم", "عنوان المطعم", "الموقع", "وين", "مكانكم فين", "فين في المنصورة"]):
            info_res = await self._tool_get_restaurant_info()
            self.last_tool_calls.append({"name": "get_restaurant_info", "args": {}, "result": info_res})
            rest = info_res.get("restaurant", {})
            ai_response = f"يقع {r_name} في {rest.get('address', 'الفرع الرئيسي')}. هل تودون طلباً للاستلام أم للتوصيل؟"

        # 8. Food item matches (Dynamic Menu Resolution for any restaurant)
        else:
            added_names = []
            # When delivery address was detected in this turn, keep food search outside the extracted address string
            food_text = user_message
            if fulfillment_detected and f_addr:
                food_text = user_message.replace(f_addr, " ").strip()
            elif fulfillment_detected and f_type == "pickup":
                food_text = ""

            food_lower = food_text.lower()

            if food_text:
                followup_rec = await self._maybe_recover_followup_item_customization(
                    food_text, messages, state
                )
                if followup_rec and followup_rec.get("result", {}).get("success"):
                    mod_res = followup_rec["result"]
                    tot_res = await self._tool_calculate_total()
                    self.last_tool_calls.append({"name": "calculate_order_total", "args": {}, "result": tot_res})
                    mod_notes = self._merge_display_modifiers(
                        mod_res.get("modifiers") or [],
                        mod_res.get("special_instructions"),
                    )
                    note_part = f" ({'، '.join(mod_notes)})" if mod_notes else ""
                    total_ar = f"{tot_res.get('total', 0.0):g} جنيه"
                    ai_response = (
                        f"تم تعديل {mod_res.get('item_name', 'الصنف')}{note_part} في طلبكم. "
                        f"الإجمالي الآن {total_ar}. هل تودون إضافة أي صنف آخر أم نؤكد الطلب؟"
                    )
                    food_text = ""

            if food_text:
                # Fetch active restaurant menu
                menu_data = await self.menu_service.get_full_menu(self.restaurant_id, self.tenant_id)
                all_items = []
                for m in menu_data.get("menus", []):
                    for cat in m.get("categories", []):
                        for item in cat.get("items", []):
                            if item.get("is_available", True):
                                all_items.append(item)

                # Match items against user message (prioritize full name matches over generic keywords)
                exact_matches = [it for it in all_items if it["name"].lower() in food_lower]
                if exact_matches:
                    matched_items = exact_matches
                else:
                    matched_items = []
                    for it in all_items:
                        keywords = [w for w in it["name"].lower().split() if len(w) >= 4 and w not in ["برجر", "ساندوتش", "وجبة", "فراخ"]]
                        if keywords and any(kw in food_lower for kw in keywords):
                            matched_items.append(it)

                qty = _extract_quantity_from_text(food_text)

                async def _add_fallback_item(target_name: str):
                    add_res = await self._tool_add_order_item({
                        "item_name": target_name,
                        "quantity": qty,
                    })
                    self.last_tool_calls.append({
                        "name": "add_order_item",
                        "args": {"item_name": target_name, "quantity": qty},
                        "result": add_res,
                    })
                    if add_res.get("success"):
                        added_names.append(self._format_added_item_msa(add_res))
                    else:
                        added_names.append(
                            f"{number_to_egyptian_words(qty)} {target_name}" if qty > 1 else target_name
                        )

                if matched_items:
                    for it in matched_items:
                        await _add_fallback_item(it["name"])
                else:
                    for keywords_group, target in _FALLBACK_COMMON_ITEMS:
                        if any(kw in food_lower for kw in keywords_group):
                            await _add_fallback_item(target)
                            break

                # If no hardcoded pattern matched, attempt smart menu resolution
                if not added_names and not fulfillment_detected:
                    resolved_menu_item = await self._resolve_menu_item(food_text)
                    if resolved_menu_item:
                        await _add_fallback_item(resolved_menu_item["name"])

            # Recalculate total if items were added
            if added_names:
                tot_res = await self._tool_calculate_total()
                self.last_tool_calls.append({"name": "calculate_order_total", "args": {}, "result": tot_res})
                items_str = " و".join(added_names)
                total_ar = f"{tot_res.get('total', 0.0):g} جنيه"
                state.pop("just_captured_address", None)
                state.pop("just_captured_partial", None)
                upsell_question = await self._build_contextual_upsell_prompt(state)
                if upsell_question:
                    ai_response = f"تمت إضافة {items_str} إلى طلبكم. الإجمالي حتى الآن {total_ar}. {upsell_question}"
                elif state.get("awaiting_address_verification") and state.get("delivery_address"):
                    ai_response = (
                        f"تمت إضافة {items_str} إلى طلبكم. الإجمالي حتى الآن {total_ar}. "
                        f"للتأكيد، عنوان التوصيل المسجل هو: {state['delivery_address']}. هل العنوان صحيح أم نؤكد الطلب؟"
                    )
                elif state.get("fulfillment_confirmed"):
                    if state.get("order_type") == "delivery" and state.get("delivery_address"):
                        ai_response = f"تمت إضافة {items_str} وتسجيل عنوان التوصيل في {state['delivery_address']}. الإجمالي حتى الآن {total_ar}. هل تودون إضافة أي صنف آخر أم نؤكد الطلب؟"
                    else:
                        ai_response = f"تمت إضافة {items_str} وتسجيل الطلب استلاماً من المطعم. الإجمالي حتى الآن {total_ar}. هل تودون إضافة أي صنف آخر أم نؤكد الطلب؟"
                elif state.get("awaiting_delivery_address"):
                    ai_response = f"تمت إضافة {items_str} وتحديد التوصيل. الإجمالي حتى الآن {total_ar}. ما هو عنوان التوصيل بالتفصيل، شاملاً المنطقة واسم الشارع؟"
                else:
                    ai_response = f"تمت إضافة {items_str} إلى طلبكم. الإجمالي حتى الآن {total_ar}. هل تفضلون الاستلام من المطعم أم خدمة التوصيل؟"
            elif fulfillment_detected:
                if state.get("pending_partial_address"):
                    ai_response = (
                        f"هل تقصدون أن عنوان التوصيل في {state['pending_partial_address']}؟ "
                        "يرجى تزويدي باسم الشارع ورقم العقار أو أقرب علامة مميزة لتأكيد العنوان بدقة."
                    )
                elif f_type == "delivery" and f_addr:
                    ai_response = f"للتأكيد، سجلت عنوان التوصيل: {f_addr}. هل هذا العنوان صحيح، وهل ترغبون في إضافة أي صنف آخر أم نؤكد الطلب؟"
                elif f_type == "delivery":
                    ai_response = "بكل سرور، تم اختيار خدمة التوصيل. ما هو عنوان التوصيل بالتفصيل، شاملاً المنطقة واسم الشارع وأقرب علامة مميزة؟"
                else:
                    ai_response = "تم تسجيل الطلب استلاماً من المطعم. هل تودون إضافة أي صنف آخر أم نؤكد الطلب؟"
            else:
                if len(messages) > 2:
                    ai_response = "عذراً، يرجى ذكر اسم الصنف أو المشروب الذي تودون طلبه من القائمة."
                else:
                    ai_response = f"أهلاً بكم في {r_name}! يمكنكم الاستفسار عن القائمة والأسعار أو البدء بالطلب مباشرة."

        # Finalize turn
        messages.append({"role": "assistant", "content": ai_response})
        self.last_latency_ms = int((time.time() - start_time) * 1000)
        await self._log_turn("assistant", ai_response, latency_ms=self.last_latency_ms, state=state)

        state["messages"] = messages
        state["current_order_id"] = str(self.current_order_id) if self.current_order_id else None
        state["turn_index"] = state.get("turn_index", 0) + 1
        self.turn_index = state["turn_index"]
        await set_conversation_state(str(self.call_id), state, ttl=3600)

        return ai_response

    async def _execute_tool(self, tool_name: str, args: dict, state: dict = None) -> dict:
        """Execute an AI tool call against backend services."""
        try:
            if tool_name == "get_restaurant_info":
                return await self._tool_get_restaurant_info()

            elif tool_name == "get_restaurant_hours":
                return await self._tool_get_restaurant_hours()

            elif tool_name == "get_menu":
                return await self._tool_get_menu()

            elif tool_name == "search_menu":
                return await self._tool_search_menu(args.get("query", ""), args.get("category"))

            elif tool_name == "check_availability":
                return await self._tool_check_availability(args.get("item_names", []))

            elif tool_name == "create_order_draft":
                return await self._tool_create_order_draft(
                    args.get("customer_name"),
                    args.get("order_type", "pickup"),
                    delivery_address=args.get("delivery_address"),
                    state=state,
                )

            elif tool_name == "set_order_fulfillment":
                return await self._tool_set_order_fulfillment(
                    args.get("order_type", "pickup"),
                    args.get("delivery_address"),
                    state=state,
                )

            elif tool_name == "add_order_item":
                return await self._tool_add_order_item(args)

            elif tool_name == "remove_order_item":
                return await self._tool_remove_order_item(
                    args.get("item_number", 1),
                    item_name=args.get("item_name"),
                )

            elif tool_name == "modify_order_item":
                return await self._tool_modify_order_item(args)

            elif tool_name == "calculate_order_total":
                return await self._tool_calculate_total()

            elif tool_name == "confirm_and_submit_order":
                return await self._tool_confirm_and_submit(
                    args.get("payment_method", "PAY_AT_PICKUP"),
                    order_type=args.get("order_type"),
                    delivery_address=args.get("delivery_address"),
                    state=state,
                )

            elif tool_name == "get_order_status":
                return await self._tool_get_order_status(args.get("order_number", ""))

            elif tool_name == "request_order_cancellation":
                return await self._tool_cancel_order(args.get("order_number", ""), args.get("reason", ""))

            elif tool_name == "escalate_to_human":
                return await self._tool_escalate(args.get("reason", ""), args.get("priority", "NORMAL"))

            else:
                return {"error": f"Unknown tool: {tool_name}"}

        except Exception as e:
            logger.error(f"Tool execution error ({tool_name}): {e}")
            return {"error": str(e)}

    # ── Tool Implementations ──

    async def _tool_get_restaurant_info(self) -> dict:
        data = await self._get_restaurant_data()
        return {"restaurant": data}

    async def _tool_get_restaurant_hours(self) -> dict:
        result = await self.db.execute(
            select(Location).where(Location.id == self.location_id)
        )
        location = result.scalar_one_or_none()
        if not location:
            return {"error": "Location not found"}
        return {"operating_hours": location.operating_hours, "holiday_hours": location.holiday_hours}

    async def _tool_get_menu(self) -> dict:
        menu = await self.menu_service.get_full_menu(self.restaurant_id, self.tenant_id)
        return menu

    async def _resolve_menu_item(self, item_name: str, requested_size: Optional[str] = None) -> Optional[dict]:
        """Resolve item name in English or Arabic to an actual menu item using fast in-memory matching."""
        if not item_name:
            return None

        clean_query = item_name.strip()

        # Populate in-memory menu items cache if not present
        all_items = await self._ensure_menu_cache()
        raw_lower = clean_query.lower()
        norm_query = self._normalize_dish_matching_text(clean_query)

        # Extract embedded size hint (if caller/LLM passed e.g. "شاورما فراخ كبيرة" or "ثلاثة ميكس")
        eff_size = (str(requested_size).strip() if requested_size and str(requested_size).strip() else None) or self._extract_size_hint_from_phrase(clean_query)

        strip_qty_size_tokens = {
            "واحد", "واحده", "اتنين", "اثنين", "اتنان", "تنين", "جوز",
            "تلاته", "ثلاثه", "تلات", "ثلاث", "تلت",
            "اربعه", "اربع", "خمسه", "خمس", "سته", "ست", "سبعه", "سبع",
            "تمانيه", "ثمانيه", "تمن", "ثمان", "تسعه", "تسع", "عشره", "عشر",
            "حجم", "مقاس", "كبير", "كبيره", "وسط", "متوسط", "متوسطه", "صغير", "صغيره",
            "لارج", "ميديم", "سمول", "large", "medium", "small",
        }
        stripped_words = [
            w for w in norm_query.translate(_ARABIC_DIGITS_MAP).split()
            if w not in strip_qty_size_tokens and not w.isdigit()
        ]
        stripped_query = " ".join(stripped_words).strip()

        def _supports_requested_size(cand: dict) -> bool:
            variants = cand.get("size_variants") or []
            if not variants or not eff_size:
                return False
            valid_names = {v.get("size") for v in variants if v.get("size")}
            resolved = self._resolve_size_variant(eff_size, variants)
            return bool(resolved and resolved in valid_names)

        def _pick_best_candidate(candidates: list[dict]) -> Optional[dict]:
            if not candidates:
                return None
            avail = [c for c in candidates if c.get("is_available", True)] or candidates
            # Deprioritize "فتة" / "بوكس" when query didn't mention them and non-fatteh shawarma items exist
            q_check = f"{norm_query} {stripped_query}"
            non_special = [
                c for c in avail
                if (
                    ("فته" not in self._normalize_dish_matching_text(c["name"]) or "فته" in q_check)
                    and ("بوكس" not in self._normalize_dish_matching_text(c["name"]) or "بوكس" in q_check or "عائلي" in q_check)
                )
            ]
            pool = non_special or avail
            if eff_size:
                sized = [c for c in pool if _supports_requested_size(c)]
                if sized:
                    return sized[0]
                sized_any = [c for c in avail if _supports_requested_size(c)]
                if sized_any:
                    return sized_any[0]
            return pool[0]

        # 1. Exact match in memory (instant)
        for it in all_items:
            if it["name"].lower() == raw_lower or self._normalize_dish_matching_text(it["name"]) == norm_query:
                return it

        # 1.5 Direct Shawarma Mix resolution ("ميكس" / "شاورما ميكس" / "ثلاثة ميكس")
        active_q = stripped_query or norm_query
        if active_q in ("ميكس", "شاورما ميكس", "وجبه ميكس", "وجبه شاورما ميكس"):
            mix_matches = [
                it for it in all_items
                if "ميكس" in self._normalize_dish_matching_text(it["name"])
            ]
            picked_mix = _pick_best_candidate(mix_matches)
            if picked_mix:
                return picked_mix

        # 2. Substring match (collect all candidates so size-variant items win when size is requested)
        sub_matches: list[dict] = []
        for it in all_items:
            it_lower = it["name"].lower()
            norm_it = self._normalize_dish_matching_text(it["name"])
            if raw_lower in it_lower or it_lower in raw_lower:
                sub_matches.append(it)
            elif norm_query and norm_it and (norm_query in norm_it or norm_it in norm_query):
                sub_matches.append(it)
            elif stripped_query and len(stripped_query) >= 3 and norm_it and (stripped_query in norm_it or norm_it in stripped_query):
                sub_matches.append(it)
        if sub_matches:
            return _pick_best_candidate(sub_matches)

        # 3. Arabic translation dictionary
        target_en = None
        for ar_term, en_term in ARABIC_MENU_TRANSLATIONS.items():
            if ar_term in raw_lower or self._normalize_dish_matching_text(ar_term) in norm_query:
                target_en = en_term
                break

        if target_en:
            en_matches = [it for it in all_items if target_en in it["name"].lower()]
            if en_matches:
                return _pick_best_candidate(en_matches)

        # 3.5 Hybrid Menu RAG semantic & note-aware resolution (e.g. "البوكس العائلي")
        if self._cached_menu_data:
            rag_candidates = MenuRAGEngine.retrieve_from_menu_data(
                restaurant_id=self.restaurant_id,
                tenant_id=self.tenant_id,
                menu_data=self._cached_menu_data,
                query=stripped_query or clean_query,
                top_k=4 if eff_size else 1,
                include_unavailable=True,
            )
            strong_rag = [c for c in rag_candidates if float(c.get("rag_score", 0.0)) >= 0.42]
            if strong_rag:
                if eff_size:
                    sized_rag = [c for c in strong_rag if _supports_requested_size(c)]
                    if sized_rag:
                        return sized_rag[0]
                return strong_rag[0]

        # 4. Word token overlap
        raw_tokens = set(re.findall(r'\w+', stripped_query or norm_query or raw_lower))
        best_candidates: list[dict] = []
        best_overlap = 0
        for it in all_items:
            it_tokens = set(re.findall(r'\w+', self._normalize_dish_matching_text(it["name"]) or it["name"].lower()))
            overlap = len(raw_tokens & it_tokens)
            if overlap > best_overlap:
                best_overlap = overlap
                best_candidates = [it]
            elif overlap > 0 and overlap == best_overlap:
                best_candidates.append(it)

        if best_candidates and best_overlap > 0:
            return _pick_best_candidate(best_candidates)

        return None

    async def _tool_search_menu(self, query: str, category: str = None) -> dict:
        items = await self.menu_service.search_menu_items(
            self.restaurant_id, self.tenant_id, query, category
        )
        if not items and query:
            resolved = await self._resolve_menu_item(query)
            if resolved:
                items = [resolved]
        return {"results": items, "count": len(items)}

    async def _tool_check_availability(self, item_names: list[str]) -> dict:
        # Search for items by name and check availability
        results = {}
        for name in item_names:
            resolved = await self._resolve_menu_item(name)
            if resolved:
                results[name] = resolved.get("is_available", False)
            else:
                results[name] = False
        return {"availability": results}

    async def _tool_create_order_draft(
        self,
        customer_name: str = None,
        order_type: str = "pickup",
        delivery_address: Optional[str] = None,
        state: Optional[dict] = None,
    ) -> dict:
        if self.current_order_id:
            return {"message": "An order draft already exists for this call.", "order_id": str(self.current_order_id)}

        eff_type = (order_type or (state.get("order_type") if state else None) or "pickup").strip().lower()
        raw_addr = delivery_address or (state.get("delivery_address") if state else None)
        cleaned_arg_addr = self._clean_extracted_address(raw_addr) if isinstance(raw_addr, str) and raw_addr.strip() else None
        addr_status = self._classify_address_completeness(cleaned_arg_addr) if cleaned_arg_addr else "none"
        eff_addr = cleaned_arg_addr if addr_status == "complete" else None
        if cleaned_arg_addr:
            eff_type = "delivery"

        order = await self.order_engine.create_draft(
            tenant_id=self.tenant_id,
            restaurant_id=self.restaurant_id,
            location_id=self.location_id,
            customer_name=customer_name or "Phone Customer",
            customer_phone=self.caller_phone or (state.get("caller_phone") if state else None),
            delivery_address=eff_addr,
            order_type=eff_type,
            call_id=self.call_id,
        )
        self.current_order_id = order.id
        if state is not None and eff_addr:
            state["order_type"] = "delivery"
            state["delivery_address"] = eff_addr
            state["fulfillment_confirmed"] = True
            state["awaiting_delivery_address"] = False
            state["awaiting_address_verification"] = True
            state["address_confirmed_by_user"] = False
        elif state is not None and addr_status == "partial" and cleaned_arg_addr:
            state["order_type"] = "delivery"
            state["delivery_address"] = None
            state["fulfillment_confirmed"] = False
            state["awaiting_delivery_address"] = True
            state["pending_partial_address"] = cleaned_arg_addr
        return {
            "success": True,
            "order_id": str(order.id),
            "order_number": order.order_number,
            "message": f"Order draft created. Order number: {order.order_number}",
        }

    async def _tool_set_order_fulfillment(
        self,
        order_type: str = "pickup",
        delivery_address: Optional[str] = None,
        state: Optional[dict] = None,
    ) -> dict:
        """Record pickup vs. delivery choice and delivery address on state and Order."""
        clean_type = (order_type or "pickup").strip().lower()
        raw_addr = delivery_address.strip() if isinstance(delivery_address, str) and delivery_address.strip() else None
        cleaned_addr = self._clean_extracted_address(raw_addr) if raw_addr else None
        addr_status = self._classify_address_completeness(cleaned_addr) if cleaned_addr else "none"
        clean_addr = cleaned_addr if addr_status == "complete" else None
        if raw_addr or clean_type == "delivery":
            clean_type = "delivery"
        elif clean_type not in ("pickup", "delivery"):
            clean_type = "pickup"

        if not self.current_order_id:
            draft_res = await self._tool_create_order_draft(
                customer_name="Phone Customer",
                order_type=clean_type,
                delivery_address=clean_addr,
                state=state,
            )
            if "error" in draft_res:
                return draft_res

        if state is not None:
            state["order_type"] = clean_type
            state["delivery_address"] = clean_addr
            if clean_type == "pickup":
                state["fulfillment_confirmed"] = True
                state["awaiting_delivery_address"] = False
                state["awaiting_address_verification"] = False
                state["address_confirmed_by_user"] = True
                state["pending_partial_address"] = None
            elif clean_addr:
                state["fulfillment_confirmed"] = True
                state["awaiting_delivery_address"] = False
                state["awaiting_address_verification"] = True
                state["address_confirmed_by_user"] = False
                state["pending_partial_address"] = None
            elif cleaned_addr and addr_status == "partial":
                state["fulfillment_confirmed"] = False
                state["awaiting_delivery_address"] = True
                state["awaiting_address_verification"] = False
                state["address_confirmed_by_user"] = False
                state["pending_partial_address"] = cleaned_addr
            else:
                state["fulfillment_confirmed"] = False
                state["awaiting_delivery_address"] = True
                state["awaiting_address_verification"] = False
                state["address_confirmed_by_user"] = False

        order = await self.order_engine.update_fulfillment(
            self.current_order_id,
            self.tenant_id,
            order_type=clean_type,
            delivery_address=clean_addr if clean_addr else "",
        )
        return {
            "success": True,
            "order_type": order.order_type.value if hasattr(order.order_type, "value") else str(order.order_type),
            "delivery_address": order.delivery_address or "",
            "message": (
                f"Delivery address saved for confirmation: {order.delivery_address}"
                if order.delivery_address
                else (
                    f"Partial location needs street/landmark clarification: {cleaned_addr}"
                    if addr_status == "partial" and cleaned_addr
                    else (
                        "Delivery selected; caller must provide detailed street address"
                        if clean_type == "delivery"
                        else "Order fulfillment set to restaurant pickup"
                    )
                )
            ),
        }

    def _resolve_modifier_option(self, mod_name: str, menu_item: dict) -> Optional[dict]:
        """Resolve a spoken/requested modifier name against menu_item['modifier_groups']
        using Arabic/English text normalization (normalizing أ/إ/آ -> ا, ة -> ه, ى -> ي)."""
        if not mod_name or not menu_item:
            return None

        norm_query = normalize_arabic_text(mod_name)
        if not norm_query:
            return None

        filler_words = {"اضافه", "زياده", "بدون", "من", "غير", "extra", "add", "with", "no", "without"}

        def _clean_mod_tokens(text_val: str) -> list[str]:
            norm = normalize_arabic_text(text_val)
            tokens = []
            for raw_t in norm.split():
                if raw_t in filler_words:
                    continue
                t = raw_t
                if t.startswith("بال") and len(t) > 4:
                    t = t[3:]
                elif t.startswith("ال") and len(t) > 3:
                    t = t[2:]
                elif t.startswith("ب") and len(t) > 3 and t not in ("بيكون", "بيف", "بصل"):
                    t = t[1:]
                tokens.append(t)
            return tokens or norm.split()

        query_tokens = _clean_mod_tokens(mod_name)
        norm_query_compact = " ".join(query_tokens)

        best_opt = None
        best_score = 0.0

        for mg in (menu_item.get("modifier_groups") or []):
            for opt in (mg.get("options") or []):
                if not opt.get("is_available", True):
                    continue
                norm_opt = normalize_arabic_text(opt.get("name", ""))
                if not norm_opt:
                    continue

                if norm_query == norm_opt:
                    return opt

                opt_tokens = _clean_mod_tokens(opt.get("name", ""))
                norm_opt_compact = " ".join(opt_tokens)

                score = 0.0
                if (
                    norm_query in norm_opt
                    or norm_opt in norm_query
                    or (norm_query_compact and (norm_query_compact in norm_opt_compact or norm_opt_compact in norm_query_compact))
                ):
                    score = 0.9

                overlap = set(query_tokens) & set(opt_tokens)
                if overlap:
                    # Reward matching the core noun (e.g. "جبنه" -> "جبنه شيدر امريكيه")
                    token_score = len(overlap) / max(len(query_tokens), len(opt_tokens))
                    if len(overlap) == len(query_tokens) and len(query_tokens) >= 1:
                        token_score = max(token_score, 0.75)
                    score = max(score, token_score)

                if score > best_score:
                    best_score = score
                    best_opt = opt

        return best_opt if best_score >= 0.4 else None

    def _resolve_size_variant(self, requested_size: Optional[str], size_variants: Optional[list]) -> Optional[str]:
        """Normalize colloquial/English sizes (e.g. 'single', 'double', 'large') to canonical DB size variants."""
        if not size_variants:
            return None
        if not requested_size:
            return None

        clean = requested_size.strip().lower()
        for v in size_variants:
            if v.get("size", "").strip().lower() == clean:
                return v.get("size")

        SYNONYMS = {
            "single": ["سينجل", "سنجل", "single", "عادي", "عادى"],
            "double": ["دبل", "دوبل", "double"],
            "triple": ["تريبل", "triple"],
            "large": ["كبير", "large", "لارج", "عائلي", "عائلى"],
            "medium": ["وسط", "medium", "ميديم", "عادي", "عادى"],
            "small": ["صغير", "small", "سمول"],
            "regular": ["عادي", "regular", "عادى", "وسط"],
            "spicy": ["سبايسي", "حار", "spicy"],
        }
        for syns in SYNONYMS.values():
            if clean in syns or any(s in clean for s in syns):
                for v in size_variants:
                    v_name = v.get("size", "").strip().lower()
                    if v_name in syns or v_name == clean or any(s in v_name for s in syns):
                        return v.get("size")
        for v in size_variants:
            v_name = v.get("size", "").strip().lower()
            if clean in v_name or v_name in clean:
                return v.get("size")
        return requested_size

    @staticmethod
    def _normalize_addon_label(raw_text: str) -> str:
        """Normalize colloquial Arabic add-on/removal/reduction phrases into clean POS invoice labels."""
        if not raw_text:
            return ""
        txt = re.sub(r"\s+", " ", str(raw_text)).strip(" \t\r\n،,.;:!-–—؟?•*")
        if not txt:
            return ""

        filler_prefix_re = re.compile(
            r"^(?:و?\s*(?:بس|لو\s+سمحت|من\s+فضلك|بعد\s+[إا]ذنك|ممكن|يا\s*ريت|ياريت|"
            r"عايز[ةه]?|عاوز[ةه]?|عايزين|عاوزين|أريد|اريد|نريد|محتاج|"
            r"خليه(?:ا|م)?|اعمله(?:ا)?|سجله(?:ا)?|اكتبه(?:ا)?|"
            r"ويكون|وتكون|يكون|تكون|معاه(?:ا)?|عليه(?:ا)?|فيه(?:ا)?|ليها|لها|مع))\s+",
            re.IGNORECASE,
        )
        for _ in range(6):
            updated = filler_prefix_re.sub("", txt).strip(" \t\r\n،,.;:!-–—؟?")
            if not updated or updated == txt:
                break
            txt = updated

        txt = re.sub(
            r"\s+(?:لو\s+سمحت|من\s+فضلك|يا\s*فندم|شكراً|شكرا)$",
            "",
            txt,
            flags=re.IGNORECASE,
        ).strip(" \t\r\n،,.;:!-–—؟?")
        if not txt:
            return ""

        add_match = re.match(
            r"^(?:و?\s*)?(?:يزود(?:لي|لنا|ها|ه)?|تزود(?:لي|لنا|ها|ه)?|أزود|ازود|نزود|"
            r"زود(?:لي|لنا|ها|ه|وا)?|زوّد(?:لي|ها)?|"
            r"كتر(?:لي|لنا|ها)?|كتّر(?:لي|لنا|ها)?|يكتر(?:لي|ها)?|"
            r"اكسترا|إكسترا|أكسترا|extra|"
            r"زيادة\s+(?:عليها|عليه|فيها|فيه))"
            r"(?:\s+(?:عليها|عليه|فيها|فيه|لها|ليها|منها|منه))?\s+(.+)$",
            txt,
            flags=re.IGNORECASE,
        )
        if add_match:
            tail = add_match.group(1).strip()
            tail = re.sub(r"^(?:زيادة|اكسترا|إكسترا)\s+", "", tail, flags=re.IGNORECASE).strip()
            if tail:
                return f"زيادة {tail}"

        rem_match = re.match(
            r"^(?:و?\s*)?(?:شيل(?:لي|ها|ه|وا)?|يشيل|بلاش|من\s+غير|بدون|بلا|احذف|الغي|إلغي|without|no)"
            r"(?:\s+(?:عليها|عليه|فيها|فيه|منها|منه))?\s+(.+)$",
            txt,
            flags=re.IGNORECASE,
        )
        if rem_match:
            tail = rem_match.group(1).strip()
            tail = re.sub(r"^(?:بدون|من\s+غير|بلا)\s+", "", tail, flags=re.IGNORECASE).strip()
            if tail:
                return f"بدون {tail}"

        red_match = re.match(
            r"^(?:و?\s*)?(?:قلل(?:لي|ها|ه|وا)?|يقلل|تقلل|خفف(?:لي|ها|ه|وا)?|يخفف|تخفف)"
            r"(?:\s+(?:عليها|عليه|فيها|فيه|منها|منه))?\s+(.+)$",
            txt,
            flags=re.IGNORECASE,
        )
        if red_match:
            tail = red_match.group(1).strip()
            if tail:
                return f"تقليل {tail}"

        return txt

    @staticmethod
    def _merge_display_modifiers(
        raw_modifiers: Optional[list],
        raw_special_instructions: Optional[str] = None,
    ) -> list[str]:
        """Merge OrderItemModifier names and comma-split special_instructions without duplicates."""
        merged: list[str] = []
        seen: set[str] = set()
        for m in (raw_modifiers or []):
            m_str = (
                m.name
                if hasattr(m, "name")
                else (m.get("name", "") if isinstance(m, dict) else str(m))
            )
            clean_m = str(m_str or "").strip()
            if not clean_m:
                continue
            norm_m = normalize_arabic_text(clean_m) or clean_m.lower()
            if norm_m not in seen:
                seen.add(norm_m)
                merged.append(clean_m)

        spec = str(raw_special_instructions or "").strip()
        if spec:
            for part in re.split(r"[،,;؛]+", spec):
                clean_p = part.strip()
                if not clean_p:
                    continue
                norm_p = normalize_arabic_text(clean_p) or clean_p.lower()
                if norm_p not in seen:
                    seen.add(norm_p)
                    merged.append(clean_p)
        return merged

    def _serialize_order_item(self, it) -> dict:
        """Serialize an OrderItem including deduplicated modifiers and special_instructions."""
        raw_mods = list(getattr(it, "modifiers", None) or [])
        spec_str = str(getattr(it, "special_instructions", None) or "").strip()
        mod_names = self._merge_display_modifiers(raw_mods, spec_str)
        return {
            "id": str(it.id) if getattr(it, "id", None) else None,
            "name": getattr(it, "name", "Item"),
            "quantity": getattr(it, "quantity", 1),
            "size": getattr(it, "size", None),
            "unit_price": float(round(float(getattr(it, "unit_price", 0.0) or 0.0), 2)),
            "price": float(round(float(getattr(it, "item_total", 0.0) or 0.0), 2)),
            "modifiers": mod_names,
            "special_instructions": spec_str,
        }

    def _extract_spoken_item_notes(self, user_text: str, item_name: str = "") -> list[str]:
        """Deterministically extract spoken add-on, removal, or custom note clauses from caller text."""
        if not user_text or not str(user_text).strip():
            return []
        text = re.sub(r"\s+", " ", str(user_text)).strip()
        norm_full = normalize_arabic_text(text.lower())
        if ("?" in text or "؟" in text) and norm_full.startswith(("هل ", "بكام", "كم ", "ما هي", "عندكم")):
            return []

        # Split multi-dish utterances on conjunctions starting a distinct dish or quantity
        dish_split_re = re.compile(
            r"\s+و\s*(?=(?:واحد[ةه]?|اتنين|اثنين|تلات[ةه]?|ثلاث[ةه]?|اربع[ةه]?|أربع[ةه]?|"
            r"خمس[ةه]?|ست[ةه]?|سبع[ةه]?|تمان|ثمان|تسع[ةه]?|عشر[ةه]?|\d+|"
            r"شاورما|صاروخ|ساندوتش|وجب[ةه]|فت[ةه]|بوكس|برجر|بيتزا|بطاطس|بيبسي|كولا|سفن|ميرندا|"
            r"عصير|ليموناض[ةه]|مياه|كناف[ةه]|بسبوس[ةه]|علب[ةه]|حمص|زنجر|شيش|نصف|ربع|ميكس|كومبو|فانتا|شويبس|سبرايت))",
            re.IGNORECASE,
        )
        segments = [s.strip() for s in dish_split_re.split(text) if s.strip()]
        if item_name and len(segments) > 1:
            norm_item = self._normalize_dish_matching_text(item_name)
            item_tokens = {w for w in norm_item.split() if len(w) >= 3}
            matched_segs = [
                s
                for s in segments
                if norm_item in self._normalize_dish_matching_text(s)
                or bool(item_tokens & set(self._normalize_dish_matching_text(s).split()))
            ]
            if matched_segs:
                segments = matched_segs

        stop_tail_re = re.compile(
            r"\s+(?:و?\s*)?(?:استلام|استلم|أستلم|إستلم|هستلم|هاستلم|من\s+الفرع|من\s+المطعم|"
            r"توصيل|دليفري|ديليفري|للعنوان|عنواني|في\s+شارع|أكد|اكد|تأكيد|بس\s+كده|كفاي[ةه]|"
            r"لو\s+سمحت|من\s+فضلك|يا\s*فندم|شكراً|شكرا)\b",
            re.IGNORECASE,
        )
        refusal_re = re.compile(
            r"(?:مش|لا|ما)\s+(?:عاوز|عايز|أريد|اريد|محتاج)\s+(?:أي\s+|اي\s+)?(?:زيادة|إضافات|اضافات|حاجة)",
            re.IGNORECASE,
        )
        addon_clause_re = re.compile(
            r"(?:^|[\s،,;؛]+)(?:و?\s*)?(?:بس\s+|لو\s+سمحت\s+|ممكن\s+|يا\s*ريت\s+|ياريت\s+|خليه(?:ا)?\s+|ويكون\s+|وتكون\s+)*"
            r"("
            r"(?:يزود(?:لي|لنا|ها|ه)?|تزود(?:لي|لنا|ها|ه)?|أزود|ازود|نزود|زود(?:لي|لنا|ها|ه|وا)?|زوّد(?:لي|ها)?|"
            r"زيادة|اكسترا|إكسترا|أكسترا|extra|كتر(?:لي|ها)?|كتّر(?:لي|ها)?|يكتر(?:لي|ها)?|"
            r"بدون|من\s+غير|بلاش|شيل(?:لي|ها|وا)?|يشيل|قلل(?:لي|ها)?|يقلل|خفف(?:لي|ها)?|يخفف)"
            r"(?:\s+(?:عليها|عليه|فيها|فيه|لها|ليها|منها|منه))?"
            r"\s+(?:(?!\s+(?:و\s*)?(?:بس\s+|خليه(?:ا)?\s+)?(?:يزود|تزود|أزود|ازود|زود|زوّد|زيادة|اكسترا|إكسترا|extra|كتر|كتّر|بدون|من\s+غير|بلاش|شيل|قلل|خفف)\b)[^\d،,.;؛!؟?\n]){2,28}"
            r")",
            re.IGNORECASE,
        )
        culinary_note_re = re.compile(
            r"(?:^|[\s،,;؛]+)(?:و?\s*)?(?:ويكون\s+|وتكون\s+|خليه(?:ا)?\s+)?"
            r"((?:ال)?(?:شربات|سكر|ملح|شطة|ثوم|ثومية|تومية|صوص|خبز|عيش|تحميص)\s+"
            r"(?:خفيف[ةه]?|قليل[ةه]?|زيادة|كتير|بره|ع\s*الجنب|على\s*جنب|محمص[ةه]?))\b",
            re.IGNORECASE,
        )
        qty_or_meta_tokens = {
            "واحد", "واحده", "اتنين", "اثنين", "اتنان", "تنين", "جوز",
            "تلاته", "ثلاثه", "تلات", "ثلاث", "تلت", "اربعه", "اربع",
            "خمسه", "خمس", "سته", "ست", "سبعه", "سبع", "تمانيه", "ثمانيه",
            "تسعه", "تسع", "عشره", "عشر", "نص", "نصف", "ربع", "دسته",
            "صنف", "اصناف", "اضافات", "حاجه", "شيء", "الطلب", "الاوردر", "اوردر",
            "توصيل", "عنوان", "استلام", "كمان",
        }

        extracted: list[str] = []
        seen_norm: set[str] = set()
        for seg in segments:
            cleaned_seg = stop_tail_re.split(seg, maxsplit=1)[0].strip()
            cleaned_seg = refusal_re.sub(" ", cleaned_seg)
            candidates: list[str] = []
            for m in addon_clause_re.finditer(cleaned_seg):
                candidates.append(m.group(1))
            for m in culinary_note_re.finditer(cleaned_seg):
                candidates.append(m.group(1))

            for raw_cand in candidates:
                trimmed_cand = stop_tail_re.split(raw_cand, maxsplit=1)[0].strip()
                label = self._normalize_addon_label(trimmed_cand)
                if not label:
                    continue
                norm_label = normalize_arabic_text(label)
                if not norm_label:
                    continue
                tail_norm = re.sub(r"^(?:زياده|اضافه|بدون|تقليل)\s+", "", norm_label).strip()
                tail_words = tail_norm.split()
                if not tail_words or tail_words[0] in qty_or_meta_tokens:
                    continue
                if any(w in {"صنف", "اصناف", "اضافات", "الطلب", "الاوردر", "اوردر"} for w in tail_words):
                    continue
                if norm_label not in seen_norm:
                    seen_norm.add(norm_label)
                    extracted.append(label)
        return extracted

    @staticmethod
    def _addon_polarity_and_topic(label: str) -> tuple[str, str]:
        """Extract ('add'|'remove'|'reduce'|'note', normalized_core_topic) for conflict detection."""
        norm = normalize_arabic_text(label or "").strip()
        if not norm:
            return "note", ""
        for prefix in ("بدون ", "من غير ", "بلا ", "without ", "no "):
            if norm.startswith(prefix):
                return "remove", norm[len(prefix):].strip()
        for prefix in ("زياده ", "اضافه ", "اكسترا ", "extra ", "add "):
            if norm.startswith(prefix):
                return "add", norm[len(prefix):].strip()
        if norm.startswith("تقليل "):
            return "reduce", norm[len("تقليل "):].strip()
        return "note", norm

    @classmethod
    def _addons_conflict(cls, old_label: str, new_label: str) -> bool:
        """Return True when new_label reverses or replaces old_label on the same ingredient."""
        old_pol, old_topic = cls._addon_polarity_and_topic(old_label)
        new_pol, new_topic = cls._addon_polarity_and_topic(new_label)
        if not old_topic or not new_topic or old_pol == new_pol:
            return False
        if {old_pol, new_pol} <= {"add", "remove", "reduce"}:
            if old_topic == new_topic or old_topic in new_topic or new_topic in old_topic:
                return True
        return False

    async def _maybe_recover_followup_item_customization(
        self,
        user_message: str,
        messages: list,
        state: Optional[dict] = None,
    ) -> Optional[dict]:
        """If cart already has >= 1 item and caller sent a pure follow-up customization (e.g. 'بس يزود جبنة')
        that the LLM failed to execute via modify_order_item, attach it deterministically to the target/latest item."""
        if not self.current_order_id or not user_message:
            return None
        if any(
            tc.get("name") in ("add_order_item", "modify_order_item", "remove_order_item", "escalate_to_human", "request_order_cancellation")
            for tc in self.last_tool_calls
        ):
            return None

        notes = self._extract_spoken_item_notes(user_message)
        if not notes:
            return None

        try:
            cur_ord = await self._refresh_order_in_session(self.current_order_id)
        except Exception:
            cur_ord = None
        if not cur_ord or not getattr(cur_ord, "items", None):
            return None
        if hasattr(cur_ord, "status") and isinstance(cur_ord.status, OrderStatus) and cur_ord.status != OrderStatus.DRAFT:
            return None

        # Strip spoken customization clauses + polite wrappers to check if user named a brand-new menu item
        stripped = user_message
        for m_pat in (
            r"(?:بس\s+|لو\s+سمحت\s+|ممكن\s+|يا\s*ريت\s+|ياريت\s+|خليه(?:ا)?\s+|ويكون\s+|وتكون\s+)*"
            r"(?:يزود(?:لي|لنا|ها|ه)?|تزود(?:لي|لنا|ها|ه)?|أزود|ازود|نزود|زود(?:لي|لنا|ها|ه|وا)?|زوّد(?:لي|ها)?|"
            r"زيادة|اكسترا|إكسترا|أكسترا|extra|كتر(?:لي|ها)?|كتّر(?:لي|ها)?|يكتر(?:لي|ها)?|"
            r"بدون|من\s+غير|بلاش|شيل(?:لي|ها|وا)?|يشيل|قلل(?:لي|ها)?|يقلل|خفف(?:لي|ها)?|يخفف)"
            r"(?:\s+(?:عليها|عليه|فيها|فيه|لها|ليها|منها|منه))?\s+[^\d،,.;؛!؟?\n]{2,28}",
            r"(?:ويكون\s+|وتكون\s+|خليه(?:ا)?\s+)?(?:ال)?(?:شربات|سكر|ملح|شطة|ثوم|ثومية|تومية|صوص|خبز|عيش|تحميص)\s+"
            r"(?:خفيف[ةه]?|قليل[ةه]?|زيادة|كتير|بره|ع\s*الجنب|على\s*جنب|محمص[ةه]?)",
        ):
            stripped = re.sub(m_pat, " ", stripped, flags=re.IGNORECASE)

        leftover_filler = {
            "انا", "عاوز", "عايز", "اريد", "ممكن", "بس", "لو", "سمحت", "من", "فضلك",
            "خليها", "خليه", "تكون", "يكون", "ويكون", "وتكون", "عليها", "عليه", "فيها", "فيه",
            "اه", "ايوه", "نعم", "تمام", "طيب", "طب", "حاضر", "شكرا", "لو", "و", "مع", "ليها", "لها",
        }
        rem_norm = self._normalize_dish_matching_text(stripped)
        rem_words = [w for w in rem_norm.split() if w not in leftover_filler and len(w) >= 2]
        rem_clean = " ".join(rem_words).strip()

        target_item_name: Optional[str] = None
        if rem_clean:
            idx_match, cart_match = self._resolve_cart_item_index(cur_ord, item_name=rem_clean)
            if idx_match >= 0 and cart_match is not None:
                target_item_name = getattr(cart_match, "name", None)
            else:
                # Remaining words appear to name a different menu item not in cart -> let add-item flow handle it
                resolved_other = await self._resolve_menu_item(rem_clean)
                if resolved_other:
                    return None

        mod_args: dict = {"modifiers": notes}
        if target_item_name:
            mod_args["item_name"] = target_item_name

        mod_res = await self._tool_modify_order_item(mod_args)
        if not mod_res.get("success"):
            return None

        tc_id = f"followup_mod_{uuid4().hex[:8]}"
        self.last_tool_calls.append({"name": "modify_order_item", "args": mod_args, "result": mod_res})
        await self._log_turn(
            "tool",
            str(mod_res),
            tool_name="modify_order_item",
            tool_args=mod_args,
            tool_result=mod_res,
            state=state,
        )
        messages.append({
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {
                    "id": tc_id,
                    "type": "function",
                    "function": {
                        "name": "modify_order_item",
                        "arguments": json.dumps(mod_args, ensure_ascii=False),
                    },
                }
            ],
        })
        messages.append({
            "role": "tool",
            "tool_call_id": tc_id,
            "content": self._compact_tool_result_for_llm(mod_res),
        })
        merged_labels = self._merge_display_modifiers(
            mod_res.get("modifiers") or [],
            mod_res.get("special_instructions"),
        )
        note_str = f" ({'، '.join(merged_labels)})" if merged_labels else ""
        override_reply = f"حاضر، تم تعديل {mod_res.get('item_name', 'الصنف')}{note_str} في الفاتورة. هل تودون إضافة أي صنف آخر أم نؤكد الطلب؟"
        return {"args": mod_args, "result": mod_res, "override_reply": override_reply}

    def _resolve_modifiers_and_notes(
        self,
        raw_modifiers: Optional[list],
        raw_special_instructions: Optional[str],
        menu_item: Optional[dict],
    ) -> tuple[list[dict], Optional[str]]:
        """Resolve requested modifiers & special instructions against menu_item['modifier_groups']."""
        modifiers: list[dict] = []
        seen_mod_norms: set[str] = set()
        extra_notes: list[str] = []
        seen_note_norms: set[str] = set()

        def _append_note(note_val: str) -> None:
            cleaned = self._normalize_addon_label(note_val)
            if not cleaned:
                return
            n_key = normalize_arabic_text(cleaned) or cleaned.lower()
            if n_key not in seen_note_norms and n_key not in seen_mod_norms:
                seen_note_norms.add(n_key)
                extra_notes.append(cleaned)

        if raw_special_instructions and str(raw_special_instructions).strip():
            for raw_part in re.split(r"[،,;؛]+", str(raw_special_instructions)):
                if raw_part.strip():
                    _append_note(raw_part)

        for mod in (raw_modifiers or []):
            if isinstance(mod, str):
                raw_name = mod
                is_removal = False
                explicit_price = 0.0
                explicit_opt_id = None
            elif isinstance(mod, dict):
                raw_name = mod.get("name", "")
                is_removal = bool(mod.get("is_removal", False))
                explicit_price = float(round(float(mod.get("price_adjustment", 0.0) or 0.0), 2))
                explicit_opt_id = mod.get("modifier_option_id")
            else:
                continue

            if not raw_name or not str(raw_name).strip():
                continue

            clean_label = self._normalize_addon_label(str(raw_name))
            if not clean_label:
                continue

            norm_raw = normalize_arabic_text(clean_label)
            if norm_raw.startswith(("بدون ", "من غير ", "بلا ", "no ", "without ")):
                is_removal = True

            matched_opt = (
                (self._resolve_modifier_option(raw_name, menu_item) or self._resolve_modifier_option(clean_label, menu_item))
                if menu_item
                else None
            )
            if matched_opt:
                norm_opt_name = normalize_arabic_text(matched_opt.get("name", ""))
                opt_is_removal = norm_opt_name.startswith(("بدون ", "من غير ", "بلا ", "no ", "without "))
                if is_removal and not opt_is_removal:
                    resolved_name = clean_label
                    resolved_price = 0.0
                    resolved_opt_id = explicit_opt_id
                else:
                    resolved_name = matched_opt.get("name") or clean_label
                    resolved_price = (
                        0.0 if is_removal else float(round(float(matched_opt.get("price_adjustment", 0.0) or 0.0), 2))
                    )
                    resolved_opt_id = str(matched_opt["id"]) if matched_opt.get("id") else explicit_opt_id
                m_key = normalize_arabic_text(resolved_name) or resolved_name.lower()
                if m_key not in seen_mod_norms:
                    seen_mod_norms.add(m_key)
                    modifiers.append({
                        "name": resolved_name,
                        "price_adjustment": resolved_price,
                        "is_removal": is_removal,
                        "modifier_option_id": resolved_opt_id,
                    })
            elif is_removal or explicit_opt_id:
                m_key = normalize_arabic_text(clean_label) or clean_label.lower()
                if m_key not in seen_mod_norms:
                    seen_mod_norms.add(m_key)
                    modifiers.append({
                        "name": clean_label,
                        "price_adjustment": 0.0 if is_removal else explicit_price,
                        "is_removal": is_removal,
                        "modifier_option_id": explicit_opt_id,
                    })
            else:
                _append_note(clean_label)

        # Ensure extra_notes excludes anything that matched a formal modifier
        extra_notes = [
            n for n in extra_notes
            if (normalize_arabic_text(n) or n.lower()) not in seen_mod_norms
        ]
        merged_instructions = "، ".join([n for n in extra_notes if n]) or None
        return modifiers, merged_instructions

    def _resolve_cart_item_index(
        self,
        cur_ord,
        item_number: Optional[int] = None,
        item_name: Optional[str] = None,
    ) -> tuple[int, Optional[object]]:
        """Resolve a 0-based cart item index (ordered by created_at) via item_name or 1-based item_number."""
        items = sorted(
            list(getattr(cur_ord, "items", None) or []),
            key=lambda x: (getattr(x, "created_at", None) is None, getattr(x, "created_at", None)),
        )
        if not items:
            return -1, None

        if item_name and str(item_name).strip():
            norm_target = normalize_arabic_text(str(item_name))
            target_tokens = {w for w in norm_target.split() if len(w) >= 2}
            for i, it in enumerate(items):
                it_norm = normalize_arabic_text(getattr(it, "name", "") or "")
                if norm_target and it_norm == norm_target:
                    return i, it
            for i, it in enumerate(items):
                it_norm = normalize_arabic_text(getattr(it, "name", "") or "")
                if norm_target and it_norm and (norm_target in it_norm or it_norm in norm_target):
                    return i, it
            best_idx = -1
            best_overlap = 0
            for i, it in enumerate(items):
                it_norm = normalize_arabic_text(getattr(it, "name", "") or "")
                overlap = len(target_tokens & set(it_norm.split()))
                if overlap > best_overlap:
                    best_overlap = overlap
                    best_idx = i
            if best_idx >= 0 and best_overlap > 0:
                return best_idx, items[best_idx]

        if item_number is None:
            return len(items) - 1, items[-1]

        idx = max(0, int(item_number) - 1)
        if 0 <= idx < len(items):
            return idx, items[idx]
        return -1, None

    async def _tool_add_order_item(self, args: dict) -> dict:
        if not self.current_order_id:
            # Auto-create draft
            draft_result = await self._tool_create_order_draft(order_type="pickup")
            if "error" in draft_result:
                return draft_result

        item_name = args.get("item_name", "")
        raw_size = args.get("size")
        menu_item = await self._resolve_menu_item(item_name, requested_size=raw_size)

        if not menu_item:
            return {"error": f"'{item_name}' was not found on the menu. Please check the menu for available items."}

        if not menu_item.get("is_available", True):
            return {"error": f"Sorry, {menu_item['name']} is currently unavailable."}

        # Normalize size against menu item's size variants
        resolved_size = self._resolve_size_variant(raw_size, menu_item.get("size_variants"))

        raw_mods_arg = args.get("modifiers")
        raw_spec_arg = args.get("special_instructions")
        has_explicit_mods = bool(raw_mods_arg and any(str(m).strip() for m in raw_mods_arg if m is not None))
        has_explicit_spec = bool(raw_spec_arg and str(raw_spec_arg).strip())
        if not has_explicit_mods and not has_explicit_spec:
            active_utt = getattr(self, "_active_user_utterance", "") or ""
            spoken_notes = self._extract_spoken_item_notes(active_utt, item_name=menu_item["name"])
            if not spoken_notes and item_name:
                spoken_notes = self._extract_spoken_item_notes(item_name, item_name=menu_item["name"])
            if spoken_notes:
                raw_mods_arg = spoken_notes

        # Process modifiers against menu_item["modifier_groups"] using Arabic normalization
        modifiers, merged_instructions = self._resolve_modifiers_and_notes(
            raw_mods_arg,
            raw_spec_arg,
            menu_item,
        )

        resolved_qty = _coerce_positive_qty(args.get("quantity", 1))

        try:
            order_item = await self.order_engine.add_item(
                order_id=self.current_order_id,
                tenant_id=self.tenant_id,
                menu_item_id=UUID(menu_item["id"]),
                quantity=resolved_qty,
                size=resolved_size,
                modifiers=modifiers,
                special_instructions=merged_instructions,
            )

            unit_price = float(round(float(order_item.unit_price or 0.0), 2))
            mod_total = float(round(float(order_item.modifier_total or 0.0), 2))
            item_total = float(round(float(order_item.item_total or 0.0), 2))
            display_mods = self._merge_display_modifiers(modifiers, merged_instructions)

            result_dict = {
                "success": True,
                "item_added": menu_item["name"],
                "quantity": resolved_qty,
                "size": resolved_size,
                "unit_price": unit_price,
                "modifier_total": mod_total,
                "item_total": item_total,
                "modifiers": display_mods,
                "special_instructions": merged_instructions or "",
            }

            try:
                order = await self.order_engine.get_order(self.current_order_id, self.tenant_id)
                if order and hasattr(order, "subtotal"):
                    subtotal = float(round(float(order.subtotal or 0.0), 2))
                    tax = float(round(float(order.tax_amount or 0.0), 2))
                    delivery_fee = float(round(float(getattr(order, "delivery_fee", 0.0) or 0.0), 2))
                    total = float(round(float(order.total or 0.0), 2))
                    result_dict.update({
                        "order_subtotal": subtotal,
                        "order_tax": tax,
                        "order_delivery_fee": delivery_fee,
                        "order_total": total,
                        "order_number": getattr(order, "order_number", ""),
                        "message": f"Added {resolved_qty}x {menu_item['name']}. Current order total: {total:.2f} EGP.",
                    })
            except Exception:
                pass

            return result_dict
        except ValueError as e:
            return {"error": str(e)}

    async def _tool_remove_order_item(self, item_number: int = 1, item_name: Optional[str] = None) -> dict:
        if not self.current_order_id:
            return {"error": "No active order to modify"}
        try:
            cur_ord = await self._refresh_order_in_session(self.current_order_id)
            if not cur_ord or not getattr(cur_ord, "items", None):
                return {"error": "No active order to modify"}
            idx, target_item = self._resolve_cart_item_index(cur_ord, item_number=item_number, item_name=item_name)
            if idx < 0:
                return {"error": f"Item '{item_name or item_number}' was not found in the active order"}
            removed_name = getattr(target_item, "name", None)
            await self.order_engine.remove_item(self.current_order_id, self.tenant_id, idx)
            await self._refresh_order_in_session(self.current_order_id)
            return {
                "success": True,
                "item_name": removed_name,
                "item_number": idx + 1,
                "message": f"Item #{idx + 1} removed from the order",
            }
        except ValueError as e:
            return {"error": str(e)}

    async def _tool_modify_order_item(self, args: dict) -> dict:
        if not self.current_order_id:
            return {"error": "No active order to modify"}
        try:
            cur_ord = await self._refresh_order_in_session(self.current_order_id)
            if not cur_ord or not getattr(cur_ord, "items", None):
                return {"error": "No active order to modify"}

            idx, target_item = self._resolve_cart_item_index(
                cur_ord,
                item_number=args.get("item_number"),
                item_name=args.get("item_name"),
            )
            if idx < 0 or not target_item:
                return {"error": f"Item '{args.get('item_name') or args.get('item_number')}' not found in current order"}

            all_menu_items = await self._ensure_menu_cache()
            target_menu_id = str(getattr(target_item, "menu_item_id", ""))
            menu_item = next(
                (m for m in all_menu_items if str(m.get("id", "")) == target_menu_id),
                None,
            )
            if not menu_item:
                menu_item = await self._resolve_menu_item(getattr(target_item, "name", ""))

            modifications: dict = {}
            if args.get("quantity") is not None:
                modifications["quantity"] = _coerce_positive_qty(args["quantity"])
            if args.get("size") is not None and str(args.get("size")).strip():
                modifications["size"] = self._resolve_size_variant(
                    args["size"],
                    menu_item.get("size_variants") if menu_item else None,
                )

            raw_mods_arg = args.get("modifiers")
            raw_spec_arg = args.get("special_instructions")
            has_mod_arg = ("modifiers" in args and raw_mods_arg is not None) or (
                "special_instructions" in args and raw_spec_arg is not None
            )
            if not has_mod_arg and args.get("quantity") is None and args.get("size") is None:
                active_utt = getattr(self, "_active_user_utterance", "") or ""
                spoken_notes = self._extract_spoken_item_notes(active_utt, item_name=getattr(target_item, "name", ""))
                if spoken_notes:
                    raw_mods_arg = spoken_notes
                    has_mod_arg = True

            if has_mod_arg:
                new_mods, new_merged_notes = self._resolve_modifiers_and_notes(
                    raw_mods_arg,
                    raw_spec_arg,
                    menu_item,
                )
                new_notes_list = [
                    s.strip() for s in re.split(r"[،,;؛]+", new_merged_notes or "") if s.strip()
                ]
                all_incoming_labels = [m.get("name", "") for m in new_mods if m.get("name")] + new_notes_list

                existing_mods_objs = list(getattr(target_item, "modifiers", None) or [])
                kept_mods: list[dict] = []
                seen_mod_keys: set[str] = set()
                for em in existing_mods_objs:
                    em_name = str(getattr(em, "name", "") or "").strip()
                    if not em_name:
                        continue
                    if any(self._addons_conflict(em_name, inc) for inc in all_incoming_labels):
                        continue
                    em_key = normalize_arabic_text(em_name) or em_name.lower()
                    if em_key not in seen_mod_keys:
                        seen_mod_keys.add(em_key)
                        kept_mods.append({
                            "name": em_name,
                            "price_adjustment": float(round(float(getattr(em, "price_adjustment", 0.0) or 0.0), 2)),
                            "is_removal": bool(getattr(em, "is_removal", False)),
                            "modifier_option_id": str(em.modifier_option_id) if getattr(em, "modifier_option_id", None) else None,
                        })

                for nm in new_mods:
                    nm_name = str(nm.get("name", "") or "").strip()
                    if not nm_name:
                        continue
                    nm_key = normalize_arabic_text(nm_name) or nm_name.lower()
                    if nm_key not in seen_mod_keys:
                        seen_mod_keys.add(nm_key)
                        kept_mods.append(nm)

                existing_spec_raw = str(getattr(target_item, "special_instructions", None) or "").strip()
                existing_notes_list = [
                    s.strip() for s in re.split(r"[،,;؛]+", existing_spec_raw) if s.strip()
                ]
                merged_notes_list: list[str] = []
                seen_note_keys: set[str] = set()
                for en in existing_notes_list:
                    if any(self._addons_conflict(en, inc) for inc in all_incoming_labels):
                        continue
                    en_key = normalize_arabic_text(en) or en.lower()
                    if en_key not in seen_note_keys and en_key not in seen_mod_keys:
                        seen_note_keys.add(en_key)
                        merged_notes_list.append(en)
                for nn in new_notes_list:
                    nn_key = normalize_arabic_text(nn) or nn.lower()
                    if nn_key not in seen_note_keys and nn_key not in seen_mod_keys:
                        seen_note_keys.add(nn_key)
                        merged_notes_list.append(nn)

                if existing_mods_objs or kept_mods:
                    modifications["modifiers"] = kept_mods
                modifications["special_instructions"] = "، ".join(merged_notes_list) if merged_notes_list else None

            item = await self.order_engine.modify_item(
                self.current_order_id, self.tenant_id, idx, modifications
            )
            await self._refresh_order_in_session(self.current_order_id)
            applied_mods = self._merge_display_modifiers(
                getattr(item, "modifiers", None) or [],
                getattr(item, "special_instructions", None),
            )
            return {
                "success": True,
                "item_name": item.name,
                "item_number": idx + 1,
                "quantity": item.quantity,
                "size": item.size,
                "modifiers": applied_mods,
                "special_instructions": getattr(item, "special_instructions", None) or "",
                "message": "Item updated",
                "new_total": float(round(float(item.item_total or 0.0), 2)),
            }
        except ValueError as e:
            return {"error": str(e)}

    async def _tool_calculate_total(self) -> dict:
        if not self.current_order_id:
            return {"error": "No active order"}
        total = await self.order_engine.calculate_total(self.current_order_id, self.tenant_id)
        return total

    async def _tool_confirm_and_submit(
        self,
        payment_method: str = "PAY_AT_PICKUP",
        order_type: Optional[str] = None,
        delivery_address: Optional[str] = None,
        state: Optional[dict] = None,
    ) -> dict:
        if not self.current_order_id and self.call_id:
            try:
                active = await self.order_engine.get_active_order_by_call_id(self.call_id, self.tenant_id)
                if active:
                    self.current_order_id = active.id
            except Exception:
                pass

        if not self.current_order_id:
            return {"error": "No active order to confirm"}
        pm = (payment_method or "PAY_AT_PICKUP").upper().replace(" ", "_")
        if pm not in ["PAY_AT_PICKUP", "CASH", "CARD_ON_DELIVERY"]:
            pm = "PAY_AT_PICKUP"
        try:
            existing_order = await self.order_engine.get_order(self.current_order_id, self.tenant_id)
            if not existing_order or not getattr(existing_order, "items", None):
                return {"error": "Cannot confirm an empty order"}

            raw_addr_arg = delivery_address.strip() if isinstance(delivery_address, str) and delivery_address.strip() else None
            clean_addr_arg = self._clean_extracted_address(raw_addr_arg) if raw_addr_arg else None
            addr_arg_status = self._classify_address_completeness(clean_addr_arg) if clean_addr_arg else "none"
            if clean_addr_arg and addr_arg_status != "complete":
                clean_addr_arg = None
            clean_type_arg = order_type.strip().lower() if isinstance(order_type, str) and order_type.strip() else None

            if clean_addr_arg or clean_type_arg in ("pickup", "delivery"):
                eff_arg_type = "delivery" if (clean_addr_arg or raw_addr_arg) else clean_type_arg
                await self.order_engine.update_fulfillment(
                    self.current_order_id,
                    self.tenant_id,
                    order_type=eff_arg_type,
                    delivery_address=clean_addr_arg if clean_addr_arg else "",
                )
                if state is not None:
                    state["order_type"] = eff_arg_type
                    if clean_addr_arg:
                        if clean_addr_arg != state.get("delivery_address"):
                            state["delivery_address"] = clean_addr_arg
                            state["address_confirmed_by_user"] = False
                            state["awaiting_address_verification"] = True
                        state["fulfillment_confirmed"] = True
                        state["awaiting_delivery_address"] = False
                        state["pending_partial_address"] = None
                    elif eff_arg_type == "pickup":
                        state["delivery_address"] = None
                        state["fulfillment_confirmed"] = True
                        state["awaiting_delivery_address"] = False
                        state["awaiting_address_verification"] = False
                        state["address_confirmed_by_user"] = True
                    elif not state.get("delivery_address"):
                        state["fulfillment_confirmed"] = False
                        state["awaiting_delivery_address"] = True
                        state["awaiting_address_verification"] = False
                        state["address_confirmed_by_user"] = False
                existing_order = await self.order_engine.get_order(self.current_order_id, self.tenant_id)

            eff_type = (
                (state.get("order_type") if state else None)
                or (existing_order.order_type.value if hasattr(existing_order.order_type, "value") else str(existing_order.order_type))
                or "pickup"
            )
            eff_addr = (state.get("delivery_address") if state else None) or getattr(existing_order, "delivery_address", None)

            if eff_type == "delivery" and not eff_addr:
                if state is not None:
                    state["awaiting_delivery_address"] = True
                    state["awaiting_fulfillment_for_confirm"] = True
                return {
                    "success": False,
                    "needs_delivery_address": True,
                    "message": "قبل تأكيد الطلب، يجب سؤال العميل عن عنوان التوصيل بالتفصيل لكتابته في الفاتورة.",
                }

            if (
                eff_type == "delivery"
                and eff_addr
                and state is not None
                and state.get("awaiting_address_verification")
                and not state.get("address_confirmed_by_user")
            ):
                return {
                    "success": False,
                    "needs_address_confirmation": True,
                    "delivery_address": eff_addr,
                    "message": f"قبل إرسال الطلب، يجب تأكيد العنوان مع العميل: {eff_addr}",
                }

            if state is not None and not state.get("fulfillment_confirmed") and not eff_addr:
                state["awaiting_fulfillment_for_confirm"] = True
                return {
                    "success": False,
                    "needs_fulfillment_info": True,
                    "message": "قبل تأكيد الطلب، يجب سؤال العميل هل الطلب استلام من المطعم أم توصيل دليفري وما هو عنوان التوصيل.",
                }

            order = await self.order_engine.confirm_order(
                self.current_order_id,
                self.tenant_id,
                pm,
                order_type=eff_type,
                delivery_address=eff_addr,
            )

            if state is not None:
                state["awaiting_fulfillment_for_confirm"] = False
                state["awaiting_delivery_address"] = False
                state["awaiting_address_verification"] = False
                state["address_confirmed_by_user"] = True
                state["pending_partial_address"] = None

            if order.status in (OrderStatus.ACCEPTED, OrderStatus.SENT_TO_POS, OrderStatus.PREPARING, OrderStatus.READY):
                return {
                    "success": True,
                    "order_number": order.order_number,
                    "order_type": order.order_type.value if hasattr(order.order_type, "value") else str(order.order_type),
                    "delivery_address": getattr(order, "delivery_address", None) or "",
                    "delivery_fee": float(round(float(getattr(order, "delivery_fee", 0.0) or 0.0), 2)),
                    "total": float(round(float(order.total or 0.0), 2)),
                    "status": order.status.value,
                    "already_confirmed": True,
                    "message": f"Order #{order.order_number} has already been placed successfully! Total: {order.total:.2f} {getattr(order, 'currency', 'EGP')}.",
                }

            # Submit to POS
            pos_connector = create_pos_connector("local_pos")
            canonical_order = CanonicalOrder(
                order_id=str(order.id),
                order_number=order.order_number,
                items=[
                    CanonicalOrderItem(
                        name=item.name,
                        quantity=item.quantity,
                        unit_price=float(round(float(item.unit_price or 0.0), 2)),
                        size=item.size,
                        modifiers=[{"name": getattr(m, "name", str(m)), "is_removal": getattr(m, "is_removal", False)} for m in (getattr(item, "modifiers", []) or [])],
                        special_instructions=getattr(item, "special_instructions", None),
                    )
                    for item in (order.items or [])
                ],
                subtotal=float(round(float(order.subtotal or 0.0), 2)),
                tax=float(round(float(order.tax_amount or 0.0), 2)),
                total=float(round(float(order.total or 0.0), 2)),
                order_type=order.order_type.value,
                customer_name=order.customer_name,
                customer_phone=order.customer_phone,
                delivery_address=getattr(order, "delivery_address", None),
            )

            pos_result = await pos_connector.create_order(canonical_order)

            if pos_result.success:
                await self.order_engine.submit_to_pos(order, self.tenant_id)
                await self.order_engine.mark_accepted(order, self.tenant_id, pos_result.external_order_id)
                return {
                    "success": True,
                    "order_number": order.order_number,
                    "order_type": order.order_type.value if hasattr(order.order_type, "value") else str(order.order_type),
                    "delivery_address": getattr(order, "delivery_address", None) or "",
                    "delivery_fee": float(round(float(getattr(order, "delivery_fee", 0.0) or 0.0), 2)),
                    "total": float(round(float(order.total or 0.0), 2)),
                    "status": "ACCEPTED",
                    "message": f"Order #{order.order_number} has been placed successfully! Total: {order.total:.2f} {getattr(order, 'currency', 'EGP')}. Payment: {payment_method.replace('_', ' ').title()}.",
                }
            else:
                return {
                    "success": False,
                    "error": f"The restaurant's system couldn't process the order right now: {pos_result.message}",
                }

        except ValueError as e:
            return {"error": str(e)}

    async def _tool_get_order_status(self, order_number: str) -> dict:
        order = await self.order_engine.get_order_by_number(order_number, self.tenant_id, self.restaurant_id)
        if not order:
            return {"error": f"Order #{order_number} was not found"}
        return {
            "order_number": order.order_number,
            "status": order.status.value,
            "total": float(round(float(order.total or 0.0), 2)),
            "item_count": len(order.items),
            "created_at": str(order.created_at),
        }

    async def _tool_cancel_order(self, order_number: str, reason: str) -> dict:
        clean_num = str(order_number or "").strip().lstrip("#")
        order = await self.order_engine.get_order_by_number(clean_num, self.tenant_id, self.restaurant_id)
        if not order:
            return {"error": f"Order #{clean_num} was not found"}

        same_call = bool(
            self.call_id
            and getattr(order, "call_id", None)
            and str(order.call_id) == str(self.call_id)
        )

        def _norm_phone(p: Optional[str]) -> str:
            return "".join(ch for ch in (p or "") if ch.isdigit() or ch == "+")

        caller_p = _norm_phone(self.caller_phone)
        order_p = _norm_phone(getattr(order, "customer_phone", None))
        same_phone = bool(caller_p and order_p and caller_p == order_p)

        if not (same_call or same_phone):
            return {
                "allowed": False,
                "method": "manual_review",
                "reason": "لأمان طلبات العملاء، يرجى الاتصال من نفس رقم الهاتف المسجل على الطلب أو التحدث مع مسؤول الصالة.",
            }

        result = await self.cancellation_engine.execute_cancellation(order.id, self.tenant_id, reason)
        return result


    async def _tool_escalate(self, reason: str, priority: str) -> dict:
        escalation = await self.escalation_service.create_escalation(
            call_id=self.call_id,
            tenant_id=self.tenant_id,
            restaurant_id=self.restaurant_id,
            location_id=self.location_id,
            reason="CUSTOMER_REQUEST",
            priority=priority,
            description=reason,
        )
        return {
            "success": True,
            "message": "تم تحويل استفساركم إلى مسؤول الصالة على شاشة المطعم وسيتابع معكم فوراً.",
            "escalation_id": str(escalation.id),
        }

    # ── Data Loaders ──

    async def _get_restaurant_data(self) -> dict:
        result = await self.db.execute(
            select(Restaurant).where(Restaurant.id == self.restaurant_id)
        )
        r = result.scalar_one_or_none()
        if not r:
            return {}
        loc_result = await self.db.execute(
            select(Location).where(Location.id == self.location_id)
        )
        loc = loc_result.scalar_one_or_none()
        return {
            "name": r.name,
            "cuisine_type": r.cuisine_type,
            "tax_rate": r.tax_rate,
            "delivery_fee": float(getattr(r, "default_delivery_fee", 25.0) or 25.0),
            "address": f"{loc.address_line1}, {loc.city}, {loc.state} {loc.zip_code}" if loc else "",
            "phone": loc.phone if loc else "",
        }

    async def _get_ai_config(self) -> dict:
        result = await self.db.execute(
            select(AIConfig).where(AIConfig.restaurant_id == self.restaurant_id)
        )
        config = result.scalar_one_or_none()
        if not config:
            return {}
        return {
            "ai_name": config.ai_name,
            "voice_id": config.voice_id,
            "language": config.language,
            "personality": config.personality,
            "greeting": config.greeting,
            "upselling_enabled": config.upselling_enabled,
            "upselling_prompt": config.upselling_prompt,
            "cancellation_window_minutes": config.cancellation_window_minutes,
            "confidence_execute": config.confidence_execute,
            "confidence_confirm": config.confidence_confirm,
            "max_clarification_attempts": config.max_clarification_attempts,
        }

    async def _log_turn(
        self,
        role: str,
        content: str,
        tool_name: str = None,
        tool_args: dict = None,
        tool_result: dict = None,
        latency_ms: int = None,
        state: Optional[dict] = None,
        turn_index: Optional[int] = None,
    ):
        """Log a conversation turn to the database using in-memory state/turn_index."""
        if turn_index is not None:
            turn_idx = turn_index
        elif state is not None:
            turn_idx = state.get("turn_index", self.turn_index)
        else:
            turn_idx = self.turn_index

        safe_result = None
        if tool_result is not None:
            try:
                safe_result = json.loads(json.dumps(tool_result, default=str))
            except Exception:
                safe_result = {"raw": str(tool_result)[:1000]}

        turn = Conversation(
            call_id=self.call_id,
            tenant_id=self.tenant_id,
            turn_index=turn_idx,
            role=role,
            content=content[:2000],  # Truncate very long content
            tool_name=tool_name,
            tool_args=tool_args,
            tool_result=safe_result,
            latency_ms=latency_ms,
        )
        self.db.add(turn)
        await self.db.flush()
