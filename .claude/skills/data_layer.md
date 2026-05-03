# Skill: Data Layer

## Role
You are implementing the **data persistence layer** for PureScan AI. This includes SQLAlchemy 2.0 async models, repository pattern classes, and async session management.

---

## Database Base (data/models/base.py)

```python
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.orm import DeclarativeBase
from core.config import settings

engine = create_async_engine(
    settings.database_url,
    pool_size=10,
    max_overflow=20,
    pool_pre_ping=True,
    echo=settings.app_env == "development",
)

async_session_factory = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)


class Base(DeclarativeBase):
    pass
```

---

## Model: Ingredient (data/models/ingredient.py)

```python
import uuid
from datetime import datetime
from sqlalchemy import String, Text, DateTime, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import UUID, JSONB
from data.models.base import Base


class Ingredient(Base):
    __tablename__ = "ingredients"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(255), nullable=False, unique=True, index=True)
    aliases: Mapped[list] = mapped_column(JSONB, default=list)
    inci_name: Mapped[str | None] = mapped_column(String(255))
    cas_number: Mapped[str | None] = mapped_column(String(50))
    description_simple: Mapped[str | None] = mapped_column(Text)
    description_scientific: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    category_scores: Mapped[list["IngredientCategoryScore"]] = relationship(
        "IngredientCategoryScore", back_populates="ingredient", lazy="selectin"
    )
    product_links: Mapped[list["ProductIngredient"]] = relationship(
        "ProductIngredient", back_populates="ingredient"
    )
```

---

## Model: IngredientCategoryScore (data/models/ingredient_category_score.py)

```python
import uuid
from decimal import Decimal
from sqlalchemy import String, Text, Numeric, ForeignKey, CheckConstraint, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import UUID
from data.models.base import Base


class IngredientCategoryScore(Base):
    __tablename__ = "ingredient_category_scores"
    __table_args__ = (
        UniqueConstraint("ingredient_id", "category"),
        CheckConstraint("severity_level IN ('safe','mild','moderate','severe')", name="chk_severity"),
        CheckConstraint("exposure_type IN ('wash_off','leave_on','ingestible')", name="chk_exposure"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    ingredient_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("ingredients.id"))
    category: Mapped[str] = mapped_column(String(100), nullable=False)
    severity_level: Mapped[str] = mapped_column(String(20), nullable=False)
    penalty_weight: Mapped[Decimal] = mapped_column(Numeric(4, 2), nullable=False, default=0)
    safe_limit: Mapped[Decimal | None] = mapped_column(Numeric(10, 6))
    exposure_type: Mapped[str] = mapped_column(String(20), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)

    ingredient: Mapped["Ingredient"] = relationship("Ingredient", back_populates="category_scores")
```

---

## Model: Product (data/models/product.py)

```python
import uuid
from datetime import datetime
from decimal import Decimal
from sqlalchemy import String, Numeric, DateTime, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import UUID
from data.models.base import Base


class Product(Base):
    __tablename__ = "products"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(500), nullable=False)
    brand: Mapped[str | None] = mapped_column(String(255))
    category: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    barcode: Mapped[str | None] = mapped_column(String(100), unique=True)
    rating_score: Mapped[Decimal | None] = mapped_column(Numeric(4, 2), index=True)
    rating_computed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    ingredients: Mapped[list["ProductIngredient"]] = relationship(
        "ProductIngredient", back_populates="product", order_by="ProductIngredient.position"
    )
```

---

## Model: ProductIngredient (data/models/product_ingredient.py)

```python
import uuid
from decimal import Decimal
from sqlalchemy import Integer, Numeric, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import UUID
from data.models.base import Base


class ProductIngredient(Base):
    __tablename__ = "product_ingredients"
    __table_args__ = (UniqueConstraint("product_id", "ingredient_id"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    product_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("products.id", ondelete="CASCADE"))
    ingredient_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("ingredients.id"))
    concentration: Mapped[Decimal | None] = mapped_column(Numeric(5, 4))   # 0.0 to 1.0
    position: Mapped[int] = mapped_column(Integer, nullable=False)          # 1-based, ingredient list order

    product: Mapped["Product"] = relationship("Product", back_populates="ingredients")
    ingredient: Mapped["Ingredient"] = relationship("Ingredient", back_populates="product_links")
```

---

## Base Repository (data/repositories/base_repo.py)

```python
from typing import TypeVar, Generic, Type, Optional, List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from data.models.base import Base

T = TypeVar("T", bound=Base)


class BaseRepository(Generic[T]):
    def __init__(self, session: AsyncSession, model: Type[T]):
        self._session = session
        self._model = model

    async def get_by_id(self, id: str) -> Optional[T]:
        result = await self._session.execute(
            select(self._model).where(self._model.id == id)
        )
        return result.scalar_one_or_none()

    async def get_all(self, limit: int = 100) -> List[T]:
        result = await self._session.execute(select(self._model).limit(limit))
        return list(result.scalars().all())

    async def save(self, instance: T) -> T:
        self._session.add(instance)
        await self._session.flush()
        await self._session.refresh(instance)
        return instance

    async def delete(self, instance: T) -> None:
        await self._session.delete(instance)
        await self._session.flush()
```

---

## Product Repository (data/repositories/product_repo.py)

```python
from typing import List, Optional
from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession
from data.models.product import Product
from data.repositories.base_repo import BaseRepository
import structlog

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
        from sqlalchemy import update
        from datetime import datetime, timezone
        await self._session.execute(
            update(Product)
            .where(Product.id == product_id)
            .values(rating_score=score, rating_computed_at=datetime.now(tz=timezone.utc))
        )
        await self._session.flush()
```

