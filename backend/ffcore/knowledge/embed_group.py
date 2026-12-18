"""327: the chunks of several documents in one embedding request.

A record of a ticket system has about three chunks; one `/internal/embed` request a document left
the model's batches almost empty. The multi-document paths (gold and silver rebuilds, a data
source's silver and gold runs) collect the texts of the next documents in a `GroupEmbedClient`,
embed them in requests of EMBED_BATCH_SIZE texts (at most 64, the request's limit) and then let
each document take its vectors from there; the single-document API path does not group.

The vectors are those of the same model and weights, computed by the same `BgeM3Embedder.encode`
(longest first, little padding): only the neighbours of a text in its batch change. A group call
that fails fails no document: it is logged, and every document then asks for its own texts as
before, so the error lands on the document whose text causes it (ARCH-06: none is left out).

347: the embedding is part of the slice's time (`SliceClock`). After `jobs.EMBED_STOP_S` no request
starts; a document that still needs vectors ends in `EmbeddingPaused`. That is no error: what it
has is stored and the next slice goes on with it.
"""

import asyncio
import contextlib
import logging
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from ffcore.core.config import Settings
from ffcore.knowledge import ahead, jobs, step_timing
from ffcore.knowledge.embed import Embeddings

log = logging.getLogger("ffcore.knowledge.ingest")

# K-106-0076: a silver group is sent at the latest when its oldest item has waited this long, so
# the progress lags, and a cut job does again, at most this much work. A timer: it runs out also
# while the next item is in its first half (R-327-0001 MAJOR-1). A constant, not a setting:
# nothing has been measured that a setting would choose by.
GROUP_WAIT_S = 60


class EmbeddingPaused(Exception):
    """347: the slice's embedding time is over before this document has all its vectors. Not an
    error of the document: it is not counted, and the next slice goes on with it."""

    def __init__(self, document_id: uuid.UUID | None = None) -> None:
        super().__init__("the slice's embedding time is over")
        self.document_id = document_id


@dataclass
class SliceClock:
    """The time of one slice (or one upload job), so that it ends before the worker's job limit.

    `progressed`: the slice got somewhere that stays (a document counted, its silver written, a
    request answered). A slice that did not may still ask once after `embed_until`, for one
    document's own texts (`late`): either the answer is the step forward, or the document fails
    and is counted. So each slice goes on by one step at least, a service that is away never
    pauses a document for ever, and the slice ends in time also when every request fails
    (R-347-0001 MAJOR-1): the last group request, then at most one more."""

    embed_until: float
    until: float
    progressed: bool = False
    late: bool = False  # the one request after `embed_until` was made

    @classmethod
    def start(cls) -> "SliceClock":
        now = time.monotonic()
        return cls(now + jobs.EMBED_STOP_S, now + jobs.SLICE_S + jobs.ITEM_TIMEOUT_S)

    def in_time(self) -> bool:
        return time.monotonic() < self.embed_until

    def may_embed(self) -> bool:
        return self.in_time() or not (self.progressed or self.late)

    def left(self) -> float:
        """What is left of the slice's whole time."""
        return max(self.until - time.monotonic(), 0.001)

    def budget(self, seconds: float) -> float:
        """`seconds`, or what is left of the slice's whole time when that is less."""
        return min(seconds, self.left())


