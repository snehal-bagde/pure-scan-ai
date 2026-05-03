"""Model router: selects the right vLLM model tier and handles retry/graceful degradation."""
import structlog
import httpx
from typing import Literal

from core.config import settings
from core.exceptions import LLMServiceError

logger = structlog.get_logger()

Complexity = Literal["low", "medium", "high"]

SYSTEM_PROMPT = """You are a cosmetic and food ingredient safety expert.
Your role is to explain ingredient safety in clear, simple language for consumers.

Rules:
- Be factual and cite severity levels when known
- Use plain language — avoid jargon
- Be concise — 2-4 sentences per ingredient explanation
- If you don't know, say "insufficient data" — never guess
- Never make medical claims
- Never recommend or endorse specific products"""


class ModelRouter:
    """Routes LLM requests to the appropriate model based on complexity."""

    MODEL_MAP: dict[Complexity, str] = {
        "low": "small",      # Gemma 2B
        "medium": "medium",  # Gemma 9B
        "high": "large",     # Mixtral 8x7B
    }

    def __init__(self) -> None:
        self._base_url = settings.vllm_base_url
        self._models: dict[str, str] = {
            "small": settings.vllm_model_small,
            "medium": settings.vllm_model_medium,
            "large": settings.vllm_model_large,
        }
        self._timeout = httpx.Timeout(30.0, read=120.0)

    async def generate(
        self,
        prompt: str,
        complexity: Complexity = "medium",
        max_tokens: int = 512,
        temperature: float = 0.3,
    ) -> str:
        model_key = self.MODEL_MAP[complexity]
        model_name = self._models[model_key]

        logger.info("llm.request", complexity=complexity, model=model_name, prompt_len=len(prompt))

        payload = {
            "model": model_name,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
            "max_tokens": max_tokens,
            "temperature": temperature,
        }

        for attempt in range(3):
            try:
                async with httpx.AsyncClient(timeout=self._timeout) as client:
                    resp = await client.post(f"{self._base_url}/chat/completions", json=payload)
                    resp.raise_for_status()
                    data = resp.json()
                    response_text = data["choices"][0]["message"]["content"].strip()
                    logger.info("llm.response", model=model_name, tokens=data["usage"]["completion_tokens"])
                    return response_text

            except httpx.HTTPStatusError as e:
                logger.warning("llm.http_error", attempt=attempt, status=e.response.status_code)
                if attempt == 2:
                    raise LLMServiceError(f"vLLM returned {e.response.status_code}")
            except httpx.TimeoutException:
                logger.warning("llm.timeout", attempt=attempt, model=model_name)
                if attempt == 2:
                    raise LLMServiceError("LLM request timed out after 3 attempts")
            except Exception as e:
                logger.error("llm.unexpected_error", error=str(e))
                raise LLMServiceError(str(e))

        raise LLMServiceError("LLM failed after all retries")

    def estimate_complexity(self, context_length: int, num_ingredients: int) -> Complexity:
        """Heuristic to pick model tier based on task complexity."""
        if context_length < 500 and num_ingredients <= 3:
            return "low"
        if context_length < 2000 and num_ingredients <= 10:
            return "medium"
        return "high"
