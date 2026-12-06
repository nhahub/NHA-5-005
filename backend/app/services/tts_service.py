"""Neural Text-to-Speech service (Microsoft Azure Neural voices via edge-tts & optional ElevenLabs).

Applies pre-TTS Egyptian Arabic speech normalization (`tts_normalizer.py`),
conversational Cairo prosody, an Egyptian-first fallback chain, and an LRU audio cache.
"""
from __future__ import annotations

import hashlib
import logging
import re
from collections import OrderedDict
from dataclasses import dataclass

import aiohttp
import edge_tts
from edge_tts.exceptions import NoAudioReceived, UnexpectedResponse, UnknownResponse, WebSocketError

from app.core.config import Settings, get_settings
from app.services.tts_normalizer import normalize_egyptian_speech

logger = logging.getLogger(__name__)

MAX_TTS_CHARS = 1200
_CACHE_MAX_ENTRIES = 128
MAX_AUDIO_CACHE_SIZE = _CACHE_MAX_ENTRIES

_ARABIC_CHAR_RE = re.compile(r"[\u0600-\u06FF]")
_VOICE_NAME_RE = re.compile(r"^[a-z]{2,3}-[A-Z]{2}-[A-Za-z]+Neural$")
_PERCENT_RE = re.compile(r"^[+-]\d{1,2}%$")
_PITCH_RE = re.compile(r"^[+-]\d{1,2}Hz$")


class TTSError(Exception):
    """Base error for speech synthesis."""


class TTSValidationError(TTSError):
    """Input text, voice, or prosody configuration is invalid."""


class TTSUpstreamError(TTSError):
    """The neural voice service failed or returned no audio."""


@dataclass(frozen=True)
class VoiceProfile:
    voice: str
    rate: str
    pitch: str
    volume: str
    provider: str = "edge-tts"


def is_arabic(text: str) -> bool:
    return bool(_ARABIC_CHAR_RE.search(text))


def prepare_text_for_speech(text: str) -> str:
    """Normalize raw LLM text into natural spoken Egyptian colloquial Arabic."""
    return normalize_egyptian_speech(text or "")


def _validate_voice(voice: str) -> str:
    if not _VOICE_NAME_RE.fullmatch(voice or ""):
        raise TTSValidationError(f"Invalid voice name: {voice!r}")
    return voice


def _coerce_prosody_sign(value: str) -> str:
    val = (value or "").strip()
    if val and val[0].isdigit():
        return f"+{val}"
    return val


def _validate_prosody(name: str, value: str, pattern: re.Pattern[str]) -> str:
    coerced = _coerce_prosody_sign(value)
    if not pattern.fullmatch(coerced):
        raise TTSValidationError(f"Invalid {name} setting: {value!r}")
    return coerced


def resolve_voice_profile(
    text: str,
    voice_override: str | None = None,
    settings: Settings | None = None,
    rate_override: str | None = None,
    pitch_override: str | None = None,
) -> VoiceProfile:
    """Choose voice + prosody for Modern Standard Arabic."""
    settings = settings or get_settings()

    if voice_override:
        _validate_voice(voice_override)
        if not voice_override.startswith("ar-"):
            raise TTSValidationError(f"Only Arabic voices are supported: {voice_override!r}")
        chosen_voice = voice_override
    else:
        chosen_voice = settings.TTS_VOICE_AR or settings.TTS_VOICE or "ar-SA-HamedNeural"

    eff_rate = rate_override or settings.TTS_AR_RATE or settings.TTS_RATE or "+14%"
    eff_pitch = pitch_override or settings.TTS_AR_PITCH or settings.TTS_PITCH or "+0Hz"

    provider = "edge-tts"
    if (
        settings.TTS_PROVIDER.strip().lower() == "elevenlabs"
        and settings.ELEVENLABS_API_KEY
        and settings.ELEVENLABS_VOICE_ID
    ):
        provider = "elevenlabs"

    return VoiceProfile(
        voice=_validate_voice(chosen_voice),
        rate=_validate_prosody("rate", eff_rate, _PERCENT_RE),
        pitch=_validate_prosody("pitch", eff_pitch, _PITCH_RE),
        volume=_validate_prosody("volume", settings.TTS_VOLUME, _PERCENT_RE),
        provider=provider,
    )


