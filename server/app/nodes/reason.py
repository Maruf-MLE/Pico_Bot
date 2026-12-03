"""
Reason node — invokes the Gemini LLM with the current conversation history,
RAG context, and bound tools.  Handles both direct answers and tool calls.
"""

from __future__ import annotations

import ast
import logging
from typing import Any, AsyncGenerator

from langchain_core.messages import AIMessage

from app.agent.state import AgentState
from app.agent.llm import get_llm
from app.agent.tools import bind_tools
from app.agent.prompts import build_prompt

logger = logging.getLogger(__name__)


def _extract_text(content: Any) -> str:
    """Extract clean string text from AIMessage.content."""
    if isinstance(content, str):
        if content.startswith("[{") and content.endswith("}]"):
            try:
                parsed = ast.literal_eval(content)
                if isinstance(parsed, list):
                    return _extract_text(parsed)
            except Exception:
                pass
        return content

    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                if "text" in item and isinstance(item["text"], str):
                    parts.append(item["text"])
        return "".join(parts).strip()

    return str(content)


async def reason_node(state: AgentState) -> dict:
    """
    LangGraph node: LLM reasoning.

    Constructs the prompt (system + RAG context + history), calls Gemini,
    and returns either a final answer or tool call requests.
    """
    llm = get_llm()
    llm_with_tools = bind_tools(llm)
    prompt = build_prompt()

    # Build the runnable chain: prompt | llm_with_tools
    chain = prompt | llm_with_tools

    # Format RAG context into the system template variable
    rag_context = state.get("rag_context", "")

    response: AIMessage = await chain.ainvoke(
        {
            "rag_context": rag_context,
            "messages": state["messages"],
        }
    )

    logger.debug(
        "reason_node: tool_calls=%d, content_len=%d",
        len(response.tool_calls) if response.tool_calls else 0,
        len(str(response.content)),
    )

    updates: dict = {"messages": [response]}

    # If the model returned a direct text answer (no tool calls), capture it
    if not response.tool_calls:
        clean_text = _extract_text(response.content)
        updates["final_answer"] = clean_text
        logger.info("reason_node: final answer produced (%d chars)", len(clean_text))

    return updates


async def reason_node_stream(state: AgentState) -> AsyncGenerator[str, None]:
    """
    Streaming version of reason_node for real-time token generation.
    
    Yields LLM response chunks as they are generated without artificial delays.
    """
    llm = get_llm()
    # Don't bind tools for streaming - tools break streaming
    prompt = build_prompt()
    
    chain = prompt | llm
    rag_context = state.get("rag_context", "")
    
    session_id = state.get("session_id", "unknown")
    logger.info(f"[Session {session_id}] Starting LLM streaming...")
    logger.debug(f"[Session {session_id}] RAG context length: {len(rag_context)}, Messages count: {len(state.get('messages', []))}")
    
    # Stream the response
    try:
        chunk_count = 0
        total_chars = 0
        empty_chunk_count = 0
        
        async for chunk in chain.astream(
            {
                "rag_context": rag_context,
                "messages": state["messages"],
            }
        ):
            if hasattr(chunk, "content") and chunk.content:
                chunk_count += 1
                content = str(chunk.content)
                content_len = len(content)
                total_chars += content_len
                
                # Detailed logging for debugging
                logger.info(f"[Session {session_id}] Chunk #{chunk_count}: length={content_len}, total_chars={total_chars}")
                logger.debug(f"[Session {session_id}] Chunk content: [{content[:200]}{'...' if len(content) > 200 else ''}]")
                
                # Yield chunk directly without splitting to avoid artificial delays
                yield content
            else:
                empty_chunk_count += 1
                logger.debug(f"[Session {session_id}] Empty chunk received (count: {empty_chunk_count})")
        
        logger.info(f"[Session {session_id}] ✅ LLM streaming complete - Chunks: {chunk_count}, Empty: {empty_chunk_count}, Total chars: {total_chars}")
    except Exception as e:
        logger.error(f"[Session {session_id}] ❌ LLM streaming error: {e}", exc_info=True)
        raise
