"""
Retriever — queries Supabase pgvector and returns matching document chunks.
"""

from __future__ import annotations

import logging
from typing import Any

from app.rag.embeddings import embed_query
from app.rag.vectorstore import similarity_search
from app.core.config import get_settings

logger = logging.getLogger(__name__)


async def retrieve_chunks(
    query: str,
    *,
    top_k: int | None = None,
    score_threshold: float | None = None,
) -> list[dict[str, Any]]:
    """
    Embeds the query and retrieves the most relevant document chunks
    from Supabase pgvector.

    Args:
        query          : User's question / transcribed text.
        top_k          : Max chunks to return (overrides settings).
        score_threshold: Min cosine similarity (overrides settings).

    Returns:
        List of dicts with keys: content, metadata, similarity.
    """
    settings = get_settings()
    _k = top_k or settings.rag_top_k
    _threshold = score_threshold if score_threshold is not None else settings.rag_score_threshold

    query_vector = await embed_query(query)

    rows = await similarity_search(
        query_vector,
        top_k=_k,
        score_threshold=_threshold,
    )

    logger.info(
        "retriever: query=%r → %d chunk(s) above threshold %.2f",
        query[:60],
        len(rows),
        _threshold,
    )
    return rows
