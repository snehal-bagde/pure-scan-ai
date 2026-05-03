"""DB-only layer: loads IngredientRules for the rating engine. No LLM imports."""
from typing import Dict, List, Optional

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.constants import Category, ExposureType, SeverityLevel
from data.models.ingredient_category_score import IngredientCategoryScore
from data.models.product import Product
from data.models.product_ingredient import ProductIngredient
from services.rating_engine.models import IngredientRule

logger = structlog.get_logger()


class RulesLoader:
    def __init__(self, session: AsyncSession):
        self._session = session

    async def load_rules_for_product(
        self, product_id: str
    ) -> tuple[List[IngredientRule], Dict[str, float]]:
        """Load all rules and concentrations for an existing product by ID."""
        result = await self._session.execute(
            select(ProductIngredient).where(ProductIngredient.product_id == product_id)
        )
        pis = list(result.scalars().all())

        product_result = await self._session.execute(
            select(Product).where(Product.id == product_id)
        )
        product = product_result.scalar_one_or_none()
        category_str = product.category if product else None

        return await self._build_rules(pis, category_str)

    async def load_rules_for_ingredient_list(
        self,
        ingredient_ids: List[str],
        concentrations: Dict[str, float],
        category: Category,
    ) -> tuple[List[IngredientRule], Dict[str, float]]:
        """Load rules for a bare list of ingredient IDs (text-analysis path)."""
        if not ingredient_ids:
            return [], {}

        from data.models.ingredient import Ingredient
        result = await self._session.execute(
            select(IngredientCategoryScore, Ingredient.name)
            .join(Ingredient, Ingredient.id == IngredientCategoryScore.ingredient_id)
            .where(
                IngredientCategoryScore.ingredient_id.in_(ingredient_ids),
                IngredientCategoryScore.category == category.value,
            )
        )
        scores_with_names = list(result.all())
        rules = [_score_to_rule(s, name) for s, name in scores_with_names]
        logger.info("rules_loader.ingredient_list", count=len(rules), category=category)
        return rules, concentrations

    async def _build_rules(
        self,
        pis: List[ProductIngredient],
        category_str: Optional[str],
    ) -> tuple[List[IngredientRule], Dict[str, float]]:
        if not pis or not category_str:
            return [], {}

        ing_ids = [str(pi.ingredient_id) for pi in pis]
        concentrations: Dict[str, float] = {
            str(pi.ingredient_id): float(pi.concentration)
            for pi in pis
            if pi.concentration is not None
        }

        from data.models.ingredient import Ingredient
        result = await self._session.execute(
            select(IngredientCategoryScore, Ingredient.name)
            .join(Ingredient, Ingredient.id == IngredientCategoryScore.ingredient_id)
            .where(
                IngredientCategoryScore.ingredient_id.in_(ing_ids),
                IngredientCategoryScore.category == category_str,
            )
        )
        scores_with_names = list(result.all())
        rules = [_score_to_rule(s, name) for s, name in scores_with_names]
        logger.info("rules_loader.product", rule_count=len(rules), category=category_str)
        return rules, concentrations


def _score_to_rule(score: IngredientCategoryScore, name: str) -> IngredientRule:
    return IngredientRule(
        ingredient_id=str(score.ingredient_id),
        ingredient_name=name,
        category=Category(score.category),
        severity_level=SeverityLevel(score.severity_level),
        penalty_weight=float(score.penalty_weight),
        exposure_type=ExposureType(score.exposure_type),
        safe_limit=float(score.safe_limit) if score.safe_limit is not None else None,
        notes=score.notes,
    )
