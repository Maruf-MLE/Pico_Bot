"""
LangGraph Nodes Package for Pico Bot.

Each module exposes a single async node function:
    transcribe_node  — normalises the incoming audio transcript
    retrieve_node    — RAG context retrieval
    reason_node      — Gemini LLM reasoning (with tool-call support)
    execute_tools_node — executes tool calls issued by reason_node
    router           — conditional edge function (should_continue)
"""
