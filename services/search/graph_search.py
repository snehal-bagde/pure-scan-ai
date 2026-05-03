"""Standalone Neo4j graph search: alias resolution and ingredient expansion."""
from typing import List, Optional
import structlog

from data.graph.neo4j_client import Neo4jClient

logger = structlog.get_logger()


class GraphSearch:
    def __init__(self) -> None:
        self._client = Neo4jClient()

    async def resolve_and_expand(self, ingredient_names: List[str]) -> dict:
        """
        Resolve aliases and get related ingredients for a list.
        Returns: {original_name: {canonical, related_ingredients}}
        """
        result = {}
        for name in ingredient_names:
            canonical = await self._client.resolve_alias(name)
            related: List[dict] = []
            if canonical:
                related = await self._client.get_related_ingredients(canonical)
            result[name] = {
                "canonical": canonical or name,
                "related": related,
            }
        return result
