"""Pure-Python data classes for the rating engine — no DB or LLM imports."""
from dataclasses import dataclass, field
from typing import List, Optional

from core.constants import Category, ExposureType, SeverityLevel


@dataclass(frozen=True)
class IngredientRule:
    """Immutable scoring rule for one ingredient in a specific product category."""
    ingredient_id: str
    ingredient_name: str
    category: Category
    severity_level: SeverityLevel
    penalty_weight: float
    exposure_type: ExposureType
    safe_limit: Optional[float] = None
    notes: Optional[str] = None


@dataclass
class IngredientResult:
    """Per-ingredient scoring outcome included in a RatingResult."""
    ingredient_name: str
    severity_level: SeverityLevel
    penalty_applied: float
    concentration: Optional[float]
    notes: Optional[str]


@dataclass
class RatingResult:
    """Complete rating output for one product scan."""
    product_id: str
    category: Category
    final_score: float
    ingredient_results: List[IngredientResult] = field(default_factory=list)
    severe_override_applied: bool = False
    flagged_ingredient_names: List[str] = field(default_factory=list)
