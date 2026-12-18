"""FOLLOWUP-347 with the database: a document whose embedding does not fit one slice is finished
over several, in a data source's runs, a knowledge base rebuild and an upload, silver and gold.

EMBED_STOP_S is 0 here: a slice makes one embedding request (two texts) when it got nowhere else,
then every document that still needs vectors is carried to the next slice. The vectors made so far
stay in `chunks`; nothing is converted or embedded twice, and a document is found by search only
when it is whole. The times themselves: tests/unit/test_347_slice_clock.py.
"""

import asyncio
import json
import uuid
from collections import Counter
from datetime import UTC, datetime, timedelta

import pytest

from ffcore.knowledge import ingest, jobs, reindex_status
from ffcore.knowledge import worker as ingest_worker
from ffcore.sources import engine, scheduler
from tests.converters import convert_without_weights
from tests.integration import sources_support
from tests.integration.sources_support import (
    API,
    PROSE,
    RecordingQueue,
    create_fs_source,
    document_text,
    found,
    runs,
    sources_url,
    sync,
    write_tree,
)
from tests.integration.test_16_6_long_layer_runs import ArqLike, cursor, in_worker, slices, step
from tests.integration.test_327_group_embedding import Requests, assert_own_vectors, states

src_world = sources_support.src_world

LARGE = "# Büyük\n\n" + "\n\n".join(
    f"## Bölüm {n}\n\n" + (PROSE + f"bolum{n}x ") * 14 for n in range(12)
)
FILES = {
    "a.md": document_text("A", "isaretAx"),
    "b.md": LARGE,
    "c.md": document_text("C", "isaretCx"),
}
HALF = ("gated", "chunking", "embedding")


@pytest.fixture
def w(src_world, monkeypatch):
    """The world of the sources' tests with two texts a request and a slice that embeds no more
    than it must; `converted` counts the conversions by file name."""
    src_world["settings"] = src_world["settings"].model_copy(update={"embed_batch_size": 2})
    src_world["requests"] = Requests(monkeypatch)
    src_world["converted"] = Counter()
    monkeypatch.setattr(jobs, "EMBED_STOP_S", 0)
    monkeypatch.setattr(reindex_status, "PROGRESS_S", 0)
    monkeypatch.setattr(ingest_worker, "get_settings", lambda: src_world["settings"])
    monkeypatch.setattr(ingest, "HttpEmbedClient", ingest.LocalEmbedClient)
    real = ingest.ingest_document

    async def document(document_id, **kwargs):
        return await real(document_id, **{**kwargs, "convert": converter(src_world)})

    monkeypatch.setattr(ingest, "ingest_document", document)
    return src_world


def converter(w):
    def convert(path, filename, settings):
        w["converted"][filename] += 1
        return convert_without_weights(path, filename, settings)

    return convert


def source_with(w, files=FILES, width=1):
    write_tree(w["root"], files)
    source = create_fs_source(w, schedule={"kind": "manual"}, parallel_documents=width)
    response = w["admin"].put(
        sources_url(w, f"/{source['id']}/acl-mappings"),
        json={"mappings": [{"external_group": "*", "role": "analyst"}]},
    )
    assert response.status_code == 200, response.text
    sync(w, source["id"])
    function, run_id = w["sync_queue"].jobs.pop(0)
    in_worker(
        w,
        lambda: engine.run_raw(
            uuid.UUID(run_id),
            settings=w["settings"],
            store=jobs.get_vector_store(w["settings"]),
            ingest_queue=w["ingest_queue"],
        ),
    )
    return source


def loaded(w, monkeypatch, width=1):
    """The files indexed in one go, then without vectors: a rebuild embeds all of them again."""
    with monkeypatch.context() as whole:
        whole.setattr(jobs, "EMBED_STOP_S", 600)
        source = source_with(w, width=width)
        slices(w, slice_s=600)
    return source


def forget(w, pg):
    pg.execute("UPDATE chunks SET embedding = NULL, sparse = NULL WHERE kb_id = %s", (w["kb"],))
    w["requests"].texts.clear()
    w["converted"].clear()


def layer_run(w, source, layer):
    return next(r for r in runs(w, source["id"]) if r["layer"] == layer)


