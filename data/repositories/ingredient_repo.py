from typing import List, Optional

import structlog
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from data.models.ingredient import Ingredient
from data.repositories.base_repo import BaseRepository

logger = structlog.get_logger()


class IngredientRepository(BaseRepository[Ingredient]):
    def __init__(self, session: AsyncSession):
        super().__init__(session, Ingredient)

    async def get_by_name(self, name: str) -> Optional[Ingredient]:
        result = await self._session.execute(
            select(Ingredient).where(Ingredient.name.ilike(name))
        )
        return result.scalar_one_or_none()

    async def search_by_name_fragment(self, fragment: str, limit: int = 5) -> List[Ingredient]:
        result = await self._session.execute(
            select(Ingredient)
            .where(Ingredient.name.ilike(f"%{fragment}%"))
            .limit(limit)
        )
        rows = list(result.scalars().all())
        logger.info("ingredient_repo.search", fragment=fragment, count=len(rows))
        return rows

    async def get_by_names(self, names: List[str]) -> List[Ingredient]:
        if not names:
            return []
        
        from sqlalchemy import func
        
        # We use PostgreSQL's pg_trgm for fuzzy matching.
        # This is extremely resilient to OCR errors like "sodium han" -> "Sodium Hyaluronate"
        
        found_ingredients = []
        for name in names:
            if len(name) < 3: continue  # Skip tiny fragments
            
            # 1. Try exact/contained match first (fast)
            query = select(Ingredient).where(
                or_(
                    Ingredient.name.ilike(f"%{name}%"),
                    Ingredient.inci_name.ilike(f"%{name}%"),
                    Ingredient.aliases.contains([name.lower()])
                )
            ).limit(1)
            
            result = await self._session.execute(query)
            ing = result.scalar_one_or_none()
            
            # 2. If not found, use Trigram Similarity (Fuzzy)
            if not ing:
                # Calculate similarity score for Name and INCI
                query_fuzzy = select(Ingredient).where(
                    or_(
                        func.similarity(Ingredient.name, name) > 0.3,
                        func.similarity(Ingredient.inci_name, name) > 0.3
                    )
                ).order_by(
                    func.similarity(Ingredient.name, name).desc()
                ).limit(1)
                
                result_fuzzy = await self._session.execute(query_fuzzy)
                ing = result_fuzzy.scalar_one_or_none()
            
            if ing:
                found_ingredients.append(ing)
        
        # Remove duplicates
        seen_ids = set()
        unique = []
        for i in found_ingredients:
            if i.id not in seen_ids:
                unique.append(i)
                seen_ids.add(i.id)
        
        logger.info("ingredient_repo.resolved", requested=len(names), found=len(unique))
        return unique
