# Skill: API Service Generator

## Role
You are a senior FastAPI architect. Generate the complete API layer for PureScan AI. API routes must never contain business logic — they delegate to controllers which call services.

---

## Architecture Rule

```
Route Handler → Controller → Service (Decision Engine / Orchestrator / Cache)
                           ↓
                    Response Schema
```

Routes: request parsing + validation only
Controllers: orchestrate service calls, handle errors
Services: all business logic

---

## Request Schemas (api/schemas/request_schemas.py)

```python
from pydantic import BaseModel, Field, field_validator
from typing import Optional
from core.constants import Category


class RecommendationRequest(BaseModel):
    category: Category
    limit: int = Field(default=5, ge=1, le=20)
    filters: dict = Field(default_factory=dict)


class AnalyzeTextRequest(BaseModel):
    ingredient_text: str = Field(..., min_length=3, max_length=10000)
    category: Category
    product_name: Optional[str] = None

    @field_validator("ingredient_text")
    @classmethod
    def strip_whitespace(cls, v: str) -> str:
        return v.strip()


class AnalyzeImageRequest(BaseModel):
    category: Category
    product_name: Optional[str] = None
```

---

## Response Schemas (api/schemas/response_schemas.py)

```python
from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime


class IngredientSummary(BaseModel):
    id: str
    name: str
    severity_level: str
    penalty: float
    notes: Optional[str] = None


class ProductRating(BaseModel):
    product_id: str
    product_name: str
    brand: Optional[str]
    category: str
    rating_score: float
    top_concerns: List[IngredientSummary]


class RecommendationResponse(BaseModel):
    category: str
    products: List[ProductRating]
    cached: bool = False
    generated_at: datetime


class AnalysisResponse(BaseModel):
    product_name: Optional[str]
    category: str
    rating_score: float
    ingredients: List[IngredientSummary]
    explanation: Optional[str] = None   # LLM output only if requested
    job_id: Optional[str] = None        # present for async image jobs


class JobStatusResponse(BaseModel):
    job_id: str
    status: str   # pending | processing | completed | failed
    result: Optional[AnalysisResponse] = None
    error: Optional[str] = None


class ErrorResponse(BaseModel):
    error: str
    code: str
    details: Optional[dict] = None
```

---

## Route: Recommendations (api/routes/recommendations.py)

```python
from fastapi import APIRouter, Depends
from api.schemas.request_schemas import RecommendationRequest
from api.schemas.response_schemas import RecommendationResponse
from api.controllers.recommendation_controller import RecommendationController
from api.dependencies import get_recommendation_controller

router = APIRouter(tags=["recommendations"])


@router.get("/recommendations", response_model=RecommendationResponse)
async def get_recommendations(
    category: str,
    limit: int = 5,
    controller: RecommendationController = Depends(get_recommendation_controller),
) -> RecommendationResponse:
    return await controller.get_recommendations(category=category, limit=limit)
```

---

## Route: Analyze Text (api/routes/analyze_text.py)

```python
from fastapi import APIRouter, Depends
from api.schemas.request_schemas import AnalyzeTextRequest
from api.schemas.response_schemas import AnalysisResponse
from api.controllers.analysis_controller import AnalysisController
from api.dependencies import get_analysis_controller

router = APIRouter(tags=["analysis"])


@router.post("/analyze/text", response_model=AnalysisResponse)
async def analyze_text(
    request: AnalyzeTextRequest,
    controller: AnalysisController = Depends(get_analysis_controller),
) -> AnalysisResponse:
    return await controller.analyze_text(request)
```

---

## Route: Analyze Image (api/routes/analyze_image.py)

```python
from fastapi import APIRouter, Depends, UploadFile, File, Form, HTTPException
from fastapi.responses import JSONResponse
from api.schemas.response_schemas import JobStatusResponse
from api.controllers.analysis_controller import AnalysisController
from api.dependencies import get_analysis_controller
from core.config import settings
from core.constants import Category

router = APIRouter(tags=["analysis"])


@router.post("/analyze/image", response_model=JobStatusResponse, status_code=202)
async def analyze_image(
    file: UploadFile = File(...),
    category: Category = Form(...),
    product_name: str = Form(None),
    controller: AnalysisController = Depends(get_analysis_controller),
) -> JobStatusResponse:
    if file.content_type not in ("image/jpeg", "image/png", "image/webp"):
        raise HTTPException(status_code=415, detail="Unsupported image format")

    content = await file.read()
    if len(content) > settings.max_upload_size_mb * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Image exceeds size limit")

    return await controller.submit_image_analysis(
        image_bytes=content,
        filename=file.filename,
        category=category,
        product_name=product_name,
    )


@router.get("/jobs/{job_id}", response_model=JobStatusResponse)
async def get_job_status(
    job_id: str,
    controller: AnalysisController = Depends(get_analysis_controller),
) -> JobStatusResponse:
    return await controller.get_job_status(job_id)
```

