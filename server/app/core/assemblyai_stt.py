"""
Real-time Speech-to-Text using AssemblyAI Streaming API.
Fast, accurate transcription with ~150ms latency via WebSocket.

Free tier: $50 credit (~700 hours of transcription)
No credit card required for signup.
"""

from __future__ import annotations

import asyncio
import logging
import io
from typing import Optional

try:
    import assemblyai as aai
    from assemblyai.streaming.v3 import (
        RealTimeTranscriber,
        RealTimeTranscriberOptions,
        RealTimeParameters,
        RealTimeEvents,
        BeginEvent,
        TurnEvent,
        TerminationEvent,
        RealTimeError,
        Encoding,
    )
    ASSEMBLYAI_AVAILABLE = True
except ImportError:
    ASSEMBLYAI_AVAILABLE = False

from app.core.config import get_settings

logger = logging.getLogger(__name__)


# ── Singleton client initialization ───────────────────────────────────────────
_client_initialized = False
_init_lock = asyncio.Lock()


async def initialize_assemblyai() -> bool:
    """
    Initialize AssemblyAI client with API key.
    Returns True if successful, False if API key not configured.
    """
    global _client_initialized
    
    if not ASSEMBLYAI_AVAILABLE:
        logger.warning("assemblyai package not installed. Install with: pip install assemblyai")
        return False
    
    async with _init_lock:
        if _client_initialized:
            return True
        
        settings = get_settings()
        
        if not settings.assemblyai_api_key:
            logger.warning("ASSEMBLYAI_API_KEY not configured in .env")
            return False
        
        # Set API key globally (AssemblyAI SDK uses global settings)
        aai.settings.api_key = settings.assemblyai_api_key
        _client_initialized = True
        logger.info("AssemblyAI client initialized successfully")
        return True


async def transcribe_audio_realtime_streaming(
    audio_bytes: bytes,
    *,
    language_code: str = "en",
) -> str:
    """
    Transcribe audio using AssemblyAI Real-time WebSocket Streaming.
    
    This uses WebSocket connection for true real-time transcription
    with ~150ms latency. Much faster than file upload approach.
    
    Args:
        audio_bytes: Raw audio data (PCM or opus/webm)
        language_code: Language code (en, es, fr, etc.)
        
    Returns:
        Transcribed text
        
    Raises:
        RuntimeError: If transcription fails or AssemblyAI not available
    """
    if not ASSEMBLYAI_AVAILABLE:
        raise RuntimeError("AssemblyAI not available. Install with: pip install assemblyai")
    
    # Initialize client if not already done
    if not await initialize_assemblyai():
        raise RuntimeError("AssemblyAI API key not configured. Set ASSEMBLYAI_API_KEY in .env")
    
    settings = get_settings()
    
    try:
        logger.info(f"Starting AssemblyAI real-time streaming ({len(audio_bytes)} bytes, language={language_code})")
        
        # Store final transcript
        final_transcript = ""
        transcript_ready = asyncio.Event()
        error_message = None
        
        # Event handlers
        def on_begin(client: RealTimeTranscriber, event: BeginEvent):
            logger.debug(f"AssemblyAI session started: {event.id}")
        
        def on_turn(client: RealTimeTranscriber, event: TurnEvent):
            nonlocal final_transcript
            if event.transcript:
                logger.debug(f"Turn: {event.transcript[:50]} (end_of_turn={event.end_of_turn})")
                # Keep updating with latest transcript
                final_transcript = event.transcript
        
        def on_terminated(client: RealTimeTranscriber, event: TerminationEvent):
            logger.info(f"Session terminated: {event.audio_duration_seconds:.2f}s audio processed")
            transcript_ready.set()
        
        def on_error(client: RealTimeTranscriber, error: RealTimeError):
            nonlocal error_message
            error_message = str(error)
            logger.error(f"AssemblyAI streaming error: {error}")
            transcript_ready.set()
        
        # Create transcriber with event handlers
        transcriber = RealTimeTranscriber(
            RealTimeTranscriberOptions(terminate_timeout=10.0),
            api_key=settings.assemblyai_api_key,
        )
        
        transcriber.on(RealTimeEvents.Begin, on_begin)
        transcriber.on(RealTimeEvents.Turn, on_turn)
        transcriber.on(RealTimeEvents.Termination, on_terminated)
        transcriber.on(RealTimeEvents.Error, on_error)
        
        # Connect with parameters
        # Use pcm16 for raw PCM or let AssemblyAI auto-detect
        transcriber.connect(
            RealTimeParameters(
                speech_model="assemblyai-stt-3-7-realtime-agent",
                # Use pcm16 for general compatibility
                # AssemblyAI will handle format conversion
                encoding=Encoding.pcm_s16le,
                sample_rate=16000,
            )
        )
        
        # Stream audio in chunks
        chunk_size = 4096  # 4KB chunks
        for i in range(0, len(audio_bytes), chunk_size):
            chunk = audio_bytes[i:i + chunk_size]
            transcriber.stream(chunk)
            # Small delay to simulate real-time (optional)
            await asyncio.sleep(0.01)
        
        # Disconnect and wait for final transcript
        transcriber.disconnect(terminate=True)
        
        # Wait for termination event (with timeout)
        try:
            await asyncio.wait_for(transcript_ready.wait(), timeout=15.0)
        except asyncio.TimeoutError:
            logger.warning("Transcription timeout - using partial transcript")
        
        if error_message:
            raise RuntimeError(f"AssemblyAI streaming error: {error_message}")
        
        result = final_transcript.strip()
        logger.info(f"Real-time transcription complete: {len(result)} chars")
        
        return result
        
    except Exception as exc:
        logger.error(f"AssemblyAI real-time streaming error: {exc}", exc_info=True)
        raise RuntimeError(f"AssemblyAI streaming failed: {exc}") from exc


