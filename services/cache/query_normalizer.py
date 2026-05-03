"""Normalize free-text queries to stable cache keys and intent signals."""
import re
from dataclasses import dataclass
from typing import Optional

from core.constants import Category, QueryIntent

# Maps raw keyword variants → canonical Category value
_CATEGORY_KEYWORDS: dict[str, Category] = {
    # leave-on cosmetics
    "sunscreen": Category.COSMETIC_LEAVE_ON,
    "spf": Category.COSMETIC_LEAVE_ON,
    "moisturizer": Category.COSMETIC_LEAVE_ON,
    "moisturiser": Category.COSMETIC_LEAVE_ON,
    "serum": Category.COSMETIC_LEAVE_ON,
    "lotion": Category.COSMETIC_LEAVE_ON,
    "cosmetic_leave_on": Category.COSMETIC_LEAVE_ON,
    "leave_on": Category.COSMETIC_LEAVE_ON,
    # wash-off cosmetics
    "face wash": Category.COSMETIC_WASH_OFF,
    "facewash": Category.COSMETIC_WASH_OFF,
    "shampoo": Category.COSMETIC_WASH_OFF,
    "body wash": Category.COSMETIC_WASH_OFF,
    "cleanser": Category.COSMETIC_WASH_OFF,
    "cosmetic_wash_off": Category.COSMETIC_WASH_OFF,
    "wash_off": Category.COSMETIC_WASH_OFF,
    # food
    "food": Category.FOOD,
    "snack": Category.FOOD,
    "protein bar": Category.FOOD,
    "drink": Category.FOOD,
    "supplement": Category.FOOD,
}

_LIMIT_PATTERN = re.compile(r"\b(top|best)\s+(\d+)\b", re.IGNORECASE)
_EXPLANATION_KEYWORDS = {"why", "what", "explain", "safe", "dangerous", "harmful", "bad", "good"}
_COMPARISON_KEYWORDS = {"compare", "vs", "versus", "better", "difference"}


@dataclass
class NormalizedQuery:
    intent: QueryIntent
    category: Optional[Category]
    limit: int
    needs_explanation: bool


def normalize_query(query: str, default_limit: int = 10) -> NormalizedQuery:
    lower = query.lower()

    # Detect category
    category: Optional[Category] = None
    for keyword, cat in _CATEGORY_KEYWORDS.items():
        if keyword in lower:
            category = cat
            break

    # Detect limit
    limit = default_limit
    m = _LIMIT_PATTERN.search(lower)
    if m:
        limit = int(m.group(2))

    # Detect intent
    words = set(lower.split())
    if words & _COMPARISON_KEYWORDS:
        intent = QueryIntent.COMPARISON
        needs_explanation = True
    elif words & _EXPLANATION_KEYWORDS:
        intent = QueryIntent.EXPLANATION
        needs_explanation = True
    elif "recommend" in lower or "top" in lower or "best" in lower:
        intent = QueryIntent.RECOMMENDATION
        needs_explanation = False
    else:
        intent = QueryIntent.ANALYSIS
        needs_explanation = False

    return NormalizedQuery(
        intent=intent,
        category=category,
        limit=limit,
        needs_explanation=needs_explanation,
    )
