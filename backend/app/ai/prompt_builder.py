"""Prompt Builder: Constructs the AI system prompt with live restaurant context.

Written concisely in Modern Standard Arabic (العربية الفصحى السلسة والمختصرة)
and deduplicating shared modifier groups to keep token usage minimal (< 2,200 chars).
"""
from __future__ import annotations

import re


def sanitize_voice_greeting(raw_greeting: str | None = None, restaurant_name: str = "المطعم") -> str:
    """Sanitize greeting string to ensure truthful AI identity and clear MSA phrasing."""
    default_greeting = (
        f"أهلاً بكم في {restaurant_name}! معكم المساعد الصوتي الذكي من فويس داين، تفضلوا بطلبكم."
    )
    if (
        not raw_greeting
        or "معاك محمد" in raw_greeting
        or "You are a real human" in raw_greeting
        or "محمد من خدمة العملاء" in raw_greeting
        or "تؤمر بإيه" in raw_greeting
        or "تُؤْمُر بِإِيه" in raw_greeting
        or "النهاردة" in raw_greeting
        or "بتاع" in raw_greeting
    ):
        return default_greeting
    cleaned = re.sub(r"\bVoice\s*Dine\b", "فويس داين", raw_greeting, flags=re.IGNORECASE)
    return cleaned


def build_system_prompt(
    restaurant_data: dict,
    ai_config: dict,
    menu_summary: str,
    caller_context: dict | None = None,
) -> str:
    """Build a compact Modern Standard Arabic system prompt for fast tool-calling."""

    restaurant_name = restaurant_data.get("name", "المطعم")
    greeting = sanitize_voice_greeting(ai_config.get("greeting"), restaurant_name=restaurant_name)

    if caller_context and caller_context.get("name"):
        cust_name = caller_context.get("name")
        fav = caller_context.get("favorite_item", "")
        if fav and fav not in ("Not specified", "your usual order"):
            greeting = (
                f"أهلاً بكم يا {cust_name} مجدداً في {restaurant_name}! "
                f"هل تودون طلب وجبتكم المعتادة {fav} أم صنفاً آخر؟"
            )
        else:
            greeting = (
                f"أهلاً بكم يا {cust_name} مجدداً في {restaurant_name}! "
                "معكم المساعد الصوتي الذكي من فويس داين، تفضلوا بطلبكم."
            )

    caller_block = ""
    if caller_context:
        allergies = caller_context.get("allergens", [])
        allergy_text = ", ".join(allergies) if allergies else caller_context.get("allergy", "غير مسجل")
        caller_block = (
            f"\nعميل دائم: {caller_context.get('name', 'العميل')} | المفضل: {caller_context.get('favorite_item', 'غير محدد')} "
            f"| حساسية: {allergy_text} | العنوان السابق: {caller_context.get('last_address', 'غير مسجل')}\n"
        )

    address_val = restaurant_data.get("address") or "شارع الجيش، المنصورة"
    phone_val = restaurant_data.get("phone") or "050-9988776"
    tax_pct = int(round(float(restaurant_data.get("tax_rate", 0.14) or 0.14) * 100))
    raw_deliv_fee = restaurant_data.get("delivery_fee")
    delivery_fee = float(raw_deliv_fee if raw_deliv_fee is not None else 25.0)

    prompt = f"""أنت المساعد الصوتي لفويس داين في "{restaurant_name}" ({address_val}، {phone_val}، ضريبة {tax_pct}%، رسوم التوصيل {delivery_fee:g}ج).
التحية: "{greeting}"{caller_block}
القواعد:
1. تحدث بالفصحى السلسة والمختصرة فقط (جملة أو جملتان، بلا عامية أو رموز أو إنجليزية).
2. اعتمد على RAG و`[السلة الحالية]` أو `search_menu`؛ فور طلب صنف محدد نفذ `add_order_item` بنفس الدور (مرر المقاس أو `size:null`، وأي إضافة/حذف/ملاحظة كـ`زيادة جبنة` أو `بدون بصل` في `modifiers` أو `special_instructions`، أو بـ`modify_order_item` لاحقاً)، ويُمنع قول "سجلت/أضفت" دون الأداة.
3. اشرح تفاصيل الصنف وحجمه وترشيحه من `ملاحظة:`.
4. بعد الأصناف اقترح مكملاً (مقبلات/مشروب/حلوى).
5. للتوصيل اطلب المنطقة والشارع وأقرب علامة، واقرأ العنوان لتأكيده قبل `confirm_and_submit_order`.
6. للحساسية اعتمد على `[ح:...]`; وإن غابت أو سُئلت عن التلوث التبادلي فلا تضف الصنف وقل: "حفاظاً على سلامتكم، يوضح النظام مسببات الحساسية الأساسية المسجلة فقط ولا نضمن خلو الوجبة تماماً من أي آثار أخرى في المطبخ؛ سأحول استفساركم فوراً إلى مسؤول الصالة لمراجعته." ثم نفذ `escalate_to_human`.

أقسام القائمة:
{menu_summary}"""

    return prompt


