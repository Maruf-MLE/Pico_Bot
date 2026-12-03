"""
Text-to-Speech service using gTTS (Google Text-to-Speech).
Provides fallback TTS for languages not supported by browser voices (e.g., Bengali).
"""

from __future__ import annotations

import logging
import io
from typing import Optional

logger = logging.getLogger(__name__)

try:
    from gtts import gTTS
    GTTS_AVAILABLE = True
except ImportError:
    GTTS_AVAILABLE = False
    logger.warning("⚠️ gTTS not installed. Bengali TTS will not work.")


async def synthesize_speech(
    text: str,
    language_code: str = "en-US",
    voice_name: Optional[str] = None,
) -> bytes:
    """
    Synthesize speech from text using gTTS.
    
    Args:
        text: Text to synthesize
        language_code: BCP-47 language code (e.g., "bn-BD", "en-US", "hi-IN")
        voice_name: Specific voice name (optional, not used in gTTS)
    
    Returns:
        Audio content as bytes (MP3 format)
    
    Raises:
        RuntimeError: If gTTS is not available
        Exception: If synthesis fails
    """
    if not GTTS_AVAILABLE:
        raise RuntimeError("gTTS not installed. Run: pip install gtts")
    
    # Convert BCP-47 to gTTS language code (e.g., "bn-BD" -> "bn")
    lang = language_code.split("-")[0].lower()
    
    logger.info(f"🔊 Synthesizing speech with gTTS: {len(text)} chars, language={lang}")
    
    try:
        # Create gTTS instance
        tts = gTTS(text=text, lang=lang, slow=False)
        
        # Save to BytesIO buffer
        audio_buffer = io.BytesIO()
        tts.write_to_fp(audio_buffer)
        
        # Get audio bytes
        audio_buffer.seek(0)
        audio_content = audio_buffer.read()
        
        logger.info(f"✅ Speech synthesized: {len(audio_content)} bytes")
        return audio_content
    
    except Exception as e:
        logger.error(f"❌ TTS synthesis failed: {e}")
        raise


async def get_available_voices(language_code: Optional[str] = None) -> list[dict]:
    """
    Get available TTS voices from gTTS.
    
    Args:
        language_code: Optional language code to filter voices (e.g., "bn-BD")
    
    Returns:
        List of voice dictionaries with name and language_codes
    """
    if not GTTS_AVAILABLE:
        return []
    
    try:
        from gtts import lang as gtts_langs
        
        langs = gtts_langs.tts_langs()
        result = []
        
        for code, name in langs.items():
            if not language_code or code == language_code.split("-")[0].lower():
                result.append({
                    "name": f"gTTS {name}",
                    "language_codes": [code],
                    "ssml_gender": "NEUTRAL",
                })
        
        logger.info(f"🔊 Found {len(result)} gTTS voices for language: {language_code or 'all'}")
        return result
    
    except Exception as e:
        logger.error(f"❌ Failed to list voices: {e}")
        return []
