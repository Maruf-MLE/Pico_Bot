"""
AI endpoints — audio transcription, text chat, and combined audio-chat.

Routes:
    POST /api/v1/ai/transcribe     — audio bytes → text (Google STT)
    POST /api/v1/ai/chat           — text → agent answer
    POST /api/v1/ai/audio-chat     — audio bytes → agent answer (combined)
"""

from __future__ import annotations

import logging
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import StreamingResponse, Response

from app.core.dependencies import get_current_user
from app.schemas.auth import UserProfile
from app.core.speech import AudioEncoding
from app.core.assemblyai_stt import transcribe_audio_with_fallback
from app.core.tts import synthesize_speech, GTTS_AVAILABLE
from app.agent.graph import PicoBotAgent
from app.schemas.ai import (
    AudioChatResponse,
    ChatRequest,
    ChatResponse,
    TranscribeResponse,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/ai", tags=["ai"])

# ── Shared agent singleton (graph is compiled once, reused across requests) ───
_agent = PicoBotAgent()


# ─────────────────────────────────────────────────────────────────────────────
# POST /ai/transcribe
# ─────────────────────────────────────────────────────────────────────────────
@router.post(
    "/transcribe",
    response_model=TranscribeResponse,
    summary="Transcribe audio to text",
    description=(
        "Accepts a raw audio file from the Pico bot and returns the transcribed text "
        "using AssemblyAI (with Gemini fallback). Supports 99 languages via AssemblyAI, "
        "and Bengali via Gemini fallback."
    ),
)
async def transcribe(
    audio: UploadFile = File(..., description="Audio file from the Pico bot."),
    language_code: str = Form(default="en-US", description="BCP-47 language code."),
    encoding: AudioEncoding = Form(
        default=AudioEncoding.OGG_OPUS,
        description="Audio encoding format.",
    ),
    sample_rate: int = Form(default=16000, description="Audio sample rate in Hz."),
    current_user: UserProfile = Depends(get_current_user),
) -> TranscribeResponse:
    """Transcribes uploaded audio bytes to text using AssemblyAI with Gemini fallback."""
    audio_bytes = await audio.read()
    if not audio_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Empty audio file received.",
        )

    # Map encoding to format string
    format_map = {
        AudioEncoding.WEBM_OPUS: "webm",
        AudioEncoding.OGG_OPUS: "ogg",
        AudioEncoding.MP3: "mp3",
        AudioEncoding.FLAC: "flac",
        AudioEncoding.LINEAR16: "wav",
    }
    source_format = format_map.get(encoding, "webm")

    try:
        transcript, source = await transcribe_audio_with_fallback(
            audio_bytes,
            language_code=language_code,
            encoding=source_format,
            sample_rate_hertz=sample_rate,
            max_duration_seconds=15.0,
        )
        
        logger.info(f"Transcription via {source}: {len(transcript)} chars")
        
    except ValueError as exc:
        # Duration limit exceeded
        logger.warning("transcribe endpoint validation error: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=str(exc),
        )
    except RuntimeError as exc:
        logger.error("transcribe endpoint error: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Speech-to-Text service error: {exc}",
        )

    return TranscribeResponse(transcript=transcript, language_code=language_code)


# ─────────────────────────────────────────────────────────────────────────────
# POST /ai/chat
# ─────────────────────────────────────────────────────────────────────────────
@router.post(
    "/chat",
    response_model=ChatResponse,
    summary="Chat with the Pico Bot AI agent",
    description=(
        "Sends already-transcribed text to the LangGraph agent (Gemini + RAG) "
        "and returns the agent's reply. Use this when the backend has already "
        "performed audio transcription."
    ),
)
async def chat(
    body: ChatRequest,
    current_user: UserProfile = Depends(get_current_user),
) -> ChatResponse:
    """Invokes the LangGraph agent with the transcribed text."""
    user_id: str = current_user.id

    try:
        answer = await _agent.chat(
            audio_text=body.text,
            session_id=body.session_id,
            user_id=user_id,
        )
    except Exception as exc:
        logger.error("chat endpoint error: %s", exc, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Agent processing failed. Please try again.",
        )

    return ChatResponse(answer=answer, session_id=body.session_id)


