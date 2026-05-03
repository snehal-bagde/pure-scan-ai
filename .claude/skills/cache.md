# Skill: Cache System

## Role
You are implementing the **Redis-based intent-aware caching layer** for PureScan AI. The cache must be based on query intent/meaning, not raw text. This is the single biggest performance lever in the system.

---

## Core Principle

Raw text → normalized intent → deterministic cache key

```
"best sunscreen for oily skin"
"top 5 sunscreen products"
"good sunscreen recommendations"
        │
        ▼  normalize_query()
   {intent: "recommendation", category: "sunscreen", limit: 5}
        │
        ▼  build_cache_key()
   "recommendation:sunscreen:top5"
```

All three queries map to the same cache entry. One Redis lookup serves all variants.

---

## Redis Client (services/cache/redis_client.py)

```python
import json
from typing import Any, Optional
import redis.asyncio as aioredis
import structlog
from core.config import settings

logger = structlog.get_logger()


class RedisClient:
    def __init__(self, url: str | None = None):
        self._redis = aioredis.from_url(
            url or settings.redis_url,
            encoding="utf-8",
            decode_responses=True,
            socket_connect_timeout=2,
            socket_timeout=2,
        )

    async def get(self, key: str) -> Optional[str]:
        try:
            value = await self._redis.get(key)
            if value:
                logger.debug("cache.hit", key=key)
            return value
        except Exception as e:
            logger.warning("cache.get_error", key=key, error=str(e))
            return None

    async def set(self, key: str, value: str, ttl: int) -> bool:
        try:
            await self._redis.set(key, value, ex=ttl)
            logger.debug("cache.set", key=key, ttl=ttl)
            return True
        except Exception as e:
            logger.warning("cache.set_error", key=key, error=str(e))
            return False

    async def get_json(self, key: str) -> Optional[Any]:
        raw = await self.get(key)
        if raw is None:
            return None
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return None

    async def set_json(self, key: str, value: Any, ttl: int) -> bool:
        return await self.set(key, json.dumps(value, default=str), ttl)

    async def delete(self, key: str) -> bool:
        try:
            await self._redis.delete(key)
            return True
        except Exception:
            return False

    async def exists(self, key: str) -> bool:
        try:
            return bool(await self._redis.exists(key))
        except Exception:
            return False

    async def ping(self) -> bool:
        try:
            return await self._redis.ping()
        except Exception:
            return False
```

---

## Query Normalizer (services/cache/query_normalizer.py)

```python
import re
from typing import Optional
from dataclasses import dataclass
from core.constants import QueryIntent, Category

CATEGORY_KEYWORDS: dict[str, str] = {
    "sunscreen": "sunscreen", "spf": "sunscreen", "sun protection": "sunscreen",
    "moisturizer": "moisturizer", "lotion": "moisturizer",
    "serum": "serum", "vitamin c": "serum",
    "shampoo": "shampoo", "conditioner": "conditioner",
    "face wash": "face_wash", "cleanser": "face_wash",
    "food": "food", "snack": "food", "chips": "food",
    "supplement": "supplement",
}

LIMIT_PATTERNS = [
    (r"top\s*(\d+)", lambda m: int(m.group(1))),
    (r"best\s*(\d+)", lambda m: int(m.group(1))),
    (r"(\d+)\s*(?:product|item)", lambda m: int(m.group(1))),
]


@dataclass
class NormalizedQuery:
    intent: str
    category: Optional[str]
    limit: int
    raw_query: str


def normalize_query(query: str, category: Optional[str] = None) -> NormalizedQuery:
    q = query.lower().strip()

    # Determine category
    detected_category = category
    if not detected_category:
        for keyword, cat in CATEGORY_KEYWORDS.items():
            if keyword in q:
                detected_category = cat
                break

    # Determine limit
    limit = 5  # default
    for pattern, extractor in LIMIT_PATTERNS:
        m = re.search(pattern, q)
        if m:
            limit = min(extractor(m), 20)  # cap at 20
            break

    # Determine intent
    if any(kw in q for kw in ["recommend", "best", "top", "suggest", "good"]):
        intent = QueryIntent.RECOMMENDATION.value
    elif any(kw in q for kw in ["why", "explain", "how", "what", "reason"]):
        intent = QueryIntent.EXPLANATION.value
    elif any(kw in q for kw in ["compare", "vs", "versus", "difference"]):
        intent = QueryIntent.COMPARISON.value
    else:
        intent = QueryIntent.ANALYSIS.value

    return NormalizedQuery(
        intent=intent,
        category=detected_category,
        limit=limit,
        raw_query=query,
    )
```

---

## Cache Key Builder (services/cache/key_builder.py)

