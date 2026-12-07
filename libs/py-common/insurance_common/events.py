"""Domain event envelope and event bus.

Transport: Redis Streams (one stream, one consumer group per service). Each service
filters the event types it cares about. Failed handlers move the event to a DLQ stream.
Without REDIS_URL an in-memory bus is used (unit/integration tests).
"""

from __future__ import annotations

import json
import os
import socket
import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Any

from .audit import log

STREAM = "insurance.events"
DLQ_STREAM = "insurance.events.dlq"


@dataclass
class Event:
    type: str
    data: dict[str, Any]
    producer: str
    version: int = 1
    event_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    occurred_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())
    correlation_id: str | None = None

    def to_json(self) -> str:
        return json.dumps(asdict(self), default=str)

    @classmethod
    def from_json(cls, raw: str) -> Event:
        return cls(**json.loads(raw))


Handler = Callable[[Event], None]


class InMemoryBus:
    """Synchronous bus for tests: publish() delivers to subscribers immediately."""

    def __init__(self, producer: str):
        self.producer = producer
        self.published: list[Event] = []
        self._subs: list[tuple[set[str], Handler]] = []

    def publish(self, type_: str, data: dict[str, Any], correlation_id: str | None = None) -> Event:
        event = Event(type=type_, data=data, producer=self.producer, correlation_id=correlation_id)
        self.published.append(event)
        for types, handler in self._subs:
            if event.type in types:
                handler(event)
        return event

    def deliver(self, event: Event) -> None:
        """Simulate an event arriving from another service."""
        for types, handler in self._subs:
            if event.type in types:
                handler(event)

    def subscribe(self, group: str, types: set[str], handler: Handler) -> None:
        self._subs.append((types, handler))

    def start(self) -> None: ...

    def stop(self) -> None: ...


class RedisStreamBus:
    def __init__(self, url: str, producer: str):
        import redis

        self.producer = producer
        self.redis = redis.Redis.from_url(url, decode_responses=True)
        self._subs: list[tuple[str, set[str], Handler]] = []
        self._stop = threading.Event()
        self._threads: list[threading.Thread] = []

    def publish(self, type_: str, data: dict[str, Any], correlation_id: str | None = None) -> Event:
        event = Event(type=type_, data=data, producer=self.producer, correlation_id=correlation_id)
        try:
            self.redis.xadd(STREAM, {"event": event.to_json()}, maxlen=100_000, approximate=True)
            log("event.published", type=type_, event_id=event.event_id)
        except Exception as exc:  # noqa: BLE001 - see docs/03-harness.md (outbox is the production fix)
            log("event.publish_failed", type=type_, error=str(exc))
        return event

    def subscribe(self, group: str, types: set[str], handler: Handler) -> None:
        self._subs.append((group, types, handler))

    def start(self) -> None:
        for group, types, handler in self._subs:
            t = threading.Thread(target=self._consume, args=(group, types, handler), daemon=True)
            t.start()
            self._threads.append(t)

    def stop(self) -> None:
        self._stop.set()

    def _ensure_group(self, group: str) -> None:
        try:
            self.redis.xgroup_create(STREAM, group, id="0", mkstream=True)
        except Exception as exc:  # noqa: BLE001
            if "BUSYGROUP" not in str(exc):
                raise

    def _consume(self, group: str, types: set[str], handler: Handler) -> None:
        consumer = f"{socket.gethostname()}-{os.getpid()}"
        ready = False
        while not self._stop.is_set():
            try:
                if not ready:
                    self._ensure_group(group)
                    ready = True
                batches = self.redis.xreadgroup(group, consumer, {STREAM: ">"}, count=10, block=2000)
                for _stream, messages in batches or []:
                    for msg_id, fields in messages:
                        self._handle(group, types, handler, msg_id, fields)
            except Exception as exc:  # noqa: BLE001
                log("event.consumer_error", group=group, error=str(exc))
                ready = False
                time.sleep(2)

    def _handle(self, group, types, handler, msg_id, fields) -> None:
        try:
            event = Event.from_json(fields["event"])
            if event.type in types:
                handler(event)
                log("event.handled", group=group, type=event.type, event_id=event.event_id)
        except Exception as exc:  # noqa: BLE001
            log("event.handler_failed", group=group, msg_id=msg_id, error=str(exc))
            self.redis.xadd(DLQ_STREAM, {"group": group, "error": str(exc), **fields})
        finally:
            self.redis.xack(STREAM, group, msg_id)


def build_bus(producer: str):
    url = os.getenv("REDIS_URL")
    return RedisStreamBus(url, producer) if url else InMemoryBus(producer)
