"""
Transcribe node — normalises and injects the audio transcript into the message history.

This node:
  1. Takes the raw `audio_text` from the agent state (already transcribed by the backend
     using Google Speech-to-Text before the graph is invoked).
  2. Creates a HumanMessage and appends it to `messages`.
  3. Passes the text forward as `audio_text` for the retrieve node.
"""

from __future__ import annotations

import logging
import re

from langchain_core.messages import HumanMessage

from app.agent.state import AgentState

logger = logging.getLogger(__name__)


def _clean_transcript(text: str) -> str:
    """Light normalisation: strip leading/trailing whitespace and collapse runs of spaces."""
    text = text.strip()
    text = re.sub(r" {2,}", " ", text)
    return text


async def transcribe_node(state: AgentState) -> dict:
    """
    LangGraph node: transcribe / normalise.

    Reads `state["audio_text"]`, cleans it, and returns an update dict
    that appends a HumanMessage to the conversation history.
    """
    raw = state.get("audio_text", "")
    cleaned = _clean_transcript(raw)

    if not cleaned:
        logger.warning("transcribe_node: received empty audio_text")
        cleaned = "(no input)"

    logger.info("transcribe_node: text=%r (len=%d)", cleaned[:80], len(cleaned))

    return {
        "messages": [HumanMessage(content=cleaned)],
        "audio_text": cleaned,
    }
