"""Qdrant async client for ingredient vector storage and similarity search."""
from typing import List
import structlog
from core.config import settings

logger = structlog.get_logger()

COLLECTION_NAME = "ingredients"
VECTOR_SIZE = 1024  # BGE-M3 output dimension


class QdrantIngredientClient:
    def __init__(self) -> None:
        from qdrant_client import AsyncQdrantClient
        self._client = AsyncQdrantClient(
            host=settings.qdrant_host,
            port=settings.qdrant_port,
        )

    async def ensure_collection(self) -> None:
        from qdrant_client.models import VectorParams, Distance
        collections = await self._client.get_collections()
        names = [c.name for c in collections.collections]
        if COLLECTION_NAME not in names:
            await self._client.create_collection(
                collection_name=COLLECTION_NAME,
                vectors_config=VectorParams(size=VECTOR_SIZE, distance=Distance.COSINE),
            )
            logger.info("qdrant.collection_created", name=COLLECTION_NAME)

    async def upsert(self, ingredient_id: str, embedding: List[float], payload: dict) -> None:
        from qdrant_client.models import PointStruct
        point = PointStruct(id=ingredient_id, vector=embedding, payload=payload)
        await self._client.upsert(collection_name=COLLECTION_NAME, points=[point])

    async def search(self, query_embedding: List[float], top_k: int = 10) -> List[dict]:
        results = await self._client.search(
            collection_name=COLLECTION_NAME,
            query_vector=query_embedding,
            limit=top_k,
            with_payload=True,
        )
        return [
            {"score": r.score, "payload": r.payload, "id": r.id}
            for r in results
        ]
