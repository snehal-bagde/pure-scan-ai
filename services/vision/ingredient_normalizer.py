import re
from typing import List
import structlog

logger = structlog.get_logger()

_SEPARATORS = re.compile(r"[,;/\n\r•·]+")
_PARENS = re.compile(r"\([^)]*\)")
_NON_ALPHA = re.compile(r"[^a-z0-9\s\-]")


class IngredientNormalizer:
    def parse_ingredient_string(self, raw_text: str) -> List[str]:
        """Split raw OCR/LLaVA text into individual ingredient tokens."""
        # Strip parenthetical notes: "Water (Aqua)" → "Water"
        text = _PARENS.sub("", raw_text)
        tokens = _SEPARATORS.split(text)
        cleaned = []
        for token in tokens:
            t = token.strip().lower()
            t = _NON_ALPHA.sub("", t).strip()
            if len(t) >= 2:
                cleaned.append(t)
        logger.info("normalizer.parsed", count=len(cleaned))
        return cleaned

    async def resolve_aliases(self, ingredient_names: List[str]) -> List[str]:
        """Resolve ingredient aliases via Neo4j. Falls back to original name if not found."""
        try:
            from data.graph.neo4j_client import Neo4jClient
            client = Neo4jClient()
            canonical = []
            for name in ingredient_names:
                resolved = await client.resolve_alias(name)
                canonical.append(resolved or name)
            return canonical
        except ImportError:
            logger.warning("Neo4jClient not found, skipping alias resolution.")
            return ingredient_names
