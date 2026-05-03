# Skill: Ingredient Rating Engine

## Role
You are implementing the **core deterministic rating system** for PureScan AI. This is the most critical module — it must be 100% rule-based, zero LLM dependency, and produce consistent reproducible scores.

---

## Design Principles

- Deterministic: same inputs → same outputs always
- Category-aware: food vs cosmetic_leave_on vs cosmetic_wash_off
- Exposure-aware: wash-off products penalized less
- Concentration-aware: ingredients below safe limit get minimal penalty
- Severe override: any severe ingredient caps the total score
- No external calls: pure Python computation

---

## Core Data Models (services/rating_engine/models.py)

```python
from dataclasses import dataclass
from typing import Optional
from core.constants import SeverityLevel, ExposureType, Category


@dataclass(frozen=True)
class IngredientRule:
    ingredient_id: str
    ingredient_name: str
    category: Category
    severity_level: SeverityLevel
    penalty_weight: float           # base penalty (0, 1, 2, 4)
    safe_limit: Optional[float]     # concentration threshold 0.0–1.0; None = always penalize
    exposure_type: ExposureType
    notes: Optional[str] = None


@dataclass
class IngredientResult:
    ingredient_id: str
    ingredient_name: str
    severity_level: SeverityLevel
    base_penalty: float
    adjusted_penalty: float         # after all multipliers
    concentration: Optional[float]
    is_below_safe_limit: bool
    notes: Optional[str]


@dataclass
class RatingResult:
    product_id: str
    category: Category
    final_score: float              # 1.0 – 10.0
    base_score: float               # before clamping
    ingredient_results: list[IngredientResult]
    severe_override_applied: bool
    total_ingredients: int
    severe_count: int
```

---

## Rating Engine (services/rating_engine/engine.py)

```python
from typing import Optional
import structlog

from services.rating_engine.models import IngredientRule, IngredientResult, RatingResult
from core.constants import (
    Category, SeverityLevel, ExposureType,
    SEVERITY_PENALTY_MAP, WASH_OFF_PENALTY_MULTIPLIER,
    BELOW_SAFE_LIMIT_MULTIPLIER, SEVERE_OVERRIDE_CAP,
    BASE_SCORE, MIN_SCORE,
)

logger = structlog.get_logger()


class RatingEngine:
    """
    Deterministic ingredient-based product safety rating engine.
    Produces a score in range [1.0, 10.0].
    """

    def calculate(
        self,
        product_id: str,
        category: Category,
        ingredient_rules: list[IngredientRule],
        ingredient_concentrations: Optional[dict[str, float]] = None,
    ) -> RatingResult:
        """
        ingredient_concentrations: {ingredient_id: concentration_0_to_1}
        If None, concentration-based reduction is skipped.
        """
        score = BASE_SCORE
        severe_count = 0
        results: list[IngredientResult] = []

        for rule in ingredient_rules:
            concentration = (ingredient_concentrations or {}).get(rule.ingredient_id)
            adjusted_penalty, is_below_limit = self._compute_penalty(rule, concentration)

            score -= adjusted_penalty

            if rule.severity_level == SeverityLevel.SEVERE:
                severe_count += 1

            results.append(IngredientResult(
                ingredient_id=rule.ingredient_id,
                ingredient_name=rule.ingredient_name,
                severity_level=rule.severity_level,
                base_penalty=rule.penalty_weight,
                adjusted_penalty=adjusted_penalty,
                concentration=concentration,
                is_below_safe_limit=is_below_limit,
                notes=rule.notes,
            ))

        severe_override = severe_count >= 1
        if severe_override:
            score = min(score, SEVERE_OVERRIDE_CAP)

        final_score = round(max(MIN_SCORE, score), 1)

        logger.info(
            "rating_computed",
            product_id=product_id,
            category=category,
            final_score=final_score,
            severe_count=severe_count,
            total=len(ingredient_rules),
        )

        return RatingResult(
            product_id=product_id,
            category=category,
            final_score=final_score,
            base_score=round(score, 2),
            ingredient_results=results,
            severe_override_applied=severe_override,
            total_ingredients=len(ingredient_rules),
            severe_count=severe_count,
        )

    def _compute_penalty(
        self,
        rule: IngredientRule,
        concentration: Optional[float],
    ) -> tuple[float, bool]:
        base_penalty = SEVERITY_PENALTY_MAP[rule.severity_level]

        # Wash-off: half the skin exposure → half the penalty
        if rule.exposure_type == ExposureType.WASH_OFF:
            base_penalty *= WASH_OFF_PENALTY_MULTIPLIER

        # Concentration below safe limit → negligible penalty
        is_below_limit = False
        if rule.safe_limit is not None and concentration is not None:
            if concentration < rule.safe_limit:
                base_penalty *= BELOW_SAFE_LIMIT_MULTIPLIER
                is_below_limit = True

        return round(base_penalty, 4), is_below_limit
```

---

## Rules Loader (services/rating_engine/rules.py)

