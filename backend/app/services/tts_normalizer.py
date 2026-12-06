"""Pre-TTS Modern Standard Arabic Normalizer (`tts_normalizer.py`).

Transforms raw LLM/fallback text into clean, natural **Modern Standard Arabic (الفصحى)**
optimized for neural TTS engines (`edge-tts` `ar-SA-HamedNeural` / `ar-SA-ZariyahNeural` and ElevenLabs):
1. Strips chain-of-thought (`<think>...</think>`), Markdown, emojis, URLs, and parenthetical tags.
2. Replaces any stray colloquial Egyptian expressions with clear, fluent Modern Standard Arabic.
3. Converts integers, decimals, prices (`125 EGP`, `75ج`, `190.50 جنيه`), clock times (`2:30`),
   percentages (`14%`), multipliers (`2x`), phone numbers, and order IDs into proper MSA words
   (`مئة وخمسة وعشرون جنيهاً`, `الثانية والنصف`, `أربعة عشر بالمئة`).
4. Transliterates English brand/menu/domain terms (`VoiceDine` -> `فويس داين`, `Mozzarella` -> `موتزاريلا`)
   so speech flows cleanly without mid-sentence foreign accent switches.

Preserves `normalize_egyptian_speech` and `apply_light_egyptian_tashkeel` symbols as backward-compatible
aliases so existing imports continue to work seamlessly.
"""
from __future__ import annotations

import re

# ── Arabic-Indic Digit Normalization ──

_ARABIC_INDIC_MAP = str.maketrans("٠١٢٣٤٥٦٧٨٩٫", "0123456789.")

# ── Modern Standard Arabic Number Tables ──

_ONES = {
    0: "صفر",
    1: "واحد",
    2: "اثنان",
    3: "ثلاثة",
    4: "أربعة",
    5: "خمسة",
    6: "ستة",
    7: "سبعة",
    8: "ثمانية",
    9: "تسعة",
    10: "عشرة",
    11: "أحد عشر",
    12: "اثنا عشر",
    13: "ثلاثة عشر",
    14: "أربعة عشر",
    15: "خمسة عشر",
    16: "ستة عشر",
    17: "سبعة عشر",
    18: "ثمانية عشر",
    19: "تسعة عشر",
}

_TENS = {
    20: "عشرون",
    30: "ثلاثون",
    40: "أربعون",
    50: "خمسون",
    60: "ستون",
    70: "سبعون",
    80: "ثمانون",
    90: "تسعون",
}

_HUNDREDS = {
    100: "مئة",
    200: "مئتان",
    300: "ثلاثمئة",
    400: "أربعمئة",
    500: "خمسمئة",
    600: "ستمئة",
    700: "سبعمئة",
    800: "ثمانمئة",
    900: "تسعمئة",
}

_ORDINALS_HOUR = {
    0: "الثانية عشرة",
    1: "الواحدة",
    2: "الثانية",
    3: "الثالثة",
    4: "الرابعة",
    5: "الخامسة",
    6: "السادسة",
    7: "السابعة",
    8: "الثامنة",
    9: "التاسعة",
    10: "العاشرة",
    11: "الحادية عشرة",
    12: "الثانية عشرة",
}

_PHONE_DIGITS = {str(d): _ONES[d] for d in range(10)}


