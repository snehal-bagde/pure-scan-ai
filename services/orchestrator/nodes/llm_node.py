import structlog
from services.orchestrator.state import GraphState
from services.llm.model_router import ModelRouter
from services.llm.prompt_templates import build_explanation_prompt

logger = structlog.get_logger()

_router = ModelRouter()


async def llm_node(state: GraphState) -> GraphState:
    logger.info("llm_node.enter")

    if state.get("error"):
        return {**state, "llm_response": ""}

    prompt = build_explanation_prompt(
        query=state["query"],
        context=state.get("retrieved_context", ""),
        ratings=state.get("ratings", {}),
        category=state["category"],
    )

    try:
        response = await _router.generate(
            prompt=prompt,
            complexity=state["metadata"].get("complexity", "medium"),
        )
        logger.info("llm_node.exit", response_len=len(response))
        return {**state, "llm_response": response}

    except Exception as e:
        logger.error("llm_node.error", error=str(e))
        return {**state, "llm_response": "Analysis unavailable — please try again.", "error": None}
