import structlog
import uuid
from typing import Optional

from services.decision_engine.engine import DecisionEngine
from services.vision.ocr_service import OCRService
from services.cache.redis_client import RedisClient
from api.schemas.request_schemas import AnalyzeTextRequest
from api.schemas.response_schemas import AnalysisResponse, JobStatusResponse
from core.exceptions import ProductNotFoundError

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
        self, image_bytes: bytes, filename: str, category: str, product_name: Optional[str]
    ) -> JobStatusResponse:
        job_id = str(uuid.uuid4())
        # Store job metadata in Redis with TTL
        await self._redis.set(
            f"job:{job_id}",
            {"status": "pending", "category": category, "product_name": product_name},
            ttl=3600,
        )
        # Upload to MinIO + publish to Kafka
        from workers.ocr_worker import publish_image_job
        await publish_image_job(job_id=job_id, image_bytes=image_bytes, filename=filename, category=category)
        return JobStatusResponse(job_id=job_id, status="pending")

    async def get_job_status(self, job_id: str) -> JobStatusResponse:
        job = await self._redis.get(f"job:{job_id}")
        if not job:
            raise ProductNotFoundError(job_id)
        return JobStatusResponse(job_id=job_id, **job)