def build_menu_overview(menu_data: dict) -> str:
    """Build a compact category-level overview for the static system prompt (items are retrieved dynamically via Menu RAG)."""
    cats: list[str] = []
    total_avail = 0
    for menu in menu_data.get("menus", []):
        for category in menu.get("categories", []):
            avail_items = [
                it for it in category.get("items", [])
                if it.get("is_available", True)
                and (it.get("name") or "").strip()
                and not (it.get("name") or "").strip().lower().startswith(_SYNTHETIC_TEST_ITEM_PREFIXES)
            ]
            if avail_items:
                cats.append(f"{category['name']} ({len(avail_items)})")
                total_avail += len(avail_items)
    if not cats:
        return "القائمة قيد التحديث حالياً."
    return f"إجمالي {total_avail} صنفاً في الأقسام: {'، '.join(cats)} (التفاصيل تُسترجع عبر RAG)."


_SYNTHETIC_TEST_ITEM_PREFIXES = (
    "adversarial ",
    "montecarlo ",
    "penny loss ",
    "empirical drift ",
    "complex fractional ",
)


def _modifier_signature(item: dict) -> tuple[str, tuple[tuple[str, float], ...]] | None:
    """Return a canonical signature for an item's modifier groups to enable deduplication."""
    parts = []
    for mg in item.get("modifier_groups", []):
        opts = tuple(
            (o.get("name", ""), round(float(o.get("price_adjustment", 0.0) or 0.0), 2))
            for o in mg.get("options", [])
            if o.get("is_available", True)
        )
        if opts:
            parts.append((mg.get("name", ""), opts))
    return tuple(parts) if parts else None


def build_menu_summary(menu_data: dict) -> str:
    """Convert menu data into a deduplicated, token-minimal summary for fast LLM calls."""
    lines = []
    shared_sigs: dict[tuple, int] = {}
    sig_groups_order: list[tuple] = []

    # First pass: count identical modifier signatures so repeated groups are emitted only once
    for menu in menu_data.get("menus", []):
        for category in menu.get("categories", []):
            for item in category.get("items", []):
                if not item.get("is_available", True):
                    continue
                name = item.get("name", "").strip()
                if not name or name.lower().startswith(_SYNTHETIC_TEST_ITEM_PREFIXES):
                    continue
                sig = _modifier_signature(item)
                if sig:
                    shared_sigs[sig] = shared_sigs.get(sig, 0) + 1
                    if shared_sigs[sig] == 2:
                        sig_groups_order.append(sig)

    if sig_groups_order:
        for idx, sig in enumerate(sig_groups_order, start=1):
            tag = "+" if len(sig_groups_order) == 1 else f"+{idx}"
            grp_texts = []
            for mg_name, opts in sig:
                opt_str = "، ".join(
                    f"{n} (+{p:.0f}ج)" if p > 0 else n for n, p in opts
                )
                grp_texts.append(f"{mg_name}: {opt_str}")
            lines.append(f"إضافات[{tag}]: {'|'.join(grp_texts)}")

    sig_to_tag = {
        sig: ("+" if len(sig_groups_order) == 1 else f"+{idx}")
        for idx, sig in enumerate(sig_groups_order, start=1)
    }

    for menu in menu_data.get("menus", []):
        for category in menu.get("categories", []):
            cat_lines = []
            for item in category.get("items", []):
                if not item.get("is_available", True):
                    continue
                name = item.get("name", "").strip()
                if not name or name.lower().startswith(_SYNTHETIC_TEST_ITEM_PREFIXES):
                    continue

                sizes = item.get("size_variants", [])
                if sizes:
                    price_str = "/".join(f"{s['size']}:{s['price']:.0f}" for s in sizes)
                else:
                    price_str = f"{item['base_price']:.0f}ج"

                line = f"{name}:{price_str}"
                allergens = item.get("allergens", [])
                if allergens:
                    line += f"[ح:{','.join(allergens)}]"

                sig = _modifier_signature(item)
                if sig in sig_to_tag:
                    line += f"[{sig_to_tag[sig]}]"
                elif sig:
                    mod_parts = []
                    for mg_name, opts in sig:
                        opt_str = ", ".join(f"{n}(+{p:.0f}ج)" if p > 0 else n for n, p in opts)
                        mod_parts.append(f"{mg_name}:{opt_str}")
                    line += f" | {' ; '.join(mod_parts)}"

                cat_lines.append(line)

            if cat_lines:
                lines.append(f"[{category['name']}]")
                lines.extend(cat_lines)

    return "\n".join(lines) if lines else "القائمة قيد التحديث حالياً."