def number_to_msa_words(n: int) -> str:
    """Convert an integer (0..999,999) into fluent Modern Standard Arabic words."""
    if n < 0:
        return f"ناقص {number_to_msa_words(-n)}"
    if n in _ONES:
        return _ONES[n]
    if n in _TENS:
        return _TENS[n]
    if n < 100:
        unit = n % 10
        ten = (n // 10) * 10
        if unit == 0:
            return _TENS[ten]
        return f"{_ONES[unit]} و{_TENS[ten]}"

    if n in _HUNDREDS:
        return _HUNDREDS[n]
    if n < 1000:
        hundred = (n // 100) * 100
        remainder = n % 100
        if remainder == 0:
            return _HUNDREDS[hundred]
        return f"{_HUNDREDS[hundred]} و{number_to_msa_words(remainder)}"

    if n < 1_000_000:
        thousands = n // 1000
        remainder = n % 1000
        if thousands == 1:
            th_str = "ألف"
        elif thousands == 2:
            th_str = "ألفان"
        elif 3 <= thousands <= 10:
            th_str = f"{_ONES[thousands]} آلاف"
        else:
            th_str = f"{number_to_msa_words(thousands)} ألف"

        if remainder == 0:
            return th_str
        return f"{th_str} و{number_to_msa_words(remainder)}"

    return str(n)


# Backward-compatible alias preserved for orchestrator/facade imports
number_to_egyptian_words = number_to_msa_words


def price_to_msa_words(amount_str: str) -> str:
    """Convert numeric prices like '125', '75', or '190.50' into proper MSA pounds."""
    cleaned_num = (amount_str or "").translate(_ARABIC_INDIC_MAP).replace(",", ".").strip()
    try:
        val = float(cleaned_num)
    except (ValueError, TypeError):
        return f"{amount_str} جنيهاً"

    integer_part = int(val)
    fraction = round((val - integer_part) * 100)

    if integer_part == 0 and fraction > 0:
        int_words = ""
    elif integer_part == 1:
        int_words = "جنيه واحد"
    elif integer_part == 2:
        int_words = "جنيهان"
    elif 3 <= (integer_part % 100) <= 10:
        int_words = f"{number_to_msa_words(integer_part)} جنيهات"
    else:
        int_words = f"{number_to_msa_words(integer_part)} جنيهاً"

    frac_words = ""
    if fraction == 50:
        frac_words = "ونصف" if int_words else "نصف جنيه"
    elif fraction == 25:
        frac_words = "وربع" if int_words else "ربع جنيه"
    elif fraction == 75:
        frac_words = "وثلاثة أرباع" if int_words else "ثلاثة أرباع جنيه"
    elif fraction > 0:
        pt_words = number_to_msa_words(fraction)
        unit = "قرش" if fraction == 1 else ("قرشان" if fraction == 2 else ("قروش" if 3 <= (fraction % 100) <= 10 else "قرشاً"))
        frac_words = f"و{pt_words} {unit}" if int_words else f"{pt_words} {unit}"

    if int_words and frac_words:
        return f"{int_words} {frac_words}".strip()
    if int_words:
        return int_words
    if frac_words:
        return frac_words
    return "صفر جنيهاً"


price_to_egyptian_words = price_to_msa_words


def time_to_msa_words(hour_str: str, minute_str: str, period_str: str | None = None) -> str:
    """Convert '2:30' or '11:00 PM' into fluent MSA ('الثانية والنصف')."""
    try:
        raw_h = int(hour_str.translate(_ARABIC_INDIC_MAP))
        raw_m = int(minute_str.translate(_ARABIC_INDIC_MAP))
    except (ValueError, TypeError):
        return f"{hour_str} و{minute_str}"

    if raw_h > 23 or raw_m > 59:
        return f"{number_to_msa_words(raw_h)} و{number_to_msa_words(raw_m)}"

    inferred_period = ""
    if raw_h == 0:
        h12 = 12
        inferred_period = "ليلاً"
    elif raw_h > 12:
        h12 = raw_h - 12
        inferred_period = "مساءً"
    else:
        h12 = raw_h

    next_h12 = 1 if h12 == 12 else h12 + 1
    h_word = _ORDINALS_HOUR.get(h12, number_to_msa_words(h12))
    next_h_word = _ORDINALS_HOUR.get(next_h12, number_to_msa_words(next_h12))

    if raw_m == 0:
        spoken = h_word
    elif raw_m == 15:
        spoken = f"{h_word} والربع"
    elif raw_m == 20:
        spoken = f"{h_word} والثلث"
    elif raw_m == 30:
        spoken = f"{h_word} والنصف"
    elif raw_m == 40:
        spoken = f"{next_h_word} إلا ثلثاً"
    elif raw_m == 45:
        spoken = f"{next_h_word} إلا ربعاً"
    else:
        spoken = f"{h_word} و{number_to_msa_words(raw_m)} دقيقة"

    p = (period_str or "").strip().lower()
    period_out = ""
    if p in ("am", "ص", "صباحا", "صباحاً", "الصبح"):
        period_out = "صباحاً"
    elif p in ("pm", "م", "مساء", "مساءً", "بالليل", "ليلاً", "ليلا"):
        period_out = "مساءً" if p != "بالليل" else "ليلاً"
    elif inferred_period:
        period_out = inferred_period

    return f"{spoken} {period_out}".strip()


time_to_egyptian_words = time_to_msa_words

# ── Pre-Compiled Cleanup & Conversion Patterns ──

_THINK_BLOCK_RE = re.compile(r"<think>[\s\S]*?(?:</think>|$)", re.IGNORECASE)
_URL_RE = re.compile(r"https?://\S+|www\.\S+", re.IGNORECASE)
_MARKDOWN_SYMBOL_RE = re.compile(r"[*#_`|~>\[\]]")
_EMOJI_RE = re.compile(
    r"[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0001F1E6-\U0001F1FF\uFE0F\u200d]"
)
_DIACRITICS_EGY_CLEANUP_RE = re.compile(r"[\u064E\u064F\u0650\u0651\u0652]")

_AR_LEFT = r"(?<![\u0600-\u06FF])"
_AR_RIGHT = r"(?![\u0600-\u06FF])"

# Convert stray colloquial expressions into crisp Modern Standard Arabic
_COLLOQUIAL_TO_MSA_SUBS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(rf"{_AR_LEFT}(?:معلش|معليش){_AR_RIGHT}"), "عذراً"),
    (re.compile(rf"{_AR_LEFT}(?:دلوقتي|دلوقت){_AR_RIGHT}"), "الآن"),
    (re.compile(rf"{_AR_LEFT}(?:عشان|علشان){_AR_RIGHT}"), "لكي"),
    (re.compile(rf"{_AR_LEFT}(?:كده|كدا){_AR_RIGHT}"), ""),
    (re.compile(rf"{_AR_LEFT}إزاي{_AR_RIGHT}"), "كيف"),
    (re.compile(rf"{_AR_LEFT}مش{_AR_RIGHT}"), "ليس"),
    (re.compile(rf"{_AR_LEFT}تؤمر بإيه(?:\s+النهاردة)?{_AR_RIGHT}"), "تفضلوا بطلبكم"),
    (re.compile(rf"{_AR_LEFT}بتاع{_AR_RIGHT}"), "الخاص بـ"),
    (re.compile(rf"{_AR_LEFT}بتاتس{_AR_RIGHT}"), "بطاطس"),
    (re.compile(r"للإلتقاط|للالتقاط"), "الاستلام من المطعم"),
    (re.compile(r"مسودة\s*(?:طلب|الطلب)"), "الطلب"),
    (re.compile(rf"{_AR_LEFT}مسودة{_AR_RIGHT}"), "طلب"),
)

