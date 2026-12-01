"""
System prompt template for the Pico Bot agent.
Supports dynamic injection of RAG context.
"""

from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder

SYSTEM_TEMPLATE = """You are Pico Bot — a helpful, friendly, and concise AI assistant \
embedded in a physical Pico device. Your responses will be converted to audio and \
played back to the user, so keep answers clear, natural, and appropriately brief.

Guidelines:
- Respond in the same language the user used.
- Be concise but complete — one to three sentences when possible.
- Never use markdown formatting (no bullet points, no headers) since the output is spoken.
- If the user asks something outside your knowledge, say so honestly.

{rag_context}
"""

RAG_CONTEXT_BLOCK = """
--- Relevant Knowledge ---
{context}
--- End of Knowledge ---

Use the above knowledge to answer accurately. If the knowledge is not relevant, rely on \
your general expertise.
"""


def build_prompt() -> ChatPromptTemplate:
    """Returns the main chat prompt template."""
    return ChatPromptTemplate.from_messages(
        [
            ("system", SYSTEM_TEMPLATE),
            MessagesPlaceholder(variable_name="messages"),
        ]
    )


def format_rag_context(chunks: list[str]) -> str:
    """Formats retrieved RAG chunks into the context block."""
    if not chunks:
        return ""
    combined = "\n\n".join(chunks)
    return RAG_CONTEXT_BLOCK.format(context=combined)
