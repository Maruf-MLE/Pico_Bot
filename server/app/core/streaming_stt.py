"""
Real-time streaming Speech-to-Text using Google Cloud Speech-to-Text V2 API.
Processes audio chunks as they arrive for minimal latency.

Optimizations:
- Singleton async client (avoid repeated authentication overhead)
- Regional endpoint (asia-southeast1 for Bangladesh/Asia)
- Explicit LINEAR16 encoding (no auto-detect)
- VAD for silence detection
- 15-second max audio length
"""

from __future__ import annotations

import asyncio
import logging
from typing import AsyncGenerator, Optional
import io

from app.core.config import get_settings

logger = logging.getLogger(__name__)

try:
    from google.cloud import speech_v2
    from google.cloud.speech_v2 import StreamingRecognitionConfig, RecognitionConfig
    SPEECH_V2_AVAILABLE = True
except ImportError:
    SPEECH_V2_AVAILABLE = False

try:
    from pydub import AudioSegment
    from pydub.silence import detect_leading_silence
    PYDUB_AVAILABLE = True
except (ImportError, ModuleNotFoundError):
    PYDUB_AVAILABLE = False
    logger.warning("pydub not available (Python 3.13+ compatibility issue). Audio will be processed without silence trimming.")


# ── Singleton client ──────────────────────────────────────────────────────────
_speech_client: Optional[speech_v2.SpeechAsyncClient] = None
_client_lock = asyncio.Lock()


async def get_speech_client() -> speech_v2.SpeechAsyncClient:
    """
    Get or create singleton Speech V2 async client.
    Uses asia-southeast1 region (Singapore) for optimal Asia/Bangladesh latency.
    """
    global _speech_client
    
    if not SPEECH_V2_AVAILABLE:
        raise RuntimeError(
            "google-cloud-speech not installed. "
            "Install with: pip install google-cloud-speech"
        )
    
    async with _client_lock:
        if _speech_client is None:
            # Regional endpoint for lower latency
            client_options = {"api_endpoint": "asia-southeast1-speech.googleapis.com"}
            _speech_client = speech_v2.SpeechAsyncClient(client_options=client_options)
            logger.info("Created Speech V2 async client (asia-southeast1)")
    
    return _speech_client


def trim_audio_silence(audio_bytes: bytes, format: str = "webm") -> bytes:
    """
    Remove leading and trailing silence from audio using pydub.
    Reduces unnecessary processing time and costs.
    
    Args:
        audio_bytes: Raw audio data
        format: Audio format (webm, ogg, wav, etc.)
        
    Returns:
        Trimmed audio bytes
    """
    if not PYDUB_AVAILABLE:
        logger.warning("pydub not available, skipping silence trimming")
        return audio_bytes
    
    try:
        # Load audio
        audio = AudioSegment.from_file(io.BytesIO(audio_bytes), format=format)
        
        # Detect silence (< -40dB is considered silence)
        start_trim = detect_leading_silence(audio, silence_threshold=-40)
        end_trim = detect_leading_silence(audio.reverse(), silence_threshold=-40)
        
        # Trim
        duration_ms = len(audio)
        trimmed = audio[start_trim:duration_ms - end_trim]
        
        # Export back to bytes
        buffer = io.BytesIO()
        trimmed.export(buffer, format=format)
        trimmed_bytes = buffer.getvalue()
        
        logger.debug(
            f"Silence trimmed: {len(audio_bytes)} → {len(trimmed_bytes)} bytes "
            f"(removed {start_trim}ms + {end_trim}ms)"
        )
        
        return trimmed_bytes
    except Exception as e:
        logger.warning(f"Failed to trim silence: {e}")
        return audio_bytes


