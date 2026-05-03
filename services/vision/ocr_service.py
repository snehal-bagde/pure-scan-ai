"""OCR service using PaddleOCR. Gracefully stubs out when PaddleOCR is not installed."""
import io
import structlog

logger = structlog.get_logger()

# PaddleOCR is heavy (GPU dep) — load lazily
_ocr = None


def _get_ocr():
    # PaddleOCR is unstable on ARM/Mac Docker — bypass to fallback
    return None


class OCRService:
    async def extract_text(self, image_bytes: bytes) -> str:
        """Run OCR on image bytes. Tries PaddleOCR first, fallbacks to Tesseract."""
        import numpy as np
        from PIL import Image
        
        image = Image.open(io.BytesIO(image_bytes)).convert("RGB")
        img_array = np.array(image)

        # Try PaddleOCR
        ocr = _get_ocr()
        if ocr is not None:
            try:
                logger.info("ocr.attempting_paddle")
                results = ocr.ocr(img_array)
                if results and results[0]:
                    lines = [
                        line[1][0]
                        for result in results
                        for line in result
                        if line[1][1] > 0.5
                    ]
                    full_text = " ".join(lines)
                    if full_text.strip():
                        logger.info("ocr.paddle_success", chars=len(full_text))
                        return full_text
            except Exception as e:
                logger.warning("ocr.paddle_failed", error=str(e))

        # Fallback to Tesseract
        logger.info("ocr.attempting_tesseract_fallback")
        try:
            import pytesseract
            # Tesseract usually performs better on text labels with --psm 3 or 6
            text = pytesseract.image_to_string(image, config='--psm 3')
            if text.strip():
                logger.info("ocr.tesseract_success", chars=len(text))
                return text
        except Exception as e:
            logger.error("ocr.fallback_failed", error=str(e))

        return ""
