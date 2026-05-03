"""Neo4j async client for alias resolution and ingredient relationship lookups."""
from typing import Optional, List
import structlog
from core.config import settings

logger = structlog.get_logger()


class Neo4jClient:
    def __init__(self) -> None:
        from neo4j import AsyncGraphDatabase
        self._driver = AsyncGraphDatabase.driver(
            settings.neo4j_uri,
            auth=(settings.neo4j_user, settings.neo4j_password),
        )

    async def close(self) -> None:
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

            # Fallback: partial match on ingredient name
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
        """Return up to 10 ingredients that interact with the given ingredient."""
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