---

## Controller: Recommendations (api/controllers/recommendation_controller.py)

```python
import structlog
from services.decision_engine.engine import DecisionEngine
from api.schemas.response_schemas import RecommendationResponse

logger = structlog.get_logger()


class RecommendationController:
    def __init__(self, decision_engine: DecisionEngine):
        self._engine = decision_engine

    async def get_recommendations(self, category: str, limit: int) -> RecommendationResponse:
        logger.info("get_recommendations", category=category, limit=limit)
        return await self._engine.handle_recommendation_query(
            category=category,
            limit=limit,
        )
```

---

## Controller: Analysis (api/controllers/analysis_controller.py)

```python
import structlog
from services.decision_engine.engine import DecisionEngine
from services.vision.ocr_service import OCRService
from services.cache.redis_client import RedisClient
from api.schemas.request_schemas import AnalyzeTextRequest
from api.schemas.response_schemas import AnalysisResponse, JobStatusResponse
import uuid

logger = structlog.get_logger()


class AnalysisController:
    def __init__(self, decision_engine: DecisionEngine, redis: RedisClient):
        self._engine = decision_engine
        self._redis = redis

    async def analyze_text(self, request: AnalyzeTextRequest) -> AnalysisResponse:
        logger.info("analyze_text", category=request.category)
        return await self._engine.handle_analysis_query(
            ingredient_text=request.ingredient_text,
            category=request.category,
            product_name=request.product_name,
        )

    async def submit_image_analysis(
        self, image_bytes: bytes, filename: str, category: str, product_name: str | None
    ) -> JobStatusResponse:
        job_id = str(uuid.uuid4())
        # Store job metadata in Redis with TTL
        await self._redis.set_json(
            f"job:{job_id}",
            {"status": "pending", "category": category, "product_name": product_name},
            ttl=3600,
        )
        # Publish to Kafka (handled by infra layer)
        from workers.ocr_worker import publish_image_job
        await publish_image_job(job_id=job_id, image_bytes=image_bytes, filename=filename, category=category)
        return JobStatusResponse(job_id=job_id, status="pending")

    async def get_job_status(self, job_id: str) -> JobStatusResponse:
        job = await self._redis.get_json(f"job:{job_id}")
        if not job:
            from core.exceptions import ProductNotFoundError
            raise ProductNotFoundError(job_id)
        return JobStatusResponse(job_id=job_id, **job)
```

---

## Dependency Injection (api/dependencies.py)

```python
from functools import lru_cache
from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession
from data.models.base import async_session_factory
from services.decision_engine.engine import DecisionEngine
from services.cache.redis_client import RedisClient
from api.controllers.recommendation_controller import RecommendationController
from api.controllers.analysis_controller import AnalysisController
from core.config import settings


async def get_db_session() -> AsyncSession:
    async with async_session_factory() as session:
        yield session


async def get_redis() -> RedisClient:
    return RedisClient(url=settings.redis_url)


async def get_decision_engine(
    session: AsyncSession = Depends(get_db_session),
    redis: RedisClient = Depends(get_redis),
) -> DecisionEngine:
    return DecisionEngine(session=session, redis=redis)


async def get_recommendation_controller(
    engine: DecisionEngine = Depends(get_decision_engine),
) -> RecommendationController:
    return RecommendationController(decision_engine=engine)


async def get_analysis_controller(
    engine: DecisionEngine = Depends(get_decision_engine),
    redis: RedisClient = Depends(get_redis),
) -> AnalysisController:
    return AnalysisController(decision_engine=engine, redis=redis)
```

---

## Middleware: Correlation ID (api/middlewares/logging_middleware.py)

```python
import uuid
import time
import structlog
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

logger = structlog.get_logger()


class CorrelationIdMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        correlation_id = request.headers.get("X-Correlation-ID", str(uuid.uuid4()))
        structlog.contextvars.bind_contextvars(correlation_id=correlation_id)

        start = time.perf_counter()
        response = await call_next(request)
        duration_ms = round((time.perf_counter() - start) * 1000, 2)

        logger.info(
            "request",
            method=request.method,
            path=request.url.path,
            status=response.status_code,
            duration_ms=duration_ms,
        )

        response.headers["X-Correlation-ID"] = correlation_id
        structlog.contextvars.unbind_contextvars("correlation_id")
        return response
```

---

## Rules for This Skill

- Routes: only parse/validate — zero logic
- Controllers: orchestrate calls, translate exceptions to HTTP errors
- All models use Pydantic v2 with field validators
- Always include `cached: bool` in recommendation responses
- Image upload returns 202 + job_id immediately (never block)
- All error responses must follow `{"error": "...", "code": "...", "details": {}}` format
