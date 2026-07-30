"""
LangGraph state machine definition for the DevMind agent.
Defines the graph structure: retrieve  llm  conditional  execute/respond.
"""
import logging
from langgraph.graph import StateGraph, END

from agent.state import AgentState
from agent.nodes import retrieve_node, llm_node, execute_node, respond_node

logger = logging.getLogger("devmind.graph")


def should_execute(state: AgentState) -> str:
    """Conditional edge: route to 'execute' if code execution is needed."""
    if state.get("should_execute", False):
        return "execute"
    return "respond"


def build_graph() -> StateGraph:
    """
    Build and compile the LangGraph agent graph.

    Graph structure:
        START  retrieve  llm  conditional_edge
        conditional_edge:
            if should_execute  execute  respond  END
            else  respond  END
    """
    graph = StateGraph(AgentState)

    # Add nodes
    graph.add_node("retrieve", retrieve_node)
    graph.add_node("llm", llm_node)
    graph.add_node("execute", execute_node)
    graph.add_node("respond", respond_node)

    # Define edges
    graph.set_entry_point("retrieve")
    graph.add_edge("retrieve", "llm")
    graph.add_conditional_edges("llm", should_execute, {
        "execute": "execute",
        "respond": "respond",
    })
    graph.add_edge("execute", "respond")
    graph.add_edge("respond", END)

    # Compile and return
    compiled = graph.compile()
    logger.info("Agent graph compiled successfully")
    return compiled

