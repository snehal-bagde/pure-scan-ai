from datetime import datetime, timezone
from typing import List, Optional

import structlog
from sqlalchemy import desc, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from data.models.product import Product
from data.repositories.base_repo import BaseRepository

logger = structlog.get_logger()


class ProductRepository(BaseRepository[Product]):
    def __init__(self, session: AsyncSession):
        super().__init__(session, Product)

    async def get_top_by_category(self, category: str, limit: int = 10) -> List[Product]:
        result = await self._session.execute(
            select(Product)
            .where(Product.category == category)
            .order_by(desc(Product.rating_score))
            .limit(limit)
        )
        products = list(result.scalars().all())
        logger.info("product_repo.top_by_category", category=category, count=len(products))
        return products

    async def get_by_barcode(self, barcode: str) -> Optional[Product]:
        result = await self._session.execute(
            select(Product).where(Product.barcode == barcode)
        )
        return result.scalar_one_or_none()

    async def update_rating(self, product_id: str, score: float) -> None:
        await self._session.execute(
            update(Product)
            .where(Product.id == product_id)
            .values(
                rating_score=score,
                rating_computed_at=datetime.now(tz=timezone.utc).replace(tzinfo=None),
            )
        )
        await self._session.flush()
        logger.info("product_repo.rating_updated", product_id=product_id, score=score)
