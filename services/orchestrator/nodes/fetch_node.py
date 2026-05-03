import structlog
from services.orchestrator.state import GraphState

logger = structlog.get_logger()


async def fetch_node(state: GraphState) -> GraphState:
    logger.info("fetch_node.enter", intent=state["intent"])

    if state.get("error"):
        return state

    try:
        from data.repositories.product_repo import ProductRepository

        session = state["metadata"].get("session")
        product_repo = ProductRepository(session)

        if state["intent"] == "recommendation":
            products = await product_repo.get_top_by_category(
                category=state["category"],
                limit=state["metadata"].get("limit", 10),
            )
            product_ids = [str(p.id) for p in products]
        else:
            product_ids = state.get("product_ids", [])

        logger.info("fetch_node.exit", product_count=len(product_ids))
        return {**state, "product_ids": product_ids}

    except Exception as e:
        logger.error("fetch_node.error", error=str(e))
        return {**state, "error": f"fetch_failed: {e}"}
