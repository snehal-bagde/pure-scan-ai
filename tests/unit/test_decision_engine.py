import pytest
from unittest.mock import AsyncMock, patch

from services.decision_engine.engine import DecisionEngine
from core.constants import Category


@pytest.fixture
def decision_engine():
    session = AsyncMock()
    redis = AsyncMock()
    return DecisionEngine(session=session, redis=redis)


def test_requires_orchestrator(decision_engine):
    # Explanation query
    assert decision_engine.requires_orchestrator("why is oxybenzone bad?") == True
    
    # Recommendation query
    assert decision_engine.requires_orchestrator("best sunscreen") == False
    
    # Analysis query
    assert decision_engine.requires_orchestrator("analyze: water, sls, fragrance") == False


@pytest.mark.asyncio
@patch("services.decision_engine.engine.CacheManager")
async def test_handle_recommendation_query_cache_hit(mock_cache_manager_cls, decision_engine):
    # Setup mock
    mock_cache = AsyncMock()
    mock_cache.get_recommendations.return_value = [{"product_id": "1", "product_name": "Test", "category": "cosmetic_leave_on", "rating_score": 10.0}]
    decision_engine._cache = mock_cache
    
    result = await decision_engine.handle_recommendation_query(category=Category.COSMETIC_LEAVE_ON.value, limit=5)
    
    assert result.cached is True
    assert len(result.products) == 1
    mock_cache.get_recommendations.assert_called_once_with(Category.COSMETIC_LEAVE_ON.value, 5)


@pytest.mark.asyncio
@patch("services.decision_engine.engine.normalize_query")
async def test_route_to_recommendation(mock_normalize, decision_engine):
    mock_normalize.return_value.intent = "recommendation"
    mock_normalize.return_value.category = Category.COSMETIC_LEAVE_ON.value
    mock_normalize.return_value.limit = 5
    
    decision_engine.handle_recommendation_query = AsyncMock(return_value="mock_recommendation")
    
    result = await decision_engine.route("best sunscreen", category=Category.COSMETIC_LEAVE_ON.value)
    
    assert result == "mock_recommendation"
    decision_engine.handle_recommendation_query.assert_called_once_with(
        category=Category.COSMETIC_LEAVE_ON.value,
        limit=5
    )


@pytest.mark.asyncio
@patch("services.decision_engine.engine.normalize_query")
async def test_route_to_analysis(mock_normalize, decision_engine):
    mock_normalize.return_value.intent = "analysis"
    mock_normalize.return_value.category = Category.COSMETIC_WASH_OFF.value
    
    decision_engine.handle_analysis_query = AsyncMock(return_value="mock_analysis")
    
    result = await decision_engine.route("analyze these ingredients", category=Category.COSMETIC_WASH_OFF.value)
    
    assert result == "mock_analysis"
    decision_engine.handle_analysis_query.assert_called_once_with(
        ingredient_text="analyze these ingredients",
        category=Category.COSMETIC_WASH_OFF.value
    )


@pytest.mark.asyncio
@patch("services.orchestrator.run_orchestrator")
@patch("services.decision_engine.engine.normalize_query")
async def test_route_to_orchestrator(mock_normalize, mock_run_orchestrator, decision_engine):
    mock_normalize.return_value.intent = "explanation"
    mock_normalize.return_value.category = Category.FOOD.value
    
    mock_run_orchestrator.return_value = "mock_state"
    
    result = await decision_engine.route("why is sugar bad?", category=Category.FOOD.value)
    
    assert result == "mock_state"
    mock_run_orchestrator.assert_called_once_with(
        query="why is sugar bad?",
        category=Category.FOOD.value,
        session=decision_engine._session,
        limit=5
    )
