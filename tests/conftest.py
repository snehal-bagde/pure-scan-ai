"""Shared pytest fixtures for all test suites."""
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from core.config import settings


@pytest_asyncio.fixture
async def db_session() -> AsyncSession:
    """Per-test AsyncSession. NullPool ensures fresh connection; no pooled state bleeds between tests."""
    engine = create_async_engine(settings.database_url, poolclass=NullPool)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    session = factory()
    yield session
    # NullPool: connection closed by asyncpg when session is GC'd — no async teardown needed
