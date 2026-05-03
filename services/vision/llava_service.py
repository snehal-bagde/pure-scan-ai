"""LLaVA vision service: extracts ingredient lists from product images via vLLM."""
import base64
import httpx
import structlog

from core.config import settings

logger = structlog.get_logger()

LLAVA_PROMPT = """You are analyzing a product label image.
Extract ONLY the ingredients list as a comma-separated list.
If no ingredients are visible, return an empty string.
Do not include any other text, just the ingredients list."""


class LLaVAService:
    def __init__(self) -> None:
        self._base_url = settings.vllm_base_url

    async def extract_ingredients(self, image_base64: str) -> str:
        """Use LLaVA via vLLM to extract ingredients from a product image."""
        payload = {
            "model": "llava-hf/llava-1.5-7b-hf",
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:image/jpeg;base64,{image_base64}"},
                        },
                        {"type": "text", "text": LLAVA_PROMPT},
                    ],
                }
            ],
            "max_tokens": 500,
            "temperature": 0.0,
        }

        async with httpx.AsyncClient(timeout=httpx.Timeout(30.0, read=120.0)) as client:
            resp = await client.post(f"{self._base_url}/chat/completions", json=payload)
            resp.raise_for_status()
            data = resp.json()
            text = data["choices"][0]["message"]["content"].strip()
            logger.info("llava.extracted", chars=len(text))
            return text
