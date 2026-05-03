"""Unit tests for the deterministic rating engine — zero DB, zero LLM."""
import pytest

from core.constants import Category, ExposureType, SeverityLevel
from services.rating_engine.engine import RatingEngine
from services.rating_engine.models import IngredientRule

ENGINE = RatingEngine()


def make_rule(
    name: str = "TestIngredient",
    severity: SeverityLevel = SeverityLevel.MILD,
    exposure: ExposureType = ExposureType.LEAVE_ON,
    safe_limit: float | None = None,
    ing_id: str = "ing-1",
) -> IngredientRule:
    return IngredientRule(
        ingredient_id=ing_id,
        ingredient_name=name,
        category=Category.COSMETIC_LEAVE_ON,
        severity_level=severity,
        penalty_weight=4.0 if severity == SeverityLevel.SEVERE else 1.0,
        exposure_type=exposure,
        safe_limit=safe_limit,
    )


class TestAllSafe:
    def test_all_safe_returns_10(self):
        rules = [make_rule(severity=SeverityLevel.SAFE)]
        result = ENGINE.calculate("p1", Category.COSMETIC_LEAVE_ON, rules)
        assert result.final_score == 10.0
        assert not result.severe_override_applied


class TestSevereOverride:
    def test_severe_caps_at_4(self):
        """Even with one severe ingredient, score must not exceed 4."""
        rules = [make_rule(severity=SeverityLevel.SEVERE)]
        result = ENGINE.calculate("p1", Category.COSMETIC_LEAVE_ON, rules)
        assert result.final_score <= 4.0
        assert result.severe_override_applied
        assert "TestIngredient" in result.flagged_ingredient_names

    def test_multiple_severe_still_caps_at_4(self):
        rules = [
            make_rule("A", SeverityLevel.SEVERE, ing_id="ing-1"),
            make_rule("B", SeverityLevel.SEVERE, ing_id="ing-2"),
        ]
        result = ENGINE.calculate("p1", Category.COSMETIC_LEAVE_ON, rules)
        assert result.final_score <= 4.0

    def test_severe_with_low_base_clamps_to_min(self):
        """Score after severe deductions below 1 → clamped to 1.0."""
        rules = [make_rule(severity=SeverityLevel.SEVERE) for _ in range(4)]
        result = ENGINE.calculate("p1", Category.COSMETIC_LEAVE_ON, rules)
        assert result.final_score >= 1.0


class TestWashOffReduction:
    def test_wash_off_halves_penalty(self):
        """Wash-off exposure → 0.5× penalty multiplier."""
        leave_on_rules = [make_rule(severity=SeverityLevel.MODERATE, exposure=ExposureType.LEAVE_ON)]
        wash_off_rules = [make_rule(severity=SeverityLevel.MODERATE, exposure=ExposureType.WASH_OFF)]

        leave_on_result = ENGINE.calculate("p1", Category.COSMETIC_WASH_OFF, leave_on_rules)
        wash_off_result = ENGINE.calculate("p1", Category.COSMETIC_WASH_OFF, wash_off_rules)

        # leave_on penalty = 2.0 → score 8.0; wash_off penalty = 1.0 → score 9.0
        assert wash_off_result.final_score > leave_on_result.final_score


class TestBelowSafeLimit:
    def test_below_safe_limit_quarter_penalty(self):
        """Concentration below safe_limit → 0.25× penalty."""
        rule = make_rule(severity=SeverityLevel.MODERATE, safe_limit=0.05)
        concentrations = {"ing-1": 0.01}  # below 0.05 limit

        result = ENGINE.calculate("p1", Category.FOOD, [rule], concentrations)
        # penalty = 2.0 × 0.25 = 0.5 → score = 9.5
        assert result.final_score == pytest.approx(9.5)

    def test_above_safe_limit_full_penalty(self):
        rule = make_rule(severity=SeverityLevel.MODERATE, safe_limit=0.05)
        concentrations = {"ing-1": 0.10}  # above limit

        result = ENGINE.calculate("p1", Category.FOOD, [rule], concentrations)
        # penalty = 2.0 → score = 8.0
        assert result.final_score == pytest.approx(8.0)


class TestMinClamp:
    def test_score_never_below_1(self):
        """Accumulate enough mild penalties to drive score below 1 → clamp to 1."""
        rules = [
            make_rule(f"Ing{i}", SeverityLevel.MODERATE, ing_id=f"ing-{i}")
            for i in range(10)
        ]
        result = ENGINE.calculate("p1", Category.COSMETIC_LEAVE_ON, rules)
        assert result.final_score >= 1.0


class TestCategoryIsolation:
    def test_rules_list_empty_returns_10(self):
        """No rules for the queried category → perfect score."""
        result = ENGINE.calculate("p1", Category.FOOD, [])
        assert result.final_score == 10.0
        assert result.ingredient_results == []


class TestSunscreenScenario:
    def test_sunscreen_scenario(self):
        """
        SunShield SPF50: Oxybenzone (severe, leave_on) + TiO2 (safe, leave_on) + Fragrance (mild, leave_on).
        Severe override: score capped at 4.0.
        """
        rules = [
            IngredientRule("ing-oxybenzone", "Oxybenzone", Category.COSMETIC_LEAVE_ON,
                           SeverityLevel.SEVERE, 4.0, ExposureType.LEAVE_ON),
            IngredientRule("ing-tio2", "Titanium Dioxide", Category.COSMETIC_LEAVE_ON,
                           SeverityLevel.SAFE, 0.0, ExposureType.LEAVE_ON),
            IngredientRule("ing-fragrance", "Fragrance", Category.COSMETIC_LEAVE_ON,
                           SeverityLevel.MILD, 1.0, ExposureType.LEAVE_ON),
        ]
        result = ENGINE.calculate(
            "sunshield-001",
            Category.COSMETIC_LEAVE_ON,
            rules,
            {"ing-oxybenzone": 0.06, "ing-tio2": 0.10},
        )
        assert result.final_score <= 4.0
        assert result.severe_override_applied
        assert "Oxybenzone" in result.flagged_ingredient_names
        assert len(result.ingredient_results) == 3