class GroupEmbedClient:
    """An embedding client (`model`, `embed`) that answers from the group's vectors; a text the
    group does not hold is asked of `client`, alone, like before. With a `clock` (347) neither
    asks once the slice's embedding time is over."""

    def __init__(self, client, settings: Settings, clock: SliceClock | None = None):
        # EMBED_BATCH_SIZE is at most the request's limit (Settings refuses more at start).
        self.client = client
        self._settings = settings
        self._vectors: dict[str, tuple[list[float], dict[int, float], bool]] = {}
        self._waiting: dict[str, None] = {}
        self.documents: list[uuid.UUID] = []
        self._texts: dict[uuid.UUID, list[str]] = {}
        self._prepare_s = 0.0
        self.id = _group_id()
        self.clock = clock

    def may_embed(self) -> bool:
        return self.clock is None or self.clock.may_embed()

    def held(self, text: str) -> tuple[list[float], dict[int, float], bool] | None:
        """(dense, sparse, truncated) of a text the group embedded."""
        return self._vectors.get(text)

    def untouched(self, document_id: uuid.UUID) -> bool:
        """347: the time is over and none of the document's texts has a vector: there is nothing
        to make or to store of it in this slice."""
        texts = self._texts.get(document_id)
        return bool(texts) and not self.may_embed() and not any(t in self._vectors for t in texts)

    @property
    def model(self) -> str:
        return self.client.model

    @property
    def size(self) -> int:
        return self._settings.embed_batch_size

    def add(self, document_id: uuid.UUID, texts: list[str], prepare_s: float = 0.0) -> None:
        """The texts one document will ask for; `prepare_s` is what finding them took."""
        self.documents.append(document_id)
        self._texts[document_id] = texts
        self._prepare_s += prepare_s
        for text in texts:
            if text not in self._vectors:
                self._waiting[text] = None

    def full(self) -> bool:
        return len(self._waiting) >= self.size or len(self.documents) >= self.size

    def fits(self, texts: list[str]) -> bool:
        """Whether one more document's texts fit what is left of the group. An empty group takes
        any document: its own texts are its own time (R-327-0001 MINOR-1)."""
        if not self.documents:
            return True
        new = {t for t in texts if t not in self._vectors and t not in self._waiting}
        return len(self._waiting) + len(new) <= self.size and len(self.documents) < self.size

    async def flush(self) -> None:
        """Embed the waiting texts, `size` a request. Never raises for a failed request: its
        documents then ask for their own texts."""
        texts, requests, failed = list(self._waiting), 0, 0
        self._waiting.clear()
        began = time.perf_counter()
        for start in range(0, len(texts), self.size):
            if self.clock is not None and not self.clock.in_time():
                break  # 347: the documents whose texts are left are paused, or ask alone
            part = texts[start : start + self.size]
            requests += 1
            try:
                result = await self._ask(part)
            except Exception as exc:
                failed += 1
                # The type only: the message may hold content.
                log.warning(
                    "embed_group_failed group=%s texts=%d error=%s; each document asks alone",
                    self.id, len(part), type(exc).__name__,
                )  # fmt: skip
                continue
            for text, dense, sparse, cut in zip(
                part, result.dense, result.sparse, result.truncated, strict=True
            ):
                self._vectors[text] = (dense, sparse, cut)
        if self.documents:
            step_timing.emit_group(
                self._settings,
                self.id,
                texts=len(texts),
                requests=requests,
                failed=failed,
                embed_ms=(time.perf_counter() - began) * 1000,
                prepare_ms=self._prepare_s * 1000,
                documents=self.documents,
            )

    def clear(self) -> None:
        """The group's documents are done: a new group with a new id."""
        self._vectors.clear()
        self._waiting.clear()
        self.documents = []
        self._texts = {}
        self._prepare_s = 0.0
        self.id = _group_id()

    async def _ask(self, texts: list[str]) -> Embeddings:
        if self.clock is None:
            return await self.client.embed(texts)
        self.clock.late = self.clock.late or not self.clock.in_time()
        # No request outlasts the slice, whatever limit the client has of its own.
        async with asyncio.timeout(self.clock.left()):
            result = await self.client.embed(texts)
        self.clock.progressed = True
        return result

    async def embed(self, texts: list[str]) -> Embeddings:
        missing = list(dict.fromkeys(t for t in texts if t not in self._vectors))
        if missing:
            if not self.may_embed():
                raise EmbeddingPaused()
            result = await self._ask(missing)
            asked = zip(missing, result.dense, result.sparse, result.truncated, strict=True)
            found = {text: (dense, sparse, cut) for text, dense, sparse, cut in asked}
        else:
            found = {}
        rows = [self._vectors.get(t) or found[t] for t in texts]
        return Embeddings([r[0] for r in rows], [r[1] for r in rows], [r[2] for r in rows])


def _group_id() -> str:
    """Twelve letters: the log scrubber never takes a run of letters for a number (326)."""
    return "".join(chr(97 + int(c, 16)) for c in uuid.uuid4().hex[:12])


