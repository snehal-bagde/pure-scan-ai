from fastapi import APIRouter, Depends
from api.schemas.request_schemas import RecommendationRequest
from api.schemas.response_schemas import RecommendationResponse
from api.controllers.recommendation_controller import RecommendationController
from api.dependencies import get_recommendation_controller
from core.constants import Category

router = APIRouter(tags=["recommendations"])


@router.get("/recommendations", response_model=RecommendationResponse)
async def get_recommendations(
    category: Category,
    limit: int = 5,
    controller: RecommendationController = Depends(get_recommendation_controller),
) -> RecommendationResponse:
    return await controller.get_recommendations(category=category, limit=limit)
