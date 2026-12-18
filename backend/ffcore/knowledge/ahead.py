"""320b: several documents of a run at once, given back in their order.

A data source's `parallel_documents` (1..8, default 3) is how many of its documents a silver or
gold run works on at the same time; a knowledge base rebuild takes each document's source value,
1 for a document without a source. `Ahead` starts the items in their order, at most their lane's
width of one lane at once and at most the largest width in all, and gives each outcome back in
the order of the items. Whoever reads them (the counters, the position a slice goes on from, the
errors in a row, the embedding window) sees them as one at a time. With 1 an item is started only
when the one before was given back and its reader asked for the next: today's behaviour.

The conversion, the masking calls and the waits for the database and the store overlap; the copy
decision (`text_hash_owner`) depends on what the documents before were decided, so a document
waits for its turn there (`my_turn`) until every item started before it has ended its first half,
however it ended (error, its time limit, a cancel): the decision is the one of one at a time, and
an item that ends badly never blocks the ones after it. That wait is not part of the item's time.

327 (R-327-0002): while the reader waits for the next outcome, `due` may say when something else
is due (the embedding group's GROUP_WAIT_S); `on_due` then runs at that time, whichever of the
items in flight is running. A reader that stops on an error takes the items in flight with
`rest()`, in their order, to give each its end (a document waiting for its gold is given up, one
that ended is recorded): none is left half done unsaid.
"""

import asyncio
import contextlib
import time
from collections import deque
from collections.abc import AsyncIterator, Awaitable, Callable, Hashable, Sequence
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any

DEFAULT_PARALLEL_DOCUMENTS = 3
MAX_PARALLEL_DOCUMENTS = 8

# (the lane's key, how many of its items at once). A document without a source is alone.
Lane = tuple[Hashable, int]
ONE: Lane = (None, 1)


class Turnstile:
    """Item i passes once every item before it has left (`leave`), in whatever way."""

    def __init__(self) -> None:
        self._left: set[int] = set()
        self._next = 0
        self._waiting: dict[int, asyncio.Future] = {}

    async def wait(self, index: int) -> None:
        if self._next >= index:
            return
        waiter = self._waiting[index] = asyncio.get_running_loop().create_future()
        try:
            await waiter
        finally:
            self._waiting.pop(index, None)

    def leave(self, index: int) -> None:
        """Synchronous: it runs in a `finally`, also of a cancelled item."""
        self._left.add(index)
        while self._next in self._left:
            self._left.discard(self._next)
            self._next += 1
        for waiting, waiter in list(self._waiting.items()):
            if waiting <= self._next and not waiter.done():
                waiter.set_result(None)


@dataclass
class Budget:
    """The time limit of the item running in this context (`embed_group.settle`)."""

    limit: asyncio.Timeout | None = None
    paused: float = 0.0


_turn: ContextVar[tuple[Turnstile, int] | None] = ContextVar("ahead_turn", default=None)
budget: ContextVar[Budget | None] = ContextVar("ahead_budget", default=None)


async def my_turn() -> None:
    """Wait until the items started before this one have ended their first half. Outside a run of
    several items at once it does not wait. The item's time limit stands still meanwhile."""
    turn = _turn.get()
    if turn is None:
        return
    turnstile, index = turn
    await _untimed(turnstile.wait(index))


@contextlib.asynccontextmanager
async def unhurried(lock: asyncio.Lock) -> AsyncIterator[None]:
    """347: `lock`, held by the items before this one; the wait for it is not the item's time."""
    await _untimed(lock.acquire())
    try:
        yield
    finally:
        lock.release()


async def _untimed(wait: Awaitable[Any]) -> None:
    """`wait` with the item's time limit standing still."""
    held = budget.get()
    limit = held.limit if held is not None else None
    when = limit.when() if limit is not None else None
    if when is not None:
        limit.reschedule(None)
    began = time.monotonic()
    try:
        await wait
    finally:
        waited = time.monotonic() - began
        if held is not None:
            held.paused += waited
        if when is not None:
            limit.reschedule(when + waited)


