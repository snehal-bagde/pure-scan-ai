"""Async Redis client — every method returns None/False on failure, never raises."""
import json
from typing import Any, Optional

import structlog
from redis.asyncio import Redis

from core.config import settings

logger = structlog.get_logger()


class RedisClient:
    def __init__(self) -> None:
        self._client: Optional[Redis] = None

    def _get_client(self) -> Redis:
        if self._client is None:
            self._client = Redis.from_url(
                settings.redis_url,
                decode_responses=True,
                socket_connect_timeout=2,
                socket_timeout=2,
            )
        return self._client

    async def ping(self) -> bool:
        try:
            return await self._get_client().ping()
        except Exception as exc:
            logger.warning("redis.ping_failed", error=str(exc))
            return False

    async def get(self, key: str) -> Optional[Any]:
        try:
            raw = await self._get_client().get(key)
            if raw is None:
                return None
            return json.loads(raw)
        except Exception as exc:
            logger.warning("redis.get_failed", key=key, error=str(exc))
            return None

    async def set(self, key: str, value: Any, ttl: int) -> bool:
        try:
            serialized = json.dumps(value, default=str)
            await self._get_client().setex(key, ttl, serialized)
            return True
        except Exception as exc:
            logger.warning("redis.set_failed", key=key, error=str(exc))
            return False

    async def delete(self, key: str) -> bool:
        try:
            await self._get_client().delete(key)
            return True
        except Exception as exc:
            logger.warning("redis.delete_failed", key=key, error=str(exc))
            return False

    async def scan_keys(self, pattern: str) -> list[str]:
        try:
            keys: list[str] = []
            cursor = 0
            while True:
                cursor, batch = await self._get_client().scan(cursor, match=pattern, count=100)
                keys.extend(batch)
                if cursor == 0:
                    break
            return keys
        except Exception as exc:
            logger.warning("redis.scan_failed", pattern=pattern, error=str(exc))
            return []

    async def delete_pattern(self, pattern: str) -> int:
        try:
            keys = await self.scan_keys(pattern)
            if not keys:
                return 0
            deleted = await self._get_client().delete(*keys)
            return deleted
        except Exception as exc:
            logger.warning("redis.delete_pattern_failed", pattern=pattern, error=str(exc))
            return 0

    async def close(self) -> None:
        try:
            if self._client:
                await self._client.aclose()
                self._client = None
        except Exception:
            pass
