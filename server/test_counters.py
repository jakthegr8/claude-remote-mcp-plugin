import asyncio
import time

import fakeredis

from counters import MemoryCounters, RedisCounters


def test_memory_counter_adds_and_expires(monkeypatch):
    now = 1000.0
    monkeypatch.setattr(time, "time", lambda: now)
    counters = MemoryCounters()

    async def run():
        nonlocal now
        assert await counters.add("k", 2, ttl=60) == 2
        assert await counters.add("k", 3, ttl=60) == 5
        assert await counters.add("k", 0, ttl=60) == 5  # a read
        now += 61
        assert await counters.add("k", 1, ttl=60) == 1

    asyncio.run(run())


def test_redis_counter_is_shared_between_replicas():
    async def run():
        redis = fakeredis.FakeAsyncRedis()
        replica_a, replica_b = RedisCounters(redis), RedisCounters(redis)
        assert await replica_a.add("k", 2, ttl=60) == 2
        assert await replica_b.add("k", 3, ttl=60) == 5
        assert 0 < await redis.ttl("k") <= 60

    asyncio.run(run())
