"""
Two-tier cache: Redis (preferred) → in-memory TTL dict (fallback).

Usage
-----
    from app.cache import cache_get, cache_set, cache_delete, cache_clear_prefix

    cached = await cache_get("dashboard:global")
    if cached is not None:
        return cached

    result = await expensive_query(db)
    await cache_set("dashboard:global", result, ttl=settings.CACHE_TTL_DASHBOARD)
    return result

The module is safe to import before the event loop starts; the Redis
connection is created lazily on first use.
"""

from __future__ import annotations

import json
import logging
import time
from typing import Any

import redis.asyncio as aioredis

from app.config import settings

logger = logging.getLogger(__name__)


# ── In-memory fallback ────────────────────────────────────────────────────────

class _MemoryCache:
    """Thread-safe TTL store for a single-process server."""

    def __init__(self) -> None:
        self._store: dict[str, tuple[Any, float]] = {}

    async def get(self, key: str) -> Any | None:
        entry = self._store.get(key)
        if entry is None:
            return None
        value, expires_at = entry
        if time.monotonic() > expires_at:
            self._store.pop(key, None)
            return None
        return value

    async def set(self, key: str, value: Any, ttl: int) -> None:
        self._store[key] = (value, time.monotonic() + ttl)

    async def delete(self, key: str) -> None:
        self._store.pop(key, None)

    async def clear_prefix(self, prefix: str) -> int:
        keys = [k for k in list(self._store) if k.startswith(prefix)]
        for k in keys:
            del self._store[k]
        return len(keys)

    async def ping(self) -> bool:
        return True


_memory = _MemoryCache()


# ── Redis client (lazy, optional) ─────────────────────────────────────────────

_redis: aioredis.Redis | None = None
_redis_available: bool | None = None   # None = not yet probed


async def _get_redis() -> aioredis.Redis | None:
    global _redis, _redis_available

    if not settings.CACHE_ENABLED:
        return None

    # Already probed and found unavailable.
    if _redis_available is False:
        return None

    if _redis is None:
        try:
            _redis = aioredis.from_url(
                settings.REDIS_URL,
                decode_responses=True,
                socket_connect_timeout=1,
                socket_timeout=1,
            )
            await _redis.ping()
            _redis_available = True
            logger.info("[cache] Redis connected at %s", settings.REDIS_URL)
        except Exception as exc:
            _redis = None
            _redis_available = False
            logger.warning("[cache] Redis unavailable (%s) — using in-memory fallback", exc)

    return _redis


# ── Public helpers ────────────────────────────────────────────────────────────

async def cache_get(key: str) -> Any | None:
    if not settings.CACHE_ENABLED:
        return None

    client = await _get_redis()
    if client is not None:
        try:
            raw = await client.get(key)
            if raw is not None:
                return json.loads(raw)
            return None
        except Exception as exc:
            logger.warning("[cache] Redis GET error: %s", exc)
            # fall through to memory cache

    return await _memory.get(key)


async def cache_set(key: str, value: Any, ttl: int) -> None:
    if not settings.CACHE_ENABLED:
        return

    serialised = json.dumps(value, default=str)

    client = await _get_redis()
    if client is not None:
        try:
            await client.setex(key, ttl, serialised)
            return
        except Exception as exc:
            logger.warning("[cache] Redis SET error: %s", exc)

    await _memory.set(key, value, ttl)


async def cache_delete(key: str) -> None:
    client = await _get_redis()
    if client is not None:
        try:
            await client.delete(key)
        except Exception:
            pass
    await _memory.delete(key)


async def cache_clear_prefix(prefix: str) -> int:
    """Delete all keys whose name starts with *prefix*."""
    count = 0
    client = await _get_redis()
    if client is not None:
        try:
            keys: list[str] = await client.keys(f"{prefix}*")
            if keys:
                count = await client.delete(*keys)
            return count
        except Exception as exc:
            logger.warning("[cache] Redis KEYS error: %s", exc)

    return await _memory.clear_prefix(prefix)


async def cache_health() -> str:
    """Return 'redis', 'memory', or 'disabled'."""
    if not settings.CACHE_ENABLED:
        return "disabled"
    client = await _get_redis()
    if client is not None:
        try:
            await client.ping()
            return "redis"
        except Exception:
            pass
    return "memory"