def asked(w):
    return Counter(text for request in w["requests"].texts for text in request)


def chunk_rows(pg, w):
    return pg.execute(
        "SELECT d.filename, c.ordinal, c.text, c.chunk_status, c.embedding::text FROM chunks c"
        " JOIN documents d ON d.id = c.document_id WHERE c.kb_id = %s ORDER BY 1, 2",
        (w["kb"],),
    ).fetchall()


def assert_whole(pg, w, converted):
    assert set(states(pg, w["kb"]).values()) == {("indexed", "")}
    texts = asked(w)
    assert set(texts.values()) == {1}, texts.most_common(3)  # each text embedded once
    assert all(len(request) <= 2 for request in w["requests"].texts)
    rows = [r for r in chunk_rows(pg, w) if r[3] != "skipped"]
    assert len(texts) == len({r[2] for r in rows}) >= 8
    assert all(r[4] is not None for r in rows)
    assert sorted(w["converted"].values()) == [1] * converted
    assert found(w, "analyst", "bolum11x")


def large_status(pg, w):
    ((status,),) = [
        (s[0],) for name, s in states(pg, w["kb"]).items() if name.endswith("b.md")
    ] or [("absent",)]
    return status


def until_half_done(pg, w, next_slice):
    """Slices until the large document holds some of its vectors and waits for the rest."""
    for _ in range(20):
        next_slice()
        (stored,) = pg.execute(
            "SELECT count(*) FROM chunks c JOIN documents d ON d.id = c.document_id"
            " WHERE c.kb_id = %s AND d.filename LIKE '%%b.md' AND c.embedding IS NOT NULL",
            (w["kb"],),
        ).fetchone()
        if stored and large_status(pg, w) == "embedding":
            return
    raise AssertionError("the large document was never half done")


# --- a data source's runs ---------------------------------------------------------------------


@pytest.mark.parametrize("width", [1, 3])
def test_347_a_source_silver_run_finishes_over_slices(w, pg, width):
    source = source_with(w, width=width)
    results = slices(w, convert=converter(w), slice_s=600)
    assert len(results) > 3
    run = layer_run(w, source, "silver")
    assert (run["status"], run["listed"], run["added"], run["updated"]) == ("completed", 3, 3, 0)
    assert run["errors"] == []
    assert_whole(pg, w, converted=3)
    assert_vectors(pg, w)


@pytest.mark.parametrize("width", [1, 3])
def test_347_a_source_gold_run_finishes_over_slices(w, pg, monkeypatch, width):
    source = loaded(w, monkeypatch, width)
    forget(w, pg)
    sync(w, source["id"], layer="gold", mode="full")
    assert len(slices(w, slice_s=600)) > 3
    run = layer_run(w, source, "gold")
    assert (run["status"], run["listed"], run["updated"]) == ("completed", 3, 3)
    assert run["errors"] == []
    assert_whole(pg, w, converted=0)
    assert_vectors(pg, w)


def assert_vectors(pg, w):
    from tests.integration import test_327_group_embedding as group

    count, group.COUNT = group.COUNT, 4
    try:
        assert_own_vectors(pg, w)
    finally:
        group.COUNT = count


def test_347_a_half_done_document_is_not_found(w, pg):
    source_with(w)
    until_half_done(pg, w, lambda: step(w, convert=converter(w), slice_s=600))
    assert not found(w, "analyst", "bolum0x")
    slices(w, convert=converter(w), slice_s=600)
    assert found(w, "analyst", "bolum0x")


def test_347_a_cancelled_waiting_run_leaves_no_half_document(w, pg):
    """S2: the cancel closes the run in the API; the document is `failed` with `run_stopped`, its
    item stays open and the next delta finishes it with the vectors it has."""
    source = source_with(w)
    until_half_done(pg, w, lambda: step(w, convert=converter(w), slice_s=600))
    run = layer_run(w, source, "silver")
    answer = w["admin"].post(sources_url(w, f"/{source['id']}/runs/{run['id']}/cancel"))
    assert answer.json()["status"] == "cancelled", answer.text
    assert {s for s, _ in states(pg, w["kb"]).values()}.isdisjoint(HALF)
    assert ("failed", "run_stopped") in states(pg, w["kb"]).values()
    w["ingest_queue"].jobs.clear()
    sync(w, source["id"], layer="silver", mode="delta")
    slices(w, convert=converter(w), slice_s=600)
    assert set(states(pg, w["kb"]).values()) == {("indexed", "")}
    assert set(asked(w).values()) == {1}


