"""Deterministic ingredient scoring engine. Zero DB calls. Zero LLM imports."""
from typing import Dict, List, Optional

from core.constants import (
    BASE_SCORE,
    MIN_SCORE,
    SEVERE_OVERRIDE_CAP,
    WASH_OFF_PENALTY_MULTIPLIER,
    SEVERITY_PENALTY_MAP,
    Category,
    ExposureType,
    SeverityLevel,
)
from services.rating_engine.models import IngredientResult, IngredientRule, RatingResult


class RatingEngine:
    def calculate(
        self,
        product_id: str,
        category: Category,
        ingredient_rules: List[IngredientRule],
        ingredient_concentrations: Optional[Dict[str, float]] = None,
    ) -> RatingResult:
        if ingredient_concentrations is None:
            ingredient_concentrations = {}

        score = BASE_SCORE
        ingredient_results: list[IngredientResult] = []
        flagged: list[str] = []
        severe_count = 0

        for rule in ingredient_rules:
            penalty = self._compute_penalty(rule, ingredient_concentrations.get(rule.ingredient_id))

            if rule.severity_level == SeverityLevel.SEVERE:
                severe_count += 1
                flagged.append(rule.ingredient_name)

            score -= penalty
            ingredient_results.append(
                IngredientResult(
                    ingredient_name=rule.ingredient_name,
                    severity_level=rule.severity_level,
                    penalty_applied=penalty,
                    concentration=ingredient_concentrations.get(rule.ingredient_id),
                    notes=rule.notes,
                )
            )

        severe_override = severe_count >= 1 and score > SEVERE_OVERRIDE_CAP
        if severe_override:
            score = SEVERE_OVERRIDE_CAP

        final_score = max(MIN_SCORE, round(score, 1))

        return RatingResult(
            product_id=product_id,
            category=category,
            final_score=final_score,
            ingredient_results=ingredient_results,
            severe_override_applied=severe_override,
            flagged_ingredient_names=flagged,
        )

    def _compute_penalty(
        self,
        rule: IngredientRule,
        concentration: Optional[float],
    ) -> float:
        penalty = SEVERITY_PENALTY_MAP[rule.severity_level]

        if rule.exposure_type == ExposureType.WASH_OFF:
            penalty *= WASH_OFF_PENALTY_MULTIPLIER

        if rule.safe_limit is not None and concentration is not None and concentration < rule.safe_limit:
            penalty *= 0.25

        return penalty
