"""Hybrid RAG: combines PostgreSQL exact match, Neo4j graph lookup,
Qdrant semantic search, and BGE reranking into a single context list."""
from typing import List, Optional
import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from data.graph.neo4j_client import Neo4jClient
from data.vector.qdrant_client import QdrantIngredientClient
from services.search.embeddings import embed_query, rerank

logger = structlog.get_logger()


class HybridRAG:
    def __init__(self, session: Optional[AsyncSession] = None) -> None:
        self._neo4j = Neo4jClient()
        self._qdrant = QdrantIngredientClient()
        self._session = session

    async def retrieve(self, query: str, category: str, top_k: int = 5) -> List[str]:
        """
        Returns a list of context strings ordered by relevance to the query.
        Sources: PostgreSQL → Neo4j → Qdrant → BGE Reranker.
        """
        all_passages: List[str] = []

        # ── Step 1: SQL — exact ingredient lookup by name fragment ────────────
        if self._session:
            try:
                from data.repositories.ingredient_repo import IngredientRepository
                repo = IngredientRepository(self._session)
                sql_results = await repo.search_by_name_fragment(query, limit=5)
                for ing in sql_results:
                    passage = (
                        f"Ingredient: {ing.name}\n"
                        f"Simple: {ing.description_simple}\n"
                        f"Scientific: {ing.description_scientific}"
                    )
                    all_passages.append(passage)
                logger.info("rag.sql_results", count=len(sql_results))
            except Exception as e:
                logger.warning("rag.sql_error", error=str(e))

        # ── Step 2: Neo4j — related ingredient interactions ───────────────────
        try:
            graph_results = await self._neo4j.get_related_ingredients(query)
            for gr in graph_results:
                all_passages.append(f"Related ingredient: {gr['name']} — {gr['effect']}")
            logger.info("rag.graph_results", count=len(graph_results))
        except Exception as e:
            logger.warning("rag.neo4j_error", error=str(e))

        # ── Step 3: Qdrant — semantic vector search ───────────────────────────
        try:
            query_embedding = embed_query(f"ingredient safety {category}: {query}")
            vector_results = await self._qdrant.search(query_embedding, top_k=10)
            for vr in vector_results:
                p = vr["payload"]
                all_passages.append(
                    f"Ingredient: {p.get('name', '')}\n"
                    f"{p.get('description', '')}\n"
                    f"Safety ({category}): {p.get('severity', 'unknown')}"
                )
            logger.info("rag.vector_results", count=len(vector_results))
        except Exception as e:
            logger.warning("rag.qdrant_error", error=str(e))

        if not all_passages:
            return []

        # ── Step 4: BGE Reranker — merge + rerank by relevance ───────────────
        reranked = rerank(query=query, passages=all_passages, top_k=top_k)
        final = [passage for _, passage in reranked]
        logger.info("rag.final_context", chunks=len(final))
        return final