_PHONE_RE = re.compile(r"(?<!\d)(?:\+?20\s*|0)(?:1[0125]\d{8}|\d{1,2}[-\s]\d{6,8})(?!\d)")
_TIME_RE = re.compile(
    r"(?<!\d)(\d{1,2}):(\d{2})(?:\s*(am|pm|ص|م|صباحاً|صباحا|مساءً|مساء|الصبح|بالليل|ليلاً|ليلا))?(?!\w)",
    re.IGNORECASE,
)
_PERCENT_AFTER_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*[%٪]")
_PERCENT_BEFORE_RE = re.compile(r"[%٪]\s*(\d+(?:[.,]\d+)?)")
_MULTIPLIER_AFTER_RE = re.compile(r"(?<!\w)(\d{1,2})\s*[xX×](?=\s|$|[\u0600-\u06FF])")
_MULTIPLIER_BEFORE_RE = re.compile(r"(?:^|\s)[xX×]\s*(\d{1,2})(?!\d)")

_CURRENCY_PATTERNS: tuple[tuple[re.Pattern[str], object], ...] = (
    (re.compile(r"\$\s?(\d+(?:[.,]\d+)?)"), lambda m: price_to_msa_words(m.group(1))),
    (re.compile(r"(\d+(?:[.,]\d+)?)\s?\$"), lambda m: price_to_msa_words(m.group(1))),
    (re.compile(r"(\d+(?:[.,]\d+)?)\s*(?:دولار|دولارات)"), lambda m: price_to_msa_words(m.group(1))),
    (re.compile(r"(\d+(?:[.,]\d+)?)\s*USD\b", re.IGNORECASE), lambda m: price_to_msa_words(m.group(1))),
    (re.compile(r"\bEGP\s*(\d+(?:[.,]\d+)?)", re.IGNORECASE), lambda m: price_to_msa_words(m.group(1))),
    (re.compile(r"(\d+(?:[.,]\d+)?)\s*EGP\b", re.IGNORECASE), lambda m: price_to_msa_words(m.group(1))),
    (re.compile(r"(\d+(?:[.,]\d+)?)\s*ج\.?م\b"), lambda m: price_to_msa_words(m.group(1))),
    (re.compile(r"(\d+(?:[.,]\d+)?)\s*جنيه(?:ات|اً|ا)?"), lambda m: price_to_msa_words(m.group(1))),
    (re.compile(r"(\d+(?:[.,]\d+)?)\s*ج(?![\u0600-\u06FF])"), lambda m: price_to_msa_words(m.group(1))),
)

