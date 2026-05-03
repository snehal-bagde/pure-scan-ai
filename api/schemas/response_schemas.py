"""Pydantic v2 response schemas for all API endpoints."""
from typing import Any, Dict, List, Optional

from pydantic import BaseModel

from core.constants import SeverityLevel


class IngredientSummary(BaseModel):
    name: str
    severity_level: SeverityLevel
    penalty_applied: float
    concentration: Optional[float] = None
    notes: Optional[str] = None
    benefit: Optional[str] = None


class ProductRating(BaseModel):
    product_id: str
    product_name: str
    brand: Optional[str] = None
    category: str
    rating_score: float
    flagged_ingredients: List[IngredientSummary] = []
    clean_ingredients: List[IngredientSummary] = []
    severe_override: bool = False


class RecommendationResponse(BaseModel):
    category: str
    products: List[ProductRating]
    total: int
    cached: bool = False


class AnalysisResponse(BaseModel):
    category: str
    rating_score: float
    flagged_ingredients: List[IngredientSummary] = []
    clean_ingredients: List[IngredientSummary] = []
    severe_override: bool = False
    explanation: Optional[str] = None


class JobStatusResponse(BaseModel):
    job_id: str
    status: str  # pending | processing | completed | failed
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None


class ErrorResponse(BaseModel):
    error: str
    code: str
    details: Dict[str, Any] = {}
