# Skill: Project Bootstrap Generator

## Role
You are a senior AI backend architect. Generate the **complete production-ready monorepo scaffold** for PureScan AI.

---

## What to Generate

When this skill is invoked, produce:
1. Full annotated folder structure
2. All `__init__.py` files with module exports
3. `requirements.txt` with pinned versions
4. `.env.example` with all variables
5. All SQLAlchemy models
6. Alembic migration setup
7. `docker-compose.yml` for local dev
8. `README.md` with setup steps

---

## Folder Structure (Exact — Do Not Deviate)

```
pure-scan-ai/
│
├── api/
│   ├── __init__.py
│   ├── main.py                         # FastAPI app factory + lifespan
│   ├── dependencies.py                 # Shared DI: db session, redis, settings
│   ├── routes/
│   │   ├── __init__.py
│   │   ├── recommendations.py          # GET /api/v1/recommendations
│   │   ├── analyze_text.py             # POST /api/v1/analyze/text
│   │   └── analyze_image.py            # POST /api/v1/analyze/image
│   ├── controllers/
│   │   ├── __init__.py
│   │   ├── recommendation_controller.py
│   │   └── analysis_controller.py
│   ├── schemas/
│   │   ├── __init__.py
│   │   ├── request_schemas.py
│   │   └── response_schemas.py
│   └── middlewares/
│       ├── __init__.py
│       ├── logging_middleware.py
│       └── rate_limit_middleware.py
│
├── services/
│   ├── decision_engine/
│   │   ├── __init__.py
│   │   └── engine.py
│   ├── orchestrator/
│   │   ├── __init__.py
│   │   ├── graph.py
│   │   ├── state.py
│   │   └── nodes/
│   │       ├── __init__.py
│   │       ├── intent_node.py
│   │       ├── fetch_node.py
│   │       ├── rating_node.py
│   │       ├── retrieval_node.py
│   │       └── llm_node.py
│   ├── rating_engine/
│   │   ├── __init__.py
│   │   ├── engine.py
│   │   ├── rules.py
│   │   └── models.py
│   ├── search/
│   │   ├── __init__.py
│   │   ├── hybrid_rag.py
│   │   ├── vector_search.py
│   │   └── graph_search.py
│   ├── vision/
│   │   ├── __init__.py
│   │   ├── ocr_service.py
│   │   └── llava_service.py
│   ├── llm/
│   │   ├── __init__.py
│   │   ├── vllm_client.py
│   │   ├── prompt_templates.py
│   │   └── model_router.py
│   └── cache/
│       ├── __init__.py
│       ├── redis_client.py
│       ├── key_builder.py
│       └── query_normalizer.py
│
├── data/
│   ├── models/
│   │   ├── __init__.py
│   │   ├── base.py
│   │   ├── ingredient.py
│   │   ├── product.py
│   │   └── product_ingredient.py
│   ├── repositories/
│   │   ├── __init__.py
│   │   ├── base_repo.py
│   │   ├── ingredient_repo.py
│   │   └── product_repo.py
│   ├── vector/
│   │   ├── __init__.py
│   │   └── qdrant_client.py
│   └── graph/
│       ├── __init__.py
│       └── neo4j_client.py
│
├── workers/
│   ├── __init__.py
│   ├── ocr_worker.py
│   ├── vision_worker.py
│   └── analytics_worker.py
│
├── core/
│   ├── __init__.py
│   ├── config.py                       # pydantic-settings Settings class
│   ├── exceptions.py                   # Custom exception hierarchy
│   ├── logging.py                      # structlog setup
│   └── constants.py                    # Enums, severity map, category list
│
├── infra/
│   ├── docker-compose.yml
│   ├── docker-compose.dev.yml
│   ├── Dockerfile.api
│   ├── Dockerfile.worker
│   ├── k8s/
│   │   ├── namespace.yaml
│   │   ├── api-deployment.yaml
│   │   ├── worker-deployment.yaml
│   │   ├── redis.yaml
│   │   ├── kafka.yaml
│   │   └── minio.yaml
│   └── monitoring/
│       ├── prometheus.yml
│       └── grafana-dashboard.json
│
├── migrations/
│   ├── env.py
│   ├── script.py.mako
│   └── versions/
│
├── scripts/
│   ├── seed_data.py
│   ├── download_models.py
│   └── precompute_ratings.py
│
├── tests/
│   ├── conftest.py
│   ├── unit/
│   │   ├── test_rating_engine.py
│   │   ├── test_cache_keys.py
│   │   └── test_decision_engine.py
│   └── integration/
│       ├── test_api.py
│       └── test_db.py
│
├── .env.example
├── .env                                # gitignored
├── requirements.txt
├── requirements-dev.txt
├── alembic.ini
├── pyproject.toml
└── README.md
```

---

## requirements.txt (Pinned)

```txt
# API
fastapi==0.115.0
uvicorn[standard]==0.30.6
pydantic==2.9.2
pydantic-settings==2.5.2
python-multipart==0.0.9

# Database
sqlalchemy==2.0.36
asyncpg==0.30.0
alembic==1.13.3

# Cache
redis[hiredis]==5.2.0

# Kafka
aiokafka==0.11.0

# Object Storage
minio==7.2.10

# Vector DB
qdrant-client==1.12.0

# Graph DB
neo4j==5.26.0

# AI / ML
vllm==0.6.3
paddlepaddle==2.6.2
paddleocr==2.8.1
FlagEmbedding==1.3.2
torch==2.4.1
transformers==4.46.0

# LangGraph
langgraph==0.2.40
langchain-core==0.3.15

# HTTP client
httpx==0.27.2

# Logging / Observability
structlog==24.4.0
prometheus-fastapi-instrumentator==7.0.0
opentelemetry-sdk==1.27.0
opentelemetry-instrumentation-fastapi==0.48b0

# Utilities
python-jose[cryptography]==3.3.0
passlib[bcrypt]==1.7.4
python-dotenv==1.0.1
ujson==5.10.0
```