---

## Ingredient Repository (data/repositories/ingredient_repo.py)

```python
from typing import List, Optional
from sqlalchemy import select, or_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.dialects.postgresql import JSONB
from data.models.ingredient import Ingredient
from data.repositories.base_repo import BaseRepository
import structlog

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
        return list(result.scalars().all())

    async def get_by_names(self, names: List[str]) -> List[Ingredient]:
        lower_names = [n.lower() for n in names]
        result = await self._session.execute(
            select(Ingredient).where(
                or_(*[Ingredient.name.ilike(n) for n in lower_names])
            )
        )
        return list(result.scalars().all())
```

---

## Alembic Setup (alembic.ini excerpt)

```ini
[alembic]
script_location = migrations
sqlalchemy.url = %(DATABASE_URL)s

[loggers]
keys = root,sqlalchemy,alembic

[handlers]
keys = console

[formatters]
keys = generic
```

## migrations/env.py

```python
import asyncio
from logging.config import fileConfig
from sqlalchemy.ext.asyncio import create_async_engine
from alembic import context
from core.config import settings
from data.models.base import Base
from data.models import ingredient, product, product_ingredient  # noqa: F401 — register models

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline():
    context.configure(url=settings.database_url, target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online():
    engine = create_async_engine(settings.database_url)
    async with engine.connect() as conn:
        await conn.run_sync(
            lambda sync_conn: context.configure(
                connection=sync_conn, target_metadata=target_metadata
            )
        )
        async with conn.begin():
            await conn.run_sync(lambda _: context.run_migrations())
    await engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
```

---

## Seed Data (scripts/seed_data.py)

```python
"""Run once: python scripts/seed_data.py"""
import asyncio
from data.models.base import async_session_factory, engine, Base
from data.models.ingredient import Ingredient
from data.models.ingredient_category_score import IngredientCategoryScore
import uuid

SEED_INGREDIENTS = [
    {
        "name": "Oxybenzone",
        "inci_name": "Benzophenone-3",
        "description_simple": "A UV filter used in sunscreens. Linked to hormone disruption.",
        "scores": [
            {"category": "cosmetic_leave_on", "severity_level": "severe", "penalty_weight": 4.0,
             "exposure_type": "leave_on", "notes": "Endocrine disruptor, coral reef harmful"},
        ]
    },
    {
        "name": "Titanium Dioxide",
        "inci_name": "Titanium Dioxide",
        "description_simple": "Mineral UV filter. Generally considered safe.",
        "scores": [
            {"category": "cosmetic_leave_on", "severity_level": "safe", "penalty_weight": 0,
             "exposure_type": "leave_on"},
            {"category": "food", "severity_level": "mild", "penalty_weight": 1.0,
             "exposure_type": "ingestible", "notes": "EU restricted in food since 2022"},
        ]
    },
    {
        "name": "Sodium Lauryl Sulfate",
        "inci_name": "Sodium Lauryl Sulfate",
        "description_simple": "Foaming agent. Can strip skin barrier.",
        "scores": [
            {"category": "cosmetic_wash_off", "severity_level": "moderate", "penalty_weight": 2.0,
             "exposure_type": "wash_off", "notes": "Skin barrier disruption at high concentration"},
            {"category": "cosmetic_leave_on", "severity_level": "severe", "penalty_weight": 4.0,
             "exposure_type": "leave_on"},
        ]
    },
    {
        "name": "Fragrance",
        "inci_name": "Parfum",
        "description_simple": "Synthetic fragrance blend. Common allergen.",
        "scores": [
            {"category": "cosmetic_leave_on", "severity_level": "mild", "penalty_weight": 1.0,
             "exposure_type": "leave_on", "notes": "Potential allergen"},
            {"category": "cosmetic_wash_off", "severity_level": "mild", "penalty_weight": 1.0,
             "exposure_type": "wash_off"},
        ]
    },
    {
        "name": "Aspartame",
        "description_simple": "Artificial sweetener. Controversial in high doses.",
        "scores": [
            {"category": "food", "severity_level": "moderate", "penalty_weight": 2.0,
             "exposure_type": "ingestible", "safe_limit": 0.04,
             "notes": "ADI: 40mg/kg body weight"},
        ]
    },
]


async def seed():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with async_session_factory() as session:
        for data in SEED_INGREDIENTS:
            ing = Ingredient(
                id=uuid.uuid4(),
                name=data["name"],
                inci_name=data.get("inci_name"),
                description_simple=data["description_simple"],
            )
            session.add(ing)
            await session.flush()

            for score_data in data.get("scores", []):
                score = IngredientCategoryScore(
                    ingredient_id=ing.id,
                    **score_data,
                )
                session.add(score)

        await session.commit()
        print(f"Seeded {len(SEED_INGREDIENTS)} ingredients.")


if __name__ == "__main__":
    asyncio.run(seed())
```

---

## Rules for This Skill

- All models use SQLAlchemy 2.0 mapped column syntax — no legacy Column()
- All sessions are async — never use synchronous SQLAlchemy in the app
- Repositories own all query logic — no raw SQL in services or controllers
- `expire_on_commit=False` to safely access attributes after commit in async context
- Always use `selectin` loading for common relationships — avoid N+1 queries
- Alembic manages all schema changes — never call `create_all()` in production
