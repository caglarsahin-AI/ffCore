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
from ffcore.knowledge import jobs, step_timing
from ffcore.knowledge.embed import Embeddings

log = logging.getLogger("ffcore.knowledge.ingest")

# K-106-0076: a silver group is sent at the latest when its oldest item has waited this long, so
# the progress lags, and a cut job does again, at most this much work. A timer: it runs out also
# while the next item is in its first half (R-327-0001 MAJOR-1). A constant, not a setting:
# nothing has been measured that a setting would choose by.
GROUP_WAIT_S = 60


class GroupEmbedClient:
    """An embedding client (`model`, `embed`) that answers from the group's vectors; a text the
    group does not hold is asked of `client`, alone, like before."""

    def __init__(self, client, settings: Settings):
        # EMBED_BATCH_SIZE is at most the request's limit (Settings refuses more at start).
        self.client = client
        self._settings = settings
        self._vectors: dict[str, tuple[list[float], dict[int, float], bool]] = {}
        self._waiting: dict[str, None] = {}
        self.documents: list[uuid.UUID] = []
        self._prepare_s = 0.0
        self.id = _group_id()

    @property
    def model(self) -> str:
        return self.client.model

    @property
    def size(self) -> int:
        return self._settings.embed_batch_size

    def add(self, document_id: uuid.UUID, texts: list[str], prepare_s: float = 0.0) -> None:
        """The texts one document will ask for; `prepare_s` is what finding them took."""
        self.documents.append(document_id)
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
            part = texts[start : start + self.size]
            requests += 1
            try:
                result = await self.client.embed(part)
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
        self._prepare_s = 0.0
        self.id = _group_id()

    async def embed(self, texts: list[str]) -> Embeddings:
        missing = list(dict.fromkeys(t for t in texts if t not in self._vectors))
        if missing:
            result = await self.client.embed(missing)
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


@dataclass
class Outcome:
    result: Any = None
    error: Exception | None = None
    # The item's own time limit ran out (jobs.ITEM_TIMEOUT_S).
    expired: bool = False
    seconds: float = 0.0


async def settle(call: Callable[[], Awaitable[Any]], budget: float) -> Outcome:
    """`call` within `budget` seconds; its result or its error, never raised."""
    limit, began = asyncio.timeout(budget), time.monotonic()
    try:
        async with limit:
            result = await call()
    except Exception as exc:
        expired = isinstance(exc, TimeoutError) and limit.expired()
        return Outcome(error=exc, expired=expired, seconds=time.monotonic() - began)
    return Outcome(result, seconds=time.monotonic() - began)


class Window:
    """The items of a run whose second half waits for the group call, in their order. `record`
    gets every item's outcome in the order the items came, whichever half ended it. An error it
    raises ends the run: each item still waiting then goes to `abandon` (key, its `Later`) before
    the error goes on, so none is left half done unsaid (R-327-0001 MAJOR-2).

    The window goes ahead only after a success: the first item, and every item after one that
    failed, is finished alone. A run whose store or embedding service is down then stops after
    its five errors in a row (04-8) with as few documents begun as before. And a group waits at
    most GROUP_WAIT_S, a timer that also runs while the next item does (`run`): a job cut
    meanwhile (job limit, worker restart) cannot finish the waiting items, the next run does them
    again. The group call itself is not part of any item's time: each of its requests has the
    client's own time limit."""

    def __init__(
        self,
        group: GroupEmbedClient,
        record: Callable[[Any, Outcome], Awaitable[None]],
        abandon: Callable[[Any, Later], Awaitable[None]] | None = None,
    ):
        self.group = group
        self._record = record
        self._abandon = abandon
        self._waiting: list[tuple[Any, Later, float]] = []
        self._careful = True
        self._since = 0.0

    async def _recorded(self, key: Any, outcome: Outcome) -> None:
        self._careful = outcome.error is not None
        await self._record(key, outcome)

    async def _given_up(self, key: Any, later: Later) -> None:
        if self._abandon is not None:
            await self._abandon(key, later)

    async def _stopped_after(self, key: Any, outcome: Outcome) -> None:
        """An item that ended its first half while the waiting ones stopped the run: given up if
        it waits for its gold, else recorded as it ended. Its record may raise the stop again
        once more (its error counted first): the run is stopping already."""
        if isinstance(outcome.result, Later):
            await self._given_up(key, outcome.result)
            return
        with contextlib.suppress(Exception):
            await self._record(key, outcome)

    async def run(self, key: Any, call: Callable[[], Awaitable[Any]], budget: float) -> None:
        """One item: `call` within `budget` (as `settle`), then `put`. While it runs, a group whose
        oldest item has waited GROUP_WAIT_S is sent and its items finished, in order, before this
        one is recorded. When that stops the run, this item still ends its first half (as it did
        when the window was drained after it) and is then given up as well."""
        task = asyncio.ensure_future(settle(call, budget))
        try:
            while self._waiting and not task.done():
                left = self._since + GROUP_WAIT_S - time.monotonic()
                if left > 0:
                    await asyncio.wait({task}, timeout=left)
                    continue
                try:
                    await self.drain()
                except Exception:
                    await self._stopped_after(key, await task)
                    raise
            outcome = await task
        finally:
            if not task.done():  # the job was cut meanwhile
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await task
        await self.put(key, outcome)

    async def put(self, key: Any, outcome: Outcome) -> None:
        if isinstance(outcome.result, Later):
            later = outcome.result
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
        own time (both halves together get jobs.ITEM_TIMEOUT_S, as one item did)."""
        if not self._waiting:
            self.group.clear()
            return
        waiting, self._waiting = self._waiting, []
        await self.group.flush()
        try:
            for n, (key, later, used) in enumerate(waiting):
                outcome = await settle(later.finish, max(jobs.ITEM_TIMEOUT_S - used, 0.001))
                outcome.seconds += used
                try:
                    await self._recorded(key, outcome)
                except Exception:
                    for rest_key, rest, _ in waiting[n + 1 :]:
                        await self._given_up(rest_key, rest)
                    raise
        finally:
            self.group.clear()
