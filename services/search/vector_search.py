"""Standalone vector search using Qdrant + BGE-M3."""
from typing import List
import structlog

from data.vector.qdrant_client import QdrantIngredientClient
from services.search.embeddings import embed_query

logger = structlog.get_logger()


class VectorSearch:
    def __init__(self) -> None:
        self._client = QdrantIngredientClient()

    async def search(self, query: str, top_k: int = 10) -> List[dict]:
        embedding = embed_query(query)
        results = await self._client.search(embedding, top_k=top_k)
        logger.info("vector_search", query=query[:50], results=len(results))
        return results
