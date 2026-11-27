import asyncio
import base64
from typing import Any

import edge_tts

VOICE_MAP: dict[str, str] = {
    "en": "en-IN-NeerjaNeural",
    "hi": "hi-IN-SwaraNeural",
    "te": "te-IN-ShrutiNeural",
}


async def _fetch_edge_audio(text: str, voice: str) -> bytes:
    communicate = edge_tts.Communicate(text=text, voice=voice, rate="-10%")
    chunks: list[bytes] = []
    async for chunk in communicate.stream():
        if chunk.get("type") == "audio":
            chunks.append(chunk["data"])
    return b"".join(chunks)


async def synthesize_speech(text: str, lang: str = "en", timeout_sec: float = 3.0) -> dict[str, Any]:
    voice = VOICE_MAP.get(lang, VOICE_MAP["en"])
    try:
        audio_bytes = await asyncio.wait_for(_fetch_edge_audio(text, voice), timeout=timeout_sec)
        if not audio_bytes:
            return {
                "provider": "browser_fallback",
                "voice": voice,
                "audio_base64": None,
                "fallback_reason": "edge-tts returned zero audio frames",
            }
        return {
            "provider": "edge-tts",
            "voice": voice,
            "audio_base64": base64.b64encode(audio_bytes).decode("ascii"),
            "fallback_reason": None,
        }
    except asyncio.TimeoutError:
        return {
            "provider": "browser_fallback",
            "voice": voice,
            "audio_base64": None,
            "fallback_reason": f"edge-tts timed out after {timeout_sec}s",
        }
    except Exception as exc:
        return {
            "provider": "browser_fallback",
            "voice": voice,
            "audio_base64": None,
            "fallback_reason": f"edge-tts unavailable: {type(exc).__name__}",
        }