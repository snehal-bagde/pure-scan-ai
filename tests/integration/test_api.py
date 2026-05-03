import pytest
from httpx import AsyncClient, ASGITransport
from api.main import app
from core.constants import Category


@pytest.mark.asyncio
async def test_health_check():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as client:
        response = await client.get("/health")
        assert response.status_code == 200
        assert response.json()["status"] == "ok"


from unittest.mock import patch

@pytest.mark.asyncio
@patch("services.decision_engine.engine.DecisionEngine.handle_recommendation_query")
async def test_get_recommendations_integration(mock_engine):
    from api.schemas.response_schemas import RecommendationResponse
    mock_engine.return_value = RecommendationResponse(
        category=Category.COSMETIC_LEAVE_ON.value,
        products=[],
        total=0,
        cached=False
    )
    
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as client:
        response = await client.get("/api/v1/recommendations", params={"category": Category.COSMETIC_LEAVE_ON.value, "limit": 5})
        
        assert response.status_code == 200
        data = response.json()
        assert data["category"] == Category.COSMETIC_LEAVE_ON.value
        assert data["products"] == []
        assert data["total"] == 0
