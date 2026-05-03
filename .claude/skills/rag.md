# Skill: Hybrid RAG System

## Role
You are implementing the **Hybrid Retrieval-Augmented Generation system** for PureScan AI. This layer combines structured SQL data, graph-based alias resolution, and semantic vector search to produce the best possible context for LLM explanations.

---

## Retrieval Flow

```
Query
  │
  ├─ Step 1: PostgreSQL  ── exact ingredient/product match by name/ID
  │                           └─ returns: ingredient facts, safety data
  │
  ├─ Step 2: Neo4j       ── alias resolution
  │                           └─ returns: canonical ingredient names from synonyms/INCI
  │
  ├─ Step 3: Qdrant      ── semantic similarity search (BGE-M3 embeddings)
  │                           └─ returns: top-K semantically similar ingredient docs
  │
  └─ Step 4: BGE Reranker ── merge all results → rerank by relevance to query
                              └─ returns: top-K ordered context chunks
```

---

## Neo4j Graph Schema

### Nodes
- `Ingredient {id, name, inci_name, cas_number}`
- `Alias {value}` — brand names, common names, alternate spellings

### Relationships
- `(Alias)-[:ALIAS_OF]->(Ingredient)`
- `(Ingredient)-[:INTERACTS_WITH {effect}]->(Ingredient)`
- `(Ingredient)-[:BELONGS_TO]->(Category {name})`

### Cypher: Alias Resolution
```cypher
MATCH (a:Alias {value: $alias})-[:ALIAS_OF]->(i:Ingredient)
RETURN i.name AS canonical_name, i.id AS ingredient_id
LIMIT 1
```

### Cypher: Related Ingredients
```cypher
MATCH (i:Ingredient {name: $name})-[:INTERACTS_WITH]->(related:Ingredient)
RETURN related.name AS name, rel.effect AS effect
LIMIT 10
```

---

## Neo4j Client (data/graph/neo4j_client.py)

```python
from neo4j import AsyncGraphDatabase
from typing import Optional, List
import structlog
from core.config import settings

logger = structlog.get_logger()


class Neo4jClient:
    def __init__(self):
        self._driver = AsyncGraphDatabase.driver(
            settings.neo4j_uri,
            auth=(settings.neo4j_user, settings.neo4j_password),
        )

    async def close(self):
        await self._driver.close()

    async def resolve_alias(self, alias: str) -> Optional[str]:
        """Return canonical ingredient name for an alias, or None if not found."""
        async with self._driver.session() as session:
            result = await session.run(
                """
                MATCH (a:Alias {value: toLower($alias)})-[:ALIAS_OF]->(i:Ingredient)
                RETURN i.name AS canonical_name
                LIMIT 1
                """,
                alias=alias.lower(),
            )
            record = await result.single()
            if record:
                return record["canonical_name"]

            # Fallback: try partial match on ingredient name
            result2 = await session.run(
                """
                MATCH (i:Ingredient)
                WHERE toLower(i.name) CONTAINS toLower($name)
                RETURN i.name AS canonical_name
                LIMIT 1
                """,
                name=alias,
            )
            record2 = await result2.single()
            return record2["canonical_name"] if record2 else None

    async def get_related_ingredients(self, ingredient_name: str) -> List[dict]:
        async with self._driver.session() as session:
            result = await session.run(
                """
                MATCH (i:Ingredient {name: $name})-[rel:INTERACTS_WITH]->(related:Ingredient)
                RETURN related.name AS name, rel.effect AS effect
                LIMIT 10
                """,
                name=ingredient_name,
            )
            return [dict(r) async for r in result]
```

---

## Qdrant Vector Client (data/vector/qdrant_client.py)

```python
from qdrant_client import AsyncQdrantClient
from qdrant_client.models import Distance, VectorParams, PointStruct, SearchRequest
from typing import List
import structlog
from core.config import settings

logger = structlog.get_logger()

COLLECTION_NAME = "ingredients"
VECTOR_SIZE = 1024  # BGE-M3 output dimension


class QdrantIngredientClient:
    def __init__(self):
        self._client = AsyncQdrantClient(
            host=settings.qdrant_host,
            port=settings.qdrant_port,
        )

    async def ensure_collection(self):
        collections = await self._client.get_collections()
        names = [c.name for c in collections.collections]
        if COLLECTION_NAME not in names:
            await self._client.create_collection(
                collection_name=COLLECTION_NAME,
                vectors_config=VectorParams(size=VECTOR_SIZE, distance=Distance.COSINE),
            )
            logger.info("qdrant.collection_created", name=COLLECTION_NAME)

    async def upsert(self, ingredient_id: str, embedding: List[float], payload: dict):
        point = PointStruct(
            id=ingredient_id,
            vector=embedding,
            payload=payload,
        )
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
```

---

## BGE Embedding + Reranker (services/search/embeddings.py)

