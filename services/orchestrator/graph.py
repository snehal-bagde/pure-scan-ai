from langgraph.graph import StateGraph, END
from services.orchestrator.state import GraphState
from services.orchestrator.nodes.intent_node import intent_node
from services.orchestrator.nodes.fetch_node import fetch_node
from services.orchestrator.nodes.rating_node import rating_node
from services.orchestrator.nodes.retrieval_node import retrieval_node
from services.orchestrator.nodes.llm_node import llm_node


def needs_explanation(state: GraphState) -> str:
    if state.get("error"):
        return "end"
    return "retrieval" if state.get("needs_explanation") else "end"


def build_graph() -> StateGraph:
    graph = StateGraph(GraphState)

    graph.add_node("intent", intent_node)
    graph.add_node("fetch", fetch_node)
    graph.add_node("rating", rating_node)
    graph.add_node("retrieval", retrieval_node)
    graph.add_node("llm", llm_node)

    graph.set_entry_point("intent")
    graph.add_edge("intent", "fetch")
    graph.add_edge("fetch", "rating")
    graph.add_conditional_edges(
        "rating",
        needs_explanation,
        {
            "retrieval": "retrieval",
            "end": END,
        },
    )
    graph.add_edge("retrieval", "llm")
    graph.add_edge("llm", END)

    return graph.compile()


orchestrator_graph = build_graph()
