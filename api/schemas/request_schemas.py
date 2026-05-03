"""Pydantic v2 request schemas for all API endpoints."""
from typing import Optional

from pydantic import BaseModel, Field, field_validator

from core.constants import Category


class RecommendationRequest(BaseModel):
    category: Category
    limit: int = Field(default=10, ge=1, le=50)


class AnalyzeTextRequest(BaseModel):
    ingredient_text: str = Field(..., min_length=2, max_length=10_000)
    category: Category
    product_name: Optional[str] = None

    @field_validator("ingredient_text")
    @classmethod
    def strip_whitespace(cls, v: str) -> str:
        return v.strip()


class AnalyzeImageRequest(BaseModel):
    category: Category
    job_id: Optional[str] = None  # populated after upload, not sent by client
