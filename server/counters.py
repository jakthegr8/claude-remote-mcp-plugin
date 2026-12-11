"""Counters that expire, for the rate limit and the daily token budget.

They live in this process by default. Set REDIS_URL to share them between
replicas, so that every replica counts against the same limits.
"""

import os
import time

import redis.asyncio


class MemoryCounters:
    def __init__(self):
        self._values: dict[str, tuple[int, float]] = {}  # key -> (value, expires at)

    async def add(self, key: str, amount: int, ttl: int) -> int:
        """Add to a counter and return its new value. add(key, 0, ttl) reads it."""
        now = time.time()
        # Every key names its own time window, so an expired key is never read again.
        self._values = {k: v for k, v in self._values.items() if v[1] > now}
        value = self._values.get(key, (0, 0))[0] + amount
        self._values[key] = (value, now + ttl)
        return value


class RedisCounters:
    def __init__(self, client: redis.asyncio.Redis):
        self._redis = client

    async def add(self, key: str, amount: int, ttl: int) -> int:
        """Add to a counter and return its new value. add(key, 0, ttl) reads it."""
        async with self._redis.pipeline(transaction=True) as pipe:
            pipe.incrby(key, amount)
            pipe.expire(key, ttl)
            value, _ = await pipe.execute()
        return value


def make_counters() -> MemoryCounters | RedisCounters:
    url = os.environ.get("REDIS_URL")
    return RedisCounters(redis.asyncio.from_url(url)) if url else MemoryCounters()
