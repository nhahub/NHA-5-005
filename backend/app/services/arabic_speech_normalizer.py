"""Arabic Speech & Text Normalizer Facade.

- Delegates pre-TTS speech normalization (`normalize_for_tts`, `normalize_arabic_speech`,
  `normalize_msa_speech`, `sanitize_spoken_text`, `number_to_msa_words`,
  `price_to_msa_words`) to `tts_normalizer.py`.
- Preserves backward-compatible aliases (`number_to_egyptian_words`,
  `price_to_egyptian_words`, `time_to_egyptian_words`).
- Provides `normalize_arabic_text` for fuzzy Arabic/English menu matching and
  `normalize_stt_transcript` for post-STT Egyptian restaurant & street phonetic repair.
"""
from __future__ import annotations

import re

from app.services.tts_normalizer import (
    apply_light_egyptian_tashkeel,
    normalize_egyptian_speech,
    normalize_for_tts,
    normalize_msa_speech as normalize_arabic_speech,
    normalize_msa_speech,
    number_to_egyptian_words,
    number_to_msa_words,
    price_to_egyptian_words,
    price_to_msa_words,
    sanitize_spoken_text as _base_sanitize_spoken_text,
    time_to_egyptian_words,
    time_to_msa_words,
)

__all__ = [
    "apply_light_egyptian_tashkeel",
    "normalize_arabic_speech",
    "normalize_arabic_text",
    "normalize_egyptian_speech",
    "normalize_for_tts",
    "normalize_msa_speech",
    "normalize_stt_transcript",
    "number_to_egyptian_words",
    "number_to_msa_words",
    "price_to_egyptian_words",
    "price_to_msa_words",
    "sanitize_spoken_text",
    "time_to_egyptian_words",
    "time_to_msa_words",
]

_TASHKEEL_RE = re.compile(r"[\u064B-\u065F\u0670\u0640]")
_WHITESPACE_RE = re.compile(r"\s+")
_ARABIC_CHAR_MAP = str.maketrans({
    "أ": "ا",
    "إ": "ا",
    "آ": "ا",
    "ٱ": "ا",
    "ة": "ه",
    "ى": "ي",
    "ؤ": "و",
    "ئ": "ي",
})

_AR_BOUND_L = r"(?<![\u0600-\u06FF])"
_AR_BOUND_R = r"(?![\u0600-\u06FF])"

