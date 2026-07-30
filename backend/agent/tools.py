"""
Tool definitions for the DevMind LangGraph agent.
"""
import logging
from typing import Optional

from langchain_core.tools import tool

from db.chroma import chroma_manager

logger = logging.getLogger("devmind.tools")


@tool
def codebase_search(query: str, repo_id: str, n_results: int = 8) -> str:
    """
    Search the indexed codebase for relevant code chunks.

    Use this tool to find functions, classes, patterns, and code that matches
    the user's question. Returns formatted code snippets with file paths
    and line numbers.

    Args:
        query: Natural language search query describing what code to find
        repo_id: ID of the indexed repository to search
        n_results: Number of results to return (default: 8)
    """
    try:
        results = chroma_manager.query_collection(repo_id, query, n_results)
    except Exception as e:
        logger.error(f"Codebase search failed: {e}")
        return f"Error searching codebase: {e}"

    if not results:
        return "No relevant code chunks found for this query."

    formatted_parts = []
    for chunk in results:
        file_path = chunk.get("file_path", "unknown")
        start_line = chunk.get("start_line", 0)
        end_line = chunk.get("end_line", 0)
        language = chunk.get("language", "")
        name = chunk.get("name", "")
        chunk_type = chunk.get("chunk_type", "")
        content = chunk.get("content", "")
        similarity = chunk.get("similarity", 0)

        header = f"FILE: {file_path} (lines {start_line}-{end_line})"
        if name and name != file_path:
            header += f" | {chunk_type}: {name}"
        header += f" [similarity: {similarity:.2f}]"

        formatted_parts.append(
            f"{header}\n```{language}\n{content}\n```"
        )

    return "\n\n---\n\n".join(formatted_parts)


@tool
def execute_code(code: str, language: str = "python") -> str:
    """
    Execute code in a sandboxed environment.

    Use this tool when the user asks you to run or test code.
    Supports python, javascript, and bash.

    Args:
        code: The code to execute
        language: Programming language (python, javascript, bash)
    """
    try:
        from sandbox.executor import execute_code as run_sandbox
        result = run_sandbox(code, language)

        output_parts = []
        if result["stdout"]:
            output_parts.append(f"STDOUT:\n{result['stdout']}")
        if result["stderr"]:
            output_parts.append(f"STDERR:\n{result['stderr']}")
        output_parts.append(f"Exit code: {result['exit_code']}")
        output_parts.append(f"Execution time: {result['execution_time_ms']}ms")

        return "\n".join(output_parts)

    except Exception as e:
        logger.error(f"Code execution failed: {e}")
        return f"Execution error: {e}"
