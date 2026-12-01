"""
Supabase pgvector store — insert and similarity-search document embeddings.

Supabase Dashboard এ pgvector enable করতে হবে এবং নিচের SQL migration চালাতে হবে:
    supabase/migrations/20240101000000_rag_documents.sql
"""

from __future__ import annotations

import json
import logging
from typing import Any

from app.core.supabase import get_supabase as get_supabase_admin
from app.core.config import get_settings

logger = logging.getLogger(__name__)

_TABLE = "rag_documents"


async def upsert_documents(
    chunks: list[dict[str, Any]],
) -> None:
    """
    Inserts or updates document chunks in the Supabase rag_documents table.

    Each chunk dict must contain:
        content   (str)  : The text chunk.
        embedding (list) : Float list from the embedding model.
        metadata  (dict) : Source file path, chunk index, etc.
    """
    client = get_supabase_admin()
    rows = [
        {
            "content": c["content"],
            "embedding": c["embedding"],
            "metadata": json.dumps(c.get("metadata", {})),
        }
        for c in chunks
    ]

    # Supabase Python client: insert in batches of 100 to stay under payload limits
    batch_size = 100
    for i in range(0, len(rows), batch_size):
        batch = rows[i : i + batch_size]
        response = client.table(_TABLE).insert(batch).execute()
        logger.info(
            "pgvector: inserted batch %d-%d (%d rows)",
            i,
            i + len(batch),
            len(batch),
        )


async def similarity_search(
    query_embedding: list[float],
    *,
    top_k: int,
    score_threshold: float,
) -> list[dict[str, Any]]:
    """
    Calls the `match_rag_documents` Postgres RPC function (defined in migration)
    and returns the top-k matching documents above the score threshold.

    Returns a list of dicts with keys: content, metadata, similarity.
    """
    client = get_supabase_admin()

    response = (
        client.rpc(
            "match_rag_documents",
            {
                "query_embedding": query_embedding,
                "match_count": top_k,
                "match_threshold": score_threshold,
            },
        )
        .execute()
    )

    rows = response.data or []
    logger.debug("pgvector: match_rag_documents returned %d row(s)", len(rows))
    return rows
