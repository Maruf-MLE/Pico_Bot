"""
Pydantic schemas for the AI agent and audio endpoints.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


# ── Audio transcription ───────────────────────────────────────────────────────

class TranscribeResponse(BaseModel):
    """Response from POST /ai/transcribe."""
    transcript: str = Field(description="Transcribed text from the audio input.")
    language_code: str = Field(description="Language code used for transcription.")


# ── Chat / agent ──────────────────────────────────────────────────────────────

class ChatRequest(BaseModel):
    """
    Request body for POST /ai/chat.
    Used when the backend has already transcribed the audio to text.
    """
    text: str = Field(
        ...,
        min_length=1,
        max_length=4096,
        description="Transcribed text from the Pico bot audio input.",
    )
    session_id: str = Field(
        ...,
        description="Unique conversation session ID (UUID recommended).",
    )


class ChatResponse(BaseModel):
    """Response from POST /ai/chat."""
    answer: str = Field(description="Agent's text reply to be converted to audio.")
    session_id: str = Field(description="Echo of the request session_id.")


# ── Audio → Chat (combined) ───────────────────────────────────────────────────

class AudioChatResponse(BaseModel):
    """
    Response from POST /ai/audio-chat.
    Combines transcription + agent answer in one call.
    """
    transcript: str = Field(description="Text transcribed from the uploaded audio.")
    answer: str = Field(description="Agent's text reply to be converted to audio.")
    session_id: str = Field(description="Echo of the request session_id.")