_ORDER_ALPHA_RE = re.compile(r"(?:رقم\s+)?#?([A-Za-z]{2,6})-(\d{1,6})\b")
_ORDER_HASH_RE = re.compile(r"(?:رقم\s+)?#(\d{1,6})\b")
_DECIMAL_NUMBER_RE = re.compile(r"(?<!\d)(\d{1,4})\.(\d{1,2})(?!\d)")
_STANDALONE_NUMBER_RE = re.compile(r"(?<!\d)(\d{1,5})(?!\d)")

_LATIN_TRANSLITERATIONS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bVoice\s*Dine\b", re.IGNORECASE), "فويس داين"),
    (re.compile(r"\bBella\s+Napoli\s+Pizzeria\b", re.IGNORECASE), "بيلا نابولي بيتزيريا"),
    (re.compile(r"\bBella\s+Napoli\b", re.IGNORECASE), "بيلا نابولي"),
    (re.compile(r"\bPizzeria\b", re.IGNORECASE), "بيتزيريا"),
    (re.compile(r"\bMargherita\b", re.IGNORECASE), "مارجريتا"),
    (re.compile(r"\bPepperoni\b", re.IGNORECASE), "بيبروني"),
    (re.compile(r"\bDiavola\b", re.IGNORECASE), "ديافولا"),
    (re.compile(r"\bQuattro\s+Formaggi\b", re.IGNORECASE), "كواترو فورماجي"),
    (re.compile(r"\bFettuccine\s+Alfredo\b", re.IGNORECASE), "فيتوتشيني ألفريدو"),
    (re.compile(r"\bAlfredo\b", re.IGNORECASE), "ألفريدو"),
    (re.compile(r"\bLasagna\b", re.IGNORECASE), "لازانيا"),
    (re.compile(r"\bPenne\s+Arrabbiata\b", re.IGNORECASE), "بيني أرابياتا"),
    (re.compile(r"\bTiramisu\b", re.IGNORECASE), "تيراميسو"),
    (re.compile(r"\bNutella\b", re.IGNORECASE), "نوتيلا"),
    (re.compile(r"\bEspresso\b", re.IGNORECASE), "إسبريسو"),
    (re.compile(r"\bCappuccino\b", re.IGNORECASE), "كابتشينو"),
    (re.compile(r"\bShawarma\b", re.IGNORECASE), "شاورما"),
    (re.compile(r"\bZinger\b", re.IGNORECASE), "زنجر"),
    (re.compile(r"\bCrispy\b", re.IGNORECASE), "كريسبي"),
    (re.compile(r"\bBurger\b", re.IGNORECASE), "برجر"),
    (re.compile(r"\bCheeseburger\b", re.IGNORECASE), "تشيز برجر"),
    (re.compile(r"\bCombo\b", re.IGNORECASE), "كومبو"),
    (re.compile(r"\bFries\b", re.IGNORECASE), "بطاطس"),
    (re.compile(r"\bMozzarella\b", re.IGNORECASE), "موتزاريلا"),
    (re.compile(r"\bCheddar\b", re.IGNORECASE), "شيدر"),
    (re.compile(r"\bRanch\b", re.IGNORECASE), "رانش"),
    (re.compile(r"\bBBQ\b", re.IGNORECASE), "باربيكيو"),
    (re.compile(r"\bSpicy\b", re.IGNORECASE), "حار"),
    (re.compile(r"\bPepsi\b", re.IGNORECASE), "بيبسي"),
    (re.compile(r"\b7\s*Up\b|\bSeven\s+Up\b", re.IGNORECASE), "سفن أب"),
    (re.compile(r"\bMirinda\b", re.IGNORECASE), "ميرندا"),
    (re.compile(r"\bSprite\b", re.IGNORECASE), "سبرايت"),
    (re.compile(r"\bCoca[-\s]?Cola\b|\bCola\b|\bCoke\b", re.IGNORECASE), "كولا"),
    (re.compile(r"\bSingle\b", re.IGNORECASE), "صغير"),
    (re.compile(r"\bDouble\b", re.IGNORECASE), "مضاعف"),
    (re.compile(r"\bLarge\b", re.IGNORECASE), "كبير"),
    (re.compile(r"\bMedium\b", re.IGNORECASE), "وسط"),
    (re.compile(r"\bSmall\b", re.IGNORECASE), "صغير"),
    (re.compile(r"\bPickup\b|\bTakeaway\b", re.IGNORECASE), "استلام من المطعم"),
    (re.compile(r"\bDelivery\b", re.IGNORECASE), "توصيل"),
    (re.compile(r"\bCash\b", re.IGNORECASE), "نقداً"),
    (re.compile(r"\bVAT\b", re.IGNORECASE), "ضريبة"),
    (re.compile(r"\bPOS\b", re.IGNORECASE), "نقطة البيع"),
    (re.compile(r"\bKDS\b", re.IGNORECASE), "شاشة المطبخ"),
    (re.compile(r"\bOK\b|\bOkay\b", re.IGNORECASE), "حسناً"),
    (re.compile(r"\bMansoura\b", re.IGNORECASE), "المنصورة"),
    (re.compile(r"\bDakahlia\b", re.IGNORECASE), "الدقهلية"),
    (re.compile(r"\bCairo\b", re.IGNORECASE), "القاهرة"),
    (re.compile(r"\bMaadi\b", re.IGNORECASE), "المعادي"),
)


