"""OCR Worker: Kafka consumer + MinIO download + PaddleOCR + publish job result to Redis.

Also exposes publish_image_job() for the API to call when submitting image analysis.
"""
import asyncio
import json
import structlog

from core.config import settings

logger = structlog.get_logger()


# ── Publisher (called from AnalysisController) ───────────────────────────────

async def publish_image_job(
    job_id: str,
    image_bytes: bytes,
    filename: str,
    category: str,
) -> None:
    """Upload image to MinIO, then publish job event to Kafka."""
    from services.vision.minio_service import MinIOService
    minio = MinIOService()
    object_name = await minio.upload_image(job_id, image_bytes, filename)

    message = {
        "job_id": job_id,
        "object_name": object_name,
        "category": category,
        "filename": filename,
    }

    from aiokafka import AIOKafkaProducer
    producer = AIOKafkaProducer(bootstrap_servers=settings.kafka_bootstrap_servers)
    await producer.start()
    try:
        await producer.send_and_wait(
            settings.kafka_topic_image_analysis,
            value=json.dumps(message).encode(),
            key=job_id.encode(),
        )
        logger.info("kafka.published", job_id=job_id, topic=settings.kafka_topic_image_analysis)
    finally:
        await producer.stop()


# ── Consumer (runs as a long-lived worker process) ────────────────────────────

async def process_ocr_job(job_id: str, object_name: str, category: str) -> None:
    """Download image, run OCR, normalize ingredients, update Redis job status."""
    from services.cache.redis_client import RedisClient
    from services.vision.minio_service import MinIOService
    from services.vision.ocr_service import OCRService
    from services.vision.ingredient_normalizer import IngredientNormalizer

    redis = RedisClient()
    await redis.set(f"job:{job_id}", {"status": "processing"}, ttl=3600)

    try:
        minio = MinIOService()
        image_bytes = await minio.download_image(object_name)

        ocr_service = OCRService()
        raw_text = await ocr_service.extract_text(image_bytes)

        normalizer = IngredientNormalizer()
        ingredient_names = normalizer.parse_ingredient_string(raw_text)
        
        # Resolve names to DB IDs
        from data.repositories.ingredient_repo import IngredientRepository
        from data.models.base import async_session_factory
        
        async with async_session_factory() as session:
            repo = IngredientRepository(session)
            ingredients = await repo.get_by_names(ingredient_names)
            ingredient_ids = [str(i.id) for i in ingredients]
            
            from services.decision_engine.engine import DecisionEngine
            from services.cache.redis_client import RedisClient
            
            engine = DecisionEngine(session=session, redis=RedisClient())
            
            analysis_result = await engine.handle_analysis_query(
                ingredient_text=raw_text,
                category=category,
            )

        await redis.set(
            f"job:{job_id}",
            {
                "status": "completed",
                "result": analysis_result.model_dump() if hasattr(analysis_result, "model_dump") else analysis_result,
            },
            ttl=3600,
        )
        logger.info("ocr_worker.done", job_id=job_id, score=analysis_result.rating_score)

    except Exception as e:
        logger.error("ocr_worker.error", job_id=job_id, error=str(e))
        from services.cache.redis_client import RedisClient as RC
        r = RC()
        await r.set(f"job:{job_id}", {"status": "failed", "error": str(e)}, ttl=3600)


async def run_ocr_worker() -> None:
    from aiokafka import AIOKafkaConsumer

    consumer = AIOKafkaConsumer(
        settings.kafka_topic_image_analysis,
        bootstrap_servers=settings.kafka_bootstrap_servers,
        group_id="ocr-workers",
        auto_offset_reset="earliest",
    )
    await consumer.start()
    logger.info("ocr_worker.started")

    try:
        async for msg in consumer:
            payload = json.loads(msg.value)
            await process_ocr_job(
                job_id=payload["job_id"],
                object_name=payload["object_name"],
                category=payload["category"],
            )
    finally:
        await consumer.stop()


if __name__ == "__main__":
    asyncio.run(run_ocr_worker())