class _LRUAudioCache(OrderedDict):
    """True OrderedDict-backed LRU cache so repeated phrases (greetings, fillers, confirmations) are instant."""

    def __init__(self, max_entries: int = _CACHE_MAX_ENTRIES) -> None:
        super().__init__()
        self.max_entries = max_entries
        self._max = max_entries

    @property
    def _data(self) -> OrderedDict:
        return self

    @staticmethod
    def key(text: str, profile: VoiceProfile) -> str:
        raw = "\x1f".join((profile.provider, profile.voice, profile.rate, profile.pitch, profile.volume, text))
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def __getitem__(self, key: str) -> bytes:
        val = super().__getitem__(key)
        self.move_to_end(key)
        return val

    def __setitem__(self, key: str, value: bytes) -> None:
        if key in self:
            super().__setitem__(key, value)
            self.move_to_end(key)
        else:
            super().__setitem__(key, value)
        limit = getattr(self, "max_entries", getattr(self, "_max", _CACHE_MAX_ENTRIES))
        while len(self) > limit:
            self.popitem(last=False)

    def get(self, key: str, default: bytes | None = None) -> bytes | None:
        if key in self:
            val = super().__getitem__(key)
            self.move_to_end(key)
            return val
        return default

    def put(self, key: str, audio: bytes) -> None:
        self[key] = audio


_AudioCache = _LRUAudioCache
audio_cache: _LRUAudioCache = _LRUAudioCache(MAX_AUDIO_CACHE_SIZE)

_tts_http_session: aiohttp.ClientSession | None = None


def _get_tts_http_session() -> aiohttp.ClientSession:
    """Return a reusable module-level aiohttp.ClientSession for low-latency TTS HTTP calls."""
    global _tts_http_session
    if _tts_http_session is None or _tts_http_session.closed:
        timeout = aiohttp.ClientTimeout(total=8.0, connect=2.5)
        _tts_http_session = aiohttp.ClientSession(timeout=timeout)
    return _tts_http_session


async def close_tts_http_session() -> None:
    """Cleanly close the shared module-level TTS HTTP session during app shutdown."""
    global _tts_http_session
    if _tts_http_session is not None and not _tts_http_session.closed:
        await _tts_http_session.close()
    _tts_http_session = None


async def _synthesize_with_edge_tts(text: str, profile: VoiceProfile) -> bytes:
    """Synthesize via Edge TTS (Azure Neural voices) keeping crisp MSA voices first."""
    voices_to_try = [profile.voice]
    for fb in ("ar-SA-HamedNeural", "ar-SA-ZariyahNeural", "ar-EG-SalmaNeural"):
        if fb not in voices_to_try:
            voices_to_try.append(fb)

    last_err: Exception | None = None
    for voice in voices_to_try:
        try:
            communicate = edge_tts.Communicate(
                text, voice, rate=profile.rate, pitch=profile.pitch, volume=profile.volume
            )
            chunks: list[bytes] = []
            async for chunk in communicate.stream():
                if chunk["type"] == "audio":
                    chunks.append(chunk["data"])
            if chunks:
                return b"".join(chunks)
        except (NoAudioReceived, UnexpectedResponse, UnknownResponse, WebSocketError, aiohttp.ClientError, TimeoutError) as exc:
            logger.warning("Neural voice %s failed (%s), attempting fallback...", voice, exc)
            last_err = exc
            continue

    raise TTSUpstreamError(f"Neural TTS failed for all candidate voices: {last_err}")


