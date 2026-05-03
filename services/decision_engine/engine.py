from typing import Optional
import structlog
import hashlib

from services.cache.redis_client import RedisClient
from services.cache.cache_manager import CacheManager
from services.cache.query_normalizer import normalize_query
from services.rating_engine.engine import RatingEngine
from services.rating_engine.rules import RulesLoader
from core.constants import Category, QueryIntent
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
                total=len(cached),
                cached=True,
            )

        # Step 2: DB query + Rating Engine
        from data.repositories.product_repo import ProductRepository
        repo = ProductRepository(self._session)
        products = await repo.get_top_by_category(category=category, limit=10)

        cat = Category(category)
        rated = []
        for product in products:
            rules, concentrations = await self._loader.load_rules_for_product(
                str(product.id)
            )
            result = _rating_engine.calculate(
                product_id=str(product.id),
                category=cat,
                ingredient_rules=rules,
                ingredient_concentrations=concentrations,
            )
            top_concerns = [
                IngredientSummary(
                    name=ir.ingredient_name,
                    severity_level=ir.severity_level,
                    penalty_applied=ir.penalty_applied,
                    notes=ir.notes,
                )
                for ir in result.ingredient_results
                if ir.penalty_applied > 0
            ]
            rated.append(ProductRating(
                product_id=str(product.id),
                product_name=product.name,
                brand=product.brand,
                category=category,
                rating_score=result.final_score,
                flagged_ingredients=[ir.ingredient_name for ir in result.ingredient_results if ir.penalty_applied > 0][:5],
                severe_override=result.severe_override_applied,
                ingredient_details=top_concerns[:5],
            ))

        # Sort by rating descending
        rated.sort(key=lambda x: x.rating_score, reverse=True)

        # Cache top10
        await self._cache.set_recommendations(category, [r.model_dump() for r in rated])

        return RecommendationResponse(
            category=category,
            products=rated[:limit],
            total=len(rated[:limit]),
            cached=False,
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
        
        # Resolve names to DB IDs
        from data.repositories.ingredient_repo import IngredientRepository
        repo = IngredientRepository(self._session)
        ingredients_db = await repo.get_by_names(canonical_names)
        
        # --- AI Fallback for missing ingredients ---
        found_names = {i.name.lower() for i in ingredients_db}
        # Also check aliases
        for i in ingredients_db:
            if i.aliases:
                for a in i.aliases:
                    found_names.add(a.lower())
        
        missing_names = [name for name in canonical_names if name.lower() not in found_names]
        
        if missing_names:
            from services.llm.ingredient_researcher import IngredientResearcher
            researcher = IngredientResearcher(self._session)
            for missing in missing_names:
                new_ing = await researcher.research_and_store(missing)
                if new_ing:
                    ingredients_db.append(new_ing)
        # -------------------------------------------

        ingredient_ids = [str(i.id) for i in ingredients_db]

        rules, _ = await self._loader.load_rules_for_ingredient_list(ingredient_ids, {}, cat)

        # Use a synthetic product_id for ad-hoc analysis
        synthetic_id = hashlib.md5(ingredient_text.encode()).hexdigest()[:12]

        result = _rating_engine.calculate(
            product_id=synthetic_id,
            category=cat,
            ingredient_rules=rules,
        )

        # Map results back to DB objects for benefits
        db_map = {str(i.id): i for i in ingredients_db}
        
        flagged: List[IngredientSummary] = []
        clean: List[IngredientSummary] = []

        for ir in result.ingredient_results:
            # Finding the DB ID from the rules map (we need this to get benefits)
            # Find the rule matching this name
            rule = next((r for r in rules if r.ingredient_name == ir.ingredient_name), None)
            db_ing = db_map.get(rule.ingredient_id) if rule else None
            
            summary = IngredientSummary(
                name=ir.ingredient_name,
                severity_level=ir.severity_level,
                penalty_applied=ir.penalty_applied,
                notes=ir.notes,
                benefit=db_ing.description_simple if db_ing else None
            )
            
            if ir.penalty_applied > 0:
                flagged.append(summary)
            else:
                clean.append(summary)

        return AnalysisResponse(
            category=category,
            rating_score=result.final_score,
            flagged_ingredients=flagged,
            clean_ingredients=clean,
            severe_override=result.severe_override_applied,
            explanation=None,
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