```python
from FlagEmbedding import FlagModel, FlagReranker
from typing import List
import structlog
from core.config import settings

logger = structlog.get_logger()

_embedding_model = FlagModel(settings.bge_embedding_model, use_fp16=True)
_reranker = FlagReranker(settings.bge_reranker_model, use_fp16=True)


def embed_query(text: str) -> List[float]:
    return _embedding_model.encode(text).tolist()


def embed_documents(texts: List[str]) -> List[List[float]]:
    return _embedding_model.encode(texts).tolist()


def rerank(query: str, passages: List[str], top_k: int = 5) -> List[tuple[float, str]]:
    """Returns list of (score, passage) sorted by relevance descending."""
    pairs = [[query, p] for p in passages]
    scores = _reranker.compute_score(pairs)
    ranked = sorted(zip(scores, passages), key=lambda x: x[0], reverse=True)
    return ranked[:top_k]
```

---

## Hybrid RAG Orchestrator (services/search/hybrid_rag.py)

```python
from typing import List
import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from data.graph.neo4j_client import Neo4jClient
from data.vector.qdrant_client import QdrantIngredientClient
from services.search.embeddings import embed_query, rerank
from data.repositories.ingredient_repo import IngredientRepository

logger = structlog.get_logger()


class HybridRAG:
    def __init__(self, session: AsyncSession | None = None):
        self._neo4j = Neo4jClient()
        self._qdrant = QdrantIngredientClient()
        self._session = session

    async def retrieve(self, query: str, category: str, top_k: int = 5) -> List[str]:
        """
        Returns list of context strings ordered by relevance to query.
        """
        all_passages = []

        # Step 1: SQL — exact ingredient lookup by name keywords
        if self._session:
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

        # Step 2: Neo4j — get related ingredients and interactions
        graph_results = await self._neo4j.get_related_ingredients(query)
        for gr in graph_results:
            all_passages.append(f"Related ingredient: {gr['name']} — {gr['effect']}")
        logger.info("rag.graph_results", count=len(graph_results))

        # Step 3: Qdrant — semantic vector search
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

        if not all_passages:
            return []

        # Step 4: Rerank all passages by relevance to query
        reranked = rerank(query=query, passages=all_passages, top_k=top_k)
        final = [passage for _, passage in reranked]

        logger.info("rag.final_context", chunks=len(final))
        return final
```

---

## Vector Search Standalone (services/search/vector_search.py)

```python
from data.vector.qdrant_client import QdrantIngredientClient
from services.search.embeddings import embed_query
from typing import List
import structlog

logger = structlog.get_logger()


class VectorSearch:
    def __init__(self):
        self._client = QdrantIngredientClient()

    async def search(self, query: str, top_k: int = 10) -> List[dict]:
        embedding = embed_query(query)
        results = await self._client.search(embedding, top_k=top_k)
        logger.info("vector_search", query=query[:50], results=len(results))
        return results
```

---

## Graph Search Standalone (services/search/graph_search.py)

```python
from data.graph.neo4j_client import Neo4jClient
from typing import List, Optional
import structlog

logger = structlog.get_logger()


class GraphSearch:
    def __init__(self):
        self._client = Neo4jClient()

    async def resolve_and_expand(self, ingredient_names: List[str]) -> dict:
        """
        Resolve aliases and get related ingredients for a list.
        Returns: {original_name: {canonical, related_ingredients}}
        """
        result = {}
        for name in ingredient_names:
            canonical = await self._client.resolve_alias(name)
            related = []
            if canonical:
                related = await self._client.get_related_ingredients(canonical)
            result[name] = {
                "canonical": canonical or name,
                "related": related,
            }
        return result
```

---

## Qdrant Indexing Script (scripts/index_ingredients.py)

```python
"""Run once to index all ingredients into Qdrant."""
import asyncio
from data.vector.qdrant_client import QdrantIngredientClient
from services.search.embeddings import embed_documents
from data.repositories.ingredient_repo import IngredientRepository
from data.models.base import async_session_factory


async def index_all():
    qdrant = QdrantIngredientClient()
    await qdrant.ensure_collection()

    async with async_session_factory() as session:
        repo = IngredientRepository(session)
        ingredients = await repo.get_all()

    texts = [f"{i.name}. {i.description_simple or ''}" for i in ingredients]
    embeddings = embed_documents(texts)

    for ing, emb in zip(ingredients, embeddings):
        await qdrant.upsert(
            ingredient_id=str(ing.id),
            embedding=emb,
            payload={
                "name": ing.name,
                "description": ing.description_simple,
                "inci_name": ing.inci_name,
            },
        )
    print(f"Indexed {len(ingredients)} ingredients.")


if __name__ == "__main__":
    asyncio.run(index_all())
```

---

## Rules for This Skill

- All three retrieval sources (SQL, Neo4j, Qdrant) are used every time — no short-circuiting
- Reranking is always the final step — never serve raw vector results without reranking
- Neo4j alias resolution must run BEFORE vector search (canonical names produce better embeddings)
- BGE models loaded once at module level — never re-instantiate per request
- Retrieval is only called when the orchestrator requires explanation — never for simple recommendation queries
