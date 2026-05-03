"""Unit tests for Hybrid RAG: embeddings, Neo4j client, Qdrant client, HybridRAG."""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch


# ─── Embeddings ───────────────────────────────────────────────────────────────

class TestEmbeddings:
    def test_embed_query_returns_list_of_floats(self):
        from services.search.embeddings import embed_query
        result = embed_query("sodium lauryl sulfate")
        assert isinstance(result, list)
        assert len(result) == 1024
        assert all(isinstance(v, float) for v in result)

    def test_embed_documents_returns_list_of_embeddings(self):
        from services.search.embeddings import embed_documents
        result = embed_documents(["water", "glycerin"])
        assert len(result) == 2
        assert len(result[0]) == 1024

    def test_rerank_returns_top_k(self):
        from services.search.embeddings import rerank
        passages = ["Water is safe.", "Parabens are controversial.", "SLS strips oils."]
        result = rerank(query="is SLS safe?", passages=passages, top_k=2)
        assert len(result) == 2
        assert all(isinstance(score, float) for score, _ in result)


# ─── Neo4j Client ─────────────────────────────────────────────────────────────

class TestNeo4jClient:
    @pytest.mark.asyncio
    @patch("neo4j.AsyncGraphDatabase")
    async def test_resolve_alias_found(self, mock_gdb):
        from data.graph.neo4j_client import Neo4jClient

        mock_record = {"canonical_name": "Sodium Lauryl Sulfate"}
        mock_result = AsyncMock()
        mock_result.single = AsyncMock(return_value=mock_record)
        mock_session = AsyncMock()
        mock_session.run = AsyncMock(return_value=mock_result)
        mock_session.__aenter__ = AsyncMock(return_value=mock_session)
        mock_session.__aexit__ = AsyncMock(return_value=False)

        mock_driver = MagicMock()
        mock_driver.session.return_value = mock_session
        mock_gdb.driver.return_value = mock_driver

        client = Neo4jClient()
        result = await client.resolve_alias("SLS")
        assert result == "Sodium Lauryl Sulfate"

    @pytest.mark.asyncio
    @patch("neo4j.AsyncGraphDatabase")
    async def test_resolve_alias_not_found_returns_none(self, mock_gdb):
        from data.graph.neo4j_client import Neo4jClient

        mock_result = AsyncMock()
        mock_result.single = AsyncMock(return_value=None)
        mock_session = AsyncMock()
        mock_session.run = AsyncMock(return_value=mock_result)
        mock_session.__aenter__ = AsyncMock(return_value=mock_session)
        mock_session.__aexit__ = AsyncMock(return_value=False)

        mock_driver = MagicMock()
        mock_driver.session.return_value = mock_session
        mock_gdb.driver.return_value = mock_driver

        client = Neo4jClient()
        result = await client.resolve_alias("unknown_ingredient_xyz")
        assert result is None


# ─── Qdrant Client ────────────────────────────────────────────────────────────

class TestQdrantClient:
    @pytest.mark.asyncio
    @patch("qdrant_client.AsyncQdrantClient")
    async def test_search_returns_results(self, mock_qdrant_cls):
        from data.vector.qdrant_client import QdrantIngredientClient

        mock_result = MagicMock()
        mock_result.score = 0.95
        mock_result.id = "abc-123"
        mock_result.payload = {"name": "Water", "description": "Solvent"}

        mock_qdrant = AsyncMock()
        mock_qdrant.search.return_value = [mock_result]
        mock_qdrant_cls.return_value = mock_qdrant

        client = QdrantIngredientClient()
        results = await client.search(query_embedding=[0.0] * 1024, top_k=3)

        assert len(results) == 1
        assert results[0]["score"] == 0.95
        assert results[0]["payload"]["name"] == "Water"


# ─── HybridRAG ────────────────────────────────────────────────────────────────

class TestHybridRAG:
    @pytest.mark.asyncio
    async def test_retrieve_returns_empty_when_all_sources_fail(self):
        from services.search.hybrid_rag import HybridRAG

        rag = HybridRAG(session=None)
        # Without a session and with Neo4j/Qdrant not running,
        # all sources will raise exceptions and be caught gracefully.
        rag._neo4j = AsyncMock()
        rag._neo4j.get_related_ingredients = AsyncMock(side_effect=Exception("Neo4j down"))
        rag._qdrant = AsyncMock()
        rag._qdrant.search = AsyncMock(side_effect=Exception("Qdrant down"))

        result = await rag.retrieve(query="SLS", category="cosmetic_wash_off", top_k=5)
        assert result == []

    @pytest.mark.asyncio
    async def test_retrieve_uses_graph_and_vector_results(self):
        from services.search.hybrid_rag import HybridRAG

        rag = HybridRAG(session=None)
        rag._neo4j = AsyncMock()
        rag._neo4j.get_related_ingredients = AsyncMock(
            return_value=[{"name": "Lauryl Alcohol", "effect": "precursor"}]
        )

        mock_qdrant_result = {"score": 0.9, "id": "1", "payload": {"name": "SLS", "description": "Surfactant", "severity": "moderate"}}
        rag._qdrant = AsyncMock()
        rag._qdrant.search = AsyncMock(return_value=[mock_qdrant_result])

        result = await rag.retrieve(query="SLS", category="cosmetic_wash_off", top_k=5)
        assert len(result) > 0
        assert any("SLS" in chunk or "Lauryl Alcohol" in chunk for chunk in result)
