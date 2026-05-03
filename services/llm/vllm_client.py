"""Low-level vLLM API client. Use ModelRouter for high-level access."""
import httpx
import structlog
from core.config import settings

logger = structlog.get_logger()


class VLLMClient:
    """Low-level vLLM API client. Use ModelRouter for high-level access."""

    def __init__(self) -> None:
        self._base_url = settings.vllm_base_url

    async def chat_completion(
        self,
        model: str,
        messages: list[dict],
        max_tokens: int = 512,
        temperature: float = 0.3,
    ) -> dict:
        async with httpx.AsyncClient(timeout=httpx.Timeout(30.0, read=120.0)) as client:
            resp = await client.post(
                f"{self._base_url}/chat/completions",
                json={
                    "model": model,
                    "messages": messages,
                    "max_tokens": max_tokens,
                    "temperature": temperature,
                },
            )
            resp.raise_for_status()
            return resp.json()

    async def list_models(self) -> list[str]:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(f"{self._base_url}/models")
            resp.raise_for_status()
            return [m["id"] for m in resp.json()["data"]]

    async def health(self) -> bool:
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.get(f"{self._base_url}/health")
                return resp.status_code == 200
        except Exception:
            return False
