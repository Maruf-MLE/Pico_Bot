"""
Recursive character text splitter configuration.
Tuned for conversational / Q&A retrieval.
"""

from __future__ import annotations

from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_core.documents import Document

from app.core.config import get_settings


def get_splitter() -> RecursiveCharacterTextSplitter:
    """
    Returns a configured RecursiveCharacterTextSplitter.
    chunk_size and chunk_overlap are read from application settings.
    """
    settings = get_settings()
    return RecursiveCharacterTextSplitter(
        chunk_size=settings.rag_chunk_size,
        chunk_overlap=settings.rag_chunk_overlap,
        length_function=len,
        is_separator_regex=False,
        separators=["\n\n", "\n", ". ", "! ", "? ", " ", ""],
    )


def split_documents(documents: list[Document]) -> list[Document]:
    """
    Splits a list of documents into smaller chunks.

    Args:
        documents: Raw documents from the loader.

    Returns:
        List of split Document chunks ready for embedding.
    """
    splitter = get_splitter()
    chunks = splitter.split_documents(documents)
    return chunks
