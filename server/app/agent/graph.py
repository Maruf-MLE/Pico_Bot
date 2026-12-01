"""
LangGraph graph definition for Pico Bot AI Agent.

Flow:
    START
      │
      ▼
  [transcribe]   ← converts audio_text into a HumanMessage
      │
      ▼
  [retrieve]     ← RAG: fetch relevant knowledge-base chunks
      │
      ▼
  [reason]       ← Gemini LLM reasons with context + tools
      │
      ├─ tool_call? ──► [execute_tools] ──► [reason]  (loop)
      │
      └─ final_answer
      │
      ▼
    END
"""

from __future__ import annotations

from langgraph.graph import END, START, StateGraph
from langgraph.checkpoint.memory import MemorySaver

from app.agent.state import AgentState
from app.nodes.transcribe import transcribe_node
from app.nodes.retrieve import retrieve_node
from app.nodes.reason import reason_node, _extract_text
from app.nodes.tools import execute_tools_node
from app.nodes.router import should_continue


def build_agent_graph() -> "CompiledGraph":
    """
    Builds and compiles the LangGraph StateGraph for the Pico Bot agent.
    Uses MemorySaver for in-process conversation memory per session.
    """
    builder = StateGraph(AgentState)

    # ── Register nodes ──────────────────────────────────────────────────────
    builder.add_node("transcribe", transcribe_node)
    builder.add_node("retrieve", retrieve_node)
    builder.add_node("reason", reason_node)
    builder.add_node("execute_tools", execute_tools_node)

    # ── Edges ────────────────────────────────────────────────────────────────
    builder.add_edge(START, "transcribe")
    builder.add_edge("transcribe", "retrieve")
    builder.add_edge("retrieve", "reason")

    # Conditional: loop back to reason if the LLM issued tool calls
    builder.add_conditional_edges(
        "reason",
        should_continue,
        {
            "continue": "execute_tools",
            "end": END,
        },
    )
    builder.add_edge("execute_tools", "reason")

    # ── Compile with memory checkpointing ────────────────────────────────────
    memory = MemorySaver()
    graph = builder.compile(checkpointer=memory)
    return graph


class PicoBotAgent:
    """
    High-level wrapper around the compiled LangGraph graph.
    Provides a clean interface for the FastAPI endpoints.
    """

    def __init__(self) -> None:
        self._graph = build_agent_graph()

    async def chat(
        self,
        *,
        audio_text: str,
        session_id: str,
        user_id: str,
    ) -> str:
        """
        Process a transcribed audio message and return the agent's text reply.

        Args:
            audio_text : Text transcribed from the Pico bot audio input.
            session_id : Conversation session identifier (for memory isolation).
            user_id    : Authenticated user ID.

        Returns:
            The agent's final text answer.
        """
        config = {"configurable": {"thread_id": session_id}}

        initial_state: AgentState = {
            "messages": [],
            "session_id": session_id,
            "user_id": user_id,
            "audio_text": audio_text,
            "rag_context": "",
            "tool_calls": [],
            "final_answer": "",
            "metadata": {},
        }

        result = await self._graph.ainvoke(initial_state, config=config)
        raw_answer = result.get("final_answer", "")
        return _extract_text(raw_answer)
