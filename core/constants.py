from enum import Enum


class Category(str, Enum):
    FOOD = "food"
    COSMETIC_LEAVE_ON = "cosmetic_leave_on"
    COSMETIC_WASH_OFF = "cosmetic_wash_off"


class SeverityLevel(str, Enum):
    SAFE = "safe"
    MILD = "mild"
    MODERATE = "moderate"
    SEVERE = "severe"


class ExposureType(str, Enum):
    WASH_OFF = "wash_off"
    LEAVE_ON = "leave_on"
    INGESTIBLE = "ingestible"


class QueryIntent(str, Enum):
    RECOMMENDATION = "recommendation"
    ANALYSIS = "analysis"
    EXPLANATION = "explanation"
    COMPARISON = "comparison"


# Penalty applied per severity level (subtracted from base score of 10)
SEVERITY_PENALTY_MAP: dict[SeverityLevel, float] = {
    SeverityLevel.SAFE: 0.0,
    SeverityLevel.MILD: 1.0,
    SeverityLevel.MODERATE: 2.0,
    SeverityLevel.SEVERE: 4.0,
}

# Wash-off products reduce skin exposure — half the penalty
WASH_OFF_PENALTY_MULTIPLIER: float = 0.5

# Concentration below safe limit — negligible penalty
BELOW_SAFE_LIMIT_MULTIPLIER: float = 0.25

# If any ingredient is severe, cap the final score at this value
SEVERE_OVERRIDE_CAP: float = 4.0

# All products start at 10 and lose points
BASE_SCORE: float = 10.0

# Score is never below 1.0
MIN_SCORE: float = 1.0
