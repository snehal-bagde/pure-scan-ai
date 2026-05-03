"""Unit tests for the core/ package — config, exceptions, constants, logging."""
import pytest

from core.config import Settings
from core.constants import (
    BASE_SCORE,
    BELOW_SAFE_LIMIT_MULTIPLIER,
    MIN_SCORE,
    SEVERE_OVERRIDE_CAP,
    SEVERITY_PENALTY_MAP,
    WASH_OFF_PENALTY_MULTIPLIER,
    Category,
    ExposureType,
    QueryIntent,
    SeverityLevel,
)
from core.exceptions import (
    CacheError,
    IngredientNotFoundError,
    InvalidImageError,
    LLMServiceError,
    ProductNotFoundError,
    PureScanException,
    RatingEngineError,
)
from core.logging import configure_logging, get_logger


# ─── Settings ────────────────────────────────────────────────────────────────

class TestSettings:
    def test_loads_from_env(self):
        s = Settings()
        assert "postgresql+asyncpg" in s.database_url
        assert "redis" in s.redis_url

    def test_defaults_present(self):
        s = Settings()
        assert s.app_env == "development"
        assert s.log_level == "INFO"
        assert s.max_upload_size_mb == 10

    def test_cors_origins_is_list(self):
        s = Settings()
        assert isinstance(s.cors_origins, list)


# ─── Exceptions ──────────────────────────────────────────────────────────────

class TestExceptions:
    def test_ingredient_not_found_status(self):
        e = IngredientNotFoundError("water")
        assert e.status_code == 404
        assert e.code == "INGREDIENT_NOT_FOUND"
        assert "water" in e.message

    def test_product_not_found_status(self):
        e = ProductNotFoundError("abc-123")
        assert e.status_code == 404
        assert e.code == "PRODUCT_NOT_FOUND"

    def test_rating_engine_error(self):
        e = RatingEngineError("divide by zero")
        assert e.status_code == 500
        assert e.code == "RATING_ENGINE_ERROR"

    def test_llm_service_error_is_503(self):
        e = LLMServiceError("timeout")
        assert e.status_code == 503
        assert e.code == "LLM_SERVICE_ERROR"

    def test_invalid_image_error_is_400(self):
        e = InvalidImageError("unsupported format")
        assert e.status_code == 400
        assert e.code == "INVALID_IMAGE"

    def test_cache_error_is_500(self):
        e = CacheError("connection refused")
        assert e.status_code == 500

    def test_all_are_purescan_exception_subclass(self):
        for exc in [
            IngredientNotFoundError("x"),
            ProductNotFoundError("x"),
            RatingEngineError("x"),
            LLMServiceError("x"),
            CacheError("x"),
            InvalidImageError("x"),
        ]:
            assert isinstance(exc, PureScanException)


# ─── Constants ───────────────────────────────────────────────────────────────

class TestConstants:
    def test_severity_penalty_map_has_all_levels(self):
        for level in SeverityLevel:
            assert level in SEVERITY_PENALTY_MAP

    def test_penalty_values_are_correct(self):
        assert SEVERITY_PENALTY_MAP[SeverityLevel.SAFE] == 0.0
        assert SEVERITY_PENALTY_MAP[SeverityLevel.MILD] == 1.0
        assert SEVERITY_PENALTY_MAP[SeverityLevel.MODERATE] == 2.0
        assert SEVERITY_PENALTY_MAP[SeverityLevel.SEVERE] == 4.0

    def test_numeric_constants(self):
        assert BASE_SCORE == 10.0
        assert MIN_SCORE == 1.0
        assert SEVERE_OVERRIDE_CAP == 4.0
        assert WASH_OFF_PENALTY_MULTIPLIER == 0.5
        assert BELOW_SAFE_LIMIT_MULTIPLIER == 0.25

    def test_category_enum_values(self):
        assert Category.FOOD == "food"
        assert Category.COSMETIC_LEAVE_ON == "cosmetic_leave_on"
        assert Category.COSMETIC_WASH_OFF == "cosmetic_wash_off"

    def test_exposure_type_enum(self):
        assert len(list(ExposureType)) == 3

    def test_query_intent_enum(self):
        assert len(list(QueryIntent)) == 4


# ─── Logging ─────────────────────────────────────────────────────────────────

class TestLogging:
    def test_configure_logging_runs_without_error(self):
        configure_logging()

    def test_get_logger_returns_logger(self):
        configure_logging()
        log = get_logger("test_module")
        assert log is not None

    def test_logger_can_log(self):
        configure_logging()
        log = get_logger("test")
        log.info("test message", component="unit_test")
