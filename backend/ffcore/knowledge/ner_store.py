"""Kept NER results for the `pii_ner` ingest filter (04-10).

The model is the slowest step of a masked silver run and answers the same text the same way, so
its findings are kept: category, start, end and score. Never kept: the text, a name, a document or
a project. The key is an HMAC of the text with a secret of the installation; a plain hash of a
short title could be found again by trying names.

Everything that changes the answer is in the key (`ner.result_settings`): another model, revision,
category list or window finds no row. The rules that use the findings (the regex recognizers,
`trim_names`) run on every call.

Only `ingest_mask` reads here. The chat, the guardrail engine and the API's NER endpoint always
ask the model. A row that cannot be read or does not fit the text is logged and the model is
asked; a store that fails never stops a document and never lets a text through unmasked.
"""

import hashlib
import hmac
import json
import logging
from collections.abc import Collection, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert

from ffcore.core import db
from ffcore.guardrails.findings import Finding
from ffcore.guardrails.recognizers import ner
from ffcore.models.knowledge import NerResult

log = logging.getLogger("ffcore.knowledge.ner_store")

# A result nobody read for this long is removed by the daily retention pass. Above the weeks
# between two full silver runs; about 300 bytes per text.
KEEP_UNREAD_DAYS = 90
# `last_used_at` is written at most once a day per row, or every read would be a write.
TOUCH_AFTER = timedelta(days=1)


@dataclass
class Counts:
    stored: int = 0
    asked: int = 0
    # The run asked the model once (MINOR-2); until then every text asks it first.
    checked: bool = False


_counts: ContextVar[Counts | None] = ContextVar("ner_store_counts", default=None)


@contextmanager
def counting() -> Iterator[Counts]:
    """How many texts inside the block came from the store and how many from the model."""
    counts = Counts()
    token = _counts.set(counts)
    try:
        yield counts
    finally:
        _counts.reset(token)


def key(client, text: str, categories: Collection[str], settings) -> bytes:
    secret = settings.secret_key.get_secret_value().encode()
    derived = hmac.new(secret, b"ffcore.ner_results", hashlib.sha256).digest()
    made_by = ner.result_settings(client.model, client.revision, categories)
    message = json.dumps(made_by, sort_keys=True).encode() + b"\0" + text.encode()
    return hmac.new(derived, message, hashlib.sha256).digest()


def _fits(record, text: str, categories: Collection[str]) -> bool:
    """Findings as `HttpNer` gives them: inside the text, in order, not overlapping."""
    if not isinstance(record, list):
        return False
    at = 0
    for hit in record:
        if not (isinstance(hit, list) and len(hit) == 4):
            return False
        category, start, end, score = hit
        if not (isinstance(category, str) and category in categories):
            return False
        if type(start) is not int or type(end) is not int or type(score) not in (int, float):
            return False
        if not at <= start < end <= len(text):
            return False
        at = end
    return True


async def _read(row_key: bytes) -> list | None:
    async with db.session_scope() as session:
        row = (
            await session.execute(
                select(NerResult.findings, NerResult.last_used_at).where(NerResult.key == row_key)
            )
        ).one_or_none()
        if row is None:
            return None
        if row.last_used_at < datetime.now(UTC) - TOUCH_AFTER:
            await session.execute(
                update(NerResult).where(NerResult.key == row_key).values(last_used_at=func.now())
            )
            await session.commit()
        return row.findings


async def _write(row_key: bytes, findings: list) -> None:
    async with db.session_scope() as session:
        statement = insert(NerResult).values(key=row_key, findings=findings)
        await session.execute(
            statement.on_conflict_do_update(
                index_elements=[NerResult.key],
                set_={"findings": statement.excluded.findings, "last_used_at": func.now()},
            )
        )
        await session.commit()


async def _check(client) -> None:
    """One request per run before a kept result is used: `HttpNer` refuses an API on another
    model (`ner_model_mismatch`), which a run whose texts are all kept would otherwise not see.
    The error is the caller's, as for any text; a failed check is tried again by the next text."""
    try:
        await client.find(ner.READINESS_TEXT, ["PERSON"])
    except Exception as exc:
        log.error(
            "ner_store_check_failed code=%s error=%s",
            getattr(exc, "code", None),
            type(exc).__name__,
        )
        raise


async def find(client, text: str, categories: Collection[str], settings) -> list[Finding]:
    """`client.find`, from the store when it has this very text. Errors of the model are the
    caller's and are never kept; of a store error only the type is logged (its message may quote
    the row)."""
    if not client.model or not client.revision:
        return await client.find(text, categories)  # not configured: says so itself
    row_key, counts = key(client, text, categories, settings), _counts.get()
    if counts is not None and not counts.checked:
        await _check(client)
        counts.checked = True
    try:
        record = await _read(row_key)
    except Exception as exc:  # noqa: BLE001 - the model answers instead
        log.error("ner_store_read_failed error=%s", type(exc).__name__)
        record = None
    if record is not None:
        if _fits(record, text, categories):
            if counts is not None:
                counts.stored += 1
            return [
                Finding(
                    category,
                    start,
                    end,
                    score,
                    ner.evidence(client.model, client.revision, score),
                    text[start:end],
                )
                for category, start, end, score in record
            ]
        log.error("ner_store_record_broken key=%s", row_key.hex()[:12])
    findings = await client.find(text, categories)
    if counts is not None:
        counts.asked += 1
    record = [[f.category, f.start, f.end, f.score] for f in findings]
    if not _fits(record, text, categories):
        log.error("ner_store_not_kept key=%s", row_key.hex()[:12])
        return findings
    try:
        await _write(row_key, record)
    except Exception as exc:  # noqa: BLE001 - the text is masked; the next run asks again
        log.error("ner_store_write_failed error=%s", type(exc).__name__)
    return findings


async def purge(settings) -> int:
    """Removes the results nobody read for KEEP_UNREAD_DAYS, also those of an earlier model."""
    # The retention pass's own batched delete, on purpose: one way to remove rows in parts.
    from ffcore.services.retention_job import _delete_where

    cutoff = datetime.now(UTC) - timedelta(days=KEEP_UNREAD_DAYS)
    async with db.session_scope() as session:
        removed = await _delete_where(
            session,
            NerResult.__table__,
            NerResult.key,
            NerResult.last_used_at < cutoff,
            False,
            settings.retention_batch,
        )
    log.info("ner_store_purged rows=%d", removed)
    return removed