def test_347_an_abandoned_run_leaves_no_half_document(w, pg):
    source = source_with(w)
    until_half_done(pg, w, lambda: step(w, convert=converter(w), slice_s=600))
    now = datetime.now(UTC)
    progress = {**json.loads(cursor(pg, source)), "at": (now - timedelta(hours=30)).isoformat()}
    pg.execute(
        "UPDATE source_sync_state SET cursor = %s WHERE data_source_id = %s AND layer = 'silver'",
        (json.dumps(progress), source["id"]),
    )
    pg.execute(
        "UPDATE sync_runs SET started_at = %s WHERE data_source_id = %s AND layer = 'silver'",
        (now - timedelta(hours=40), source["id"]),
    )
    asyncio.run(scheduler.tick(now=now, settings=w["settings"], sync_queue=RecordingQueue()))
    assert layer_run(w, source, "silver")["error"] == "run_abandoned"
    assert states(pg, w["kb"])
    assert {s for s, _ in states(pg, w["kb"]).values()}.isdisjoint(HALF)


def cut(w, monkeypatch, work, *, job_limit):
    """The worker cancels the job at its first embedding request."""
    real, task = ingest.LocalEmbedClient.embed, None

    async def embed(client, texts):
        task.cancel()
        await asyncio.sleep(30)

    async def go():
        nonlocal task
        task = asyncio.create_task(work())
        with pytest.raises(asyncio.CancelledError):
            await task

    with monkeypatch.context() as patched:
        patched.setattr(ingest.LocalEmbedClient, "embed", embed)
        patched.setattr(jobs, "INGEST_JOB_TIMEOUT_S", job_limit)
        in_worker(w, go)
    assert ingest.LocalEmbedClient.embed is real


def source_slice(w, run_id):
    return engine.run_layer(
        uuid.UUID(run_id),
        settings=w["settings"],
        store=jobs.get_vector_store(w["settings"]),
        embed_client=ingest.LocalEmbedClient(w["settings"]),
        convert=converter(w),
        ingest_queue=w["ingest_queue"],
        slice_s=600,
    )


def test_347_a_worker_restart_mid_slice_loses_and_repeats_nothing(w, pg, monkeypatch):
    source = source_with(w)
    until_half_done(pg, w, lambda: step(w, convert=converter(w), slice_s=600))
    job = w["ingest_queue"].jobs.pop(0)
    before = layer_run(w, source, "silver")["listed"]
    cut(w, monkeypatch, lambda: source_slice(w, job[1]), job_limit=3600)
    run = layer_run(w, source, "silver")
    assert (run["status"], run["listed"]) == ("running", before)
    w["ingest_queue"].jobs.append(job)  # arq runs the same message again
    slices(w, convert=converter(w), slice_s=600)
    run = layer_run(w, source, "silver")
    assert (run["status"], run["listed"], run["added"]) == ("completed", 3, 3)
    assert set(states(pg, w["kb"]).values()) == {("indexed", "")}


def test_347_a_run_that_ends_with_an_error_leaves_no_half_document(w, pg, monkeypatch):
    source = source_with(w)
    until_half_done(pg, w, lambda: step(w, convert=converter(w), slice_s=600))
    job = w["ingest_queue"].jobs.pop(0)
    cut(w, monkeypatch, lambda: source_slice(w, job[1]), job_limit=0)
    run = layer_run(w, source, "silver")
    assert (run["status"], run["error"]) == ("failed", "run_timeout")
    assert {s for s, _ in states(pg, w["kb"]).values()}.isdisjoint(HALF)
    assert ("b.md", "run_stopped") in [(e["external_id"], e["code"]) for e in run["errors"]]


# --- a knowledge base rebuild ------------------------------------------------------------------