async def transcribe_audio_with_fallback(
    audio_bytes: bytes,
    *,
    language_code: str = "en-US",
    encoding: str = "webm",
    sample_rate_hertz: int = 16000,
    max_duration_seconds: float = 15.0,
) -> tuple[str, str]:
    """
    Transcribe audio with configurable service selection.
    
    Strategy controlled by STT_SERVICE env variable:
    - "auto": Try Deepgram first, fallback to Gemini (default)
    - "deepgram": Only use Deepgram (fails if unavailable)
    - "assemblyai": Only use AssemblyAI (fails if unavailable)
    - "gemini": Only use Gemini (never try Deepgram/AssemblyAI)
    
    Args:
        audio_bytes: Raw audio data
        language_code: BCP-47 language code (e.g., "en-US", "bn-BD")
        encoding: Audio format
        sample_rate_hertz: Sample rate
        max_duration_seconds: Max duration limit
        
    Returns:
        Tuple of (transcript, source) where source is "deepgram", "assemblyai", or "gemini"
        
    Note:
        For Bengali (bn-BD), automatically uses Gemini as Deepgram/AssemblyAI don't support it.
    """
    logger.info(f"🎯 transcribe_audio_with_fallback called - audio_bytes: {len(audio_bytes)} bytes, language: {language_code}, encoding: {encoding}, sample_rate: {sample_rate_hertz}")
    
    settings = get_settings()
    stt_service = settings.stt_service.lower()
    
    logger.info(f"📋 STT_SERVICE config: {stt_service}")
    
    # Extract base language code (en-US -> en)
    base_lang = language_code.split("-")[0].lower()
    
    # Bengali detection - always use Gemini (Deepgram/AssemblyAI don't support it)
    if base_lang == "bn":
        logger.info("🇧🇩 Bengali detected - using Gemini (Deepgram/AssemblyAI don't support Bengali)")
        transcript = await _transcribe_with_gemini(
            audio_bytes, language_code, encoding, sample_rate_hertz
        )
        logger.info(f"✅ Bengali transcription complete: {len(transcript)} chars")
        return transcript, "gemini"
    
    # Service selection based on STT_SERVICE setting
    if stt_service == "gemini":
        # Force Gemini only
        logger.info("⚙️ STT_SERVICE=gemini - using Gemini (skipping Deepgram/AssemblyAI)")
        transcript = await _transcribe_with_gemini(
            audio_bytes, language_code, encoding, sample_rate_hertz
        )
        logger.info(f"✅ Gemini transcription complete: {len(transcript)} chars")
        return transcript, "gemini"
    
    elif stt_service == "deepgram":
        # Force Deepgram only (no fallback)
        logger.info("🎯 STT_SERVICE=deepgram - using Deepgram WebSocket streaming (no fallback)")
        
        try:
            from app.core.deepgram_stt import transcribe_audio_deepgram_streaming, initialize_deepgram
            
            logger.info("📦 Deepgram module imported successfully")
            
            if not await initialize_deepgram():
                raise RuntimeError(
                    "Deepgram not configured. Set DEEPGRAM_API_KEY in .env or "
                    "change STT_SERVICE to 'gemini' or 'auto'"
                )
            
            logger.info(f"🎤 Calling transcribe_audio_deepgram_streaming with {len(audio_bytes)} bytes, language={base_lang}, format={encoding}")
            
            transcript = await transcribe_audio_deepgram_streaming(
                audio_bytes,
                language_code=base_lang,
                source_format=encoding,  # Pass source format for conversion
            )
            
            logger.info(f"✅ Deepgram returned: '{transcript[:100] if transcript else 'EMPTY'}' ({len(transcript)} chars)")
            
            return transcript, "deepgram"
            
        except Exception as e:
            logger.error(f"❌ Deepgram failed with error: {e}", exc_info=True)
            raise RuntimeError(f"Deepgram transcription failed: {e}")
    
    elif stt_service == "assemblyai":
        # Force AssemblyAI only (no fallback)
        logger.info("⚙️ STT_SERVICE=assemblyai - using AssemblyAI real-time streaming (no fallback)")
        if not await initialize_assemblyai():
            raise RuntimeError(
                "AssemblyAI not configured. Set ASSEMBLYAI_API_KEY in .env or "
                "change STT_SERVICE to 'gemini' or 'auto'"
            )
        
        logger.info(f"🎤 Calling AssemblyAI with {len(audio_bytes)} bytes, language={base_lang}")
        transcript = await transcribe_audio_realtime_streaming(
            audio_bytes,
            language_code=base_lang,
        )
        logger.info(f"✅ AssemblyAI returned: {len(transcript)} chars")
        return transcript, "assemblyai"
    
    else:  # "auto" or any other value defaults to auto
        # Try Deepgram first (fastest), fallback to Gemini
        logger.info("🔄 STT_SERVICE=auto - trying Deepgram first (fastest)")
        
        try:
            from app.core.deepgram_stt import transcribe_audio_deepgram_streaming, initialize_deepgram
            
            logger.info("📦 Attempting Deepgram initialization...")
            
            if not await initialize_deepgram():
                logger.warning("⚠️ Deepgram not initialized, falling back to Gemini")
                transcript = await _transcribe_with_gemini(
                    audio_bytes, language_code, encoding, sample_rate_hertz
                )
                logger.info(f"✅ Gemini fallback complete: {len(transcript)} chars")
                return transcript, "gemini"
            
            logger.info(f"🎤 Trying Deepgram with {len(audio_bytes)} bytes, language={base_lang}")
            transcript = await transcribe_audio_deepgram_streaming(
                audio_bytes,
                language_code=base_lang,
            )
            
            # If Deepgram returns empty, try Gemini
            if not transcript or transcript.strip() == "":
                logger.warning("⚠️ Deepgram returned empty transcript, falling back to Gemini")
                transcript = await _transcribe_with_gemini(
                    audio_bytes, language_code, encoding, sample_rate_hertz
                )
                logger.info(f"✅ Gemini fallback complete: {len(transcript)} chars")
                return transcript, "gemini"
            
            logger.info(f"✅ Deepgram success: {len(transcript)} chars")
            return transcript, "deepgram"
            
        except Exception as e:
            logger.warning(f"⚠️ Deepgram failed, falling back to Gemini: {e}")
            
            # Fallback to Gemini
            transcript = await _transcribe_with_gemini(
                audio_bytes, language_code, encoding, sample_rate_hertz
            )
            logger.info(f"✅ Gemini fallback complete: {len(transcript)} chars")
            return transcript, "gemini"


async def _transcribe_with_gemini(
    audio_bytes: bytes,
    language_code: str,
    encoding: str,
    sample_rate_hertz: int,
) -> str:
    """Helper function to transcribe with Gemini."""
    from app.core.speech import transcribe_audio, AudioEncoding
    
    # Map encoding string to enum
    encoding_map = {
        "webm": AudioEncoding.WEBM_OPUS,
        "ogg": AudioEncoding.OGG_OPUS,
        "mp3": AudioEncoding.MP3,
        "flac": AudioEncoding.FLAC,
        "wav": AudioEncoding.LINEAR16,
    }
    audio_encoding = encoding_map.get(encoding.lower(), AudioEncoding.WEBM_OPUS)
    
    transcript = await transcribe_audio(
        audio_bytes,
        language_code=language_code,
        encoding=audio_encoding,
        sample_rate_hertz=sample_rate_hertz,
    )
    
    return transcript
