"""
End-to-end RAG pipeline using Supabase pgvector.
Accepts a query string, retrieves relevant chunks, and returns formatted context.
"""

from __future__ import annotations

import logging

from app.rag.retriever import retrieve_chunks
from app.agent.prompts import format_rag_context

logger = logging.getLogger(__name__)


async def retrieve(query: str) -> str:
    """
    Retrieves relevant knowledge-base chunks from Supabase pgvector for a given query.

    Args:
        query: The user's question / transcribed audio text.

    Returns:
        A formatted context string to inject into the agent prompt.
        Returns an empty string when no relevant documents are found.
    """
    if not query or not query.strip():
        return ""

    try:
        rows = await retrieve_chunks(query)

        if not rows:
            logger.debug("RAG: no relevant documents found for query=%r", query)
            return ""

        chunks = [row["content"] for row in rows]
        logger.info("RAG: retrieved %d chunk(s) for query=%r", len(chunks), query[:60])
        return format_rag_context(chunks)

    except Exception as exc:
        # RAG failure must never crash the agent — degrade gracefully
        logger.warning("RAG retrieval failed: %s", exc, exc_info=True)
        return ""
