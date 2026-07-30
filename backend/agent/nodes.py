"""
LangGraph node functions for the DevMind agent.
Each node represents a step in the agent's reasoning pipeline.
"""
import os
import re
import logging
from typing import Dict, Any

from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.messages import HumanMessage, AIMessage, SystemMessage

from agent.state import AgentState
from agent.tools import codebase_search, execute_code
from db.chroma import chroma_manager

logger = logging.getLogger("devmind.nodes")

DEFAULT_GEMINI_MODEL = "gemini-flash-lite-latest"
DEFAULT_GEMINI_FALLBACK_MODEL = "gemini-3.1-flash-lite"

SYSTEM_PROMPT = """You are DevMind, an expert AI coding assistant with deep knowledge of the indexed codebase.

You have access to retrieved code chunks from the repository that are relevant to the user's question. Use these chunks to provide accurate, specific answers.

## Guidelines:
1. **Always cite specific file paths and line numbers** when referencing code from the repository.
2. **Match the coding style** of the existing codebase when generating new code.
3. **Be thorough but concise** - explain the "why" not just the "what".
4. **Use markdown formatting** with proper code blocks and syntax highlighting.
5. **When writing new code**, ensure it's consistent with the patterns, naming conventions, and architecture of the existing codebase.
6. If the user asks to run or execute code, include the code in a fenced code block with a `# EXECUTE` comment on the first line.

## Retrieved Code Context:
{context}
"""


async def retrieve_node(state: AgentState) -> Dict[str, Any]:
    """
    Retrieve relevant code chunks from ChromaDB based on the latest user message.
    """
    messages = state["messages"]
    repo_id = state["repo_id"]

    # Get the latest user message
    latest_message = ""
    for msg in reversed(messages):
        if msg.get("role") == "user":
            latest_message = msg.get("content", "")
            break

    if not latest_message:
        return {"retrieved_chunks": []}

    # Query ChromaDB for relevant chunks
    try:
        import asyncio
        loop = asyncio.get_event_loop()
        chunks = await loop.run_in_executor(
            None, chroma_manager.query_collection, repo_id, latest_message, 8
        )
        logger.info(f"Retrieved {len(chunks)} chunks for query: {latest_message[:80]}...")
        return {"retrieved_chunks": chunks}
    except Exception as e:
        logger.error(f"Retrieval failed: {e}")
        return {"retrieved_chunks": []}


async def llm_node(state: AgentState) -> Dict[str, Any]:
    """
    Generate a response using the Gemini LLM with retrieved context.
    Uses async ainvoke() so astream_events() can emit token-level streaming events.
    """
    messages = state["messages"]
    retrieved_chunks = state.get("retrieved_chunks", [])

    # Format context from retrieved chunks
    context_parts = []
    for chunk in retrieved_chunks:
        file_path = chunk.get("file_path", "unknown")
        start_line = chunk.get("start_line", 0)
        end_line = chunk.get("end_line", 0)
        language = chunk.get("language", "")
        content = chunk.get("content", "")

        context_parts.append(
            f"FILE: {file_path} (lines {start_line}-{end_line})\n"
            f"```{language}\n{content}\n```"
        )

    context_text = "\n\n---\n\n".join(context_parts) if context_parts else "No code context retrieved."

    # Build LLM message sequence
    system_prompt = SYSTEM_PROMPT.format(context=context_text)
    llm_messages = [SystemMessage(content=system_prompt)]

    for msg in messages:
        role = msg.get("role", "user")
        content = msg.get("content", "")
        if role == "user":
            llm_messages.append(HumanMessage(content=content))
        elif role == "assistant":
            llm_messages.append(AIMessage(content=content))

    model_name = os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL)
    fallback_model = os.getenv("GEMINI_FALLBACK_MODEL", DEFAULT_GEMINI_FALLBACK_MODEL)

    def _make_llm(name: str) -> ChatGoogleGenerativeAI:
        return ChatGoogleGenerativeAI(
            model=name,
            google_api_key=os.getenv("GEMINI_API_KEY"),
            temperature=0.3,
            streaming=True,
        )

    # Use async invoke so astream_events() emits on_chat_model_stream events
    try:
        response = await _make_llm(model_name).ainvoke(llm_messages)
    except Exception as exc:
        message = str(exc).lower()
        should_fallback = (
            fallback_model
            and fallback_model != model_name
            and ("404" in message or "notfound" in message or "no longer available" in message)
        )
        if not should_fallback:
            raise

        logger.warning(
            "Gemini model %s failed (%s). Falling back to %s.",
            model_name,
            exc,
            fallback_model,
        )
        response = await _make_llm(fallback_model).ainvoke(llm_messages)
    response_text = response.content if hasattr(response, "content") else str(response)

    # Check if the response contains executable code
    should_execute = bool(re.search(r"#\s*EXECUTE", response_text))

    return {
        "messages": [{"role": "assistant", "content": response_text}],
        "should_execute": should_execute,
        "final_response": response_text,
    }


async def execute_node(state: AgentState) -> Dict[str, Any]:
    """
    Execute code from the LLM response in the sandbox.
    Only runs if should_execute is True.
    """
    response = state.get("final_response", "")

    # Extract code blocks marked with # EXECUTE
    code_blocks = re.findall(
        r"```(\w+)?\n(#\s*EXECUTE\n[\s\S]*?)```",
        response,
    )

    if not code_blocks:
        # Try to find any code block with EXECUTE comment
        code_blocks = re.findall(
            r"```(\w+)?\n([\s\S]*?#\s*EXECUTE[\s\S]*?)```",
            response,
        )

    if not code_blocks:
        return {"execution_result": None, "should_execute": False}

    language, code = code_blocks[0]
    language = language or "python"

    # Remove the EXECUTE comment
    code = re.sub(r"#\s*EXECUTE\n?", "", code).strip()

    try:
        import asyncio
        loop = asyncio.get_event_loop()
        result_str = await loop.run_in_executor(
            None, execute_code.invoke, {"code": code, "language": language}
        )
        return {
            "execution_result": {
                "output": result_str,
                "code": code,
                "language": language,
            },
        }
    except Exception as e:
        logger.error(f"Execution node error: {e}")
        return {
            "execution_result": {
                "output": f"Execution failed: {e}",
                "code": code,
                "language": language,
            },
        }


async def respond_node(state: AgentState) -> Dict[str, Any]:
    """
    Format the final response, appending execution results if any.
    """
    response = state.get("final_response", "")
    execution_result = state.get("execution_result")

    if execution_result:
        exec_output = execution_result.get("output", "")
        response += f"\n\n**Execution Result:**\n```\n{exec_output}\n```"

    return {
        "final_response": response,
    }

