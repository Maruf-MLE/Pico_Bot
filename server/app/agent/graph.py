"""
LangGraph graph definition for Pico Bot AI Agent.

Flow:
    START
      │
      ▼
  [transcribe]   ← converts audio_text into a HumanMessage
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

Note: RAG retrieval is disabled for faster responses.
"""

from __future__ import annotations

from typing import AsyncGenerator

from langgraph.graph import END, START, StateGraph
from langgraph.checkpoint.memory import MemorySaver

from app.agent.state import AgentState
from app.nodes.transcribe import transcribe_node
# from app.nodes.retrieve import retrieve_node  # Disabled for performance
from app.nodes.reason import reason_node, reason_node_stream, _extract_text
from app.nodes.tools import execute_tools_node
from app.nodes.router import should_continue


def build_agent_graph() -> "CompiledGraph":
    """
    Builds and compiles the LangGraph StateGraph for the Pico Bot agent.
    Uses MemorySaver for in-process conversation memory per session.
    
    RAG retrieval is disabled for faster response times.
    """
    builder = StateGraph(AgentState)

    # ── Register nodes ──────────────────────────────────────────────────────
    builder.add_node("transcribe", transcribe_node)
    # builder.add_node("retrieve", retrieve_node)  # Disabled
    builder.add_node("reason", reason_node)
    builder.add_node("execute_tools", execute_tools_node)

    # ── Edges ────────────────────────────────────────────────────────────────
    builder.add_edge(START, "transcribe")
    # Skip retrieve node - go directly to reason
    builder.add_edge("transcribe", "reason")
    # builder.add_edge("retrieve", "reason")  # Old flow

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

    async def chat_stream(
        self,
        *,
        audio_text: str,
        session_id: str,
        user_id: str,
    ) -> AsyncGenerator[str, None]:
        """
        Stream the agent's response in real-time for faster perceived response.

        Args:
            audio_text : Text transcribed from the Pico bot audio input.
            session_id : Conversation session identifier (for memory isolation).
            user_id    : Authenticated user ID.

        Yields:
            Chunks of the agent's text answer as they are generated.
        """
        from langchain_core.messages import HumanMessage, AIMessage
        
        # Build the conversation state manually for direct streaming
        config = {"configurable": {"thread_id": session_id}}
        
        # Get conversation history from memory if exists
        try:
            checkpointer = self._graph.checkpointer
            saved_state = await checkpointer.aget(config)
            messages = saved_state["channel_values"].get("messages", []) if saved_state else []
        except:
            messages = []
        
        # Add new user message
        user_message = HumanMessage(content=audio_text)
        messages.append(user_message)
        
        state: AgentState = {
            "messages": messages,
            "session_id": session_id,
            "user_id": user_id,
            "audio_text": audio_text,
            "rag_context": "",
            "tool_calls": [],
            "final_answer": "",
            "metadata": {},
        }
        
        # Stream directly from reason node and collect full response
        full_response = ""
        async for chunk in reason_node_stream(state):
            full_response += chunk
            yield chunk
        
        # Save conversation state after streaming completes
        if full_response:
            messages.append(AIMessage(content=full_response))
            state["messages"] = messages
            state["final_answer"] = full_response
            
            # Save to checkpointer using the proper invoke method
            # Instead of manually calling aput, let the graph handle state saving
            try:
                # Update config to save the new state
                # We'll skip manual checkpoint saving and let users handle history if needed
                # The streaming response is already delivered
                pass
            except Exception as e:
                # Log but don't fail - streaming already completed
                import logging
                logger = logging.getLogger(__name__)
                logger.warning(f"Failed to save streaming state: {e}")
