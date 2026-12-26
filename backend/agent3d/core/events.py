"""Eventos en vivo. Se publican desde cualquier hilo y llegan a cada WebSocket en orden."""

from __future__ import annotations

import asyncio
import threading
import time
from collections import deque
from collections.abc import Callable
from typing import Any

from .models import Actor, Event
from .sharing import WHO


class EventHub:
    def __init__(self, history: int = 512) -> None:
        self._lock = threading.Lock()
        self._seq = 0
        self._ring: deque[Event] = deque(maxlen=history)
        self._queues: dict[int, tuple[asyncio.AbstractEventLoop, asyncio.Queue[Event | None]]] = {}
        self._listeners: list[Callable[[Event], None]] = []
        self._next = 0

    @property
    def seq(self) -> int:
        return self._seq

    @property
    def clients(self) -> int:
        return len(self._queues)

    def publish(self, type_: str, data: dict[str, Any] | None = None, actor: Actor = "system",
                by: str | None = None) -> Event:
        by = by or (WHO.get() if actor == "agent" else None)
        with self._lock:
            self._seq += 1
            event = Event(seq=self._seq, type=type_, time=time.time(), actor=actor, by=by, data=data or {})
            self._ring.append(event)
            for loop, queue in self._queues.values():
                loop.call_soon_threadsafe(self._offer, queue, event)
            listeners = list(self._listeners)
        for listener in listeners:
            listener(event)
        return event

    @staticmethod
    def _offer(queue: asyncio.Queue[Event | None], event: Event) -> None:
        if queue.full():
            # Cliente demasiado lento: se le desconecta y al volver recibe el estado completo.
            while not queue.empty():
                queue.get_nowait()
            queue.put_nowait(None)
            return
        queue.put_nowait(event)

    def listen(self, fn: Callable[[Event], None]) -> Callable[[], None]:
        self._listeners.append(fn)
        return lambda: self._listeners.remove(fn)

    def subscribe(self) -> tuple[int, asyncio.Queue[Event | None]]:
        with self._lock:
            self._next += 1
            queue: asyncio.Queue[Event | None] = asyncio.Queue(maxsize=2000)
            self._queues[self._next] = (asyncio.get_running_loop(), queue)
            return self._next, queue

    def unsubscribe(self, token: int) -> None:
        with self._lock:
            self._queues.pop(token, None)

    def recent(self, since: int = 0) -> list[Event]:
        with self._lock:
            return [e for e in self._ring if e.seq > since]
