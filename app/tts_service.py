import asyncio
import base64
import re
from collections import OrderedDict
from typing import Any

import edge_tts

VOICE_MAP: dict[str, str] = {
    "en": "en-IN-NeerjaNeural",
    "hi": "hi-IN-SwaraNeural",
    "te": "te-IN-ShrutiNeural",
}

MAX_CACHE_ITEMS = 128
_AUDIO_CACHE: OrderedDict[tuple[str, str], str] = OrderedDict()


async def _fetch_edge_audio(text: str, voice: str) -> bytes:
    communicate = edge_tts.Communicate(text=text, voice=voice, rate="-10%")
    chunks: list[bytes] = []
    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            chunks.append(chunk["data"])
    return b"".join(chunks)


def _get_cached_audio(cache_key: tuple[str, str]) -> str | None:
    if cache_key in _AUDIO_CACHE:
        _AUDIO_CACHE.move_to_end(cache_key)
        return _AUDIO_CACHE[cache_key]
    return None


def _store_cached_audio(cache_key: tuple[str, str], audio_b64: str) -> None:
    _AUDIO_CACHE[cache_key] = audio_b64
    _AUDIO_CACHE.move_to_end(cache_key)
    while len(_AUDIO_CACHE) > MAX_CACHE_ITEMS:
        _AUDIO_CACHE.popitem(last=False)


def voice_language_for_text(text: str, requested_lang: str = "en") -> str:
    """Pick the voice from the script of the text, not from the UI language.

    An English sentence read by a Telugu voice is mangled, so English text always
    gets the English voice even when the user is speaking Telugu.
    """

    telugu = len(re.findall(r"[\u0C00-\u0C7F]", text))
    devanagari = len(re.findall(r"[\u0900-\u097F]", text))
    latin = len(re.findall(r"[A-Za-z]", text))
    if telugu > devanagari and telugu >= latin * 0.5 and telugu > 0:
        return "te"
    if devanagari >= telugu and devanagari >= latin * 0.5 and devanagari > 0:
        return "hi"
    return "en"


async def synthesize_speech(
    text: str,
    lang: str = "en",
    timeout_sec: float = 6.0,
) -> dict[str, Any]:
    cleaned = text.strip()
    voice = VOICE_MAP.get(voice_language_for_text(cleaned, lang), VOICE_MAP["en"])
    if not cleaned:
        return {
            "provider": "browser_fallback",
            "voice": voice,
            "audio_base64": None,
            "fallback_reason": "empty text",
        }

    cache_key = (voice, cleaned)
    cached = _get_cached_audio(cache_key)
    if cached:
        return {
            "provider": "edge-tts",
            "voice": voice,
            "audio_base64": cached,
            "fallback_reason": None,
            "cached": True,
        }

    try:
        audio_bytes = await asyncio.wait_for(
            _fetch_edge_audio(cleaned, voice),
            timeout=timeout_sec,
        )
        if not audio_bytes:
            return {
                "provider": "browser_fallback",
                "voice": voice,
                "audio_base64": None,
                "fallback_reason": "empty audio stream",
            }
        audio_b64 = base64.b64encode(audio_bytes).decode("ascii")
        _store_cached_audio(cache_key, audio_b64)
        return {
            "provider": "edge-tts",
            "voice": voice,
            "audio_base64": audio_b64,
            "fallback_reason": None,
            "cached": False,
        }
    except asyncio.TimeoutError:
        return {
            "provider": "browser_fallback",
            "voice": voice,
            "audio_base64": None,
            "fallback_reason": "edge-tts timed out",
        }
    except Exception as exc:
        return {
            "provider": "browser_fallback",
            "voice": voice,
            "audio_base64": None,
            "fallback_reason": f"edge-tts error: {type(exc).__name__}",
        }