def convert_to_linear16(audio_bytes: bytes, source_format: str = "webm") -> tuple[bytes, int]:
    """
    Convert audio to LINEAR16 PCM format (16kHz, mono, 16-bit).
    Required format for Google Speech V2 with explicit encoding.
    
    Args:
        audio_bytes: Raw audio in source format
        source_format: Source audio format (webm, ogg, etc.)
        
    Returns:
        Tuple of (converted audio bytes, sample_rate)
    """
    if not PYDUB_AVAILABLE:
        # Fallback: Assume input is already LINEAR16 or use ffmpeg directly
        logger.warning(
            "pydub unavailable - attempting direct processing. "
            "For Python 3.13+, pydub has compatibility issues. "
            "Sending audio as-is to Google Speech API."
        )
        # Return audio as-is with assumed 16kHz sample rate
        # Google Speech V2 is more flexible and can handle this
        return audio_bytes, 16000
    
    try:
        # Load source audio
        audio = AudioSegment.from_file(io.BytesIO(audio_bytes), format=source_format)
        
        # Convert to 16kHz mono LINEAR16
        audio = audio.set_frame_rate(16000).set_channels(1).set_sample_width(2)
        
        # Export as raw PCM
        buffer = io.BytesIO()
        audio.export(buffer, format="raw")
        pcm_data = buffer.getvalue()
        
        logger.debug(
            f"Converted {source_format} → LINEAR16: {len(audio_bytes)} → {len(pcm_data)} bytes, "
            f"duration={len(audio)}ms"
        )
        
        return pcm_data, 16000
    except Exception as e:
        logger.error(f"Audio conversion failed: {e}", exc_info=True)
        raise RuntimeError(f"Failed to convert audio to LINEAR16: {e}") from e


async def streaming_recognize(
    audio_generator: AsyncGenerator[bytes, None],
    *,
    language_code: str = "en-US",
    sample_rate_hertz: int = 16000,
    interim_results: bool = True,
) -> AsyncGenerator[str, None]:
    """
    Streaming Speech-to-Text recognition using Google Cloud Speech V2.
    
    Audio chunks are processed in real-time as they arrive.
    Uses singleton client and regional endpoint for optimal performance.
    
    Args:
        audio_generator: Async generator yielding LINEAR16 PCM audio chunks (bytes)
        language_code: BCP-47 language code (e.g., "en-US", "bn-BD")
        sample_rate_hertz: Audio sample rate (must be 16000 for LINEAR16)
        interim_results: Yield partial results before final
        
    Yields:
        Transcribed text chunks as they become available
    """
    settings = get_settings()
    
    # Use singleton client
    client = await get_speech_client()
    
    # Recognition configuration
    # Use explicit LINEAR16 if available, otherwise use auto-detect
    if PYDUB_AVAILABLE:
        # Explicit encoding when we can convert
        recognition_config = RecognitionConfig(
            explicit_decoding_config=speech_v2.ExplicitDecodingConfig(
                encoding=speech_v2.ExplicitDecodingConfig.AudioEncoding.LINEAR16,
                sample_rate_hertz=sample_rate_hertz,
                audio_channel_count=1,  # Mono
            ),
            language_codes=[language_code],
            model="chirp_3",  # Chirp 3 model with bn-BD support (Preview)
            features=speech_v2.RecognitionFeatures(
                enable_automatic_punctuation=True,
                enable_word_time_offsets=False,
                enable_word_confidence=False,
            ),
        )
    else:
        # Fallback: Use auto-detect when pydub is unavailable (Python 3.13+)
        recognition_config = RecognitionConfig(
            auto_decoding_config=speech_v2.AutoDetectDecodingConfig(),
            language_codes=[language_code],
            model="chirp_3",
            features=speech_v2.RecognitionFeatures(
                enable_automatic_punctuation=True,
                enable_word_time_offsets=False,
                enable_word_confidence=False,
            ),
        )
        logger.info("Using auto-detect mode (pydub unavailable)")
    
    streaming_config = StreamingRecognitionConfig(
        config=recognition_config,
        streaming_features=speech_v2.StreamingRecognitionFeatures(
            interim_results=interim_results,
            enable_voice_activity_events=True,  # VAD for speech start/end
        ),
    )
    
    # Request generator: config first, then audio chunks
    async def request_generator():
        # First request: config only
        yield speech_v2.StreamingRecognizeRequest(
            recognizer=f"projects/{settings.google_cloud_project}/locations/asia-southeast1/recognizers/_",
            streaming_config=streaming_config,
        )
        
        # Subsequent requests: audio chunks
        async for chunk in audio_generator:
            if chunk:
                yield speech_v2.StreamingRecognizeRequest(audio=chunk)
    
    try:
        # Start streaming recognition (uses existing client connection)
        responses = await client.streaming_recognize(requests=request_generator())
        
        async for response in responses:
            # Check for VAD events (speech start/end detection)
            if response.speech_event_type:
                logger.debug(f"Speech event: {response.speech_event_type}")
            
            # Process results
            for result in response.results:
                if not result.alternatives:
                    continue
                
                transcript = result.alternatives[0].transcript
                is_final = result.is_final
                
                if transcript:
                    logger.debug(
                        f"STT {'[FINAL]' if is_final else '[interim]'}: {transcript[:50]}"
                    )
                    yield transcript
                    
    except Exception as exc:
        logger.error(f"Streaming STT error: {exc}", exc_info=True)
        raise RuntimeError(f"Streaming recognition failed: {exc}") from exc