class RebuildJobs:
    """A rebuild asked for over the API and the ingest worker's jobs of it."""

    def __init__(self, w, layer, full=True):
        self.w, self.redis = w, ArqLike()
        self.args = self.request(layer, full)

    def request(self, layer, full):
        answer = self.w["admin"].post(self.url("/reindex"), json={"layer": layer, "full": full})
        assert answer.status_code == 202, answer.text
        # The message stays in the recording queue: its length makes the next job id.
        self.redis.jobs.append(
            (answer.json()["job_id"], None, "reindex_job", (self.w["kb"], layer, full))
        )

    def url(self, suffix=""):
        return f"{API}/projects/{self.w['project']}/knowledge-bases/{self.w['kb']}{suffix}"

    @property
    def record(self):
        return self.w["admin"].get(self.url()).json()["last_reindex"]

    def work(self, job):
        job_id, _, function, args = job
        assert function == "reindex_job"
        return ingest_worker.reindex_job({"redis": self.redis, "job_id": job_id}, *args)

    def step(self):
        job = self.redis.jobs.pop(0)
        return in_worker(self.w, lambda: self.work(job))

    def rest(self):
        results = []
        while self.redis.jobs:
            results.append(self.step())
        return results


@pytest.mark.parametrize("width", [1, 3])
@pytest.mark.parametrize("layer", ["silver", "gold"])
def test_347_a_rebuild_finishes_over_slices(w, pg, monkeypatch, layer, width):
    loaded(w, monkeypatch, width)
    whole = chunk_rows(pg, w)
    forget(w, pg)
    work = RebuildJobs(w, layer)
    results = work.rest()
    assert len(results) > 3 and results[-1]["finished"]
    assert (work.record["status"], work.record["done"], work.record["failed"]) == (
        "completed", 3, 0,
    )  # fmt: skip
    assert_whole(pg, w, converted=3 if layer == "silver" else 0)
    assert chunk_rows(pg, w) == whole  # as made in one go: texts, order, states, vectors


def test_347_a_cancelled_waiting_rebuild_leaves_no_half_document(w, pg, monkeypatch):
    loaded(w, monkeypatch)
    forget(w, pg)
    work = RebuildJobs(w, "silver")
    until_half_done(pg, w, work.step)
    answer = w["admin"].post(work.url("/reindex/cancel")).json()
    assert answer["status"] == "cancelled" and answer["failed"] >= 1
    found_ = states(pg, w["kb"])
    assert {s for s, _ in found_.values()}.isdisjoint(HALF)
    assert ("failed", "run_stopped") in found_.values()
    assert [r["status"] for r in work.rest()] == ["cancelled"]
    assert states(pg, w["kb"]) == found_
    # The next rebuild of what failed finishes it with the vectors it has.
    again = RebuildJobs(w, "silver", full=False)
    again.rest()
    assert set(states(pg, w["kb"]).values()) == {("indexed", "")}


def test_347_a_cancel_leaves_alone_what_another_job_finished(w, pg, monkeypatch):
    """The record names the documents that were carried; one may be whole by now."""
    loaded(w, monkeypatch)
    forget(w, pg)
    work = RebuildJobs(w, "silver")
    until_half_done(pg, w, work.step)
    pg.execute("UPDATE documents SET status = 'indexed' WHERE kb_id = %s", (w["kb"],))
    answer = w["admin"].post(work.url("/reindex/cancel")).json()
    assert (answer["status"], answer["failed"]) == ("cancelled", 0)
    assert set(states(pg, w["kb"]).values()) == {("indexed", "")}


def test_347_a_rebuild_that_takes_over_marks_what_the_old_one_left(w, pg, monkeypatch):
    """The waiting rebuild's message was lost for a day: a new request takes its place. What the
    new one does is not written over by the old one's late message."""
    loaded(w, monkeypatch)
    forget(w, pg)
    old = RebuildJobs(w, "silver")
    until_half_done(pg, w, old.step)
    at = (datetime.now(UTC) - reindex_status.WAITING_ABANDON_AFTER - timedelta(hours=1)).isoformat()
    pg.execute(
        "UPDATE knowledge_bases SET last_reindex = jsonb_set(last_reindex, '{updated_at}',"
        " to_jsonb(%s::text)) WHERE id = %s",
        (at, w["kb"]),
    )
    new = RebuildJobs(w, "gold")
    assert {s for s, _ in states(pg, w["kb"]).values()}.isdisjoint(HALF)
    new.rest()
    after = states(pg, w["kb"])
    assert [r["status"] for r in old.rest()] == ["superseded"]
    assert states(pg, w["kb"]) == after and set(after.values()) == {("indexed", "")}


