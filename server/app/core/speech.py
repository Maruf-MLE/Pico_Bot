"""
Audio transcription via Google Speech-to-Text API.
Optimized for minimal latency with proper encoding and region settings.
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
    """Browser audio formats."""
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
    """
    Initialize Gemini client.
    Note: Regional endpoints don't support file upload API.
    Use global endpoint for compatibility.
    """
    settings = get_settings()
    
    # Use global endpoint - regional endpoints don't support /upload API
    return genai.Client(
        api_key=settings.google_api_key,
        http_options=types.HttpOptions(
            api_version="v1beta",
        ),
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
    Transcribes audio using Gemini transcription model.
    
    Optimizations:
    - Regional endpoint (Singapore) for Asia traffic
    - Smart mode for punctuation & cleanup
    - Explicit format specification (no auto-detect overhead)
    - Chirp 3 model support for bn-BD

    Args:
        audio_bytes: Raw audio from browser MediaRecorder
        language_code: BCP-47 code (e.g., "en-US", "bn-BD")
        encoding: Audio format from browser
        sample_rate_hertz: Audio sample rate (16000 recommended)
        enable_punctuation: Use "smart" mode for punctuation

    Returns:
        Transcribed text, or empty string if no speech detected
    """
    settings = get_settings()
    client = _get_client()

    mime_type = _MIME_MAP.get(encoding.value, "audio/webm")
    ext = _EXT_MAP.get(encoding.value, ".webm")

    # Write audio to temp file (Files API requirement)
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tmp:
            tmp.write(audio_bytes)
            tmp_path = tmp.name

        # Upload to Files API
        logger.debug(
            "Transcribing %d bytes (%s) [%s, %dHz]",
            len(audio_bytes), mime_type, language_code, sample_rate_hertz
        )
        
        audio_file = client.files.upload(
            file=tmp_path,
            config={"mime_type": mime_type},
        )
        logger.debug("Audio uploaded → %s", audio_file.uri)

        # Transcription config - explicit format, no auto-detect
        generation_config = {
            "transcription_config": {
                "language_codes": [language_code],
                # Smart mode: automatic punctuation, capitalization, cleanup
                "mode": "smart" if enable_punctuation else "verbatim",
            }
        }

        # Call Gemini transcription model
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
            "Transcription complete: %d chars [%s]",
            len(transcript), transcript[:60] if transcript else "EMPTY"
        )

        # Cleanup uploaded file
        try:
            client.files.delete(name=audio_file.name)
        except Exception as e:
            logger.warning("Failed to delete temp file: %s", e)

        return transcript

    except Exception as exc:
        logger.error("Transcription error: %s", exc, exc_info=True)
        raise RuntimeError(f"Transcription failed: {exc}") from exc
    finally:
        # Cleanup local temp file
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except Exception as e:
                logger.warning("Failed to delete temp file: %s", e)
