"""Run once to index all ingredients from PostgreSQL into Qdrant."""
import asyncio
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from data.vector.qdrant_client import QdrantIngredientClient
from services.search.embeddings import embed_documents
from data.repositories.ingredient_repo import IngredientRepository
from data.models.base import async_session_factory


async def index_all() -> None:
    qdrant = QdrantIngredientClient()
    await qdrant.ensure_collection()

    async with async_session_factory() as session:
        repo = IngredientRepository(session)
        ingredients = await repo.get_all()

    if not ingredients:
        print("No ingredients found in database. Run scripts/seed_data.py first.")
        return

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

    print(f"Indexed {len(ingredients)} ingredients into Qdrant collection 'ingredients'.")


if __name__ == "__main__":
    asyncio.run(index_all())
