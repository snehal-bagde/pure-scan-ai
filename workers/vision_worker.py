"""Vision Worker: Kafka consumer + MinIO download + LLaVA extraction + Redis status update.

Runs as a separate consumer group (vision-workers) in parallel with ocr-workers.
"""
import asyncio
import base64
import json
import structlog

from core.config import settings

logger = structlog.get_logger()


async def process_vision_job(job_id: str, object_name: str, category: str) -> None:
    """Download image, run LLaVA, normalize ingredients, update Redis job status."""
    from services.cache.redis_client import RedisClient
    from services.vision.minio_service import MinIOService
    from services.vision.llava_service import LLaVAService
    from services.vision.ingredient_normalizer import IngredientNormalizer

    redis = RedisClient()
    await redis.set(f"job:{job_id}:vision", {"status": "processing"}, ttl=3600)

    try:
        minio = MinIOService()
        image_bytes = await minio.download_image(object_name)
        image_b64 = base64.b64encode(image_bytes).decode()

        llava = LLaVAService()
        raw_text = await llava.extract_ingredients(image_b64)

        normalizer = IngredientNormalizer()
        names = normalizer.parse_ingredient_string(raw_text)
        
        # Resolve names to DB IDs
        from data.repositories.ingredient_repo import IngredientRepository
        from data.models.base import async_session_factory
        
        async with async_session_factory() as session:
            repo = IngredientRepository(session)
            ingredients = await repo.get_by_names(names)
            
            from services.decision_engine.engine import DecisionEngine
            from services.cache.redis_client import RedisClient as RC
            
            engine = DecisionEngine(session=session, redis=RC())
            
            analysis_result = await engine.handle_analysis_query(
                ingredient_text=raw_text,
                category=category,
            )

        await redis.set(
            f"job:{job_id}:vision",
            {
                "status": "completed",
                "result": analysis_result.model_dump() if hasattr(analysis_result, "model_dump") else analysis_result,
            },
            ttl=3600,
        )
        logger.info("vision_worker.done", job_id=job_id, score=analysis_result.rating_score)

    except Exception as e:
        logger.error("vision_worker.error", job_id=job_id, error=str(e))
        from services.cache.redis_client import RedisClient as RC
        r = RC()
        await r.set(
            f"job:{job_id}:vision",
            {"status": "failed", "error": str(e)},
            ttl=3600,
        )


async def run_vision_worker() -> None:
    from aiokafka import AIOKafkaConsumer

    consumer = AIOKafkaConsumer(
        settings.kafka_topic_image_analysis,
        bootstrap_servers=settings.kafka_bootstrap_servers,
        group_id="vision-workers",       # separate group — runs in parallel with ocr-workers
        auto_offset_reset="earliest",
    )
    await consumer.start()
    logger.info("vision_worker.started")

    try:
        async for msg in consumer:
            payload = json.loads(msg.value)
            await process_vision_job(
                job_id=payload["job_id"],
                object_name=payload["object_name"],
                category=payload["category"],
            )
    finally:
        await consumer.stop()


if __name__ == "__main__":
    asyncio.run(run_vision_worker())
