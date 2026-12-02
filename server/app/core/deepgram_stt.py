"""
Real-time Speech-to-Text using Deepgram WebSocket Streaming API.
Ultra-fast transcription with ~300ms latency.

Free tier: $200 credit (~40,000+ minutes)
No credit card required for signup.
"""

from __future__ import annotations

import asyncio
import logging
import io
from typing import Optional

try:
    from deepgram import AsyncDeepgramClient
    from deepgram.core.events import EventType
    DEEPGRAM_AVAILABLE = True
except ImportError:
    DEEPGRAM_AVAILABLE = False
    EventType = None

try:
    from pydub import AudioSegment
    PYDUB_AVAILABLE = True
except ImportError:
    PYDUB_AVAILABLE = False

from app.core.config import get_settings

logger = logging.getLogger(__name__)


def convert_audio_to_linear16(audio_bytes: bytes, source_format: str = "webm") -> bytes:
    """
    Convert audio to LINEAR16 PCM format (16kHz, mono, 16-bit).
    Required for Deepgram WebSocket streaming.
    
    Args:
        audio_bytes: Raw audio in source format
        source_format: Source audio format (webm, ogg, etc.)
        
    Returns:
        Converted PCM audio bytes
    """
    if not PYDUB_AVAILABLE:
        logger.warning("pydub not available - sending audio as-is (may fail)")
        return audio_bytes
    
    try:
        # Load source audio
        audio = AudioSegment.from_file(io.BytesIO(audio_bytes), format=source_format)
        
        # Convert to 16kHz mono LINEAR16
        audio = audio.set_frame_rate(16000).set_channels(1).set_sample_width(2)
        
        # Export as raw PCM
        buffer = io.BytesIO()
        audio.export(buffer, format="raw")
        pcm_data = buffer.getvalue()
        
        logger.info(
            f"✅ Converted {source_format} → LINEAR16: {len(audio_bytes)} → {len(pcm_data)} bytes, "
            f"duration={len(audio)}ms"
        )
        
        return pcm_data
    except Exception as e:
        logger.error(f"Audio conversion failed: {e}", exc_info=True)
        # Return original audio as fallback
        return audio_bytes


# ── Singleton client initialization ───────────────────────────────────────────
_client_initialized = False
_deepgram_client: Optional[AsyncDeepgramClient] = None
_init_lock = asyncio.Lock()


async def initialize_deepgram() -> bool:
    """
    Initialize Deepgram async client with API key.
    Returns True if successful, False if API key not configured.
    """
    global _client_initialized, _deepgram_client
    
    if not DEEPGRAM_AVAILABLE:
        logger.warning("deepgram-sdk not installed. Install with: pip install deepgram-sdk")
        return False
    
    async with _init_lock:
        if _client_initialized:
            return True
        
        settings = get_settings()
        
        if not settings.deepgram_api_key:
            logger.warning("DEEPGRAM_API_KEY not configured in .env")
            return False
        
        # Create AsyncDeepgramClient for async operations
        _deepgram_client = AsyncDeepgramClient(api_key=settings.deepgram_api_key)
        _client_initialized = True
        logger.info("Deepgram async client initialized successfully")
        return True


