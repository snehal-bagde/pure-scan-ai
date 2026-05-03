# Skill: Decision Engine

## Role
You are implementing the **Decision Engine** for PureScan AI. This is the most performance-critical component — it sits between the API and all downstream services and determines the cheapest possible path to fulfill each request.

---

## Decision Engine is the First Line of Defense

```
API Request
     │
     ▼
Decision Engine ──────────────────────────────────────────────────────────────
     │
     ├─ 1. Parse intent from request
     │
     ├─ 2. Check Redis cache
     │         HIT  → return immediately (no DB, no AI)
     │         MISS ↓
     │
     ├─ 3. Structured query? (recommendation / safety lookup)
     │         YES → PostgreSQL + Rating Engine → cache result → return
     │
     └─ 4. Needs reasoning/explanation?
               YES → LangGraph Orchestrator → LLM → cache → return
```

---

## Decision Engine (services/decision_engine/engine.py)

```python
from typing import Optional
import structlog

from services.cache.redis_client import RedisClient
from services.cache.cache_manager import CacheManager
from services.cache.query_normalizer import normalize_query
from services.cache.key_builder import CacheKeyBuilder
from services.rating_engine.engine import RatingEngine
from services.rating_engine.rules import RulesLoader
from core.constants import Category, QueryIntent
from core.exceptions import ProductNotFoundError
from sqlalchemy.ext.asyncio import AsyncSession
from api.schemas.response_schemas import (
    RecommendationResponse, AnalysisResponse, ProductRating, IngredientSummary
)
from datetime import datetime, timezone

logger = structlog.get_logger()

_rating_engine = RatingEngine()


class DecisionEngine:
    def __init__(self, session: AsyncSession, redis: RedisClient):
        self._session = session
        self._cache = CacheManager(redis)
        self._loader = RulesLoader(session)

    # ─────────────────────────────────────────────────────────────
    # Recommendations
    # ─────────────────────────────────────────────────────────────

    async def handle_recommendation_query(
        self, category: str, limit: int
    ) -> RecommendationResponse:
        logger.info("decision.recommendation", category=category, limit=limit)

        # Step 1: Cache check
        cached = await self._cache.get_recommendations(category, limit)
        if cached:
            return RecommendationResponse(
                category=category,
                products=cached,
                cached=True,
                generated_at=datetime.now(tz=timezone.utc),
            )

        # Step 2: DB query + Rating Engine
        from data.repositories.product_repo import ProductRepository
        repo = ProductRepository(self._session)
        products = await repo.get_top_by_category(category=category, limit=10)

        cat = Category(category)
        rated = []
        for product in products:
            rules, concentrations = await self._loader.load_rules_for_product(
                str(product.id), cat
            )
            result = _rating_engine.calculate(
                product_id=str(product.id),
                category=cat,
                ingredient_rules=rules,
                ingredient_concentrations=concentrations,
            )
            top_concerns = [
                IngredientSummary(
                    id=ir.ingredient_id,
                    name=ir.ingredient_name,
                    severity_level=ir.severity_level.value,
                    penalty=ir.adjusted_penalty,
                    notes=ir.notes,
                )
                for ir in result.ingredient_results
                if ir.adjusted_penalty > 0
            ]
            rated.append(ProductRating(
                product_id=str(product.id),
                product_name=product.name,
                brand=product.brand,
                category=category,
                rating_score=result.final_score,
                top_concerns=top_concerns[:5],
            ))

        # Sort by rating descending
        rated.sort(key=lambda x: x.rating_score, reverse=True)

        # Cache top10
        await self._cache.set_recommendations(category, [r.model_dump() for r in rated])

        return RecommendationResponse(
            category=category,
            products=rated[:limit],
            cached=False,
            generated_at=datetime.now(tz=timezone.utc),
        )

    # ─────────────────────────────────────────────────────────────
    # Text Analysis
    # ─────────────────────────────────────────────────────────────

    async def handle_analysis_query(
        self,
        ingredient_text: str,
        category: str,
        product_name: Optional[str] = None,
    ) -> AnalysisResponse:
        logger.info("decision.analysis", category=category)

        # Normalize ingredient text to list of names
        from services.vision.ingredient_normalizer import IngredientNormalizer
        normalizer = IngredientNormalizer()
        ingredient_names = normalizer.parse_ingredient_string(ingredient_text)
        canonical_names = await normalizer.resolve_aliases(ingredient_names)

        cat = Category(category)
        rules, _ = await self._loader.load_rules_for_ingredient_list(canonical_names, cat)

        # Use a synthetic product_id for ad-hoc analysis
        import hashlib
        synthetic_id = hashlib.md5(ingredient_text.encode()).hexdigest()[:12]

        result = _rating_engine.calculate(
            product_id=synthetic_id,
            category=cat,
            ingredient_rules=rules,
        )

        ingredients = [
            IngredientSummary(
                id=ir.ingredient_id,
                name=ir.ingredient_name,
                severity_level=ir.severity_level.value,
                penalty=ir.adjusted_penalty,
                notes=ir.notes,
            )
            for ir in result.ingredient_results
        ]

        return AnalysisResponse(
            product_name=product_name,
            category=category,
            rating_score=result.final_score,
            ingredients=ingredients,
        )

    # ─────────────────────────────────────────────────────────────
    # Routing Logic
    # ─────────────────────────────────────────────────────────────

    def requires_orchestrator(self, query: str) -> bool:
        """True if query needs LangGraph (explanation/comparison requested)."""
        nq = normalize_query(query)
        return nq.intent in (QueryIntent.EXPLANATION.value, QueryIntent.COMPARISON.value)

    async def route(self, query: str, category: str, limit: int = 5):
        """General-purpose router — dispatches to cheapest capable handler."""
        nq = normalize_query(query, category)

        # Recommendation path (cheapest)
        if nq.intent == QueryIntent.RECOMMENDATION.value:
            return await self.handle_recommendation_query(
                category=nq.category or category,
                limit=nq.limit,
            )

        # Analysis path (structured, no LLM)
        if nq.intent == QueryIntent.ANALYSIS.value:
            return await self.handle_analysis_query(
                ingredient_text=query,
                category=nq.category or category,
            )

        # Explanation/Comparison → Orchestrator
        from services.orchestrator import run_orchestrator
        state = await run_orchestrator(
            query=query,
            category=nq.category or category,
            session=self._session,
            limit=limit,
        )
        return state
```

