"""Standalone Modern Standard Arabic (الفصحى) Voice & Fast-Path Verification Script.

Runs 5 realistic Arabic restaurant call-center turns through:
1. `tts_normalizer.py` (showing raw input -> clean MSA phonetic output)
2. `tts_service.py` (saving MSA MP3 audio samples at +14% rate with ar-SA-HamedNeural)

Usage (from `backend/`):
    ..\.venv\Scripts\python.exe -B test_egyptian_voice.py
"""
from __future__ import annotations

import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.services.tts_normalizer import normalize_msa_speech
from app.services.tts_service import audio_cache, synthesize_speech

SAMPLE_TURNS: list[tuple[str, str]] = [
    (
        "01_greeting",
        "أهلاً بكم في شاورما أبو أنس السوري! معكم المساعد الصوتي الذكي من VoiceDine، تفضلوا بطلبكم.",
    ),
    (
        "02_menu_recommendation",
        "لدينا شاورما دجاج ولحم ومشويات ومقبلات، ومن أشهر أطباقنا صاروخ شاورما فراخ بسعر 75ج وفتة شاورما لحم بسعر 155 EGP.",
    ),
    (
        "03_order_items_and_total",
        "**بكل سرور!** تمت إضافة 2x صاروخ شاورما فراخ مع إضافة جبنة Mozzarella وبدون مخلل، والإجمالي حتى الآن 190.50 EGP شاملة 14% ضريبة.",
    ),
    (
        "04_fulfillment_and_hours",
        "نعمل يومياً حتى الساعة 2:30 ليلاً. قبل إرسال الطلب إلى المطبخ، هل تفضلون الاستلام من المطعم أم التوصيل؟",
    ),
    (
        "05_confirmation_closing",
        "تم تسجيل عنوان التوصيل في شارع الجمهورية أمام بوابة علوم وتأكيد طلبكم رقم #LPOS-1042 وإرساله إلى المطبخ، الإجمالي 125 EGP عند الاستلام، بالعافية والهناء!",
    ),
]


async def main() -> None:
    out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "voice_samples")
    os.makedirs(out_dir, exist_ok=True)

    print("=" * 78)
    print(" VoiceDine — Modern Standard Arabic (MSA) TTS Normalizer & Speed Check")
    print("=" * 78)

    audio_cache.clear()
    for slug, raw_sentence in SAMPLE_TURNS:
        normalized = normalize_msa_speech(raw_sentence)
        audio_bytes, profile = await synthesize_speech(raw_sentence)

        out_path = os.path.join(out_dir, f"{slug}_MSA.mp3")
        with open(out_path, "wb") as f:
            f.write(audio_bytes)

        print("-" * 78)
        print(f"Sample : {slug}")
        print(f"RAW    : {raw_sentence}")
        print(f"MSA    : {normalized}")
        print(
            f"AUDIO  : {out_path} ({len(audio_bytes):,} bytes | "
            f"voice={profile.voice}, rate={profile.rate}, pitch={profile.pitch}, provider={profile.provider})"
        )

    print("=" * 78)
    print(f"Done! Listen to all MSA samples in: {out_dir}")


if __name__ == "__main__":
    asyncio.run(main())