async def _synthesize_with_elevenlabs(text: str, settings: Settings) -> bytes:
    """Synthesize via ElevenLabs API reusing a persistent module-level HTTP session."""
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{settings.ELEVENLABS_VOICE_ID}"
    headers = {
        "xi-api-key": settings.ELEVENLABS_API_KEY,
        "Content-Type": "application/json",
        "Accept": "audio/mpeg",
    }
    payload = {
        "text": text,
        "model_id": settings.ELEVENLABS_MODEL,
        "voice_settings": {
            "stability": settings.ELEVENLABS_STABILITY,
            "similarity_boost": settings.ELEVENLABS_SIMILARITY_BOOST,
            "style": settings.ELEVENLABS_STYLE,
            "speed": settings.ELEVENLABS_SPEED,
            "use_speaker_boost": True,
        },
    }
    session = _get_tts_http_session()
    async with session.post(url, json=payload, headers=headers) as resp:
        if resp.status != 200:
            err_text = await resp.text()
            raise TTSUpstreamError(f"ElevenLabs error ({resp.status}): {err_text[:200]}")
        return await resp.read()


async def synthesize_speech(
    text: str,
    voice_override: str | None = None,
    *,
    normalize: bool = True,
    rate_override: str | None = None,
    pitch_override: str | None = None,
) -> tuple[bytes, VoiceProfile]:
    """Return MP3 audio bytes for ``text`` and the voice profile used."""
    cleaned = prepare_text_for_speech(text) if normalize else (text or "").strip()
    if not cleaned:
        raise TTSValidationError("Text is empty after cleaning.")
    if len(cleaned) > MAX_TTS_CHARS:
        raise TTSValidationError(f"Text exceeds {MAX_TTS_CHARS} characters.")

    settings = get_settings()
    profile = resolve_voice_profile(
        cleaned,
        voice_override=voice_override,
        settings=settings,
        rate_override=rate_override,
        pitch_override=pitch_override,
    )
    cache_key = audio_cache.key(cleaned, profile)
    cached = audio_cache.get(cache_key)
    if cached is not None:
        return cached, profile

    audio: bytes | None = None

    if profile.provider == "elevenlabs":
        try:
            audio = await _synthesize_with_elevenlabs(cleaned, settings)
        except Exception as exc:
            logger.warning("ElevenLabs synthesis failed, falling back to EdgeTTS: %s", exc)
            profile = VoiceProfile(
                voice=profile.voice,
                rate=profile.rate,
                pitch=profile.pitch,
                volume=profile.volume,
                provider="edge-tts",
            )

    if audio is None:
        audio = await _synthesize_with_edge_tts(cleaned, profile)

    audio_cache.put(cache_key, audio)
    return audio, profile


COMMON_FILLER_PHRASES = [
    "لحظة من فضلك، جاري تأكيد الطلب وإرساله إلى المطبخ.",
    "لحظة من فضلك، أحول طلبكم إلى مسؤول الصالة.",
    "لحظة واحدة، أراجع حالة إلغاء الطلب.",
    "حاضر، جاري تسجيل بيانات الاستلام.",
    "لحظة من فضلك، جاري تسجيل طلبكم.",
    "لحظة واحدة، أحسب لكم الإجمالي.",
    "لحظة واحدة، أتحقق من حالة الطلب.",
    "لحظة واحدة، أراجع القائمة.",
    "لحظة من فضلك.",
]


async def prewarm_tts_phrases(phrases: list[str]) -> int:
    """Pre-synthesize a list of phrases into the LRU audio cache."""
    warmed = 0
    for phrase in phrases or []:
        if not phrase or not str(phrase).strip():
            continue
        try:
            await synthesize_speech(phrase)
            warmed += 1
        except Exception as exc:
            logger.debug("TTS warmup skipped for phrase: %s", exc)
            break
    if warmed > 0:
        logger.info("TTS audio cache pre-warmed with %d phrases.", warmed)
    return warmed


async def warmup_filler_cache() -> int:
    """Pre-synthesize common conversational fillers into the LRU audio cache on startup."""
    return await prewarm_tts_phrases(COMMON_FILLER_PHRASES)