async def transcribe_audio_deepgram_streaming(
    audio_bytes: bytes,
    *,
    language_code: str = "en",
    source_format: str = "webm",
) -> str:
    """
    Transcribe audio using Deepgram WebSocket Streaming (Async v7 SDK).
    
    Uses async WebSocket connection for ultra-fast transcription.
    ~300-500ms latency for pre-recorded audio chunks.
    
    Args:
        audio_bytes: Raw audio data (webm, ogg, mp3, etc.)
        language_code: Language code (en, es, fr, etc.)
        source_format: Source audio format (webm, ogg, mp3, wav, etc.)
        
    Returns:
        Transcribed text
        
    Raises:
        RuntimeError: If transcription fails or Deepgram not available
        
    Note:
        Deepgram supports 60+ languages but NOT Bengali.
        For Bengali, use Gemini fallback.
    """
    if not DEEPGRAM_AVAILABLE:
        raise RuntimeError("Deepgram not available. Install with: pip install deepgram-sdk")
    
    # Initialize client if not already done
    if not await initialize_deepgram():
        raise RuntimeError("Deepgram API key not configured. Set DEEPGRAM_API_KEY in .env")
    
    global _deepgram_client
    
    try:
        logger.info(f"🎤 Starting Deepgram ({len(audio_bytes)} bytes, lang={language_code}, format={source_format})")
        
        # Verify audio has content
        if len(audio_bytes) < 100:
            raise RuntimeError(f"Audio too short: {len(audio_bytes)} bytes")
        
        # Store all transcript parts
        transcript_parts = []
        error_message = None
        messages_received = 0
        
        # Deepgram WebSocket connection with minimal parameters
        # Deepgram auto-detects audio format - no need for encoding/sample_rate!
        async with _deepgram_client.listen.v1.connect(
            model="nova-3",
            language=language_code,
            smart_format=True,
            interim_results=True,
        ) as dg_connection:
            
            logger.info(f"🔌 Deepgram WebSocket connected")
            
            # Event handlers
            async def on_open(open_event):
                logger.info("✅ Deepgram connection opened")
            
            async def on_message(result):
                nonlocal messages_received
                messages_received += 1
                try:
                    logger.info(f"📨 Message #{messages_received}: {type(result).__name__}")
                    
                    # Check for transcript
                    if hasattr(result, 'channel') and result.channel and hasattr(result.channel, 'alternatives'):
                        alternatives = result.channel.alternatives
                        if alternatives and len(alternatives) > 0:
                            sentence = alternatives[0].transcript
                            if sentence and len(sentence) > 0:
                                # Check if this is a final result
                                is_final = getattr(result, 'is_final', False)
                                speech_final = getattr(result, 'speech_final', False)
                                
                                logger.info(f"✅ Transcript [{messages_received}]: '{sentence}' (is_final={is_final}, speech_final={speech_final})")
                                
                                # Always append to collect all versions
                                transcript_parts.append(sentence)
                except Exception as e:
                    logger.error(f"❌ Error processing message: {e}", exc_info=True)
            
            async def on_error(error):
                nonlocal error_message
                error_message = str(error)
                logger.error(f"❌ Deepgram error: {error}")
            
            async def on_close(close_event):
                logger.info(f"🔒 Connection closed (messages: {messages_received}, transcripts: {len(transcript_parts)})")
            
            # Register async event handlers
            dg_connection.on(EventType.OPEN, on_open)
            dg_connection.on(EventType.MESSAGE, on_message)
            dg_connection.on(EventType.ERROR, on_error)
            dg_connection.on(EventType.CLOSE, on_close)
            
            # Create audio sender task (runs concurrently with listener)
            async def send_audio():
                """Send audio chunks to Deepgram."""
                chunk_size = 8192
                chunks_sent = 0
                logger.info(f"📤 Sending audio ({len(audio_bytes)} bytes)...")
                
                for i in range(0, len(audio_bytes), chunk_size):
                    chunk = audio_bytes[i:i + chunk_size]
                    await dg_connection.send_media(chunk)
                    chunks_sent += 1
                    # Minimal delay
                    await asyncio.sleep(0.01)
                
                logger.info(f"✅ Audio sent ({chunks_sent} chunks)")
            
            # Run listener and audio sender concurrently
            # start_listening() is a blocking async function, so we run it in background
            listener_task = asyncio.create_task(dg_connection.start_listening())
            
            # Wait a tiny bit for connection to establish
            await asyncio.sleep(0.1)
            
            # Send audio
            await send_audio()
            
            # Wait longer for final results - give Deepgram time to process everything
            # This ensures we capture late-arriving transcripts
            logger.info("⏳ Waiting for transcription (5 seconds to capture all speech)...")
            await asyncio.sleep(5.0)
            
            # Cancel listener task (it runs indefinitely)
            listener_task.cancel()
            try:
                await listener_task
            except asyncio.CancelledError:
                pass
        
        # Connection closed by context manager
        
        if error_message and "timeout" not in error_message.lower():
            raise RuntimeError(f"Deepgram error: {error_message}")
        
        # Get the LONGEST transcript (most complete)
        # Deepgram sends multiple interim results, the longest is usually most complete
        if transcript_parts:
            result = max(transcript_parts, key=len).strip()
            logger.info(f"📊 Selected longest transcript from {len(transcript_parts)} parts")
        else:
            result = ""
        
        logger.info(f"🎯 Complete: '{result}' ({len(result)} chars)")
        
        return result
        
    except Exception as exc:
        logger.error(f"Deepgram streaming error: {exc}", exc_info=True)
        raise RuntimeError(f"Deepgram transcription failed: {exc}") from exc
