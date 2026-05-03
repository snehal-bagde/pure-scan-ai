"""Unit tests for LangGraph orchestrator nodes and state."""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch


# ─── GraphState ───────────────────────────────────────────────────────────────

def make_state(**overrides) -> dict:
    base = {
        "query": "why is SLS bad?",
        "intent": "",
        "category": "cosmetic_wash_off",
        "needs_explanation": False,
        "product_ids": [],
        "ingredient_list": [],
        "ratings": {},
        "retrieved_context": "",
        "llm_response": "",
        "error": None,
        "cache_hit": False,
        "metadata": {"session": MagicMock(), "limit": 5},
    }
    base.update(overrides)
    return base


# ─── intent_node ─────────────────────────────────────────────────────────────

class TestIntentNode:
    def test_explanation_intent_on_why_query(self):
        from services.orchestrator.nodes.intent_node import intent_node
        state = make_state(query="why is SLS bad?")
        result = intent_node(state)
        assert result["intent"] == "explanation"
        assert result["needs_explanation"] is True

    def test_recommendation_intent(self):
        from services.orchestrator.nodes.intent_node import intent_node
        state = make_state(query="best sunscreen for oily skin")
        result = intent_node(state)
        assert result["intent"] == "recommendation"

    def test_comparison_intent(self):
        from services.orchestrator.nodes.intent_node import intent_node
        state = make_state(query="compare product A vs product B")
        result = intent_node(state)
        assert result["intent"] == "comparison"
        assert result["needs_explanation"] is True

    def test_analysis_intent_no_explanation_keywords(self):
        from services.orchestrator.nodes.intent_node import intent_node
        state = make_state(query="sodium chloride, water, glycerin")
        result = intent_node(state)
        assert result["intent"] == "analysis"
        assert result["needs_explanation"] is False


# ─── fetch_node ──────────────────────────────────────────────────────────────

class TestFetchNode:
    @pytest.mark.asyncio
    async def test_skip_on_error(self):
        from services.orchestrator.nodes.fetch_node import fetch_node
        state = make_state(error="prior_error")
        result = await fetch_node(state)
        assert result["error"] == "prior_error"

    @pytest.mark.asyncio
    @patch("data.repositories.product_repo.ProductRepository")
    async def test_recommendation_fetches_products(self, mock_repo_cls):
        from services.orchestrator.nodes.fetch_node import fetch_node

        mock_product = MagicMock()
        mock_product.id = "abc-123"
        mock_repo = AsyncMock()
        mock_repo.get_top_by_category.return_value = [mock_product]
        mock_repo_cls.return_value = mock_repo

        state = make_state(intent="recommendation")
        result = await fetch_node(state)

        assert result["product_ids"] == ["abc-123"]
        assert result["error"] is None


# ─── rating_node ─────────────────────────────────────────────────────────────

class TestRatingNode:
    @pytest.mark.asyncio
    async def test_skip_if_no_product_ids(self):
        from services.orchestrator.nodes.rating_node import rating_node
        state = make_state(product_ids=[])
        result = await rating_node(state)
        assert result["ratings"] == {}

    @pytest.mark.asyncio
    async def test_skip_on_error(self):
        from services.orchestrator.nodes.rating_node import rating_node
        state = make_state(product_ids=["p1"], error="prior_error")
        result = await rating_node(state)
        assert result["error"] == "prior_error"
        assert result["ratings"] == {}


# ─── retrieval_node ──────────────────────────────────────────────────────────

class TestRetrievalNode:
    @pytest.mark.asyncio
    async def test_skip_on_error(self):
        from services.orchestrator.nodes.retrieval_node import retrieval_node
        state = make_state(error="prior_error")
        result = await retrieval_node(state)
        assert result["error"] == "prior_error"

    @pytest.mark.asyncio
    @patch("services.search.hybrid_rag.HybridRAG")
    async def test_retrieves_context(self, mock_rag_cls):
        from services.orchestrator.nodes.retrieval_node import retrieval_node

        mock_rag = AsyncMock()
        mock_rag.retrieve.return_value = ["SLS is a surfactant.", "SLS causes irritation."]
        mock_rag_cls.return_value = mock_rag

        state = make_state(query="why is SLS bad?", category="cosmetic_wash_off")
        result = await retrieval_node(state)

        assert "SLS is a surfactant." in result["retrieved_context"]
        assert result["error"] is None


# ─── llm_node ────────────────────────────────────────────────────────────────

class TestLLMNode:
    @pytest.mark.asyncio
    async def test_returns_empty_on_error(self):
        from services.orchestrator.nodes.llm_node import llm_node
        state = make_state(error="retrieval_failed")
        result = await llm_node(state)
        assert result["llm_response"] == ""

    @pytest.mark.asyncio
    @patch("services.orchestrator.nodes.llm_node._router")
    async def test_generates_response(self, mock_router):
        from services.orchestrator.nodes.llm_node import llm_node

        mock_router.generate = AsyncMock(return_value="SLS is a harsh surfactant.")

        state = make_state(
            query="why is SLS bad?",
            retrieved_context="SLS strips skin oils.",
            metadata={"session": MagicMock(), "limit": 5, "complexity": "medium"},
        )
        result = await llm_node(state)
        assert result["llm_response"] == "SLS is a harsh surfactant."
        assert result["error"] is None


# ─── Graph Routing ────────────────────────────────────────────────────────────

class TestGraphRouting:
    def test_needs_explanation_returns_retrieval(self):
        from services.orchestrator.graph import needs_explanation
        state = make_state(needs_explanation=True)
        assert needs_explanation(state) == "retrieval"

    def test_needs_explanation_returns_end(self):
        from services.orchestrator.graph import needs_explanation
        state = make_state(needs_explanation=False)
        assert needs_explanation(state) == "end"

    def test_error_routes_to_end(self):
        from services.orchestrator.graph import needs_explanation
        state = make_state(needs_explanation=True, error="something failed")
        assert needs_explanation(state) == "end"
