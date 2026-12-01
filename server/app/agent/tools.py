"""
Agent tools — registered LangChain tools available to the Gemini agent.
Add new tools here and they will automatically be bound to the LLM.
"""

from __future__ import annotations

from langchain_core.tools import tool
from langchain_google_genai import ChatGoogleGenerativeAI


@tool
def get_current_time() -> str:
    """Returns the current UTC date and time."""
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc)
    return now.strftime("%Y-%m-%d %H:%M:%S UTC")


@tool
def calculator(expression: str) -> str:
    """
    Evaluates a simple arithmetic expression and returns the result.
    Only supports +, -, *, /, **, and parentheses.
    Example: '(3 + 5) * 2'
    """
    import ast
    import operator as op

    allowed_ops = {
        ast.Add: op.add,
        ast.Sub: op.sub,
        ast.Mult: op.mul,
        ast.Div: op.truediv,
        ast.Pow: op.pow,
        ast.USub: op.neg,
    }

    def _eval(node: ast.AST):
        if isinstance(node, ast.Constant):
            return node.value
        elif isinstance(node, ast.BinOp):
            return allowed_ops[type(node.op)](_eval(node.left), _eval(node.right))
        elif isinstance(node, ast.UnaryOp):
            return allowed_ops[type(node.op)](_eval(node.operand))
        else:
            raise ValueError(f"Unsupported expression: {expression!r}")

    try:
        tree = ast.parse(expression, mode="eval")
        result = _eval(tree.body)
        return str(result)
    except Exception as exc:
        return f"Error evaluating expression: {exc}"


# ── Tool registry ─────────────────────────────────────────────────────────────
AGENT_TOOLS = [get_current_time, calculator]


def bind_tools(llm: ChatGoogleGenerativeAI) -> ChatGoogleGenerativeAI:
    """Binds all registered agent tools to the LLM."""
    return llm.bind_tools(AGENT_TOOLS)
