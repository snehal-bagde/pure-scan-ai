"""Unit tests for LLM service: VLLMClient, ModelRouter, and prompt templates."""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from core.exceptions import LLMServiceError


# ─── VLLMClient Tests ────────────────────────────────────────────────────────

class TestVLLMClient:
    @pytest.mark.asyncio
    @patch("services.llm.vllm_client.httpx.AsyncClient")
    async def test_chat_completion_success(self, mock_client_cls):
        from services.llm.vllm_client import VLLMClient

        mock_resp = MagicMock()
        mock_resp.json.return_value = {
            "choices": [{"message": {"content": "This is safe."}}],
            "usage": {"completion_tokens": 10},
        }
        mock_resp.raise_for_status = MagicMock()

        mock_client = AsyncMock()
        mock_client.post.return_value = mock_resp
        mock_client_cls.return_value.__aenter__.return_value = mock_client

        client = VLLMClient()
        result = await client.chat_completion(
            model="google/gemma-2-2b-it",
            messages=[{"role": "user", "content": "Is sodium safe?"}],
        )

        assert result["choices"][0]["message"]["content"] == "This is safe."

    @pytest.mark.asyncio
    @patch("services.llm.vllm_client.httpx.AsyncClient")
    async def test_health_returns_true(self, mock_client_cls):
        from services.llm.vllm_client import VLLMClient

        mock_resp = MagicMock()
        mock_resp.status_code = 200

        mock_client = AsyncMock()
        mock_client.get.return_value = mock_resp
        mock_client_cls.return_value.__aenter__.return_value = mock_client

        client = VLLMClient()
        result = await client.health()
        assert result is True

    @pytest.mark.asyncio
    @patch("services.llm.vllm_client.httpx.AsyncClient")
    async def test_health_returns_false_on_exception(self, mock_client_cls):
        from services.llm.vllm_client import VLLMClient

        mock_client_cls.return_value.__aenter__.side_effect = Exception("Connection refused")

        client = VLLMClient()
        result = await client.health()
        assert result is False


# ─── ModelRouter Tests ────────────────────────────────────────────────────────

class TestModelRouter:
    def test_estimate_complexity_low(self):
        from services.llm.model_router import ModelRouter
        router = ModelRouter()
        assert router.estimate_complexity(context_length=100, num_ingredients=2) == "low"

    def test_estimate_complexity_medium(self):
        from services.llm.model_router import ModelRouter
        router = ModelRouter()
        assert router.estimate_complexity(context_length=1000, num_ingredients=8) == "medium"

    def test_estimate_complexity_high(self):
        from services.llm.model_router import ModelRouter
        router = ModelRouter()
        assert router.estimate_complexity(context_length=5000, num_ingredients=20) == "high"

    @pytest.mark.asyncio
    @patch("services.llm.model_router.httpx.AsyncClient")
    async def test_generate_success(self, mock_client_cls):
        from services.llm.model_router import ModelRouter

        mock_resp = MagicMock()
        mock_resp.json.return_value = {
            "choices": [{"message": {"content": "  This ingredient is safe.  "}}],
            "usage": {"completion_tokens": 12},
        }
        mock_resp.raise_for_status = MagicMock()

        mock_client = AsyncMock()
        mock_client.post.return_value = mock_resp
        mock_client_cls.return_value.__aenter__.return_value = mock_client

        router = ModelRouter()
        result = await router.generate(prompt="Why is water safe?", complexity="low")
        assert result == "This ingredient is safe."

    @pytest.mark.asyncio
    @patch("services.llm.model_router.httpx.AsyncClient")
    async def test_generate_raises_llm_error_after_retries(self, mock_client_cls):
        from services.llm.model_router import ModelRouter
        import httpx

        mock_client = AsyncMock()
        mock_resp = MagicMock()
        mock_resp.status_code = 503
        mock_client.post.side_effect = httpx.HTTPStatusError(
            "Service Unavailable", request=MagicMock(), response=mock_resp
        )
        mock_client_cls.return_value.__aenter__.return_value = mock_client

        router = ModelRouter()
        with pytest.raises(LLMServiceError, match="vLLM returned"):
            await router.generate(prompt="test", complexity="low")


# ─── Prompt Template Tests ────────────────────────────────────────────────────

class TestPromptTemplates:
    def test_build_explanation_prompt_includes_query(self):
        from services.llm.prompt_templates import build_explanation_prompt
        prompt = build_explanation_prompt(
            query="Why is oxybenzone bad?",
            context="Oxybenzone is a UV filter...",
            ratings={},
            category="cosmetic_leave_on",
        )
        assert "Why is oxybenzone bad?" in prompt
        assert "cosmetic_leave_on" in prompt

    def test_build_ingredient_explanation_prompt(self):
        from services.llm.prompt_templates import build_ingredient_explanation_prompt
        prompt = build_ingredient_explanation_prompt(
            ingredient_name="Sodium Lauryl Sulfate",
            category="cosmetic_wash_off",
            severity="moderate",
            context="SLS is a surfactant...",
        )
        assert "Sodium Lauryl Sulfate" in prompt
        assert "moderate" in prompt
        assert "cosmetic_wash_off" in prompt

    def test_build_comparison_prompt(self):
        from services.llm.prompt_templates import build_comparison_prompt
        prompt = build_comparison_prompt(
            product_a_name="Product Alpha",
            product_a_score=8.5,
            product_a_concerns=["fragrance"],
            product_b_name="Product Beta",
            product_b_score=5.0,
            product_b_concerns=["parabens", "SLS"],
            category="cosmetic_leave_on",
            context="Reference context...",
        )
        assert "Product Alpha" in prompt
        assert "Product Beta" in prompt
        assert "8.5/10" in prompt
        assert "5.0/10" in prompt
        assert "parabens" in prompt