# ─────────────────────────────────────────────────────────────────────────────
# POST /ai/chat-stream (streaming version for faster response)
# ─────────────────────────────────────────────────────────────────────────────
@router.post(
    "/chat-stream",
    summary="Chat with streaming response (faster)",
    description=(
        "Streams the agent's response in real-time for faster perceived response. "
        "Returns Server-Sent Events (SSE) format."
    ),
)
async def chat_stream(
    body: ChatRequest,
    current_user: UserProfile = Depends(get_current_user),
) -> StreamingResponse:
    """Streams the LangGraph agent response as tokens are generated."""
    user_id: str = current_user.id

    async def event_generator():
        import json
        
        logger.info(f"[Session {body.session_id}] 📡 Starting SSE event generator for chat-stream")
        
        try:
            chunk_count = 0
            total_length = 0
            
            async for chunk in _agent.chat_stream(
                audio_text=body.text,
                session_id=body.session_id,
                user_id=user_id,
            ):
                chunk_count += 1
                total_length += len(chunk)
                
                # Escape special characters for JSON
                chunk_escaped = json.dumps(chunk)
                data = f"data: {{\"type\": \"answer\", \"text\": {chunk_escaped}}}\n\n"
                
                logger.info(f"[Session {body.session_id}] 📤 Sending chunk #{chunk_count}, length: {len(chunk)}, total: {total_length}")
                logger.debug(f"[Session {body.session_id}] Chunk content: {chunk[:100]}")
                
                yield data
            
            # Send complete marker
            logger.info(f"[Session {body.session_id}] ✅ Stream complete - Total chunks: {chunk_count}, Total length: {total_length}")
            yield f"data: {{\"type\": \"complete\"}}\n\n"
            
        except Exception as exc:
            logger.error(f"[Session {body.session_id}] ❌ chat_stream endpoint error: %s", exc, exc_info=True)
            error_escaped = json.dumps(str(exc))
            yield f"data: {{\"type\": \"error\", \"text\": {error_escaped}}}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


# ─────────────────────────────────────────────────────────────────────────────
# POST /ai/audio-chat  (combined: transcribe + agent in one request)
# ─────────────────────────────────────────────────────────────────────────────
@router.post(
    "/audio-chat",
    response_model=AudioChatResponse,
    summary="Audio → AI agent reply (combined endpoint)",
    description=(
        "Accepts a raw audio file from the Pico bot, transcribes it via AssemblyAI (with Gemini fallback), "
        "then sends the transcript to the LangGraph agent and returns both the transcript "
        "and the agent's final text answer in a single response."
    ),
)
async def audio_chat(
    audio: UploadFile = File(..., description="Audio file from the Pico bot."),
    session_id: str = Form(
        default_factory=lambda: str(uuid.uuid4()),
        description="Conversation session ID. A new UUID is generated if omitted.",
    ),
    language_code: str = Form(default="en-US", description="BCP-47 language code."),
    encoding: AudioEncoding = Form(default=AudioEncoding.OGG_OPUS),
    sample_rate: int = Form(default=16000),
    current_user: UserProfile = Depends(get_current_user),
) -> AudioChatResponse:
    """Transcribes audio and invokes the agent in a single request."""
    audio_bytes = await audio.read()
    if not audio_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Empty audio file received.",
        )

    # Map encoding to format string
    format_map = {
        AudioEncoding.WEBM_OPUS: "webm",
        AudioEncoding.OGG_OPUS: "ogg",
        AudioEncoding.MP3: "mp3",
        AudioEncoding.FLAC: "flac",
        AudioEncoding.LINEAR16: "wav",
    }
    source_format = format_map.get(encoding, "webm")

    # Step 1 — Transcription with AssemblyAI/Gemini fallback
    try:
        transcript, source = await transcribe_audio_with_fallback(
            audio_bytes,
            language_code=language_code,
            encoding=source_format,
            sample_rate_hertz=sample_rate,
            max_duration_seconds=15.0,
        )
        logger.info(f"Transcription via {source}: {len(transcript)} chars")
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=str(exc),
        )
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Speech-to-Text service error: {exc}",
        )

    if not transcript:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Could not detect speech in the uploaded audio.",
        )

    # Step 2 — Agent
    user_id: str = current_user.id
    try:
        answer = await _agent.chat(
            audio_text=transcript,
            session_id=session_id,
            user_id=user_id,
        )
    except Exception as exc:
        logger.error("audio_chat agent error: %s", exc, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Agent processing failed. Please try again.",
        )

    return AudioChatResponse(
        transcript=transcript,
        answer=answer,
        session_id=session_id,
    )


