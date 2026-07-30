"""
Agent state definition for the DevMind LangGraph agent.
"""
from typing import TypedDict, List, Annotated
import operator


class AgentState(TypedDict):
    """State that flows through the LangGraph agent nodes."""

    # Conversation messages (accumulated via operator.add)
    messages: Annotated[List[dict], operator.add]

    # Repository being queried
    repo_id: str

    # Retrieved code chunks from ChromaDB
    retrieved_chunks: List[dict]

    # Whether to execute code in sandbox
    should_execute: bool

    # Result of code execution (if any)
    execution_result: dict | None

    # Final formatted response
    final_response: str
