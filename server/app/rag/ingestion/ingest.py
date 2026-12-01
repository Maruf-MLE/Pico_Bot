"""
Ingestion entry-point for Supabase pgvector.
Run directly:  python -m app.rag.ingestion.ingest

This script:
  1. Loads all documents from knowledge_base/
  2. Splits them into chunks
  3. Embeds each chunk via Google text-embedding-004
  4. Upserts them into Supabase rag_documents table (pgvector)
"""

from __future__ import annotations

import asyncio
import logging
import sys
from pathlib import Path

# Allow running as a script from the server/ directory
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

from dotenv import load_dotenv
load_dotenv()

from app.rag.ingestion.loader import load_documents
from app.rag.ingestion.splitter import split_documents
from app.rag.embeddings import embed_documents
from app.rag.vectorstore import upsert_documents

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
)
logger = logging.getLogger(__name__)

_EMBED_BATCH_SIZE = 50  # Google embedding API batch limit


async def ingest(source_dir: Path | None = None) -> None:
    """
    Full ingestion pipeline: load → split → embed → upsert to Supabase.

    Args:
        source_dir: Optional override for the knowledge base directory.
    """
    logger.info("── Pico Bot RAG Ingestion (Supabase pgvector) ───────────")

    # 1. Load
    logger.info("Step 1/4: Loading documents…")
    documents = load_documents(source_dir)
    if not documents:
        logger.warning("No documents found. Add files to rag/knowledge_base/ and retry.")
        return
    logger.info("Loaded %d document(s).", len(documents))

    # 2. Split
    logger.info("Step 2/4: Splitting documents…")
    chunks = split_documents(documents)
    logger.info("Created %d chunk(s).", len(chunks))

    # 3. Embed (in batches to respect API limits)
    logger.info("Step 3/4: Embedding chunks via Google text-embedding-004…")
    texts = [c.page_content for c in chunks]
    all_vectors: list[list[float]] = []

    for i in range(0, len(texts), _EMBED_BATCH_SIZE):
        batch_texts = texts[i : i + _EMBED_BATCH_SIZE]
        batch_vectors = await embed_documents(batch_texts)
        all_vectors.extend(batch_vectors)
        logger.info(
            "  Embedded batch %d-%d / %d",
            i + 1,
            min(i + _EMBED_BATCH_SIZE, len(texts)),
            len(texts),
        )

    # 4. Upsert to Supabase
    logger.info("Step 4/4: Upserting into Supabase rag_documents…")
    records = [
        {
            "content": chunk.page_content,
            "embedding": vector,
            "metadata": chunk.metadata,
        }
        for chunk, vector in zip(chunks, all_vectors)
    ]

    await upsert_documents(records)
    logger.info("Ingestion complete. %d chunk(s) stored in Supabase.", len(records))
    logger.info("────────────────────────────────────────────────────────")


if __name__ == "__main__":
    asyncio.run(ingest())
