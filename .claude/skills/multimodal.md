# Skill: Multimodal Pipeline

## Role
You are implementing the **async image-based ingredient analysis pipeline** for PureScan AI. All image processing is asynchronous via Kafka. The API returns a `job_id` immediately (202) and consumers process in the background.

---

## Pipeline Flow

```
POST /analyze/image
        │
        ├─ validate file (type, size)
        ├─ upload to MinIO
        ├─ publish job to Kafka topic: image_analysis_queue
        └─ return {job_id, status: "pending"}    ← 202 Accepted

                          ┌─────────────────────────────────┐
Kafka Consumer:           │                                 │
  ocr_worker.py     ──►  PaddleOCR ──► raw text            │
  vision_worker.py  ──►  LLaVA     ──► structured JSON     │
                          └────────────┬────────────────────┘
                                       │
                              normalize_ingredients()
                                       │
                              publish to analysis_ready_queue
                                       │
                              update Redis job status
                                       │
                              LangGraph picks up → rating + explanation
```

---

## MinIO Upload Service (services/vision/minio_service.py)

```python
import io
from minio import Minio
from minio.error import S3Error
import structlog
from core.config import settings
from core.exceptions import PureScanException

logger = structlog.get_logger()


class MinIOService:
    def __init__(self):
        self._client = Minio(
            endpoint=settings.minio_endpoint,
            access_key=settings.minio_access_key,
            secret_key=settings.minio_secret_key,
            secure=False,
        )
        self._bucket = settings.minio_bucket_images

    async def upload_image(self, job_id: str, image_bytes: bytes, filename: str) -> str:
        """Upload image and return object path."""
        ext = filename.rsplit(".", 1)[-1].lower()
        object_name = f"jobs/{job_id}/original.{ext}"

        try:
            self._client.put_object(
                bucket_name=self._bucket,
                object_name=object_name,
                data=io.BytesIO(image_bytes),
                length=len(image_bytes),
                content_type=f"image/{ext}",
            )
            logger.info("minio.upload", job_id=job_id, object=object_name, size=len(image_bytes))
            return object_name
        except S3Error as e:
            logger.error("minio.upload_error", job_id=job_id, error=str(e))
            raise PureScanException(f"Storage upload failed: {e}", "STORAGE_ERROR", 500)

    async def download_image(self, object_name: str) -> bytes:
        """Download image bytes from MinIO."""
        response = self._client.get_object(self._bucket, object_name)
        return response.read()

    def ensure_bucket(self):
        if not self._client.bucket_exists(self._bucket):
            self._client.make_bucket(self._bucket)
            logger.info("minio.bucket_created", bucket=self._bucket)
```

---

## Kafka Publisher (workers/ocr_worker.py — publish side)

```python
import json
import uuid
from aiokafka import AIOKafkaProducer
from core.config import settings
import structlog

logger = structlog.get_logger()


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
```

---

## OCR Worker (workers/ocr_worker.py — consumer side)

```python
import json
import asyncio
from aiokafka import AIOKafkaConsumer
from services.vision.ocr_service import OCRService
from services.vision.ingredient_normalizer import IngredientNormalizer
from services.cache.redis_client import RedisClient
from core.config import settings
import structlog

logger = structlog.get_logger()

ocr_service = OCRService()
normalizer = IngredientNormalizer()


async def run_ocr_worker():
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
            job_id = payload["job_id"]
            object_name = payload["object_name"]
            category = payload["category"]

            logger.info("ocr_worker.processing", job_id=job_id)
            await process_ocr_job(job_id, object_name, category)
    finally:
        await consumer.stop()


async def process_ocr_job(job_id: str, object_name: str, category: str):
    redis = RedisClient(url=settings.redis_url)
    await redis.set_json(f"job:{job_id}", {"status": "processing"}, ttl=3600)

    try:
        from services.vision.minio_service import MinIOService
        minio = MinIOService()
        image_bytes = await minio.download_image(object_name)

        raw_text = await ocr_service.extract_text(image_bytes)
        ingredient_names = normalizer.parse_ingredient_string(raw_text)
        canonical_names = await normalizer.resolve_aliases(ingredient_names)

        await redis.set_json(
            f"job:{job_id}",
            {
                "status": "completed",
                "ingredient_list": canonical_names,
                "category": category,
            },
            ttl=3600,
        )

        logger.info("ocr_worker.done", job_id=job_id, ingredients=len(canonical_names))

    except Exception as e:
        logger.error("ocr_worker.error", job_id=job_id, error=str(e))
        await redis.set_json(f"job:{job_id}", {"status": "failed", "error": str(e)}, ttl=3600)
```

---

## OCR Service (services/vision/ocr_service.py)

