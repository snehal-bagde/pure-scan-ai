from services.orchestrator.graph import orchestrator_graph
from services.orchestrator.state import GraphState
from sqlalchemy.ext.asyncio import AsyncSession
import structlog

logger = structlog.get_logger()


async def run_orchestrator(
    query: str,
    category: str,
    session: AsyncSession,
    product_ids: list[str] | None = None,
    ingredient_list: list[str] | None = None,
    limit: int = 5,
) -> GraphState:
    initial_state: GraphState = {
        "query": query,
        "intent": "",
        "category": category,
        "needs_explanation": False,
        "product_ids": product_ids or [],
        "ingredient_list": ingredient_list or [],
        "ratings": {},
        "retrieved_context": "",
        "llm_response": "",
        "error": None,
        "cache_hit": False,
        "metadata": {"session": session, "limit": limit},
    }

    logger.info("orchestrator.start", query=query, category=category)
    result = await orchestrator_graph.ainvoke(initial_state)
    logger.info("orchestrator.end", error=result.get("error"))
    return result
