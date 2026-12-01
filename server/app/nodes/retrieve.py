"""
Retrieve node — performs RAG lookup and injects context into the agent state.
"""

from __future__ import annotations

import logging

from app.agent.state import AgentState
from app.rag.pipeline import retrieve

logger = logging.getLogger(__name__)


async def retrieve_node(state: AgentState) -> dict:
    """
    LangGraph node: RAG retrieval.

    Uses the cleaned `audio_text` to query the vector store and returns
    the formatted context string that will be injected into the system prompt.
    """
    query = state.get("audio_text", "")
    rag_context = await retrieve(query)

    if rag_context:
        logger.info("retrieve_node: context injected (%d chars)", len(rag_context))
    else:
        logger.debug("retrieve_node: no relevant context found")

    return {"rag_context": rag_context}
