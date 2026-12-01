"""
Google Generative AI Embeddings wrapper.
Uses text-embedding-004 (768-dim) — no vector store dependency here.
Returns raw float lists suitable for Supabase pgvector insertion/querying.
"""

from __future__ import annotations

import logging
from functools import lru_cache

from langchain_google_genai import GoogleGenerativeAIEmbeddings

from app.core.config import get_settings

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def _doc_embedding_model() -> GoogleGenerativeAIEmbeddings:
    """Cached embedding model for indexing (document mode)."""
    settings = get_settings()
    return GoogleGenerativeAIEmbeddings(
        model=settings.embedding_model,
        google_api_key=settings.google_api_key,
        task_type="retrieval_document",
        base_url="https://generativelanguage.googleapis.com",
        api_version="v1beta",
    )


@lru_cache(maxsize=1)
def _query_embedding_model() -> GoogleGenerativeAIEmbeddings:
    """Cached embedding model for querying (query mode)."""
    settings = get_settings()
    return GoogleGenerativeAIEmbeddings(
        model=settings.embedding_model,
        google_api_key=settings.google_api_key,
        task_type="retrieval_query",
        base_url="https://generativelanguage.googleapis.com",
        api_version="v1beta",
    )


async def embed_documents(texts: list[str]) -> list[list[float]]:
    """
    Embeds a list of document texts (for ingestion).

    Returns:
        List of float vectors, one per input text.
    """
    model = _doc_embedding_model()
    vectors = await model.aembed_documents(texts)
    logger.debug("embed_documents: embedded %d text(s)", len(texts))
    return vectors


async def embed_query(text: str) -> list[float]:
    """
    Embeds a single query string (for retrieval).

    Returns:
        A single float vector.
    """
    model = _query_embedding_model()
    vector = await model.aembed_query(text)
    logger.debug("embed_query: embedded query (len=%d)", len(text))
    return vector
