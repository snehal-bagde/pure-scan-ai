"""Unit tests for cache layer — mocked Redis, no real connection needed."""
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from core.constants import Category, QueryIntent
from services.cache.cache_manager import CacheManager
from services.cache.key_builder import CacheKeyBuilder
from services.cache.query_normalizer import normalize_query
from services.cache.redis_client import RedisClient


# ── Query normalizer tests ─────────────────────────────────────────────────────

class TestQueryNormalizer:
    def test_recommendation_sunscreen(self):
        r = normalize_query("top 5 sunscreen")
        assert r.intent == QueryIntent.RECOMMENDATION
        assert r.category == Category.COSMETIC_LEAVE_ON
        assert r.limit == 5
        assert not r.needs_explanation

    def test_recommendation_top10_default(self):
        r = normalize_query("best sunscreen")
        assert r.intent == QueryIntent.RECOMMENDATION
        assert r.limit == 10  # default

    def test_explanation_intent(self):
        r = normalize_query("why is oxybenzone bad?")
        assert r.intent == QueryIntent.EXPLANATION
        assert r.needs_explanation

    def test_comparison_intent(self):
        r = normalize_query("compare product A vs product B")
        assert r.intent == QueryIntent.COMPARISON
        assert r.needs_explanation

    def test_different_limits_same_cache_key(self):
        """Limit 3 and limit 7 should resolve to the same recommendation cache key."""
        key3 = CacheKeyBuilder.recommendation("cosmetic_leave_on", 3)
        key7 = CacheKeyBuilder.recommendation("cosmetic_leave_on", 7)
        assert key3 == key7

    def test_food_category(self):
        r = normalize_query("top food snack")
        assert r.category == Category.FOOD

    def test_wash_off_category(self):
        r = normalize_query("best face wash for oily skin")
        assert r.category == Category.COSMETIC_WASH_OFF


# ── Cache manager tests ────────────────────────────────────────────────────────

def _make_redis_mock(get_return=None) -> RedisClient:
    """Build a RedisClient with async-mocked methods."""
    mock = MagicMock(spec=RedisClient)
    mock.get = AsyncMock(return_value=get_return)
    mock.set = AsyncMock(return_value=True)
    mock.delete = AsyncMock(return_value=True)
    mock.delete_pattern = AsyncMock(return_value=1)
    return mock


class TestCacheManagerRecommendations:
    async def test_cache_miss_returns_none(self):
        manager = CacheManager(_make_redis_mock(get_return=None))
        result = await manager.get_recommendations("cosmetic_leave_on", 5)
        assert result is None

    async def test_cache_hit_slices_to_limit(self):
        products = [{"id": str(i)} for i in range(10)]
        manager = CacheManager(_make_redis_mock(get_return=products))
        result = await manager.get_recommendations("cosmetic_leave_on", 3)
        assert result is not None
        assert len(result) == 3

    async def test_set_recommendations(self):
        redis_mock = _make_redis_mock()
        manager = CacheManager(redis_mock)
        ok = await manager.set_recommendations("food", [{"id": "1"}])
        assert ok is True
        redis_mock.set.assert_awaited_once()


class TestCacheManagerProductRating:
    async def test_get_miss(self):
        manager = CacheManager(_make_redis_mock(get_return=None))
        assert await manager.get_product_rating("p-1") is None

    async def test_get_hit(self):
        manager = CacheManager(_make_redis_mock(get_return={"score": 7.5}))
        result = await manager.get_product_rating("p-1")
        assert result == {"score": 7.5}


class TestRedisClientFailure:
    async def test_get_returns_none_on_exception(self):
        """Redis failures must never propagate to callers."""
        client = RedisClient()
        client._client = MagicMock()
        client._client.get = AsyncMock(side_effect=ConnectionError("down"))
        result = await client.get("any-key")
        assert result is None

    async def test_set_returns_false_on_exception(self):
        client = RedisClient()
        client._client = MagicMock()
        client._client.setex = AsyncMock(side_effect=ConnectionError("down"))
        result = await client.set("any-key", {"data": 1}, 60)
        assert result is False

    async def test_ping_returns_false_on_exception(self):
        client = RedisClient()
        client._client = MagicMock()
        client._client.ping = AsyncMock(side_effect=ConnectionError("down"))
        result = await client.ping()
        assert result is False