# ─────────────────────────────────────────────────────────────────────────────
# POST /ai/audio-chat-stream (streaming version for audio input)
# ─────────────────────────────────────────────────────────────────────────────
@router.post(
    "/audio-chat-stream",
    summary="Audio → AI agent streaming reply (fastest)",
    description=(
        "Accepts audio, transcribes it via AssemblyAI (with Gemini fallback), then streams the agent's response in real-time. "
        "This is the fastest endpoint for audio-based interaction."
    ),
)
async def audio_chat_stream(
    audio: UploadFile = File(..., description="Audio file from the Pico bot."),
    session_id: str = Form(
        default_factory=lambda: str(uuid.uuid4()),
        description="Conversation session ID.",
    ),
    language_code: str = Form(default="en-US", description="BCP-47 language code."),
    encoding: AudioEncoding = Form(default=AudioEncoding.OGG_OPUS),
    sample_rate: int = Form(default=16000),
    current_user: UserProfile = Depends(get_current_user),
) -> StreamingResponse:
    """Transcribes audio and streams the agent response."""
    audio_bytes = await audio.read()
    if not audio_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Empty audio file received.",
        )

    # Map encoding to format string
    format_map = {
        AudioEncoding.WEBM_OPUS: "webm",
        AudioEncoding.OGG_OPUS: "ogg",
        AudioEncoding.MP3: "mp3",
        AudioEncoding.FLAC: "flac",
        AudioEncoding.LINEAR16: "wav",
    }
    source_format = format_map.get(encoding, "webm")

    # Step 1 — Transcription with AssemblyAI/Gemini fallback
    try:
        transcript, source = await transcribe_audio_with_fallback(
            audio_bytes,
            language_code=language_code,
            encoding=source_format,
            sample_rate_hertz=sample_rate,
            max_duration_seconds=15.0,
        )
        logger.info(f"Transcription via {source}: {len(transcript)} chars")
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=str(exc),
        )
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Speech-to-Text service error: {exc}",
        )

    if not transcript:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Could not detect speech in the uploaded audio.",
        )

    # Step 2 — Stream agent response
    user_id: str = current_user.id

    async def event_generator():
        import json
        
        logger.info(f"[Session {session_id}] 🎤 Starting audio-chat-stream event generator")
        logger.info(f"[Session {session_id}] 📝 Transcript: {transcript[:100]}{'...' if len(transcript) > 100 else ''} (length: {len(transcript)})")
        
        # First, send the transcript
        transcript_escaped = json.dumps(transcript)
        logger.debug(f"[Session {session_id}] 📤 Sending transcript event")
        yield f"data: {{\"type\": \"transcript\", \"text\": {transcript_escaped}}}\n\n"
        
        logger.info(f"[Session {session_id}] 🚀 Starting AI response streaming...")
        
        try:
            chunk_count = 0
            full_response = ""
            
            async for chunk in _agent.chat_stream(
                audio_text=transcript,
                session_id=session_id,
                user_id=user_id,
            ):
                chunk_count += 1
                full_response += chunk
                
                # Escape special characters for JSON
                chunk_escaped = json.dumps(chunk)
                data = f"data: {{\"type\": \"answer\", \"text\": {chunk_escaped}}}\n\n"
                
                logger.info(f"[Session {session_id}] 📤 Sending answer chunk #{chunk_count}, length: {len(chunk)}, total: {len(full_response)}")
                logger.debug(f"[Session {session_id}] Chunk preview: {chunk[:100]}")
                
                yield data
            
            # Send complete marker
            logger.info(f"[Session {session_id}] ✅ Stream complete - Total chunks: {chunk_count}, Total response: {len(full_response)} chars")
            logger.debug(f"[Session {session_id}] Full response: {full_response[:200]}{'...' if len(full_response) > 200 else ''}")
            yield f"data: {{\"type\": \"complete\"}}\n\n"
            
        except Exception as exc:
            logger.error(f"[Session {session_id}] ❌ audio_chat_stream error: %s", exc, exc_info=True)
            error_escaped = json.dumps(str(exc))
            yield f"data: {{\"type\": \"error\", \"text\": {error_escaped}}}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


# -----------------------------------------------------------------------------
# POST /ai/text-to-speech
# -----------------------------------------------------------------------------
@router.post(
    "/text-to-speech",
    summary="Synthesize speech from text",
    description=(
        "Converts text to speech using Google Cloud Text-to-Speech. "
        "Supports Bengali and 100+ other languages. "
        "Returns audio in MP3 format."
    ),
)
async def text_to_speech(
    text: str = Form(..., description="Text to synthesize"),
    language_code: str = Form(default="en-US", description="BCP-47 language code (e.g., bn-BD, en-US)"),
    voice_name: str = Form(default=None, description="Optional specific voice name"),
    user: UserProfile = Depends(get_current_user),
):
    """
    Synthesize speech from text using gTTS (Google Text-to-Speech).
    Fallback for languages not supported by browser TTS (e.g., Bengali).
    """
    if not GTTS_AVAILABLE:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Text-to-Speech service not available. Install gtts."
        )
    
    if not text or not text.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Text cannot be empty"
        )
    
    logger.info(f"?? TTS request: {len(text)} chars, language={language_code}, voice={voice_name}")
    
    try:
        # Synthesize speech
        audio_content = await synthesize_speech(
            text=text.strip(),
            language_code=language_code,
            voice_name=voice_name,
        )
        
        logger.info(f"? TTS complete: {len(audio_content)} bytes")
        
        # Return audio as MP3
        return Response(
            content=audio_content,
            media_type="audio/mpeg",
            headers={
                "Content-Disposition": f'inline; filename="speech.mp3"',
            }
        )
    
    except Exception as e:
        logger.error(f"? TTS error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"TTS synthesis failed: {str(e)}"
        )
