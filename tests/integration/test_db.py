"""Integration tests for DB repositories against live PostgreSQL."""
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from data.repositories.ingredient_repo import IngredientRepository
from data.repositories.product_repo import ProductRepository


class TestIngredientRepository:
    async def test_get_by_name_exact(self, db_session: AsyncSession):
        repo = IngredientRepository(db_session)
        ing = await repo.get_by_name("Oxybenzone")
        assert ing is not None
        assert ing.name == "Oxybenzone"
        assert ing.inci_name == "Benzophenone-3"

    async def test_get_by_name_case_insensitive(self, db_session: AsyncSession):
        repo = IngredientRepository(db_session)
        ing = await repo.get_by_name("oxybenzone")
        assert ing is not None
        assert ing.name == "Oxybenzone"

    async def test_get_by_name_not_found(self, db_session: AsyncSession):
        repo = IngredientRepository(db_session)
        ing = await repo.get_by_name("nonexistent_ingredient_xyz")
        assert ing is None

    async def test_search_by_name_fragment(self, db_session: AsyncSession):
        repo = IngredientRepository(db_session)
        results = await repo.search_by_name_fragment("titanium")
        assert len(results) >= 1
        assert any("Titanium" in r.name for r in results)

    async def test_get_by_names_multiple(self, db_session: AsyncSession):
        repo = IngredientRepository(db_session)
        results = await repo.get_by_names(["Oxybenzone", "Fragrance"])
        names = {r.name for r in results}
        assert "Oxybenzone" in names
        assert "Fragrance" in names

    async def test_get_by_names_empty(self, db_session: AsyncSession):
        repo = IngredientRepository(db_session)
        results = await repo.get_by_names([])
        assert results == []

    async def test_get_all(self, db_session: AsyncSession):
        repo = IngredientRepository(db_session)
        all_ings = await repo.get_all()
        assert len(all_ings) >= 5


class TestProductRepository:
    async def test_get_top_by_category_returns_products(self, db_session: AsyncSession):
        repo = ProductRepository(db_session)
        products = await repo.get_top_by_category("cosmetic_leave_on", limit=10)
        assert len(products) >= 1
        assert all(p.category == "cosmetic_leave_on" for p in products)

    async def test_get_top_by_category_empty(self, db_session: AsyncSession):
        repo = ProductRepository(db_session)
        products = await repo.get_top_by_category("nonexistent_category", limit=10)
        assert products == []

    async def test_get_by_barcode_found(self, db_session: AsyncSession):
        repo = ProductRepository(db_session)
        product = await repo.get_by_barcode("TEST-001")
        assert product is not None
        assert product.name == "SunShield SPF50"

    async def test_get_by_barcode_not_found(self, db_session: AsyncSession):
        repo = ProductRepository(db_session)
        product = await repo.get_by_barcode("BARCODE-DOES-NOT-EXIST")
        assert product is None

    async def test_update_rating(self, db_session: AsyncSession):
        repo = ProductRepository(db_session)
        product = await repo.get_by_barcode("TEST-002")
        assert product is not None

        await repo.update_rating(str(product.id), 7.5)
        # Core UPDATE doesn't sync identity map — expire so the re-fetch hits the DB
        await db_session.flush()
        db_session.expire_all()
        updated = await repo.get_by_barcode("TEST-002")
        assert updated is not None
        assert float(updated.rating_score) == pytest.approx(7.5)
