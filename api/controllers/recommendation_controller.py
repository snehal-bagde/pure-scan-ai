import structlog
from services.decision_engine.engine import DecisionEngine
from api.schemas.response_schemas import RecommendationResponse

logger = structlog.get_logger()


class RecommendationController:
    def __init__(self, decision_engine: DecisionEngine):
        self._engine = decision_engine

    async def get_recommendations(self, category: str, limit: int) -> RecommendationResponse:
        logger.info("get_recommendations", category=category, limit=limit)
        return await self._engine.handle_recommendation_query(
            category=category,
            limit=limit,
        )
