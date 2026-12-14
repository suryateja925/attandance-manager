"""Sarvam AI client for STT and TTS operations.

STT: POST https://api.sarvam.ai/speech-to-text
  - Accepts audio files (WAV, MP3, etc.)
  - Returns Telugu transcript
  
TTS: POST https://api.sarvam.ai/text-to-speech
  - Converts text to speech audio
  - Returns base64-encoded WAV audio
  - Supports Telugu with bulbul:v3 model
"""

import base64
import os
import tempfile
from typing import Optional

import httpx
import structlog

from app.config import settings

logger = structlog.get_logger(__name__)

SARVAM_API_BASE = "https://api.sarvam.ai"


async def speech_to_text(
    audio_file_path: str,
    language_code: Optional[str] = None,
    model: Optional[str] = None,
) -> dict:
    """Transcribe audio to Telugu text with retry on failure."""
    from app.retry import retry_with_backoff

    lang = language_code or settings.sarvam_language
    stt_model = model or settings.sarvam_stt_model

    if not os.path.exists(audio_file_path):
        logger.error("sarvam_stt_file_not_found", path=audio_file_path)
        return {"error": "Audio file not found", "transcript": ""}

    async def _do_stt():
        async with httpx.AsyncClient(timeout=30.0) as client:
            with open(audio_file_path, "rb") as f:
                files = {"file": (os.path.basename(audio_file_path), f, "audio/wav")}
                data = {"model": stt_model, "language_code": lang}
                response = await client.post(
                    f"{SARVAM_API_BASE}/speech-to-text",
                    headers={"api-subscription-key": settings.sarvam_api_key},
                    files=files, data=data,
                )
            if response.status_code == 429:
                raise httpx.HTTPStatusError("Rate limited", request=response.request, response=response)
            response.raise_for_status()
            return response.json()

    try:
        result = await retry_with_backoff(_do_stt, max_retries=3, base_delay=2.0)
        logger.info("sarvam_stt_success", language=result.get("language_code"),
                     transcript_length=len(result.get("transcript", "")))
        return {
            "transcript": result.get("transcript", ""),
            "language_code": result.get("language_code"),
            "request_id": result.get("request_id"),
        }
    except Exception as e:
        logger.error("sarvam_stt_error", error=str(e))
        return {"error": str(e), "transcript": ""}


async def speech_to_text_bytes(
    audio_bytes: bytes,
    language_code: Optional[str] = None,
    model: Optional[str] = None,
) -> dict:
    """Transcribe raw audio bytes to text."""
    lang = language_code or settings.sarvam_language
    stt_model = model or settings.sarvam_stt_model

    async def _do_stt():
        async with httpx.AsyncClient(timeout=30.0) as client:
            files = {"file": ("recording.wav", audio_bytes, "audio/wav")}
            data = {"model": stt_model, "language_code": lang}
            response = await client.post(
                f"{SARVAM_API_BASE}/speech-to-text",
                headers={"api-subscription-key": settings.sarvam_api_key},
                files=files, data=data,
            )
            if response.status_code == 429:
                raise httpx.HTTPStatusError("Rate limited", request=response.request, response=response)
            response.raise_for_status()
            return response.json()

    try:
        from app.retry import retry_with_backoff
        result = await retry_with_backoff(_do_stt, max_retries=3, base_delay=2.0)
        logger.info("sarvam_stt_bytes_success", language=result.get("language_code"),
                     transcript_length=len(result.get("transcript", "")))
        return {
            "transcript": result.get("transcript", ""),
            "language_code": result.get("language_code"),
            "request_id": result.get("request_id"),
        }
    except Exception as e:
        logger.error("sarvam_stt_bytes_error", error=str(e))
        return {"error": str(e), "transcript": ""}


async def text_to_speech(
    text: str,
    output_path: Optional[str] = None,
    language_code: Optional[str] = None,
    speaker: Optional[str] = None,
    pace: Optional[float] = None,
    sample_rate: Optional[int] = None,
) -> dict:
    """Convert text to Telugu speech with retry on failure."""
    from app.retry import retry_with_backoff

    lang = language_code or settings.sarvam_language
    spk = speaker or settings.tts_speaker
    spd = pace or settings.tts_pace
    sr = sample_rate or settings.tts_sample_rate

    if not text or not text.strip():
        return {"error": "Empty text provided"}

    if len(text) > 2500:
        text = text[:2500]

    # Truncate very long responses to keep phone calls natural
    if len(text) > 300:
        # Find a natural break point
        for sep in [".", "!", "?", ","]:
            idx = text.rfind(sep, 0, 280)
            if idx > 100:
                text = text[:idx + 1]
                break
        else:
            text = text[:280]

    async def _do_tts():
        async with httpx.AsyncClient(timeout=30.0) as client:
            payload = {
                "text": text, "language_code": lang, "speaker": spk,
                "model": settings.sarvam_tts_model, "pace": spd,
                "speech_sample_rate": sr,
                "audio_format": "wav",
            }
            response = await client.post(
                f"{SARVAM_API_BASE}/text-to-speech",
                headers={"api-subscription-key": settings.sarvam_api_key,
                         "Content-Type": "application/json"},
                json=payload,
            )
            if response.status_code == 429:
                raise httpx.HTTPStatusError("Rate limited", request=response.request, response=response)
            response.raise_for_status()
            return response.json()

    try:
        result = await retry_with_backoff(_do_tts, max_retries=3, base_delay=2.0)

        audio_base64 = "".join(result.get("audios", []))
        if not audio_base64:
            return {"error": "No audio data in response"}

        audio_bytes = base64.b64decode(audio_base64)

        if output_path is None:
            output_path = os.path.join(
                tempfile.gettempdir(),
                f"sarvam_tts_{result.get('request_id', 'unknown')}.wav",
            )

        os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
        with open(output_path, "wb") as f:
            f.write(audio_bytes)

        try:
            safe_text = text[:50].encode("ascii", errors="replace").decode("ascii")
        except Exception:
            safe_text = "..."
        logger.info("sarvam_tts_success", text_length=len(text), audio_size=len(audio_bytes), speaker=spk)
        return {"audio_path": output_path, "audio_bytes": audio_bytes,
                "request_id": result.get("request_id")}

    except Exception as e:
        logger.error("sarvam_tts_error", error=str(e))
        return {"error": str(e)}


async def text_to_speech_base64(
    text: str, language_code: Optional[str] = None, speaker: Optional[str] = None,
) -> Optional[str]:
    """Convert text to speech and return base64-encoded audio."""
    result = await text_to_speech(text, language_code=language_code, speaker=speaker)
    if "error" in result:
        return None
    return base64.b64encode(result["audio_bytes"]).decode("utf-8")
