"""Unit tests for Phase 11 Multimodal Pipeline components."""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch


# ─── OCRService ───────────────────────────────────────────────────────────────

class TestOCRService:
    @pytest.mark.asyncio
    async def test_extract_text_stub_returns_empty_when_paddle_missing(self):
        """When PaddleOCR is not installed, extract_text returns empty string gracefully."""
        from services.vision.ocr_service import OCRService
        import services.vision.ocr_service as ocr_module

        # Force stub mode
        ocr_module._ocr = None
        with patch.dict("sys.modules", {"paddleocr": None}):
            service = OCRService()
            result = await service.extract_text(b"fake_image_bytes")
            assert result == ""


# ─── LLaVAService ────────────────────────────────────────────────────────────

class TestLLaVAService:
    @pytest.mark.asyncio
    @patch("services.vision.llava_service.httpx.AsyncClient")
    async def test_extract_ingredients_success(self, mock_client_cls):
        from services.vision.llava_service import LLaVAService

        mock_resp = MagicMock()
        mock_resp.json.return_value = {
            "choices": [{"message": {"content": "water, glycerin, sodium lauryl sulfate"}}]
        }
        mock_resp.raise_for_status = MagicMock()
        mock_client = AsyncMock()
        mock_client.post.return_value = mock_resp
        mock_client_cls.return_value.__aenter__.return_value = mock_client

        service = LLaVAService()
        result = await service.extract_ingredients("base64_image_data")
        assert "water" in result
        assert "glycerin" in result


# ─── MinIOService ─────────────────────────────────────────────────────────────

class TestMinIOService:
    @patch("services.vision.minio_service.Minio")
    def test_upload_image_returns_object_path(self, mock_minio_cls):
        import asyncio
        from services.vision.minio_service import MinIOService

        mock_minio = MagicMock()
        mock_minio.put_object = MagicMock()
        mock_minio_cls.return_value = mock_minio

        service = MinIOService()
        result = asyncio.run(
            service.upload_image("job-123", b"fake_bytes", "label.jpg")
        )

        assert result == "jobs/job-123/original.jpg"
        mock_minio.put_object.assert_called_once()

    @patch("services.vision.minio_service.Minio")
    def test_upload_image_raises_on_minio_error(self, mock_minio_cls):
        import asyncio
        from services.vision.minio_service import MinIOService
        from core.exceptions import PureScanException

        mock_minio = MagicMock()
        mock_minio.put_object.side_effect = Exception("connection refused")
        mock_minio_cls.return_value = mock_minio

        service = MinIOService()
        with pytest.raises(PureScanException) as exc_info:
            asyncio.run(
                service.upload_image("job-456", b"bytes", "label.png")
            )
        assert exc_info.value.code == "STORAGE_ERROR"


# ─── OCR Worker (publish side) ────────────────────────────────────────────────

class TestOCRWorkerPublish:
    @pytest.mark.asyncio
    @patch("aiokafka.AIOKafkaProducer")
    @patch("services.vision.minio_service.MinIOService")
    async def test_publish_image_job_uploads_and_publishes(self, mock_minio_cls, mock_producer_cls):
        from workers.ocr_worker import publish_image_job

        mock_minio = AsyncMock()
        mock_minio.upload_image.return_value = "jobs/job-1/original.jpg"
        mock_minio_cls.return_value = mock_minio

        mock_producer = AsyncMock()
        mock_producer_cls.return_value = mock_producer

        await publish_image_job(
            job_id="job-1",
            image_bytes=b"test_bytes",
            filename="label.jpg",
            category="cosmetic_leave_on",
        )

        mock_minio.upload_image.assert_called_once_with("job-1", b"test_bytes", "label.jpg")
        mock_producer.start.assert_called_once()
        mock_producer.send_and_wait.assert_called_once()
        mock_producer.stop.assert_called_once()


# ─── Vision Worker (process side) ─────────────────────────────────────────────

class TestVisionWorkerProcess:
    @pytest.mark.asyncio
    @patch("services.cache.redis_client.RedisClient")
    @patch("services.vision.minio_service.MinIOService")
    @patch("services.vision.llava_service.LLaVAService")
    @patch("services.vision.ingredient_normalizer.IngredientNormalizer")
    async def test_process_vision_job_success(self, mock_norm_cls, mock_llava_cls, mock_minio_cls, mock_redis_cls):
        from workers.vision_worker import process_vision_job

        mock_redis = AsyncMock()
        mock_redis_cls.return_value = mock_redis
        mock_minio = AsyncMock()
        mock_minio.download_image.return_value = b"fake_image_bytes"
        mock_minio_cls.return_value = mock_minio
        mock_llava = AsyncMock()
        mock_llava.extract_ingredients.return_value = "water, glycerin"
        mock_llava_cls.return_value = mock_llava
        mock_norm = AsyncMock()
        mock_norm.parse_ingredient_string.return_value = ["water", "glycerin"]
        mock_norm.resolve_aliases.return_value = ["water", "glycerin"]
        mock_norm_cls.return_value = mock_norm

        await process_vision_job("job-2", "jobs/job-2/original.jpg", "cosmetic_wash_off")

        set_calls = mock_redis.set.call_args_list
        final_call = set_calls[-1]
        assert final_call[0][1]["status"] == "completed"
        assert "water" in final_call[0][1]["ingredient_list"]