@dataclass
class Later:
    """A document whose first half is done; `finish` does the rest once its group is embedded."""

    document_id: uuid.UUID
    texts: list[str]
    finish: Callable[[], Awaitable[Any]]
    # What finding `texts` took: the group's line shows it (326).
    prepare_s: float = 0.0
    # 347: its silver was made in this slice; False for a document carried from the one before.
    fresh: bool = True


@dataclass
class Outcome:
    result: Any = None
    error: Exception | None = None
    # The item's own time limit ran out (jobs.ITEM_TIMEOUT_S).
    expired: bool = False
    seconds: float = 0.0


async def settle(call: Callable[[], Awaitable[Any]], budget: float) -> Outcome:
    """`call` within `budget` seconds; its result or its error, never raised. 320b: the time
    an item waits for its turn (`ahead.my_turn`) is added to its limit and is not in `seconds`."""
    limit, began = asyncio.timeout(budget), time.monotonic()
    held = ahead.Budget(limit)
    token = ahead.budget.set(held)
    try:
        async with limit:
            result = await call()
    except Exception as exc:
        expired = isinstance(exc, TimeoutError) and limit.expired()
        return Outcome(error=exc, expired=expired, seconds=_own(began, held))
    finally:
        ahead.budget.reset(token)
    return Outcome(result, seconds=_own(began, held))


async def _nothing() -> None:
    """The second half of an item that is given up."""


def _own(began: float, held: "ahead.Budget") -> float:
    return time.monotonic() - began - held.paused


