import structlog
from services.orchestrator.state import GraphState

logger = structlog.get_logger()


async def retrieval_node(state: GraphState) -> GraphState:
    logger.info("retrieval_node.enter")

    if state.get("error"):
        return state

    try:
        from services.search.hybrid_rag import HybridRAG
        rag = HybridRAG()
        context_chunks = await rag.retrieve(
            query=state["query"],
            category=state["category"],
            top_k=5,
        )
        retrieved_context = "\n\n".join(context_chunks)
        logger.info("retrieval_node.exit", chunks=len(context_chunks))
        return {**state, "retrieved_context": retrieved_context}

    except Exception as e:
        logger.error("retrieval_node.error", error=str(e))
        return {**state, "error": f"retrieval_failed: {e}", "retrieved_context": ""}
