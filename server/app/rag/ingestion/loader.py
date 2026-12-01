"""
Multi-format document loader for the knowledge base.
Supports: .txt, .md, .pdf, .docx, .csv, .json
"""

from __future__ import annotations

import logging
from pathlib import Path

from langchain_community.document_loaders import (
    DirectoryLoader,
    TextLoader,
    PyPDFLoader,
    Docx2txtLoader,
    CSVLoader,
    JSONLoader,
    UnstructuredMarkdownLoader,
)
from langchain_core.documents import Document

logger = logging.getLogger(__name__)

# knowledge_base/ sits next to this file's parent (rag/)
KNOWLEDGE_BASE_DIR = Path(__file__).parent.parent / "knowledge_base"


def load_documents(source_dir: Path | None = None) -> list[Document]:
    """
    Loads all supported documents from the knowledge_base directory.

    Args:
        source_dir: Override directory (defaults to rag/knowledge_base/).

    Returns:
        List of LangChain Document objects with page_content and metadata.
    """
    _dir = source_dir or KNOWLEDGE_BASE_DIR
    if not _dir.exists():
        logger.warning("Knowledge base directory not found: %s", _dir)
        return []

    documents: list[Document] = []

    loaders: list[tuple[str, type]] = [
        ("**/*.txt", TextLoader),
        ("**/*.md", UnstructuredMarkdownLoader),
        ("**/*.pdf", PyPDFLoader),
        ("**/*.docx", Docx2txtLoader),
        ("**/*.csv", CSVLoader),
    ]

    for glob_pattern, loader_cls in loaders:
        try:
            loader = DirectoryLoader(
                str(_dir),
                glob=glob_pattern,
                loader_cls=loader_cls,
                show_progress=False,
                use_multithreading=True,
            )
            docs = loader.load()
            if docs:
                logger.info("Loaded %d doc(s) via %s", len(docs), loader_cls.__name__)
                documents.extend(docs)
        except Exception as exc:
            logger.warning("Failed to load %s files: %s", glob_pattern, exc)

    # JSON files — manually iterate to set jq_schema per file
    for json_path in _dir.rglob("*.json"):
        try:
            json_loader = JSONLoader(
                file_path=str(json_path),
                jq_schema=".",
                text_content=False,
            )
            docs = json_loader.load()
            documents.extend(docs)
            logger.info("Loaded %d doc(s) from %s", len(docs), json_path.name)
        except Exception as exc:
            logger.warning("Failed to load JSON %s: %s", json_path, exc)

    logger.info("Total documents loaded: %d", len(documents))
    return documents
