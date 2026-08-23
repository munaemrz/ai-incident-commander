"""Investigation event fan-out. `InMemoryEventBus` for tests and single-
process use, `RedisEventBus` for real deployments where more than one API
process might need to see the same investigation's events (see the
README's architecture note: this is Redis's actual job in this system, not
a task queue — see ADR-0008, once written).
"""

from __future__ import annotations

import asyncio
import json
from collections import defaultdict
from collections.abc import AsyncIterator
from typing import Protocol

from aic.events.models import InvestigationEvent


class EventBus(Protocol):
    async def publish(self, channel: str, event: InvestigationEvent) -> None: ...
    def subscribe(self, channel: str) -> AsyncIterator[InvestigationEvent]: ...


class InMemoryEventBus:
    def __init__(self) -> None:
        self._subscribers: dict[str, list[asyncio.Queue[InvestigationEvent]]] = defaultdict(list)

    async def publish(self, channel: str, event: InvestigationEvent) -> None:
        for queue in self._subscribers.get(channel, []):
            await queue.put(event)

    async def subscribe(self, channel: str) -> AsyncIterator[InvestigationEvent]:
        queue: asyncio.Queue[InvestigationEvent] = asyncio.Queue()
        self._subscribers[channel].append(queue)
        try:
            while True:
                yield await queue.get()
        finally:
            self._subscribers[channel].remove(queue)


class RedisEventBus:
    def __init__(self, redis_url: str) -> None:
        import redis.asyncio as redis

        self._redis = redis.from_url(redis_url)

    async def publish(self, channel: str, event: InvestigationEvent) -> None:
        await self._redis.publish(channel, event.model_dump_json())

    async def subscribe(self, channel: str) -> AsyncIterator[InvestigationEvent]:
        pubsub = self._redis.pubsub()
        await pubsub.subscribe(channel)
        try:
            async for message in pubsub.listen():
                if message["type"] != "message":
                    continue
                payload = json.loads(message["data"])
                yield InvestigationEvent.model_validate(payload)
        finally:
            await pubsub.unsubscribe(channel)
            await pubsub.aclose()  # type: ignore[no-untyped-call]  # redis-py's stub omits this one