# Post-STT phonetic repair rules for Egyptian restaurant dishes, loanwords, and Mansoura/Cairo streets
_STT_LOANWORD_AND_PHONETIC_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    # English menu loanwords emitted by mixed-language Whisper/WebSpeech ASR
    (re.compile(r"\bcombo\b", re.IGNORECASE), "كومبو"),
    (re.compile(r"\bdouble\b", re.IGNORECASE), "دبل"),
    (re.compile(r"\bsingle\b", re.IGNORECASE), "سنجل"),
    (re.compile(r"\bspicy\b", re.IGNORECASE), "سبايسي"),
    (re.compile(r"\bextra\b", re.IGNORECASE), "إكسترا"),
    (re.compile(r"\b(?:barbecue|bbq)\b", re.IGNORECASE), "باربكيو"),
    (re.compile(r"\branch\b", re.IGNORECASE), "رانش"),
    (re.compile(r"\bcheddar\b", re.IGNORECASE), "شيدر"),
    (re.compile(r"\bmozzarella\b", re.IGNORECASE), "موتزاريلا"),
    (re.compile(r"\bcrispy\b", re.IGNORECASE), "كريسبي"),
    (re.compile(r"\bzinger\b", re.IGNORECASE), "زنجر"),
    (re.compile(r"\bshawarma\b", re.IGNORECASE), "شاورما"),
    (re.compile(r"\bburger\b", re.IGNORECASE), "برجر"),
    (re.compile(r"\bfries\b", re.IGNORECASE), "بطاطس"),
    (re.compile(r"\bfanta\b", re.IGNORECASE), "فانتا"),
    (re.compile(r"\bschweppes\b", re.IGNORECASE), "شويبس"),
    (re.compile(r"\bpepsi\b", re.IGNORECASE), "بيبسي"),
    (re.compile(r"\b(?:7\s*up|seven\s+up)\b", re.IGNORECASE), "سفن أب"),
    (re.compile(r"\bmirinda\b", re.IGNORECASE), "ميرندا"),
    (re.compile(r"\bsprite\b", re.IGNORECASE), "سبرايت"),
    (re.compile(r"\b(?:coca[-\s]?cola|coke|cola)\b", re.IGNORECASE), "كولا"),
    (re.compile(r"\bbig\s+tasty\b", re.IGNORECASE), "بيج تيستي"),
    # Arabic STT dish/beverage & pickup fulfillment misrecognitions
    (re.compile(rf"{_AR_BOUND_L}(و?)(?:[أإا]ستلام|[أإا]ستلم|هستلمه?|هاستلمه?)\s+من\s+الفرح{_AR_BOUND_R}"), r"\1استلام من الفرع"),
    (re.compile(rf"{_AR_BOUND_L}(و?)[أإا]ستلم\s+من\s+الفرع{_AR_BOUND_R}"), r"\1استلام من الفرع"),
    (re.compile(rf"{_AR_BOUND_L}من\s+الفرح{_AR_BOUND_R}"), "استلام من الفرع"),
    (re.compile(rf"{_AR_BOUND_L}(و?شاورما)\s+لحم[ةه]{_AR_BOUND_R}"), r"\1 لحم"),
    (re.compile(rf"{_AR_BOUND_L}(?:فانته|فانتة|فنطه|فنطة){_AR_BOUND_R}"), "فانتا"),
    (re.compile(rf"{_AR_BOUND_L}(?:شوبس|شويبز|شويبس){_AR_BOUND_R}"), "شويبس"),
    (re.compile(rf"{_AR_BOUND_L}(?:توميه|تومية|ثوميه){_AR_BOUND_R}"), "ثومية"),
    (re.compile(rf"{_AR_BOUND_L}(?:اكسترا|إكستره|اكستره){_AR_BOUND_R}"), "إكسترا"),
    (re.compile(rf"{_AR_BOUND_L}(?:باربيكيو|بربكيو){_AR_BOUND_R}"), "باربكيو"),
    (re.compile(rf"{_AR_BOUND_L}(?:سبايسى|اسبايسي|إسبايسي){_AR_BOUND_R}"), "سبايسي"),
    (re.compile(rf"{_AR_BOUND_L}(?:دابل){_AR_BOUND_R}"), "دبل"),
    (re.compile(rf"{_AR_BOUND_L}(?:كومبوا){_AR_BOUND_R}"), "كومبو"),
    # Common Mansoura / Cairo street & district ASR mishearings
    (re.compile(rf"{_AR_BOUND_L}تورين{_AR_BOUND_R}"), "توريل"),
    (re.compile(rf"{_AR_BOUND_L}المشايخ{_AR_BOUND_R}"), "المشاية"),
)


def sanitize_spoken_text(text: str) -> str:
    """Clean spoken text, converting `#1005` -> `رقم 1005` and stripping standalone `#`."""
    if not text:
        return ""
    pre = re.sub(r"(?:رقم\s+)?#\s*([0-9٠-٩]+)", r"رقم \1", text)
    pre = pre.replace("#", " ")
    return _base_sanitize_spoken_text(pre)


def normalize_stt_transcript(text: str) -> str:
    """Repair common Egyptian restaurant STT misrecognitions, English food loanwords, and street names."""
    if not text:
        return ""
    repaired = text.strip()
    for pattern, replacement in _STT_LOANWORD_AND_PHONETIC_RULES:
        repaired = pattern.sub(replacement, repaired)
    return _WHITESPACE_RE.sub(" ", repaired).strip()


def normalize_arabic_text(text: str) -> str:
    """Normalize Arabic/English text for fuzzy menu item & modifier matching."""
    if not text:
        return ""
    cleaned = _TASHKEEL_RE.sub("", text.strip().lower())
    cleaned = cleaned.translate(_ARABIC_CHAR_MAP)
    cleaned = re.sub(r"[^\w\s\u0600-\u06FF]", " ", cleaned)
    return _WHITESPACE_RE.sub(" ", cleaned).strip()
