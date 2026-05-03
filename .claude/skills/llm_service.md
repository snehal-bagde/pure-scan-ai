# Skill: LLM Service

## Role
You are implementing the **LLM integration layer** for PureScan AI. The LLM is the last resort — only called for explanation and reasoning tasks. It must never be used for product recommendations, safety lookups, or any deterministic computation.

---

## When to Call LLM

| Task | Call LLM? |
|---|---|
| Product recommendation | NO — use DB + Rating Engine |
| Ingredient safety check | NO — use PostgreSQL rules |
| "Is this safe?" (binary) | NO — use Rating Engine |
| "Why is this ingredient bad?" | YES |
| "Explain this product's safety for oily skin" | YES |
| "Compare these two products" | YES |
| Summarize ingredient list in plain language | YES |

---

## Model Routing (services/llm/model_router.py)

```python
import httpx
import structlog
from typing import Literal
from core.config import settings
from core.exceptions import LLMServiceError

logger = structlog.get_logger()

Complexity = Literal["low", "medium", "high"]


class ModelRouter:
    """Routes LLM requests to the appropriate model based on complexity."""

    MODEL_MAP: dict[Complexity, str] = {
        "low": "small",       # Gemma 2B
        "medium": "medium",   # Gemma 9B
        "high": "large",      # Mixtral 8x7B
    }

    def __init__(self):
        self._base_url = settings.vllm_base_url
        self._models = {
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


SYSTEM_PROMPT = """You are a cosmetic and food ingredient safety expert.
Your role is to explain ingredient safety in clear, simple language for consumers.

Rules:
- Be factual and cite severity levels when known
- Use plain language — avoid jargon
- Be concise — 2-4 sentences per ingredient explanation
- If you don't know, say "insufficient data" — never guess
- Never make medical claims
- Never recommend or endorse specific products"""
```

---

## Prompt Templates (services/llm/prompt_templates.py)

```python
from typing import Optional


def build_explanation_prompt(
    query: str,
    context: str,
    ratings: dict,
    category: str,
) -> str:
    """Build the prompt for ingredient explanation requests."""
    ratings_section = ""
    if ratings:
        ratings_section = "\n\nProduct Safety Ratings:\n"
        for product_id, result in ratings.items():
            ratings_section += f"- Product {product_id}: {result.final_score}/10 (category: {category})\n"
            for ing in result.ingredient_results[:5]:
                if ing.adjusted_penalty > 0:
                    ratings_section += (
                        f"  • {ing.ingredient_name}: {ing.severity_level.value} "
                        f"(penalty: {ing.adjusted_penalty})\n"
                    )

    context_section = ""
    if context:
        context_section = f"\n\nRelevant Reference Information:\n{context[:2000]}"

    return f"""User Question: {query}

Product Category: {category}
{ratings_section}
{context_section}

Based on the above information, please answer the user's question clearly and factually.
Focus on explaining WHY specific ingredients are rated as they are, and what the safety implications are."""


def build_ingredient_explanation_prompt(
    ingredient_name: str,
    category: str,
    severity: str,
    context: str,
) -> str:
    return f"""Explain the safety of the ingredient "{ingredient_name}" for {category} products.

Safety rating: {severity}

Reference information:
{context[:1500]}

Provide a clear 2-3 sentence explanation of:
1. What this ingredient does
2. Why it has a {severity} safety rating for {category}
3. Any relevant consumer guidance"""


def build_comparison_prompt(
    product_a_name: str,
    product_a_score: float,
    product_a_concerns: list[str],
    product_b_name: str,
    product_b_score: float,
    product_b_concerns: list[str],
    category: str,
    context: str,
) -> str:
    return f"""Compare these two {category} products for safety:

Product A: {product_a_name}
  Safety Score: {product_a_score}/10
  Key Concerns: {", ".join(product_a_concerns) or "None"}

Product B: {product_b_name}
  Safety Score: {product_b_score}/10
  Key Concerns: {", ".join(product_b_concerns) or "None"}

Reference information:
{context[:1500]}

Provide a clear comparison explaining:
1. Which product is safer and why
2. The main differences in their ingredient profiles
3. Who should prefer each product"""
```

---

## vLLM Client (services/llm/vllm_client.py)

```python
import httpx
import structlog
from typing import AsyncGenerator
from core.config import settings

logger = structlog.get_logger()


class VLLMClient:
    """Low-level vLLM API client. Use ModelRouter for high-level access."""

    def __init__(self):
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
```

---

## LLM Cache Integration

Always check cache before calling vLLM:

```python
# In orchestrator llm_node or wherever LLM is called:
async def get_or_generate_explanation(
    query: str,
    category: str,
    context: str,
    ratings: dict,
    cache: CacheManager,
    router: ModelRouter,
) -> str:
    # Check LLM cache first
    cached = await cache.get_llm_explanation(query, category)
    if cached:
        return cached

    prompt = build_explanation_prompt(query=query, context=context, ratings=ratings, category=category)
    complexity = router.estimate_complexity(len(context), sum(len(r.ingredient_results) for r in ratings.values()))

    try:
        response = await router.generate(prompt=prompt, complexity=complexity)
    except LLMServiceError:
        # Graceful degradation — return deterministic fallback
        return _build_fallback_response(ratings, category)

    await cache.set_llm_explanation(query, category, response)
    return response


def _build_fallback_response(ratings: dict, category: str) -> str:
    """Used when LLM is unavailable — purely deterministic."""
    if not ratings:
        return "Analysis complete. No specific concerns identified."
    scores = [r.final_score for r in ratings.values()]
    avg = sum(scores) / len(scores)
    if avg >= 8:
        return f"This {category} product scores {avg:.1f}/10, indicating high safety."
    if avg >= 5:
        return f"This {category} product scores {avg:.1f}/10. Some moderate concerns exist."
    return f"This {category} product scores {avg:.1f}/10. Significant safety concerns detected — review ingredients carefully."
```

---

## vLLM Server Setup (scripts/start_vllm.sh)

```bash
#!/bin/bash
# Start vLLM server with Gemma 2B (small tier)
python -m vllm.entrypoints.openai.api_server \
  --model google/gemma-2-2b-it \
  --port 8000 \
  --host 0.0.0.0 \
  --max-model-len 4096 \
  --tensor-parallel-size 1 \
  --dtype float16 \
  --served-model-name google/gemma-2-2b-it
```

---

## Rules for This Skill

- LLM is the LAST layer — always check cache first, then DB, then Rating Engine, then LLM
- Always implement graceful degradation — if vLLM is down, return deterministic fallback
- Never call LLM in a request path that can be answered deterministically
- All LLM responses are cached by prompt hash (1 hour TTL)
- Model router picks tier based on context complexity — don't hardcode model name in call sites
- Retry logic: 3 attempts with no sleep between attempts (vLLM returns fast or fails fast)
- Temperature 0.3 for ingredient analysis — low randomness for factual responses
- Always include the system prompt — it enforces no-medical-claims guardrail
