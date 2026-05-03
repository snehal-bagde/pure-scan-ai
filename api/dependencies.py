from functools import lru_cache
from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from data.models.base import async_session_factory
from services.decision_engine.engine import DecisionEngine
from services.cache.redis_client import RedisClient
from api.controllers.recommendation_controller import RecommendationController
from api.controllers.analysis_controller import AnalysisController
from core.config import settings


async def get_db_session() -> AsyncSession:
    async with async_session_factory() as session:
        yield session


async def get_redis() -> RedisClient:
    # Assuming redis connection will be managed cleanly
    return RedisClient()


async def get_decision_engine(
    session: AsyncSession = Depends(get_db_session),
    redis: RedisClient = Depends(get_redis),
) -> DecisionEngine:
    return DecisionEngine(session=session, redis=redis)


async def get_recommendation_controller(
    engine: DecisionEngine = Depends(get_decision_engine),
) -> RecommendationController:
    return RecommendationController(decision_engine=engine)


async def get_analysis_controller(
    engine: DecisionEngine = Depends(get_decision_engine),
    redis: RedisClient = Depends(get_redis),
) -> AnalysisController:
    return AnalysisController(decision_engine=engine, redis=redis)