@pytest.mark.parametrize("layer", ["silver", "gold"])
def test_347_a_rebuild_s_slice_run_again_counts_once(w, pg, monkeypatch, layer):
    loaded(w, monkeypatch)
    forget(w, pg)
    work = RebuildJobs(w, layer)
    until_half_done(pg, w, work.step)
    job = work.redis.jobs.pop(0)
    cut(w, monkeypatch, lambda: work.work(job), job_limit=3600)
    assert work.record["status"] == "running"
    work.redis.jobs.append(job)
    work.rest()
    record = work.record
    assert (record["status"], record["done"], record["failed"]) == ("completed", 3, 0)
    assert set(states(pg, w["kb"]).values()) == {("indexed", "")}


def cut_after_the_pause(w, monkeypatch, work):
    """The worker shuts down when the large document was paused, before the slice wrote where it
    stopped: arq runs the same message again, from the same place."""

    def write(position):
        raise asyncio.CancelledError()

    async def go():
        with pytest.raises(asyncio.CancelledError):
            await work()

    with monkeypatch.context() as patched:
        patched.setattr(ingest.Position, "write", write)
        in_worker(w, go)


def large_first(pg, w):
    """The first document of the slice gets a request whatever the time is: it ends half done."""
    pg.execute(
        "UPDATE documents SET created_at = created_at - interval '1 hour'"
        " WHERE kb_id = %s AND filename LIKE '%%b.md'",
        (w["kb"],),
    )


@pytest.mark.parametrize("full", [False, True])
def test_347_a_gold_rebuild_cut_after_a_pause_finds_the_document_again(w, pg, monkeypatch, full):
    loaded(w, monkeypatch)
    forget(w, pg)
    work = RebuildJobs(w, "gold", full=full)
    large_first(pg, w)
    cut_after_the_pause(w, monkeypatch, lambda: work.work(work.redis.jobs[0]))
    assert large_status(pg, w) == "embedding"
    work.rest()
    assert work.record["status"] == "completed"
    assert set(states(pg, w["kb"]).values()) == {("indexed", "")}


@pytest.mark.parametrize("uploaded", [False, True])
def test_347_a_preset_rebuild_cut_after_a_pause_finds_the_document_again(
    w, pg, monkeypatch, uploaded
):
    """R-347-0001 MINOR-1: the preset selects by the problem, and the paused document has it no
    more. A new version that waits for its own job meanwhile (`uploaded`) is left to that job."""
    loaded(w, monkeypatch)
    forget(w, pg)
    pg.execute(
        "UPDATE documents SET status = 'timeout' WHERE kb_id = %s AND filename LIKE '%%b.md'",
        (w["kb"],),
    )
    work = RebuildJobs(w, "silver")
    (job,) = work.redis.jobs
    work.redis.jobs[0] = (*job[:3], (w["kb"], "silver", True, False, "timeout"))
    cut_after_the_pause(w, monkeypatch, lambda: work.work(work.redis.jobs[0]))
    assert large_status(pg, w) in HALF
    if uploaded:
        pg.execute(
            "UPDATE documents SET status = 'pending' WHERE kb_id = %s AND filename LIKE '%%b.md'",
            (w["kb"],),
        )
    work.rest()
    record = work.record
    assert (record["status"], record["failed"]) == ("completed", 0)
    assert record["documents"] == record["done"] == (0 if uploaded else 1)
    assert large_status(pg, w) == ("pending" if uploaded else "indexed")
    assert sum(w["converted"].values()) == 1  # its silver is not made again