```python
from typing import Optional
from services.cache.query_normalizer import NormalizedQuery


class CacheKeyBuilder:
    """
    All keys follow: {namespace}:{category}:{parameter}

    Examples:
      recommendation:sunscreen:top5
      recommendation:sunscreen:top10
      ingredient:safety:uuid-1234
      product:rating:uuid-5678:food
      llm:explanation:sha256-of-prompt
    """

    @staticmethod
    def recommendation(category: str, limit: int) -> str:
        # Always cache top10, serve slices from it
        n = 10 if limit <= 10 else limit
        return f"recommendation:{category}:top{n}"

    @staticmethod
    def ingredient_safety(ingredient_id: str) -> str:
        return f"ingredient:safety:{ingredient_id}"

    @staticmethod
    def product_rating(product_id: str, category: str) -> str:
        return f"product:rating:{product_id}:{category}"

    @staticmethod
    def llm_explanation(query_hash: str) -> str:
        return f"llm:explanation:{query_hash}"

    @staticmethod
    def from_normalized(nq: NormalizedQuery) -> Optional[str]:
        if nq.intent == "recommendation" and nq.category:
            return CacheKeyBuilder.recommendation(nq.category, nq.limit)
        return None

    @staticmethod
    def query_hash(query: str, category: str) -> str:
        import hashlib
        text = f"{query}:{category}".lower().strip()
        return hashlib.sha256(text.encode()).hexdigest()[:16]
```

---

## TTL Constants

```python
# services/cache/ttls.py

class TTL:
    RECOMMENDATION = 3600         # 1 hour — product lists change occasionally
    PRODUCT_RATING = 86400        # 24 hours — ratings change only on data update
    INGREDIENT_SAFETY = 604800    # 7 days — ingredient rules rarely change
    LLM_EXPLANATION = 3600        # 1 hour — explanations can be reused
    JOB_STATUS = 3600             # 1 hour — image analysis jobs
    INGREDIENT_DETAIL = 86400     # 24 hours
```

---

## Cache-Through Pattern (Cache Manager)

```python
# services/cache/cache_manager.py

import json
from typing import Any, Callable, Optional
from services.cache.redis_client import RedisClient
from services.cache.key_builder import CacheKeyBuilder
from services.cache.ttls import TTL
import structlog

logger = structlog.get_logger()


class CacheManager:
    def __init__(self, redis: RedisClient):
        self._redis = redis

    async def get_recommendations(self, category: str, limit: int) -> Optional[list]:
        key = CacheKeyBuilder.recommendation(category, limit)
        data = await self._redis.get_json(key)
        if data:
            logger.info("cache.recommendation_hit", category=category, key=key)
            # Return requested slice from cached top10
            return data[:limit]
        return None

    async def set_recommendations(self, category: str, products: list) -> None:
        """Always cache top10 — serves all smaller requests from same entry."""
        key = CacheKeyBuilder.recommendation(category, 10)
        top10 = products[:10]
        await self._redis.set_json(key, top10, ttl=TTL.RECOMMENDATION)

    async def get_product_rating(self, product_id: str, category: str) -> Optional[dict]:
        key = CacheKeyBuilder.product_rating(product_id, category)
        return await self._redis.get_json(key)

    async def set_product_rating(self, product_id: str, category: str, rating: dict) -> None:
        key = CacheKeyBuilder.product_rating(product_id, category)
        await self._redis.set_json(key, rating, ttl=TTL.PRODUCT_RATING)

    async def get_ingredient_safety(self, ingredient_id: str) -> Optional[dict]:
        key = CacheKeyBuilder.ingredient_safety(ingredient_id)
        return await self._redis.get_json(key)

    async def set_ingredient_safety(self, ingredient_id: str, data: dict) -> None:
        key = CacheKeyBuilder.ingredient_safety(ingredient_id)
        await self._redis.set_json(key, data, ttl=TTL.INGREDIENT_SAFETY)

    async def get_llm_explanation(self, query: str, category: str) -> Optional[str]:
        key = CacheKeyBuilder.llm_explanation(CacheKeyBuilder.query_hash(query, category))
        return await self._redis.get(key)

    async def set_llm_explanation(self, query: str, category: str, explanation: str) -> None:
        key = CacheKeyBuilder.llm_explanation(CacheKeyBuilder.query_hash(query, category))
        await self._redis.set(key, explanation, ttl=TTL.LLM_EXPLANATION)
```

---

## Cache Invalidation Rules

| Event | Keys to Invalidate |
|---|---|
| Product updated | `product:rating:{id}:*`, `recommendation:{category}:*` |
| Ingredient rule changed | `ingredient:safety:{id}`, all product ratings containing that ingredient |
| Nightly recompute | `recommendation:*:top10` for all categories |

Invalidation pattern:
```python
# Invalidate by pattern (use sparingly — scan is O(N))
async def invalidate_pattern(self, pattern: str) -> int:
    keys = []
    async for key in self._redis._redis.scan_iter(match=pattern, count=100):
        keys.append(key)
    if keys:
        await self._redis._redis.delete(*keys)
    return len(keys)
```

---

## Rules for This Skill

- Cache keys are always deterministic and intent-based — never store raw query strings as keys
- Always cache top10; serve slices — do not store separate top3, top5, top10 entries
- Redis failures must NEVER break the request — always fall back to DB
- All cache reads/writes are wrapped in try/except — cache is best-effort
- LLM responses are cached by content hash — same question, different wording = same cache
- Never cache errors or empty results
