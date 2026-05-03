from typing import Any, Optional


class PureScanException(Exception):
    def __init__(
        self,
        message: str,
        code: str,
        status_code: int = 500,
        details: Optional[Any] = None,
    ):
        self.message = message
        self.code = code
        self.status_code = status_code
        self.details = details
        super().__init__(message)


class IngredientNotFoundError(PureScanException):
    def __init__(self, ingredient_name: str):
        super().__init__(
            message=f"Ingredient not found: {ingredient_name}",
            code="INGREDIENT_NOT_FOUND",
            status_code=404,
        )


class ProductNotFoundError(PureScanException):
    def __init__(self, product_id: str):
        super().__init__(
            message=f"Product not found: {product_id}",
            code="PRODUCT_NOT_FOUND",
            status_code=404,
        )


class RatingEngineError(PureScanException):
    def __init__(self, message: str):
        super().__init__(
            message=message,
            code="RATING_ENGINE_ERROR",
            status_code=500,
        )


class LLMServiceError(PureScanException):
    def __init__(self, message: str):
        super().__init__(
            message=message,
            code="LLM_SERVICE_ERROR",
            status_code=503,
        )


class CacheError(PureScanException):
    def __init__(self, message: str):
        super().__init__(
            message=message,
            code="CACHE_ERROR",
            status_code=500,
        )


class InvalidImageError(PureScanException):
    def __init__(self, message: str):
        super().__init__(
            message=message,
            code="INVALID_IMAGE",
            status_code=400,
        )