def _format_phone_for_speech(match: re.Match) -> str:
    raw = match.group(0)
    digits = [ch for ch in raw if ch.isdigit()]
    if raw.lstrip().startswith("+20") and len(digits) >= 11:
        digits = ["0"] + digits[2:]
    return " ".join(_PHONE_DIGITS.get(d, d) for d in digits)


def _format_order_number(num_str: str) -> str:
    try:
        return f"رقم {number_to_msa_words(int(num_str))}"
    except Exception:
        return f"رقم {num_str}"


def _format_decimal_number(match: re.Match) -> str:
    whole_s, frac_s = match.group(1), match.group(2)
    whole = int(whole_s)
    frac = int(frac_s.ljust(2, "0")[:2])
    whole_w = number_to_msa_words(whole)
    if frac == 50:
        return f"{whole_w} ونصف"
    if frac == 25:
        return f"{whole_w} وربع"
    if frac == 75:
        return f"{whole_w} وثلاثة أرباع"
    if frac == 0:
        return whole_w
    return f"{whole_w} فاصلة {number_to_msa_words(int(frac_s))}"


def _format_percentage(match: re.Match) -> str:
    num_s = match.group(1).replace(",", ".").strip()
    dec_match = re.match(r"^(\d+)\.(\d+)$", num_s)
    if dec_match:
        return f"{_format_decimal_number(dec_match)} بالمئة"
    return f"{number_to_msa_words(int(float(num_s)))} بالمئة"