@pytest.mark.parametrize("mode", ["delta", "full"])
def test_347_a_source_gold_run_cut_after_a_pause_finds_the_document_again(w, pg, monkeypatch, mode):
    source = loaded(w, monkeypatch)
    forget(w, pg)
    sync(w, source["id"], layer="gold", mode=mode)
    large_first(pg, w)
    cut_after_the_pause(w, monkeypatch, lambda: source_slice(w, w["ingest_queue"].jobs[0][1]))
    assert large_status(pg, w) == "embedding"
    slices(w, slice_s=600)
    run = layer_run(w, source, "gold")
    assert (run["status"], run["errors"]) == ("completed", [])
    assert set(states(pg, w["kb"]).values()) == {("indexed", "")}


def test_347_a_rebuild_that_meets_the_job_limit_leaves_no_half_document(w, pg, monkeypatch):
    loaded(w, monkeypatch)
    forget(w, pg)
    work = RebuildJobs(w, "silver")
    until_half_done(pg, w, work.step)
    job = work.redis.jobs.pop(0)
    cut(w, monkeypatch, lambda: work.work(job), job_limit=0)
    assert (work.record["status"], work.record["error"]) == ("failed", "run_timeout")
    assert {s for s, _ in states(pg, w["kb"]).values()}.isdisjoint(HALF)


@pytest.mark.parametrize("layer", ["silver", "gold"])
def test_347_a_document_changed_between_slices_is_not_taken_back(w, pg, monkeypatch, layer):
    """Another job finished the document meanwhile: the rebuild ends, it stays whole. A new
    version that waits for its own job is not published from the old silver."""
    loaded(w, monkeypatch)
    forget(w, pg)
    work = RebuildJobs(w, layer)
    until_half_done(pg, w, work.step)
    pg.execute(
        "UPDATE documents SET status = 'pending' WHERE kb_id = %s AND filename LIKE '%%b.md'",
        (w["kb"],),
    )
    work.rest()
    assert (work.record["status"], work.record["done"]) == ("completed", 3)
    # Silver makes it from raw, the current version; gold leaves it to its own job.
    assert large_status(pg, w) == ("indexed" if layer == "silver" else "pending")


# --- an upload (S1) -----------------------------------------------------------------------------


def upload_job(w, pg):
    files = {"files": ("b.md", LARGE.encode(), "text/markdown")}
    url = f"{API}/projects/{w['project']}/knowledge-bases/{w['kb']}/documents"
    answer = w["analyst"].post(url, files=files)
    assert answer.status_code < 300, answer.text
    ((function, document_id),) = w["ingest_queue"].jobs
    w["ingest_queue"].jobs.clear()
    assert function == "ingest_document_job"
    return document_id


def upload_step(w, redis, job_id, args):
    ctx = {"redis": redis, "job_id": job_id}
    return in_worker(w, lambda: ingest_worker.ingest_document_job(ctx, *args))


def test_347_a_large_upload_finishes_over_jobs(w, pg):
    document_id, redis = upload_job(w, pg), ArqLike()
    result, ids = upload_step(w, redis, "root", (document_id,)), []
    assert result["status"] == "embedding"
    # arq runs the first job again: the rest is queued once, under its fixed id.
    upload_step(w, redis, "root", (document_id,))
    assert len(redis.jobs) == 1
    while redis.jobs:
        job_id, queue, function, args = redis.jobs.pop(0)
        assert (queue, function) == (w["settings"].arq_queue_ingest, "ingest_document_job")
        ids.append(job_id)
        result = upload_step(w, redis, job_id, args)
    assert result["status"] == "indexed"
    assert ids == [f"root:{n}" for n in range(1, len(ids) + 1)] and len(ids) > 2
    assert found(w, "analyst", "bolum11x")
    assert set(asked(w).values()) == {1}


def test_347_a_late_part_of_a_replaced_upload_does_nothing(w, pg):
    document_id, redis = upload_job(w, pg), ArqLike()
    upload_step(w, redis, "root", (document_id,))
    pg.execute("UPDATE documents SET status = 'pending' WHERE id = %s", (document_id,))
    w["requests"].texts.clear()
    job_id, _, _, args = redis.jobs.pop(0)
    assert upload_step(w, redis, job_id, args)["status"] == "pending"
    assert redis.jobs == [] and w["requests"].texts == []
