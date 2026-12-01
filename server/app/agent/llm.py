"""
LLM factory — returns a configured Google Gemini chat model.
All model parameters are read from application settings.
"""

from __future__ import annotations

from functools import lru_cache

from langchain_google_genai import ChatGoogleGenerativeAI

from app.core.config import get_settings


@lru_cache(maxsize=1)
def get_llm() -> ChatGoogleGenerativeAI:
    """
    Returns a cached Gemini chat model instance.
    Uses gemini-2.0-flash by default (fast, cost-effective).
    Override GEMINI_MODEL in .env to switch models.
    """
    settings = get_settings()
    return ChatGoogleGenerativeAI(
        model=settings.gemini_model,
        google_api_key=settings.google_api_key,
        temperature=settings.gemini_temperature,
        max_output_tokens=settings.gemini_max_output_tokens,
        convert_system_message_to_human=False,
        # Force global AI Studio endpoint — avoid region quota=0
        base_url="https://generativelanguage.googleapis.com",
        api_version="v1beta",
    )
