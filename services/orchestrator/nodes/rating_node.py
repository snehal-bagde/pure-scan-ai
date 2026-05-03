import structlog
from services.orchestrator.state import GraphState
from services.rating_engine.engine import RatingEngine
from services.rating_engine.rules import RulesLoader
from core.constants import Category

logger = structlog.get_logger()

_engine = RatingEngine()  # stateless singleton


async def rating_node(state: GraphState) -> GraphState:
    logger.info("rating_node.enter", product_count=len(state.get("product_ids", [])))

    if state.get("error") or not state.get("product_ids"):
        return state

    session = state["metadata"].get("session")
    loader = RulesLoader(session)
    category = Category(state["category"])

    ratings = {}
    for pid in state["product_ids"]:
        rules, concentrations = await loader.load_rules_for_product(pid, category)
        result = _engine.calculate(
            product_id=pid,
            category=category,
            ingredient_rules=rules,
            ingredient_concentrations=concentrations,
        )
        ratings[pid] = result

    logger.info("rating_node.exit", rated=len(ratings))
    return {**state, "ratings": ratings}