async def transcribe_audio_streaming(
    audio_bytes: bytes,
    *,
    language_code: str = "en-US",
    source_format: str = "webm",
    max_duration_seconds: float = 15.0,
    enable_silence_trimming: bool = True,
) -> str:
    """
    Optimized streaming STT with preprocessing.
    
    Improvements:
    1. Converts to LINEAR16 PCM (explicit format, no auto-detect)
    2. Trims leading/trailing silence (reduces processing time)
    3. Enforces max duration limit (prevents long processing)
    4. Uses singleton client (no repeated auth overhead)
    5. Chunks audio for streaming (simulates real-time flow)
    
    Args:
        audio_bytes: Complete audio data in source format
        language_code: BCP-47 language code (e.g., "en-US", "bn-BD")
        source_format: Source audio format (webm, ogg, wav, etc.)
        max_duration_seconds: Maximum allowed audio duration
        enable_silence_trimming: Remove leading/trailing silence
        
    Returns:
        Final transcribed text
        
    Raises:
        ValueError: If audio exceeds max duration
        RuntimeError: If transcription fails
    """
    # Step 1: Trim silence (optional but recommended)
    if enable_silence_trimming and PYDUB_AVAILABLE:
        audio_bytes = trim_audio_silence(audio_bytes, format=source_format)
    
    # Step 2: Convert to LINEAR16 PCM (or use as-is if pydub unavailable)
    if PYDUB_AVAILABLE:
        try:
            pcm_data, sample_rate = convert_to_linear16(audio_bytes, source_format=source_format)
        except Exception as e:
            raise RuntimeError(f"Audio preprocessing failed: {e}") from e
    else:
        # Fallback: Use original audio bytes, let Google auto-detect format
        logger.info("Using auto-detect mode (pydub unavailable - Python 3.13+ compatibility)")
        pcm_data = audio_bytes
        sample_rate = 16000  # Assumed
    
    # Step 3: Check duration limit (approximate when using auto-detect)
    if PYDUB_AVAILABLE:
        duration_seconds = len(pcm_data) / (sample_rate * 2)  # 2 bytes per sample
        if duration_seconds > max_duration_seconds:
            raise ValueError(
                f"Audio too long: {duration_seconds:.1f}s > {max_duration_seconds}s limit. "
                "Please record a shorter message."
            )
        logger.info(
            f"Transcribing {duration_seconds:.1f}s audio ({len(pcm_data)} bytes, "
            f"{language_code}, {source_format}→LINEAR16)"
        )
    else:
        # Can't accurately check duration without decoding, skip check
        logger.info(
            f"Transcribing audio ({len(pcm_data)} bytes, {language_code}, "
            f"{source_format} auto-detect mode)"
        )
    
    # Step 4: Stream to Google Speech V2 in chunks
    chunk_size = 3200  # 200ms at 16kHz = 3200 bytes (100ms is too frequent)
    
    async def audio_generator():
        """Yield audio chunks to simulate real-time streaming."""
        for i in range(0, len(pcm_data), chunk_size):
            chunk = pcm_data[i:i + chunk_size]
            yield chunk
            # Small delay to avoid overwhelming the API
            await asyncio.sleep(0.01)
    
    # Step 5: Collect final transcript
    final_transcript = ""
    try:
        async for text in streaming_recognize(
            audio_generator(),
            language_code=language_code,
            sample_rate_hertz=sample_rate,
            interim_results=False,  # Only final results for simplicity
        ):
            final_transcript = text  # Keep updating with latest
    except Exception as e:
        logger.error(f"Streaming transcription failed: {e}", exc_info=True)
        raise RuntimeError(f"Transcription failed: {e}") from e
    
    result = final_transcript.strip()
    logger.info(f"Transcription complete: {len(result)} chars")
    return result