---

## core/config.py

```python
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import AnyUrl
from typing import List


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", case_sensitive=False)

    # App
    app_env: str = "development"
    log_level: str = "INFO"
    cors_origins: List[str] = ["http://localhost:3000"]
    max_upload_size_mb: int = 10

    # PostgreSQL
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/purescan"

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # Qdrant
    qdrant_host: str = "localhost"
    qdrant_port: int = 6333

    # Neo4j
    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = "password"

    # Kafka
    kafka_bootstrap_servers: str = "localhost:9092"
    kafka_topic_image_analysis: str = "image_analysis_queue"
    kafka_topic_analysis_ready: str = "analysis_ready_queue"

    # MinIO
    minio_endpoint: str = "localhost:9000"
    minio_access_key: str = "minioadmin"
    minio_secret_key: str = "minioadmin"
    minio_bucket_images: str = "product-images"

    # vLLM
    vllm_base_url: str = "http://localhost:8000/v1"
    vllm_model_small: str = "google/gemma-2-2b-it"
    vllm_model_medium: str = "google/gemma-2-9b-it"
    vllm_model_large: str = "mistralai/Mixtral-8x7B-Instruct-v0.1"

    # BGE
    bge_embedding_model: str = "BAAI/bge-m3"
    bge_reranker_model: str = "BAAI/bge-reranker-v2-m3"


settings = Settings()
```

---

## core/exceptions.py

```python
from typing import Optional, Any


class PureScanException(Exception):
    def __init__(self, message: str, code: str, status_code: int = 500, details: Optional[Any] = None):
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
        super().__init__(message=message, code="RATING_ENGINE_ERROR", status_code=500)


class LLMServiceError(PureScanException):
    def __init__(self, message: str):
        super().__init__(message=message, code="LLM_SERVICE_ERROR", status_code=503)


class CacheError(PureScanException):
    def __init__(self, message: str):
        super().__init__(message=message, code="CACHE_ERROR", status_code=500)


class InvalidImageError(PureScanException):
    def __init__(self, message: str):
        super().__init__(message=message, code="INVALID_IMAGE", status_code=400)
```

---

## core/constants.py

```python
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


SEVERITY_PENALTY_MAP: dict[SeverityLevel, float] = {
    SeverityLevel.SAFE: 0.0,
    SeverityLevel.MILD: 1.0,
    SeverityLevel.MODERATE: 2.0,
    SeverityLevel.SEVERE: 4.0,
}

WASH_OFF_PENALTY_MULTIPLIER = 0.5
BELOW_SAFE_LIMIT_MULTIPLIER = 0.25
SEVERE_OVERRIDE_CAP = 4.0
BASE_SCORE = 10.0
MIN_SCORE = 1.0
```

---

## api/main.py

```python
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import structlog

from core.config import settings
from core.exceptions import PureScanException
from core.logging import configure_logging
from api.routes import recommendations, analyze_text, analyze_image
from api.middlewares.logging_middleware import CorrelationIdMiddleware

configure_logging()
logger = structlog.get_logger()


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("startup", env=settings.app_env)
    yield
    logger.info("shutdown")


app = FastAPI(
    title="PureScan AI",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(CorrelationIdMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(recommendations.router, prefix="/api/v1")
app.include_router(analyze_text.router, prefix="/api/v1")
app.include_router(analyze_image.router, prefix="/api/v1")


@app.exception_handler(PureScanException)
async def purescan_exception_handler(request: Request, exc: PureScanException):
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": exc.message, "code": exc.code, "details": exc.details},
    )


@app.get("/health")
async def health():
    return {"status": "ok"}
```

---

## .env.example

```env
# App
APP_ENV=development
LOG_LEVEL=INFO
CORS_ORIGINS=["http://localhost:3000"]
MAX_UPLOAD_SIZE_MB=10

# PostgreSQL
DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/purescan

# Redis
REDIS_URL=redis://localhost:6379/0

# Qdrant
QDRANT_HOST=localhost
QDRANT_PORT=6333

# Neo4j
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=password

# Kafka
KAFKA_BOOTSTRAP_SERVERS=localhost:9092
KAFKA_TOPIC_IMAGE_ANALYSIS=image_analysis_queue
KAFKA_TOPIC_ANALYSIS_READY=analysis_ready_queue

# MinIO
MINIO_ENDPOINT=localhost:9000
MINIO_ACCESS_KEY=minioadmin
MINIO_SECRET_KEY=minioadmin
MINIO_BUCKET_IMAGES=product-images

# vLLM
VLLM_BASE_URL=http://localhost:8000/v1
VLLM_MODEL_SMALL=google/gemma-2-2b-it
VLLM_MODEL_MEDIUM=google/gemma-2-9b-it
VLLM_MODEL_LARGE=mistralai/Mixtral-8x7B-Instruct-v0.1

# BGE
BGE_EMBEDDING_MODEL=BAAI/bge-m3
BGE_RERANKER_MODEL=BAAI/bge-reranker-v2-m3
```

---

## Constraints

- No placeholder/stub code — every module must be functional
- All models must use SQLAlchemy 2.0 async style
- All config via Settings class — no os.environ direct access
- All exceptions via custom hierarchy — no bare Exception raises
- Include at least 5 seed ingredients per category in seed_data.py
