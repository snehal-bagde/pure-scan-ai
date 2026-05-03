"""MinIO service: upload and download product images for async analysis jobs."""
import io
import structlog
from minio import Minio

from core.config import settings
from core.exceptions import PureScanException

logger = structlog.get_logger()


class MinIOService:
    def __init__(self) -> None:
        self._client = Minio(
            endpoint=settings.minio_endpoint,
            access_key=settings.minio_access_key,
            secret_key=settings.minio_secret_key,
            secure=False,
        )
        self._bucket = settings.minio_bucket_images

    def ensure_bucket(self) -> None:
        if not self._client.bucket_exists(self._bucket):
            self._client.make_bucket(self._bucket)
            logger.info("minio.bucket_created", bucket=self._bucket)

    async def upload_image(self, job_id: str, image_bytes: bytes, filename: str) -> str:
        """Upload image to MinIO and return object path."""
        ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else "jpg"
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
        except Exception as e:
            logger.error("minio.upload_error", job_id=job_id, error=str(e))
            raise PureScanException(f"Storage upload failed: {e}", "STORAGE_ERROR", 500)

    async def download_image(self, object_name: str) -> bytes:
        """Download image bytes from MinIO."""
        try:
            response = self._client.get_object(self._bucket, object_name)
            return response.read()
        except Exception as e:
            logger.error("minio.download_error", object=object_name, error=str(e))
            raise PureScanException(f"Storage download failed: {e}", "STORAGE_ERROR", 500)