def sanitize_spoken_text(text: str) -> str:
    """Clean LLM/fallback text for chat UI bubbles and downstream MSA TTS synthesis."""
    if not text:
        return ""

    text = _THINK_BLOCK_RE.sub(" ", text)
    text = _URL_RE.sub(" ", text)
    text = re.sub(r"-{2,}", " ", text)
    text = re.sub(r"={2,}", " ", text)
    text = re.sub(r"(?m)^#{1,6}\s+", "", text)
    # Convert order hashtags (#1005 / # 1005 / #LPOS-1042) to spoken 'رقم ...' and strip standalone '#'
    text = re.sub(r"(?:رقم\s+)?#\s*[A-Za-z]{2,6}-([0-9٠-٩]{1,6})\b", r"رقم \1", text)
    text = re.sub(r"(?:رقم\s+)?#\s*([0-9٠-٩]{1,6})\b", r"رقم \1", text)
    text = text.replace("#", " ")
    text = re.sub(r"\*{0,2}الخطوة\s*\d+\s*:\*{0,2}[^.\n\-]+", "", text)
    text = re.sub(r"(?:الخطوة الأولى|الخطوة الثانية|الخطوة الثالثة|الخطوة الرابعة)[:\s]*[^.\n\-]*", "", text)
    text = re.sub(r"\s*\((?:أقوم|جاري|سأقوم|أحسب|سأقوم بـ|قمت بـ|أنشئ|إنشاء)[^)]*\)", "", text)
    text = re.sub(r"\s*\([A-Za-z0-9\s/_.,+-]+\)", "", text)
    text = re.sub(r"\s*\(([^)]+)\)", r"، \1، ", text)

    for pattern, replacement in _COLLOQUIAL_TO_MSA_SUBS:
        text = pattern.sub(replacement, text)

    text = re.sub(r"\*\*([^*]+)\*\*", r"\1", text)
    text = re.sub(r"\*([^*]+)\*", r"\1", text)
    text = re.sub(r"__([^_]+)__", r"\1", text)
    text = re.sub(r"`([^`]+)`", r"\1", text)
    text = re.sub(r"[*_~`]", "", text)
    text = re.sub(r"(?:^|\s)[-•]\s+", " ", text)

    text = re.sub(r"(?:\.{2,}|…+)\s*$", ".", text)
    text = re.sub(r"(?:\.{2,}|…+)", "، ", text)
    text = re.sub(r"\s+([.،!؟])", r"\1", text)
    text = re.sub(r"([،!؟])(?=[^\s،!؟])", r"\1 ", text)
    text = re.sub(r"[،,]{2,}", "، ", text)
    text = re.sub(r"\s{2,}", " ", text)

    return text.strip(" ،,")


def apply_light_egyptian_tashkeel(text: str) -> str:
    """Backward-compatible no-op preserved for callers expecting this helper in MSA mode."""
    return text


def _expand_fractional_egp_pre_tts(text: str) -> str:
    """Normalize fractional EGP strings like '188.1 جنيه' or '188.10 جنيه' or '188.0 جنيه'
    before generic decimal expansion so TTS never utters 'فاصل' / 'فاصلة'."""

    def _repl_egp_fraction(match: re.Match) -> str:
        whole_str = match.group(1)
        frac_str = match.group(2)
        piastres = int(frac_str.ljust(2, "0")[:2])
        whole_val = int(whole_str)
        if piastres <= 0:
            return f"{whole_val} جنيه"
        if piastres == 50:
            return price_to_msa_words(f"{whole_val}.50")
        if piastres == 25:
            return price_to_msa_words(f"{whole_val}.25")
        if piastres == 75:
            return price_to_msa_words(f"{whole_val}.75")
        unit = "قرش" if piastres == 1 else ("قرشان" if piastres == 2 else ("قروش" if 3 <= (piastres % 100) <= 10 else "قرشاً"))
        return f"{price_to_msa_words(str(whole_val))} و{number_to_msa_words(piastres)} {unit}"

    # Match '<whole>.<frac> جنيه / ج.م / ج م / جم / ج / EGP'
    text = re.sub(
        r"(?<!\d)(\d+)[.,](\d{1,2})\s*(?:جنيه(?:ات|اً|ا)?|ج\.?\s*م\.?|جم|EGP\b|ج(?![\u0600-\u06FF]))",
        _repl_egp_fraction,
        text,
        flags=re.IGNORECASE,
    )
    # Match 'EGP <whole>.<frac>'
    text = re.sub(
        r"\bEGP\s*(\d+)[.,](\d{1,2})(?!\d)",
        _repl_egp_fraction,
        text,
        flags=re.IGNORECASE,
    )
    # Match bare total phrases like 'الإجمالي 188.1' where currency word was omitted
    text = re.sub(
        r"((?:الإجمالي|المجموع|الحساب|السعر|التكلفة|بسعر)\s+)(\d+)[.,](\d{1,2})(?!\d|\s*[%٪])",
        lambda m: m.group(1) + price_to_msa_words(f"{m.group(2)}.{m.group(3)}"),
        text,
    )
    return text