```python
import io
from paddleocr import PaddleOCR
import structlog

logger = structlog.get_logger()

_ocr = PaddleOCR(use_angle_cls=True, lang="en", show_log=False)


class OCRService:
    async def extract_text(self, image_bytes: bytes) -> str:
        """Run PaddleOCR on image bytes and return concatenated text."""
        import numpy as np
        from PIL import Image

        image = Image.open(io.BytesIO(image_bytes)).convert("RGB")
        img_array = np.array(image)

        results = _ocr.ocr(img_array, cls=True)
        if not results or not results[0]:
            return ""

        lines = [line[1][0] for result in results for line in result if line[1][1] > 0.5]
        full_text = " ".join(lines)

        logger.info("ocr.extracted", chars=len(full_text))
        return full_text
```

---

## LLaVA Vision Service (services/vision/llava_service.py)

```python
import httpx
import structlog
from core.config import settings

logger = structlog.get_logger()

LLAVA_PROMPT = """You are analyzing a product label image.
Extract ONLY the ingredients list as a comma-separated list.
If no ingredients are visible, return an empty string.
Do not include any other text, just the ingredients list."""


class LLaVAService:
    def __init__(self):
        self._base_url = settings.vllm_base_url

    async def extract_ingredients(self, image_base64: str) -> str:
        """Use LLaVA via vLLM to extract ingredients from product image."""
        payload = {
            "model": "llava-hf/llava-1.5-7b-hf",
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{image_base64}"}},
                        {"type": "text", "text": LLAVA_PROMPT},
                    ],
                }
            ],
            "max_tokens": 500,
            "temperature": 0.0,
        }

        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(f"{self._base_url}/chat/completions", json=payload)
            resp.raise_for_status()
            data = resp.json()
            return data["choices"][0]["message"]["content"].strip()
```

---

## Ingredient Normalizer (services/vision/ingredient_normalizer.py)

```python
import re
from typing import List
import structlog

logger = structlog.get_logger()

_SEPARATORS = re.compile(r"[,;/\n\r•·]+")
_PARENS = re.compile(r"\([^)]*\)")
_NON_ALPHA = re.compile(r"[^a-z0-9\s\-]")


class IngredientNormalizer:
    def parse_ingredient_string(self, raw_text: str) -> List[str]:
        """Split raw OCR/LLaVA text into individual ingredient tokens."""
        # Strip parenthetical notes: "Water (Aqua)" → "Water"
        text = _PARENS.sub("", raw_text)
        tokens = _SEPARATORS.split(text)
        cleaned = []
        for token in tokens:
            t = token.strip().lower()
            t = _NON_ALPHA.sub("", t).strip()
            if len(t) >= 2:
                cleaned.append(t)
        logger.info("normalizer.parsed", count=len(cleaned))
        return cleaned

    async def resolve_aliases(self, ingredient_names: List[str]) -> List[str]:
        """Resolve ingredient aliases via Neo4j. Falls back to original name if not found."""
        from data.graph.neo4j_client import Neo4jClient
        client = Neo4jClient()
        canonical = []
        for name in ingredient_names:
            resolved = await client.resolve_alias(name)
            canonical.append(resolved or name)
        return canonical
```

---

## Vision Worker (workers/vision_worker.py)

```python
import json
import base64
import asyncio
from aiokafka import AIOKafkaConsumer
from services.vision.llava_service import LLaVAService
from services.vision.ingredient_normalizer import IngredientNormalizer
from services.cache.redis_client import RedisClient
from core.config import settings
import structlog

logger = structlog.get_logger()

llava = LLaVAService()
normalizer = IngredientNormalizer()


async def run_vision_worker():
    consumer = AIOKafkaConsumer(
        settings.kafka_topic_image_analysis,
        bootstrap_servers=settings.kafka_bootstrap_servers,
        group_id="vision-workers",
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


async def process_vision_job(job_id: str, object_name: str, category: str):
    redis = RedisClient(url=settings.redis_url)
    try:
        from services.vision.minio_service import MinIOService
        minio = MinIOService()
        image_bytes = await minio.download_image(object_name)
        image_b64 = base64.b64encode(image_bytes).decode()

        raw_text = await llava.extract_ingredients(image_b64)
        names = normalizer.parse_ingredient_string(raw_text)
        canonical = await normalizer.resolve_aliases(names)

        await redis.set_json(
            f"job:{job_id}:vision",
            {"ingredient_list": canonical, "category": category},
            ttl=3600,
        )
        logger.info("vision_worker.done", job_id=job_id, ingredients=len(canonical))
    except Exception as e:
        logger.error("vision_worker.error", job_id=job_id, error=str(e))
        await redis.set_json(f"job:{job_id}:vision", {"status": "failed", "error": str(e)}, ttl=3600)
```

---

## Rules for This Skill

- All image analysis is ASYNC — API never waits for OCR/LLaVA
- MinIO is the single source of truth for image bytes
- OCR worker and Vision worker run in PARALLEL (different consumer groups on same topic)
- Alias resolution always goes through Neo4j before rating
- Job status is persisted in Redis with TTL
- If both OCR and LLaVA produce results, merge and deduplicate ingredient lists
- Always return job_id on image upload — never the analysis result directly