class Ahead[T]:
    """`call(item)` for the items in their order, several at once; `async for item, outcome`.

    `stop()` starts no more items: the ones begun are still given back. An error of the reader
    (or of `call`) ends the iteration: the items begun end on their own and are not given back. A
    cancel of the reader cancels them."""

    def __init__(
        self,
        items: Sequence[T],
        call: Callable[[T], Awaitable[Any]],
        *,
        lane: Callable[[T], Lane] = lambda _: ONE,
        due: Callable[[], float | None] | None = None,
        on_due: Callable[[], Awaitable[None]] | None = None,
    ) -> None:
        self._items = list(items)
        self._call = call
        self._due = due
        self._on_due = on_due
        self._lanes = [_bounded(lane(item)) for item in self._items]
        self.width = max((n for _, n in self._lanes), default=1)
        self._turnstile = Turnstile()
        self._running: dict[Hashable, int] = {}
        self._pending: deque[tuple[int, asyncio.Task]] = deque()
        self._next = 0
        self.consumed = 0
        self.stopped = False

    def stop(self) -> None:
        self.stopped = True

    @property
    def remaining(self) -> int:
        """Items not started yet."""
        return len(self._items) - self._next

    @property
    def started(self) -> int:
        """Items started, given back or not."""
        return self._next

    async def rest(self) -> list[tuple[T, Any]]:
        """The items begun and not given back, in their order, each once it has ended: its result,
        or the error it raised. After it the iteration has nothing more to give."""
        pending = list(self._pending)
        self._pending.clear()
        results = await asyncio.gather(*(task for _, task in pending), return_exceptions=True)
        return [
            (self._items[index], result)
            for (index, _), result in zip(pending, results, strict=True)
        ]

    async def __aenter__(self) -> "Ahead[T]":
        return self

    async def __aexit__(self, kind, error, trace) -> None:
        tasks = [task for _, task in self._pending]
        self._pending.clear()
        if not tasks:
            return
        if kind is not None and not issubclass(kind, Exception):
            for task in tasks:
                task.cancel()
        # The begun items end (an error stops the run; a document is not left half written).
        await asyncio.gather(*tasks, return_exceptions=True)

    async def feed(
        self,
        give: Callable[[T, Any], Awaitable[None]],
        after: Callable[[T], Awaitable[None]] | None = None,
        stopped: Callable[[T, Any], Awaitable[None]] | None = None,
    ) -> None:
        """`give` each outcome in order, `after` after it. An error of either stops: the items in
        flight end, and `stopped` gets each of them in order (an ended task's result, or its
        error) before the error goes on."""
        try:
            async for item, outcome in self:
                await give(item, outcome)
                if after is not None:
                    await after(item)
        except Exception:
            for item, outcome in await self.rest():
                if stopped is not None:
                    await stopped(item, outcome)
            raise

    def __aiter__(self) -> AsyncIterator[tuple[T, Any]]:
        return self._iterate()

    async def _iterate(self) -> AsyncIterator[tuple[T, Any]]:
        while True:
            self._start()
            if not self._pending:
                return
            index, head = self._pending[0]
            while not head.done():
                when = self._when()
                if when is not None and when <= time.monotonic():
                    await self._on_due()  # _when(): it is given
                    continue
                timeout = None if when is None else when - time.monotonic()
                running = {task for _, task in self._pending if not task.done()}
                await asyncio.wait(running, timeout=timeout, return_when=asyncio.FIRST_COMPLETED)
                self._start()
            self._pending.popleft()
            yield self._items[index], head.result()
            # Counted when the reader asks for the next one: with 1, nothing starts before.
            self.consumed += 1

    def _when(self) -> float | None:
        if self._due is None or self._on_due is None:
            return None
        return self._due()

    def _start(self) -> None:
        while not self.stopped and self._next < len(self._items):
            key, width = self._lanes[self._next]
            # In order only: an item whose lane is full holds back the ones after it.
            if len(self._pending) >= self.width or self._running.get(key, 0) >= width:
                return
            index = self._next
            self._next += 1
            self._running[key] = self._running.get(key, 0) + 1
            self._pending.append((index, asyncio.create_task(self._one(index, key))))

    async def _one(self, index: int, key: Hashable) -> Any:
        _turn.set((self._turnstile, index))
        try:
            return await self._call(self._items[index])
        finally:
            self._running[key] -= 1
            self._turnstile.leave(index)


def _bounded(lane: Lane) -> Lane:
    key, width = lane
    return key, min(max(int(width), 1), MAX_PARALLEL_DOCUMENTS)
