import asyncio
import base64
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
    communicate = edge_tts.Communicate(text=text, voice=voice, rate="-6%")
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


async def synthesize_speech(
    text: str,
    lang: str = "en",
    timeout_sec: float = 6.0,
) -> dict[str, Any]:
    voice = VOICE_MAP.get(lang, VOICE_MAP["en"])
    cleaned = text.strip()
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