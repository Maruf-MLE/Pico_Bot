"""
Router / conditional edge for the LangGraph agent loop.
Decides whether to continue (run tools) or end (return final answer).
"""

from __future__ import annotations

from langchain_core.messages import AIMessage

from app.agent.state import AgentState


def should_continue(state: AgentState) -> str:
    """
    Conditional edge function for the reason → (execute_tools | END) branch.

    Returns:
        "continue" if the last AIMessage contains tool calls.
        "end"      if the model produced a direct answer.
    """
    last_message = state["messages"][-1]

    if isinstance(last_message, AIMessage) and last_message.tool_calls:
        return "continue"

    return "end"