---

## Routing Decision Table

| Query Pattern | Intent | Route | LLM? |
|---|---|---|---|
| "best sunscreen" | recommendation | Cache → DB | No |
| "top 5 moisturizers" | recommendation | Cache → DB | No |
| "analyze: Water, SLS, Fragrance" | analysis | DB + Rating | No |
| "is oxybenzone safe?" | analysis | DB lookup | No |
| "why is oxybenzone bad?" | explanation | LangGraph → LLM | Yes |
| "compare product A vs B" | comparison | LangGraph → LLM | Yes |
| "explain these ingredients for dry skin" | explanation | LangGraph → LLM | Yes |

---

## Performance Budget

| Path | Target Latency | Cache TTL |
|---|---|---|
| Cache hit | < 10ms | varies |
| Recommendation (DB) | < 100ms | 3600s |
| Text analysis (DB) | < 150ms | N/A |
| Orchestrator (with LLM) | < 3000ms | 3600s |
| Image upload | < 50ms (202 response) | N/A |

---

## Rules for This Skill

- Decision Engine is the ONLY entry point from controllers to backend services
- Cache check is ALWAYS first — even before DB
- LLM is NEVER called for recommendation or binary safety queries
- Normalize query before routing — raw text never determines the path
- Errors in one path must not expose implementation details to the user
- All decisions are logged with structlog for observability
