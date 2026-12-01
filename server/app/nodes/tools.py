"""
Execute tools node — runs tool calls requested by the reason node and
appends ToolMessages back into the conversation history.
"""

from __future__ import annotations

import logging
from typing import Any

from langchain_core.messages import AIMessage, ToolMessage

from app.agent.state import AgentState
from app.agent.tools import AGENT_TOOLS

logger = logging.getLogger(__name__)

# Build a name → callable map for fast dispatch
_TOOL_MAP: dict[str, Any] = {t.name: t for t in AGENT_TOOLS}


async def execute_tools_node(state: AgentState) -> dict:
    """
    LangGraph node: tool execution.

    Reads the last AIMessage's tool_calls, invokes each tool,
    and returns ToolMessages to be appended to the conversation history.
    """
    last_message: AIMessage = state["messages"][-1]
    tool_calls = getattr(last_message, "tool_calls", []) or []

    tool_messages: list[ToolMessage] = []
    executed_calls: list[dict] = []

    for call in tool_calls:
        tool_name: str = call["name"]
        tool_args: dict = call.get("args", {})
        call_id: str = call["id"]

        tool_fn = _TOOL_MAP.get(tool_name)
        if tool_fn is None:
            result = f"Error: unknown tool '{tool_name}'"
            logger.warning("execute_tools_node: unknown tool '%s'", tool_name)
        else:
            try:
                # LangChain tools may be sync or async
                if hasattr(tool_fn, "ainvoke"):
                    result = await tool_fn.ainvoke(tool_args)
                else:
                    result = tool_fn.invoke(tool_args)
                logger.info("execute_tools_node: %s(%s) → %r", tool_name, tool_args, str(result)[:80])
            except Exception as exc:
                result = f"Tool error: {exc}"
                logger.error("execute_tools_node: %s failed — %s", tool_name, exc, exc_info=True)

        tool_messages.append(
            ToolMessage(
                content=str(result),
                tool_call_id=call_id,
            )
        )
        executed_calls.append({"name": tool_name, "args": tool_args, "result": str(result)})

    return {
        "messages": tool_messages,
        "tool_calls": executed_calls,
    }
