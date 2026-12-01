"""
RAG (Retrieval-Augmented Generation) Package for Pico Bot.
Vector store: Supabase pgvector (PostgreSQL + pgvector extension).

Architecture:
    rag/
    ├── __init__.py          ← public API surface
    ├── pipeline.py          ← end-to-end retrieve(query) → context string
    ├── embeddings.py        ← Google text-embedding-004 (doc + query modes)
    ├── vectorstore.py       ← Supabase pgvector: upsert + similarity_search
    ├── retriever.py         ← embed query → call vectorstore → return chunks
    ├── ingestion/
    │   ├── __init__.py
    │   ├── loader.py        ← multi-format document loaders
    │   ├── splitter.py      ← recursive text splitter config
    │   └── ingest.py        ← CLI: python -m app.rag.ingestion.ingest
    └── knowledge_base/      ← raw source documents (.txt/.md/.pdf/.docx)
        ├── .gitkeep
        └── README.md

Supabase setup:
    Run  server/supabase/migrations/20240101000000_rag_documents.sql
    in the Supabase SQL Editor before ingesting documents.
"""

from app.rag.pipeline import retrieve

__all__ = ["retrieve"]
