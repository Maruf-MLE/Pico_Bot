"""
Agent State definition for LangGraph.
Defines the shared state that flows through the graph nodes.
"""

from __future__ import annotations

from typing import Annotated, Any
from typing_extensions import TypedDict

from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages


class AgentState(TypedDict):
    """
    Shared state passed between LangGraph nodes.

    Fields:
        messages     : Full conversation history (auto-appended via add_messages reducer).
        session_id   : Unique session / conversation ID for memory isolation.
        user_id      : Authenticated user's ID from Supabase.
        audio_text   : Raw transcription coming from the Pico bot audio input.
        rag_context  : Retrieved document chunks injected into the prompt.
        tool_calls   : Intermediate tool call results produced by the agent node.
        final_answer : The resolved, user-facing text reply.
        metadata     : Arbitrary key-value pairs for tracing / debugging.
    """

    messages: Annotated[list[BaseMessage], add_messages]
    session_id: str
    user_id: str
    audio_text: str
    rag_context: str
    tool_calls: list[dict[str, Any]]
    final_answer: str
    metadata: dict[str, Any]