def normalize_for_tts(text: str) -> str:
    """Complete pre-TTS normalization pipeline producing fluent Modern Standard Arabic."""
    if not text:
        return ""

    # Step 1: Convert '#1005' / '# 1005' -> 'رقم 1005' before symbol cleanup or digit expansion
    pre = text.translate(_ARABIC_INDIC_MAP)
    pre = re.sub(r"(?:رقم\s+)?#\s*[A-Za-z]{2,6}-(\d{1,6})\b", r"رقم \1", pre)
    pre = re.sub(r"(?:رقم\s+)?#\s*(\d{1,6})\b", r"رقم \1", pre)

    cleaned = sanitize_spoken_text(pre)
    cleaned = _EMOJI_RE.sub("", cleaned)
    cleaned = _MARKDOWN_SYMBOL_RE.sub(" ", cleaned)
    cleaned = cleaned.replace("#", " ")
    # Strip dialectal fatha/kasra/damma marks if any leaked from old templates (keep tanween fath 'ً')
    cleaned = _DIACRITICS_EGY_CLEANUP_RE.sub("", cleaned)
    cleaned = cleaned.translate(_ARABIC_INDIC_MAP)

    cleaned = _PHONE_RE.sub(_format_phone_for_speech, cleaned)
    cleaned = _ORDER_ALPHA_RE.sub(lambda m: _format_order_number(m.group(2)), cleaned)
    cleaned = _ORDER_HASH_RE.sub(lambda m: _format_order_number(m.group(1)), cleaned)
    cleaned = _TIME_RE.sub(lambda m: time_to_msa_words(m.group(1), m.group(2), m.group(3)), cleaned)
    cleaned = _PERCENT_AFTER_RE.sub(_format_percentage, cleaned)
    cleaned = _PERCENT_BEFORE_RE.sub(_format_percentage, cleaned)
    cleaned = _MULTIPLIER_AFTER_RE.sub(lambda m: number_to_msa_words(int(m.group(1))), cleaned)
    cleaned = _MULTIPLIER_BEFORE_RE.sub(lambda m: " " + number_to_msa_words(int(m.group(1))), cleaned)

    # Clean fractional EGP ('188.1 جنيه' -> 'مئة وثمانية وثمانون جنيهاً وعشرة قروش') before generic decimals
    cleaned = _expand_fractional_egp_pre_tts(cleaned)

    for pattern, repl_fn in _CURRENCY_PATTERNS:
        cleaned = pattern.sub(repl_fn, cleaned)

    cleaned = _DECIMAL_NUMBER_RE.sub(_format_decimal_number, cleaned)
    cleaned = _STANDALONE_NUMBER_RE.sub(lambda m: number_to_msa_words(int(m.group(1))), cleaned)

    for pattern, ar_phonetic in _LATIN_TRANSLITERATIONS:
        cleaned = pattern.sub(ar_phonetic, cleaned)

    cleaned = re.sub(r"\s*[:：;؛—–]\s*", "، ", cleaned)
    cleaned = re.sub(r"\s+-\s+", "، ", cleaned)
    cleaned = re.sub(r"\?", "؟", cleaned)
    cleaned = re.sub(r",", "،", cleaned)

    cleaned = re.sub(r"[،]{2,}", "،", cleaned)
    cleaned = re.sub(r"\.{2,}", ".", cleaned)
    cleaned = re.sub(r"\s+([.،!؟])", r"\1", cleaned)
    cleaned = re.sub(r"([،!؟])(?=[^\s،!؟.])", r"\1 ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" ،")

    return cleaned


# Backward-compatible aliases preserved for tts_service & callers
normalize_msa_speech = normalize_for_tts
normalize_egyptian_speech = normalize_for_tts