class Window:
    """The items of a run whose second half waits for the group call, in their order. `record`
    gets every item's outcome in the order the items came, whichever half ended it. An error it
    raises ends the run: each item still waiting then goes to `abandon` (key, its `Later`) before
    the error goes on, so none is left half done unsaid (R-327-0001 MAJOR-2).

    The window goes ahead only after a success: the first item, and every item after one that
    failed, is finished alone. A run whose store or embedding service is down then stops after
    its five errors in a row (04-8) with as few documents begun as before. And a group waits at
    most GROUP_WAIT_S, a timer that also runs while the next items do (`take`, `run`): a job cut
    meanwhile (job limit, worker restart) cannot finish the waiting items, the next run does them
    again. The group call itself is not part of any item's time: each of its requests has the
    client's own time limit.

    320b, several items at once (`ahead.Ahead`, R-327-0002): the outcomes still come one by one in
    the order of the items, so "after a failure" (`_careful`) and "the oldest waiting item"
    (`_since`) are in that order: the item recorded after a failed one is finished alone, and the
    group's time counts from the put of its first item. Items whose first half was already running
    when an item failed go on; only what is put after it waits for the failure to be known. The
    timer is the runner's (`due`): it runs out whichever item in flight is running. When the run
    stops, every item in flight ends its first half and is then given its end (`take`): waiting for
    its gold, given up; ended, recorded. A stop therefore waits for the slowest item in flight. The
    second halves of a group run `width` at once and are recorded in order.

    347: with the group's `clock`, an item whose vectors do not fit the slice ends in
    `EmbeddingPaused`; `record` gets that outcome like any other and carries the item."""

    def __init__(
        self,
        group: GroupEmbedClient,
        record: Callable[[Any, Outcome], Awaitable[None]],
        abandon: Callable[[Any, Later], Awaitable[None]] | None = None,
        *,
        width: int = 1,
    ):
        self.group = group
        self._record = record
        self._abandon = abandon
        # 320b: how many second halves run at once; they are still recorded in order.
        self.width = width
        self._waiting: list[tuple[Any, Later, float]] = []
        self._careful = True
        self._since = 0.0

    def due(self) -> float | None:
        """When the waiting group is to be sent at the latest (time.monotonic), None without one."""
        return self._since + GROUP_WAIT_S if self._waiting else None

    async def _recorded(self, key: Any, outcome: Outcome) -> None:
        self._careful = outcome.error is not None
        if self.group.clock is not None and not isinstance(outcome.error, EmbeddingPaused):
            self.group.clock.progressed = True
        await self._record(key, outcome)

    async def _given_up(self, key: Any, later: Later) -> None:
        if self._abandon is not None:
            await self._abandon(key, later)

    async def _stopped_after(self, key: Any, outcome: Any) -> None:
        """An item that ended its first half while the run stopped: given up if it waits for its
        gold, else recorded as it ended. Its record may raise the stop again once more (its error
        counted first): the run is stopping already."""
        if not isinstance(outcome, Outcome):
            return  # its task was cancelled: the job itself is cut
        if isinstance(outcome.result, Later):
            await self._given_up(key, outcome.result)
            return
        if isinstance(outcome.error, EmbeddingPaused):
            await self._given_up(key, Later(outcome.error.document_id, [], _nothing))
            return
        with contextlib.suppress(Exception):
            await self._record(key, outcome)

    async def take(
        self, runner: "ahead.Ahead", after: Callable[[Any], Awaitable[None]] | None = None
    ) -> None:
        """Every outcome of `runner` (made by `self.runner`) into the window, in order; `after`
        after each, with its key. An error stops the run: the items in flight end their first
        half and get their end (`_stopped_after`) before the error goes on."""
        await runner.feed(self.put, after, self._stopped_after)

    def runner(self, items, call, **lanes) -> "ahead.Ahead":
        """An `ahead.Ahead` over `items` whose waits also send this window's group in time."""
        return ahead.Ahead(items, call, due=self.due, on_due=self.drain, **lanes)

    async def run(self, key: Any, call: Callable[[], Awaitable[Any]], budget: float) -> None:
        """One item: `call` within `budget` (as `settle`), then `put`. While it runs, a group whose
        oldest item has waited GROUP_WAIT_S is sent and its items finished, in order, before this
        one is recorded. When that stops the run, this item still ends its first half (as it did
        when the window was drained after it) and is then given up as well. A run of one item of
        `take`; a cut job cancels it."""
        single = self.runner([key], lambda _: settle(call, budget))
        async with single:
            await self.take(single)

    async def put(self, key: Any, outcome: Outcome) -> None:
        if isinstance(outcome.result, Later):
            later = outcome.result
            if later.fresh and self.group.clock is not None:
                self.group.clock.progressed = True
            if not self._waiting:
                self._since = time.monotonic()
            self._waiting.append((key, later, outcome.seconds))
            self.group.add(later.document_id, later.texts, later.prepare_s)
            waited = time.monotonic() - self._since >= GROUP_WAIT_S
            if self._careful or waited or self.group.full():
                await self.drain()
            return
        try:
            await self.drain()
        except Exception:
            await self._stopped_after(key, outcome)
            raise
        await self._recorded(key, outcome)

    async def drain(self) -> None:
        """The group call, then the second half of each waiting item within what is left of its
        own time (both halves together get jobs.ITEM_TIMEOUT_S, as one item did). A record that
        stops the run: the halves begun meanwhile end and are recorded, the ones not begun are
        given up."""
        if not self._waiting:
            self.group.clear()
            return
        waiting, self._waiting = self._waiting, []
        await self.group.flush()

        async def finish(entry: tuple[Any, Later, float]) -> Outcome:
            _, later, used = entry
            if self.group.untouched(later.document_id):
                return Outcome(error=EmbeddingPaused(later.document_id), seconds=used)
            left = max(jobs.ITEM_TIMEOUT_S - used, 0.001)
            if self.group.clock is not None:
                left = self.group.clock.budget(left)
            outcome = await settle(later.finish, left)
            if isinstance(outcome.error, EmbeddingPaused):
                outcome.error.document_id = later.document_id
            outcome.seconds += used
            return outcome

        try:
            halves = ahead.Ahead(waiting, finish, lane=lambda _: (None, self.width))
            async with halves:
                try:
                    async for (key, _, _), outcome in halves:
                        await self._recorded(key, outcome)
                except Exception:
                    for (key, _, _), outcome in await halves.rest():
                        await self._stopped_after(key, outcome)
                    for key, later, _ in waiting[halves.started :]:
                        await self._given_up(key, later)
                    raise
        finally:
            self.group.clear()
