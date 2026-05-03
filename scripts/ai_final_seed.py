import asyncio
import json
import httpx
import uuid
import re
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from data.models.ingredient import Ingredient
from data.models.ingredient_category_score import IngredientCategoryScore

DATABASE_URL = "postgresql+asyncpg://postgres:postgres@postgres:5432/purescan"
OLLAMA_URL = "http://host.docker.internal:11434/v1/chat/completions"

MISSING = [
    "PALMITIC ACID", "STEARIC ACID", "NIACINAMIDE", "DIMETHICONE", 
    "ETHYLHEXYL METHOXYCINNAMATE", "BUTYL METHOXYDIBENZOYLMETHANE", 
    "TITANIUM DIOXIDE", "SODIUM ASCORBYL PHOSPHATE", "ISOPROPYL MYRISTATE", 
    "TOCOPHERYL ACETATE", "ALLANTOIN", "PYRIDOXINE HYDROCHLORIDE", 
    "CETYL ALCOHOL", "ALUMINUM HYDROXIDE", "CINNAMYL ALCOHOL"
]

def clean_float(val):
    if isinstance(val, (int, float)): return float(val)
    # Extract first number from string
    match = re.search(r"(\d+\.\d+|\d+)", str(val))
    return float(match.group(1)) if match else 0.0

async def research(name):
    prompt = f'Analyze "{name}". Provide ONLY JSON: {{"name": "...", "description_simple": "...", "typical_severity": "safe/mild/moderate/severe", "typical_penalty": 0.0}}'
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
        for name in MISSING:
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
                    penalty_weight=clean_float(data.get("typical_penalty", 0.0)),
                    exposure_type="leave_on"
                )
                session.add(score)
                print(f"Added {name} via AI.")
        
        await session.commit()
    print("Done!")

if __name__ == "__main__":
    asyncio.run(main())
