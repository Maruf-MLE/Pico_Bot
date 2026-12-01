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

from app.core.dependencies import get_current_user
from app.schemas.auth import UserProfile
from app.core.speech import AudioEncoding, transcribe_audio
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
        "using Google Speech-to-Text. Supported formats: OGG/OPUS (default), WAV, FLAC, MP3."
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
    """Transcribes uploaded audio bytes to text."""
    audio_bytes = await audio.read()
    if not audio_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Empty audio file received.",
        )

    try:
        transcript = await transcribe_audio(
            audio_bytes,
            language_code=language_code,
            encoding=encoding,
            sample_rate_hertz=sample_rate,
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
# POST /ai/audio-chat  (combined: transcribe + agent in one request)
# ─────────────────────────────────────────────────────────────────────────────
@router.post(
    "/audio-chat",
    response_model=AudioChatResponse,
    summary="Audio → AI agent reply (combined endpoint)",
    description=(
        "Accepts a raw audio file from the Pico bot, transcribes it via Google STT, "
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

    # Step 1 — Transcription
    try:
        transcript = await transcribe_audio(
            audio_bytes,
            language_code=language_code,
            encoding=encoding,
            sample_rate_hertz=sample_rate,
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
