"""
Audio transcription via gemini-3.5-transcribe (Interactions API).
generate_content নয় — এই model এ client.interactions.create() use করতে হয়।
"""

from __future__ import annotations

import logging
import tempfile
import os
from enum import Enum

from google import genai
from google.genai import types

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class AudioEncoding(str, Enum):
    """Browser থেকে আসা audio format।"""
    FLAC      = "FLAC"
    LINEAR16  = "LINEAR16"
    MP3       = "MP3"
    OGG_OPUS  = "OGG_OPUS"
    WEBM_OPUS = "WEBM_OPUS"


_MIME_MAP: dict[str, str] = {
    "WEBM_OPUS": "audio/webm",
    "OGG_OPUS":  "audio/ogg",
    "MP3":       "audio/mp3",
    "FLAC":      "audio/flac",
    "LINEAR16":  "audio/wav",
}

_EXT_MAP: dict[str, str] = {
    "WEBM_OPUS": ".webm",
    "OGG_OPUS":  ".ogg",
    "MP3":       ".mp3",
    "FLAC":      ".flac",
    "LINEAR16":  ".wav",
}


def _get_client() -> genai.Client:
    settings = get_settings()
    return genai.Client(
        api_key=settings.google_api_key,
        http_options=types.HttpOptions(api_version="v1beta"),
    )


async def transcribe_audio(
    audio_bytes: bytes,
    *,
    language_code: str = "en-US",
    encoding: AudioEncoding = AudioEncoding.WEBM_OPUS,
    sample_rate_hertz: int = 16000,
    enable_punctuation: bool = True,
) -> str:
    """
    Transcribes raw audio bytes using gemini-3.5-transcribe (Interactions API).

    1. Audio bytes → temp file → Files API upload
    2. interactions.create() call  
    3. response.output_text → return

    Args:
        audio_bytes    : Raw audio from browser MediaRecorder.
        language_code  : BCP-47 code e.g. "en-US", "bn-BD".
        encoding       : Audio format from browser.
        sample_rate_hertz : Unused (model detects automatically).
        enable_punctuation: Use "smart" mode for punctuation & cleanup.

    Returns:
        Transcribed text string, or empty string if no speech detected.
    """
    settings = get_settings()
    client = _get_client()

    mime_type = _MIME_MAP.get(encoding.value, "audio/webm")
    ext = _EXT_MAP.get(encoding.value, ".webm")

    # Write audio to a temp file (Files API needs a file path)
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tmp:
            tmp.write(audio_bytes)
            tmp_path = tmp.name
        # File must be closed before upload on Windows (file locking)

        # Step 1: Upload to Files API
        logger.debug("transcribe_audio: uploading %d bytes (%s)", len(audio_bytes), mime_type)
        audio_file = client.files.upload(
            file=tmp_path,
            config={"mime_type": mime_type},
        )
        logger.debug("transcribe_audio: uploaded → uri=%s", audio_file.uri)

        # Step 2: Transcribe via Interactions API
        generation_config = {
            "transcription_config": {
                "language_codes": [language_code] if language_code else [],
                "mode": "smart" if enable_punctuation else "verbatim",
            }
        }

        response = client.interactions.create(
            model=settings.gemini_transcribe_model,
            input=[
                {
                    "type": "audio",
                    "uri": audio_file.uri,
                    "mime_type": mime_type,
                }
            ],
            generation_config=generation_config,
        )

        transcript = (getattr(response, "output_text", None) or "").strip()
        logger.info(
            "transcribe_audio: transcript=%r (len=%d)",
            transcript[:80],
            len(transcript),
        )

        # Cleanup uploaded file
        try:
            client.files.delete(name=audio_file.name)
        except Exception:
            pass

        return transcript

    except Exception as exc:
        logger.error("Gemini transcription error: %s", exc, exc_info=True)
        raise RuntimeError(f"Gemini transcription failed: {exc}") from exc
    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.unlink(tmp_path)
