import asyncio
import json
import httpx
import uuid
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from data.models.base import Base
from data.models.ingredient import Ingredient
from data.models.ingredient_category_score import IngredientCategoryScore

DATABASE_URL = "postgresql+asyncpg://postgres:postgres@localhost:5433/purescan"
OLLAMA_URL = "http://localhost:11434/v1/chat/completions"

MISSING_INGREDIENTS = [
    "Methylparaben", "Propylparaben", "Potassium Hydroxide", "Disodium EDTA",
    "Alpha-isomethyl Ionone", "Benzyl Salicylate", "Butylphenyl Methylpropional",
    "Citronellol", "Geraniol", "Hexyl Cinnamal", "Coumarin", "Limonene", "Linalool"
]

async def research(name):
    prompt = f"""Analyze the cosmetic ingredient "{name}".
    Provide a JSON response with:
    - name: Canonical INCI name
    - description_simple: 1-2 sentence benefit
    - typical_severity: "safe", "mild", "moderate", or "severe"
    - typical_penalty: 0.0 to 4.0
    
    Response MUST be valid JSON only."""
    
    async with httpx.AsyncClient(timeout=60.0) as client:
        try:
            resp = await client.post(OLLAMA_URL, json={
                "model": "gemma2:2b",
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.1
            })
            content = resp.json()["choices"][0]["message"]["content"]
            if "```json" in content:
                content = content.split("```json")[1].split("```")[0].strip()
            return json.loads(content)
        except Exception as e:
            print(f"Error researching {name}: {e}")
            return None

async def main():
    engine = create_async_engine(DATABASE_URL)
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    
    async with async_session() as session:
        for name in MISSING_INGREDIENTS:
            print(f"Researching {name}...")
            data = await research(name)
            if data:
                ing = Ingredient(
                    id=uuid.uuid4(),
                    name=data.get("name", name),
                    description_simple=data.get("description_simple", "N/A"),
                    aliases=[name.lower()],
                    is_confirmed=False
                )
                session.add(ing)
                await session.flush()
                
                score = IngredientCategoryScore(
                    id=uuid.uuid4(),
                    ingredient_id=ing.id,
                    category="cosmetic_leave_on",
                    severity_level=data.get("typical_severity", "safe"),
                    penalty_weight=float(data.get("typical_penalty", 0.0)),
                    exposure_type="leave_on"
                )
                session.add(score)
                print(f"Added {name} via AI.")
        
        await session.commit()
    print("Done!")

if __name__ == "__main__":
    asyncio.run(main())
