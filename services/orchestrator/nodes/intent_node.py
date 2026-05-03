import structlog
from services.orchestrator.state import GraphState
from core.constants import QueryIntent

logger = structlog.get_logger()

EXPLANATION_KEYWORDS = {"why", "explain", "how", "what", "reason", "cause", "effect", "compare"}


def intent_node(state: GraphState) -> GraphState:
    logger.info("intent_node.enter", query=state["query"])

    query_lower = state["query"].lower()
    needs_explanation = any(kw in query_lower for kw in EXPLANATION_KEYWORDS)

    # Determine intent from query structure
    if "recommend" in query_lower or "best" in query_lower or "top" in query_lower:
        intent = QueryIntent.RECOMMENDATION.value
    elif "compare" in query_lower or "vs" in query_lower:
        intent = QueryIntent.COMPARISON.value
        needs_explanation = True
    elif needs_explanation:
        intent = QueryIntent.EXPLANATION.value
    else:
        intent = QueryIntent.ANALYSIS.value

    logger.info("intent_node.exit", intent=intent, needs_explanation=needs_explanation)
    return {**state, "intent": intent, "needs_explanation": needs_explanation}
