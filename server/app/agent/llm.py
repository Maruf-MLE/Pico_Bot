"""
LLM factory — returns a configured Google Gemini chat model.
All model parameters are read from application settings.
"""

from __future__ import annotations

from langchain_google_genai import ChatGoogleGenerativeAI

from app.core.config import get_settings


def get_llm() -> ChatGoogleGenerativeAI:
    """
    Returns a Gemini chat model instance.
    No caching - always reads fresh config.
    """
    settings = get_settings()
    return ChatGoogleGenerativeAI(
        model=settings.gemini_model,
        google_api_key=settings.google_api_key,
        temperature=settings.gemini_temperature,
        max_output_tokens=settings.gemini_max_output_tokens,
        convert_system_message_to_human=False,
        # Force global AI Studio endpoint
        base_url="https://generativelanguage.googleapis.com",
        api_version="v1beta",
        # Enable streaming for faster perceived response time
        streaming=True,
        # Add timeout to prevent hanging requests (90 seconds for longer responses)
        timeout=90.0,
        # Increase max retries for better reliability
        max_retries=2,
    )
