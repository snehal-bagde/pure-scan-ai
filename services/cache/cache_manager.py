"""High-level cache operations. Delegates to RedisClient; never raises."""
from typing import Any, List, Optional

import structlog

from services.cache.key_builder import CacheKeyBuilder
from services.cache.redis_client import RedisClient
from services.cache.ttls import TTL

logger = structlog.get_logger()


class CacheManager:
    def __init__(self, redis: RedisClient) -> None:
        self._redis = redis

    # ── Recommendations ──────────────────────────────────────────────────────

    async def get_recommendations(self, category: str, limit: int) -> Optional[List[Any]]:
        key = CacheKeyBuilder.recommendation(category)
        data = await self._redis.get(key)
        if data is None:
            return None
        logger.info("cache.hit", key=key)
        return data[:limit]

    async def set_recommendations(self, category: str, products: List[Any]) -> bool:
        key = CacheKeyBuilder.recommendation(category)
        return await self._redis.set(key, products, TTL.RECOMMENDATION)

    # ── Product ratings ───────────────────────────────────────────────────────

    async def get_product_rating(self, product_id: str) -> Optional[Any]:
        key = CacheKeyBuilder.product_rating(product_id)
        data = await self._redis.get(key)
        if data is not None:
            logger.info("cache.hit", key=key)
        return data

    async def set_product_rating(self, product_id: str, rating: Any) -> bool:
        key = CacheKeyBuilder.product_rating(product_id)
        return await self._redis.set(key, rating, TTL.PRODUCT_RATING)

    # ── Ingredient safety ─────────────────────────────────────────────────────

    async def get_ingredient_safety(self, ingredient_id: str, category: str) -> Optional[Any]:
        key = CacheKeyBuilder.ingredient_safety(ingredient_id, category)
        return await self._redis.get(key)

    async def set_ingredient_safety(
        self, ingredient_id: str, category: str, data: Any
    ) -> bool:
        key = CacheKeyBuilder.ingredient_safety(ingredient_id, category)
        return await self._redis.set(key, data, TTL.INGREDIENT_SAFETY)

    # ── LLM explanations ──────────────────────────────────────────────────────

    async def get_llm_explanation(self, product_id: str, category: str) -> Optional[str]:
        key = CacheKeyBuilder.llm_explanation(product_id, category)
        return await self._redis.get(key)

    async def set_llm_explanation(self, product_id: str, category: str, text: str) -> bool:
        key = CacheKeyBuilder.llm_explanation(product_id, category)
        return await self._redis.set(key, text, TTL.LLM_EXPLANATION)

    # ── Job status ────────────────────────────────────────────────────────────

    async def get_job_status(self, job_id: str) -> Optional[Any]:
        key = CacheKeyBuilder.job_status(job_id)
        return await self._redis.get(key)

    async def set_job_status(self, job_id: str, status: Any) -> bool:
        key = CacheKeyBuilder.job_status(job_id)
        return await self._redis.set(key, status, TTL.JOB_STATUS)

    # ── Invalidation ─────────────────────────────────────────────────────────

    async def invalidate_pattern(self, pattern: str) -> int:
        return await self._redis.delete_pattern(pattern)

    async def invalidate_recommendations(self, category: str) -> int:
        return await self._redis.delete_pattern(f"recommendation:{category}:*")