```python
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, join
from data.models.ingredient import Ingredient
from data.models.product_ingredient import ProductIngredient
from data.models.ingredient_category_score import IngredientCategoryScore
from services.rating_engine.models import IngredientRule
from core.constants import Category, SeverityLevel, ExposureType
import structlog

logger = structlog.get_logger()


class RulesLoader:
    def __init__(self, session: AsyncSession):
        self._session = session

    async def load_rules_for_product(
        self, product_id: str, category: Category
    ) -> tuple[list[IngredientRule], dict[str, float]]:
        """Returns (rules, concentration_map)."""
        stmt = (
            select(
                Ingredient.id,
                Ingredient.name,
                ProductIngredient.concentration,
                IngredientCategoryScore.severity_level,
                IngredientCategoryScore.penalty_weight,
                IngredientCategoryScore.safe_limit,
                IngredientCategoryScore.exposure_type,
                IngredientCategoryScore.notes,
            )
            .join(ProductIngredient, ProductIngredient.ingredient_id == Ingredient.id)
            .join(
                IngredientCategoryScore,
                (IngredientCategoryScore.ingredient_id == Ingredient.id)
                & (IngredientCategoryScore.category == category.value),
            )
            .where(ProductIngredient.product_id == product_id)
            .order_by(ProductIngredient.position)
        )

        rows = (await self._session.execute(stmt)).all()

        rules = []
        concentrations = {}

        for row in rows:
            rule = IngredientRule(
                ingredient_id=str(row.id),
                ingredient_name=row.name,
                category=category,
                severity_level=SeverityLevel(row.severity_level),
                penalty_weight=float(row.penalty_weight),
                safe_limit=float(row.safe_limit) if row.safe_limit else None,
                exposure_type=ExposureType(row.exposure_type),
                notes=row.notes,
            )
            rules.append(rule)
            if row.concentration is not None:
                concentrations[str(row.id)] = float(row.concentration)

        logger.info("rules_loaded", product_id=product_id, count=len(rules))
        return rules, concentrations

    async def load_rules_for_ingredient_list(
        self, ingredient_names: list[str], category: Category
    ) -> tuple[list[IngredientRule], dict]:
        """Used when analyzing a raw ingredient list (text input)."""
        stmt = (
            select(
                Ingredient.id,
                Ingredient.name,
                IngredientCategoryScore.severity_level,
                IngredientCategoryScore.penalty_weight,
                IngredientCategoryScore.safe_limit,
                IngredientCategoryScore.exposure_type,
                IngredientCategoryScore.notes,
            )
            .join(
                IngredientCategoryScore,
                (IngredientCategoryScore.ingredient_id == Ingredient.id)
                & (IngredientCategoryScore.category == category.value),
            )
            .where(Ingredient.name.in_(ingredient_names))
        )

        rows = (await self._session.execute(stmt)).all()
        rules = [
            IngredientRule(
                ingredient_id=str(row.id),
                ingredient_name=row.name,
                category=category,
                severity_level=SeverityLevel(row.severity_level),
                penalty_weight=float(row.penalty_weight),
                safe_limit=float(row.safe_limit) if row.safe_limit else None,
                exposure_type=ExposureType(row.exposure_type),
                notes=row.notes,
            )
            for row in rows
        ]
        return rules, {}
```

---

## Scoring Examples

### Sunscreen (cosmetic_leave_on)
Ingredients: Oxybenzone (severe), Titanium Dioxide (safe), Fragrance (mild)
```
score = 10
Oxybenzone:      penalty=4.0  (leave_on, no wash_off reduction)
Titanium Dioxide: penalty=0.0
Fragrance:       penalty=1.0
score = 10 - 4 - 0 - 1 = 5
severe_count = 1 → cap at 4
final_score = 4.0
```

### Facial Wash (cosmetic_wash_off)
Ingredients: SLS (moderate), Fragrance (mild), Water (safe)
```
score = 10
SLS:      base=2.0, wash_off → 2.0*0.5 = 1.0
Fragrance: base=1.0, wash_off → 1.0*0.5 = 0.5
Water:     base=0.0
score = 10 - 1.0 - 0.5 - 0 = 8.5
final_score = 8.5
```

### Food Product
Ingredients: Aspartame (moderate), Red 40 (moderate), Salt (safe)
```
score = 10
Aspartame: penalty=2.0 (ingestible, no multiplier)
Red 40:    penalty=2.0
Salt:      penalty=0.0
score = 10 - 2 - 2 = 6.0
final_score = 6.0
```

---

## Test Cases to Always Generate

```python
def test_severe_override():
    """One severe ingredient caps score at max 4."""
    ...

def test_wash_off_reduction():
    """Moderate ingredient in wash_off product gets 50% penalty."""
    ...

def test_below_safe_limit():
    """Ingredient at 0.001% when safe limit is 0.01% gets 25% penalty."""
    ...

def test_all_safe_ingredients():
    """Product with only safe ingredients scores 10."""
    ...

def test_min_score_clamp():
    """Score never drops below 1.0."""
    ...

def test_category_isolation():
    """Same ingredient produces different scores for food vs cosmetic."""
    ...
```

---

## Rules (Non-Negotiable)

- Never call an LLM or external service inside the rating engine
- All computation in pure Python — no DB calls inside `RatingEngine.calculate()`
- DB calls happen in `RulesLoader` only
- `RatingEngine` is stateless — instantiate once, reuse
- Always return `RatingResult` — never return raw floats
- Scores are always rounded to 1 decimal place
- Score range is always [1.0, 10.0]
