"""16-6 (BUG-288): a silver or gold run longer than the ingest worker's job limit goes on in slices.

A budget of 0 seconds is one item per slice. `slices()` is the ingest worker: it takes the jobs
from the queue in order and gives the run the queue to put itself back on.
"""

import asyncio
import json
import logging
import uuid
from datetime import UTC, datetime, timedelta

import pytest

from ffcore.knowledge import embed_group, ingest, jobs
from ffcore.knowledge import worker as ingest_worker
from ffcore.sources import engine, scheduler
from ffcore.sources.base import SourceError
from tests.converters import convert_without_weights
from tests.integration import sources_support
from tests.integration.engines import worker_engine
from tests.integration.sources_support import (
    RecordingQueue,
    create_fs_source,
    document_text,
    documents,
    drain,
    runs,
    sources_url,
    sync,
    write_tree,
)

src_world = sources_support.src_world
NAMES = [f"b{n}.md" for n in range(5)]


def in_worker(w, work):
    async def go():
        async with worker_engine(w["database_url"]):
            return await work()

    return asyncio.run(go())


async def one_slice(w, run_id, *, convert=convert_without_weights, slice_s=0.0):
    return await engine.run_layer(
        uuid.UUID(run_id),
        settings=w["settings"],
        store=jobs.get_vector_store(w["settings"]),
        embed_client=ingest.LocalEmbedClient(w["settings"]),
        convert=convert,
        ingest_queue=w["ingest_queue"],
        slice_s=slice_s,
    )


def step(w, **options):
    """The next job of the ingest queue."""
    function, run_id = w["ingest_queue"].jobs.pop(0)
    assert function == engine.SOURCE_LAYER_JOB
    return in_worker(w, lambda: one_slice(w, run_id, **options))


def slices(w, **options):
    results = []
    while w["ingest_queue"].jobs:
        results.append(step(w, **options))
    return results


def raw_only(w, monkeypatch=None, schedule=None):
    """A source with five files read and its first silver run queued."""
    write_tree(w["root"], {name: document_text(name, f"isaret{name[1]}") for name in NAMES})
    # 320b: these runs are watched document by document; several at once is test_320b_*.
    source = create_fs_source(w, schedule=schedule or {"kind": "manual"}, parallel_documents=1)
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
    assert len(w["ingest_queue"].jobs) == 1
    return source


def silver(w, source):
    (run,) = [r for r in runs(w, source["id"]) if r["layer"] == "silver"][:1]
    return run


def recording_items(monkeypatch, fail=()):
    """The items the silver run worked on, in order."""
    seen, real = [], engine._silver_item

    async def item(row, *args, **kwargs):
        seen.append(row.external_id)
        if row.external_id in fail:
            raise SourceError("item_malformed", "broken")
        return await real(row, *args, **kwargs)

    monkeypatch.setattr(engine, "_silver_item", item)
    return seen


def cursor(pg, source, layer="silver"):
    row = pg.execute(
        "SELECT cursor FROM source_sync_state WHERE data_source_id = %s AND layer = %s",
        (source["id"], layer),
    ).fetchone()
    return row and row[0]


def test_16_6_silver_goes_on_in_slices_as_one_run(src_world, pg, monkeypatch):
    w = src_world
    source = raw_only(w)
    seen = recording_items(monkeypatch)
    results = slices(w)
    assert [r["status"] for r in results] == ["running"] * 4 + ["completed"]
    assert seen == NAMES  # each once, in order
    run = silver(w, source)
    assert (run["status"], run["listed"], run["added"], run["errors"]) == ("completed", 5, 5, [])
    assert len([r for r in runs(w, source["id"]) if r["layer"] == "silver"]) == 1
    assert len(documents(pg, w["kb"])) == 5
    assert datetime.fromisoformat(cursor(pg, source)) == datetime.fromisoformat(run["started_at"])


def test_16_6_a_full_silver_run_takes_every_item_once(src_world, monkeypatch):
    w = src_world
    source = raw_only(w)
    slices(w)
    seen = recording_items(monkeypatch)
    sync(w, source["id"], layer="silver", mode="full")
    assert len(slices(w)) == 5
    assert seen == NAMES
    run = silver(w, source)
    assert (run["listed"], run["added"], run["updated"]) == (5, 0, 5)


def test_16_6_progress_is_visible_and_a_waiting_upload_goes_first(src_world, pg):
    w = src_world
    source = raw_only(w)
    w["ingest_queue"].jobs.append(("ingest_document_job", "upload"))
    started = None
    for done in (1, 2):
        assert step(w)["status"] == "running"
        run = silver(w, source)
        assert (run["status"], run["listed"], run["added"]) == ("running", done, done)
        started = started or run["started_at"]
        assert run["started_at"] == started and run["ended_at"] is None
        if done == 1:
            # The run put itself behind the upload that came while it worked.
            assert [job[0] for job in w["ingest_queue"].jobs] == [
                "ingest_document_job",
                engine.SOURCE_LAYER_JOB,
            ]
            w["ingest_queue"].jobs.pop(0)
    response = w["admin"].post(sources_url(w, f"/{source['id']}/sync"), json={})
    assert response.status_code == 409  # still the one active run


def test_16_6_gold_goes_on_in_slices(src_world, pg, monkeypatch):
    w = src_world
    source = raw_only(w)
    slices(w)
    done, real = [], ingest._gold

    async def gold(document_id, **kwargs):
        done.append(document_id)
        return await real(document_id, **kwargs)

    monkeypatch.setattr(ingest, "_gold", gold)
    sync(w, source["id"], layer="gold", mode="full")
    assert [r["status"] for r in slices(w)] == ["running"] * 4 + ["completed"]
    assert len(done) == 5 and {d[0] for d in documents(pg, w["kb"])} == set(done)
    (run,) = [r for r in runs(w, source["id"]) if r["layer"] == "gold"]
    assert (run["listed"], run["updated"]) == (5, 5) and run["reused"] >= 5


def test_16_6_a_second_message_never_runs_the_same_run_beside_the_first(src_world, monkeypatch):
    w = src_world
    raw_only(w)
    (job,) = w["ingest_queue"].jobs
    seen = recording_items(monkeypatch)

    async def both():
        return await asyncio.gather(
            one_slice(w, job[1]), one_slice(w, job[1]), return_exceptions=True
        )

    w["ingest_queue"].jobs.clear()
    results = in_worker(w, both)
    refused = [r for r in results if isinstance(r, SourceError)]
    assert [r.code for r in refused] == ["run_not_queued"] and seen == NAMES[:1]
    # A repeated message between two slices takes the next slice; the run's own message then
    # finds nothing to take, or the following slice: never an item twice.
    w["ingest_queue"].jobs.append(job)
    while w["ingest_queue"].jobs:
        try:
            step(w)
        except SourceError as exc:
            assert exc.code == "run_not_queued"
    assert seen == NAMES


def test_16_6_an_item_error_is_kept_over_the_slices(src_world, pg, monkeypatch):
    w = src_world
    source = raw_only(w)
    seen = recording_items(monkeypatch, fail={"b1.md"})
    slices(w)
    assert seen == NAMES  # not tried again in this run
    run = silver(w, source)
    assert run["status"] == "completed" and (run["listed"], run["added"]) == (5, 4)
    assert [(e["external_id"], e["code"]) for e in run["errors"]] == [("b1.md", "item_malformed")]
    assert cursor(pg, source) is None  # the layer's cursor stays where it was


def test_16_6_cancel_between_slices(src_world, monkeypatch):
    w = src_world
    source = raw_only(w)
    seen = recording_items(monkeypatch)
    step(w)
    run = silver(w, source)
    url = sources_url(w, f"/{source['id']}/runs/{run['id']}/cancel")
    # It waits for its turn: cancelled at once, and the late message is refused (r1 NOTE 2).
    answer = w["admin"].post(url)
    assert answer.status_code == 200 and answer.json()["status"] == "cancelled"
    with pytest.raises(SourceError) as refused:
        step(w)
    assert refused.value.code == "run_not_queued" and w["ingest_queue"].jobs == []
    run = silver(w, source)
    assert run["ended_at"] is not None and w["admin"].post(url).status_code == 409
    assert (run["status"], run["listed"]) == ("cancelled", 1) and seen == NAMES[:1]
    # The source is free, and the next run takes the rest.
    sync(w, source["id"], layer="silver", mode="delta")
    slices(w)
    assert seen == NAMES and silver(w, source)["added"] == 4


def test_16_6_a_failing_slice_ends_the_run(src_world, monkeypatch):
    w = src_world
    source = raw_only(w)
    step(w)
    with monkeypatch.context() as patched:

        def broken(*args, **kwargs):
            raise SourceError("config_invalid", "x")

        patched.setattr(engine, "make_driver", broken)
        assert step(w) == {"status": "failed", "error": "config_invalid"}
    run = silver(w, source)
    assert (run["status"], run["error"], run["listed"]) == ("failed", "config_invalid", 1)
    assert sync(w, source["id"], layer="silver", mode="delta")["status"] == "queued"


def test_16_6_a_queue_that_refuses_the_rest_ends_the_run(src_world, monkeypatch):
    w = src_world
    source = raw_only(w)
    queue = w["ingest_queue"]

    async def refuse(function, *args):
        raise RuntimeError("redis down")

    with monkeypatch.context() as patched:
        patched.setattr(queue, "enqueue", refuse)
        assert step(w) == {"status": "failed", "error": "enqueue_failed"}
    run = silver(w, source)
    assert (run["status"], run["error"], run["listed"]) == ("failed", "enqueue_failed", 1)


def interrupted(w, monkeypatch, at, *, job_limit):
    """The worker cancels the job while the item `at` is processed."""
    real = engine._silver_item

    async def item(row, *args, **kwargs):
        if row.external_id == at:
            task.cancel()
            await asyncio.sleep(30)
        return await real(row, *args, **kwargs)

    function, run_id = w["ingest_queue"].jobs.pop(0)
    task = None

    async def go():
        nonlocal task
        task = asyncio.create_task(one_slice(w, run_id, slice_s=600))
        with pytest.raises(asyncio.CancelledError):  # arq sees it: a timeout or a run again
            await task

    with monkeypatch.context() as patched:
        patched.setattr(engine, "_silver_item", item)
        patched.setattr(jobs, "INGEST_JOB_TIMEOUT_S", job_limit)
        in_worker(w, go)
    return function, run_id


@pytest.mark.parametrize("wait", ["default", 0])
def test_16_6_the_job_limit_ends_the_run_with_a_code(src_world, pg, monkeypatch, wait):
    """327 (K-106-0076): a silver item whose gold waits for its embedding group is not done when
    the job is cut; the next run does it again. Only the items waiting then are done again: at
    most embed_group.GROUP_WAIT_S of work (with 0 the window waits for nothing, as before 327)."""
    w = src_world
    if wait == 0:
        monkeypatch.setattr(embed_group, "GROUP_WAIT_S", 0)
    source = raw_only(w)
    interrupted(w, monkeypatch, "b2.md", job_limit=0)
    run = silver(w, source)
    # b0 goes alone (the first item), b1 was waiting for its group when b2 was cut.
    done = 2 if wait == 0 else 1
    assert (run["status"], run["error"], run["listed"]) == ("failed", "run_timeout", done)
    assert run["ended_at"] is not None
    seen = recording_items(monkeypatch)
    sync(w, source["id"], layer="silver", mode="delta")
    slices(w)
    assert seen == NAMES[done:]
    # Nothing lost: every file is one indexed document.
    found = documents(pg, w["kb"])
    assert len(found) == 5 and {status for *_, status, _ in found} == {"indexed"}


@pytest.mark.parametrize("wait", ["default", 0])
def test_16_6_a_worker_restart_goes_on_with_the_same_run(src_world, pg, monkeypatch, wait):
    """arq runs a job again that its own shutdown cancelled: it takes the run where it stood.
    327: an item waiting for its group then is done again, counted once, as `added`: its document
    was made in this run (R-327-0001 MINOR-2), though registered before the restart."""
    w = src_world
    if wait == 0:
        monkeypatch.setattr(embed_group, "GROUP_WAIT_S", 0)
    source = raw_only(w)
    job = interrupted(w, monkeypatch, "b2.md", job_limit=3600)
    run = silver(w, source)
    done = 2 if wait == 0 else 1
    assert (run["status"], run["listed"], run["added"]) == ("running", done, done)
    w["ingest_queue"].jobs.append(job)
    slices(w)
    run = silver(w, source)
    assert (run["status"], run["listed"]) == ("completed", 5)
    assert (run["added"], run["updated"]) == (5, 0)
    found = documents(pg, w["kb"])
    assert len(found) == 5 and {status for *_, status, _ in found} == {"indexed"}


def test_16_6_an_item_over_its_own_limit_does_not_hold_the_rest(src_world, monkeypatch):
    w = src_world
    source = raw_only(w)
    real = engine._silver_item

    async def item(row, *args, **kwargs):
        if row.external_id == "b0.md":
            await asyncio.sleep(30)
        return await real(row, *args, **kwargs)

    monkeypatch.setattr(engine, "_silver_item", item)
    monkeypatch.setattr(jobs, "ITEM_TIMEOUT_S", 3)
    slices(w, slice_s=600)
    run = silver(w, source)
    assert run["status"] == "completed" and (run["listed"], run["added"]) == (5, 4)
    assert [(e["external_id"], e["code"]) for e in run["errors"]] == [("b0.md", "item_timeout")]


def test_16_6_a_run_that_goes_on_is_not_abandoned(src_world, pg):
    """The tick runs on the real clock; this source's own times are moved back (the database is
    shared: a tick in the future would start other tests' sources)."""
    w = src_world
    source = raw_only(w)
    step(w)
    now = datetime.now(UTC)
    pg.execute(
        "UPDATE sync_runs SET started_at = %s WHERE data_source_id = %s AND layer = 'silver'",
        (now - timedelta(hours=40), source["id"]),
    )

    def tick():
        asyncio.run(scheduler.tick(now=now, settings=w["settings"], sync_queue=RecordingQueue()))
        run = silver(w, source)
        return run["status"], run["error"]

    def last_slice(hours, waiting):
        progress = {**json.loads(cursor(pg, source)), "waiting": waiting}
        progress["at"] = (now - timedelta(hours=hours)).isoformat()
        pg.execute(
            "UPDATE source_sync_state SET cursor = %s"
            " WHERE data_source_id = %s AND layer = 'silver'",
            (json.dumps(progress), source["id"]),
        )

    assert tick() == ("running", None)
    last_slice(12, waiting=False)
    assert tick() == ("running", None)
    last_slice(24, waiting=True)  # behind a long row of uploads; its message is still there
    assert tick() == ("running", None)
    last_slice(26, waiting=True)  # the message is gone
    assert tick() == ("failed", "run_abandoned")
    # The late message of that run is refused, and a new run starts from the rest.
    with pytest.raises(SourceError):
        step(w)
    sync(w, source["id"], layer="silver", mode="delta")
    slices(w)
    run = silver(w, source)
    assert (run["status"], run["added"]) == ("completed", 4)
    assert datetime.fromisoformat(cursor(pg, source))  # a time again, nothing of the dead run


def test_16_6_without_a_queue_the_run_is_whole(src_world):
    w = src_world
    source = raw_only(w)
    (result,) = drain(w)
    assert result["status"] == "completed" and silver(w, source)["added"] == 5


# --- make reindex, "Rebuild a layer" ---------------------------------------------------------


class ArqLike:
    """`enqueue_job` as arq answers: None for a job id it already has."""

    def __init__(self):
        self.jobs, self.ids = [], set()

    async def enqueue_job(self, function, *args, _job_id=None, _queue_name=None):
        if _job_id in self.ids:
            return None
        self.ids.add(_job_id)
        self.jobs.append((_job_id, _queue_name, function, args))
        return object()


def reindex(w, monkeypatch, redis, *args, job_id="root", between=None):
    """The first job and what it queued after itself."""
    monkeypatch.setattr(ingest_worker, "get_settings", lambda: w["settings"])
    monkeypatch.setattr(ingest, "HttpEmbedClient", ingest.LocalEmbedClient)
    monkeypatch.setattr(jobs, "SLICE_S", 0)
    results = []

    async def go():
        results.append(
            await ingest_worker.reindex_job({"redis": redis, "job_id": job_id}, w["kb"], *args)
        )
        while redis.jobs:
            if between:
                between()
            next_id, _, function, rest = redis.jobs.pop(0)
            assert function == "reindex_job"
            results.append(
                await ingest_worker.reindex_job({"redis": redis, "job_id": next_id}, *rest)
            )

    in_worker(w, go)
    return results


@pytest.mark.parametrize(
    "args", [("gold", True), ("silver", True), ("silver", False, False, "engine:kept")]
)
def test_16_6_reindex_goes_on_in_slices(src_world, pg, monkeypatch, args):
    w = src_world
    raw_only(w)
    slices(w)
    pg.execute("UPDATE documents SET convert_engine = 'kept' WHERE kb_id = %s", (w["kb"],))
    done = []
    name = "_gold" if args[0] == "gold" else "ingest_document"
    real = getattr(ingest, name)

    async def document(document_id, **kwargs):
        done.append(document_id)
        if name == "ingest_document":
            kwargs["convert"] = convert_without_weights
        return await real(document_id, **kwargs)

    monkeypatch.setattr(ingest, name, document)
    results = reindex(w, monkeypatch, ArqLike(), *args)
    assert [r["documents"] for r in results] == [1, 2, 3, 4, 5]
    assert [r["finished"] for r in results] == [False] * 4 + [True]
    expected = pg.execute(
        "SELECT id FROM documents WHERE kb_id = %s ORDER BY created_at, id", (w["kb"],)
    ).fetchall()
    assert done == [r[0] for r in expected]


@pytest.mark.parametrize(("layer", "status"), [("gold", "failed"), ("silver", "timeout")])
def test_16_6_r1_a_reindex_gives_up_on_one_document_only(src_world, pg, monkeypatch, layer, status):
    w = src_world
    raw_only(w)
    slices(w)
    first, *others = pg.execute(
        "SELECT id FROM documents WHERE kb_id = %s ORDER BY created_at, id", (w["kb"],)
    ).fetchall()
    name = "_gold" if layer == "gold" else "ingest_document"
    real = getattr(ingest, name)

    async def document(document_id, **kwargs):
        if document_id == first[0]:
            await asyncio.sleep(30)
        if name == "ingest_document":
            kwargs["convert"] = convert_without_weights
        return await real(document_id, **kwargs)

    monkeypatch.setattr(ingest, name, document)
    monkeypatch.setattr(jobs, "ITEM_TIMEOUT_S", 3)
    results = reindex(w, monkeypatch, ArqLike(), layer, True)
    assert results[-1]["finished"] and results[-1]["documents"] == 5
    rows = dict(
        pg.execute("SELECT id, status FROM documents WHERE kb_id = %s", (w["kb"],)).fetchall()
    )
    assert rows == {first[0]: status, **{row[0]: "indexed" for row in others}}
    (error,) = pg.execute("SELECT error FROM documents WHERE id = %s", (first[0],)).fetchone()
    assert error.startswith("item_timeout: ")


def test_16_6_r1_a_gold_run_records_the_item_it_gave_up(src_world, pg, monkeypatch):
    w = src_world
    source = raw_only(w)
    slices(w)
    before, real = cursor(pg, source, "gold"), ingest._gold
    slow = pg.execute(
        "SELECT document_id FROM source_items WHERE data_source_id = %s AND external_id = 'b1.md'",
        (source["id"],),
    ).fetchone()[0]

    async def gold(document_id, **kwargs):
        if document_id == slow:
            await asyncio.sleep(30)
        return await real(document_id, **kwargs)

    monkeypatch.setattr(ingest, "_gold", gold)
    monkeypatch.setattr(jobs, "ITEM_TIMEOUT_S", 3)
    sync(w, source["id"], layer="gold", mode="full")
    slices(w)
    (run,) = [r for r in runs(w, source["id"]) if r["layer"] == "gold"]
    assert (run["status"], run["listed"], run["updated"]) == ("completed", 5, 4)
    assert [(e["external_id"], e["code"]) for e in run["errors"]] == [("b1.md", "item_timeout")]
    assert cursor(pg, source, "gold") == before


def test_16_6_a_document_uploaded_during_a_reindex_is_not_part_of_it(src_world, pg, monkeypatch):
    w = src_world
    raw_only(w)
    slices(w)
    once = []

    def upload():
        if not once:
            once.append(1)
            pg.execute(
                "UPDATE documents SET created_at = now() + interval '1 hour'"
                " WHERE id = (SELECT id FROM documents WHERE kb_id = %s"
                " ORDER BY created_at DESC, id DESC LIMIT 1)",
                (w["kb"],),
            )

    results = reindex(w, monkeypatch, ArqLike(), "gold", True, between=upload)
    assert results[-1]["finished"] and results[-1]["documents"] == 4


def test_16_6_a_reindex_job_run_again_does_not_start_a_second_chain(src_world, monkeypatch, caplog):
    w = src_world
    raw_only(w)
    slices(w)
    caplog.set_level(logging.INFO)
    redis = ArqLike()
    monkeypatch.setattr(ingest_worker, "get_settings", lambda: w["settings"])
    monkeypatch.setattr(ingest, "HttpEmbedClient", ingest.LocalEmbedClient)
    monkeypatch.setattr(jobs, "SLICE_S", 0)
    ctx = {"redis": redis, "job_id": "root"}
    for _ in range(2):  # the worker died after queueing the rest: arq runs the job again
        in_worker(w, lambda: ingest_worker.reindex_job(ctx, w["kb"], "gold", True))
    assert len(redis.jobs) == 1 and redis.jobs[0][1] == w["settings"].arq_queue_ingest


# --- 16-5 r1 (MINOR-5) -----------------------------------------------------------------------


def test_16_5_r1_a_later_error_does_not_hide_the_refused_sign_in(src_world, monkeypatch):
    w = src_world
    source = raw_only(w, schedule={"kind": "minutes", "every": 5})
    slices(w)

    async def listing(self, since):
        raise SourceError("source_auth_failed", "401")
        yield

    async def reresolve(ctx, store):
        ctx.stats.error("b0.md", "acl_update_failed", "store_unavailable")

    from ffcore.sources.fs import FsDriver

    monkeypatch.setattr(FsDriver, "list_changes", listing)
    monkeypatch.setattr(engine, "_reresolve_acl", reresolve)
    sync(w, source["id"], mode="delta")
    (raw, *_) = drain(w)
    assert raw["status"] == "failed"
    run = runs(w, source["id"])[0]
    assert run["error"] == "source_auth_failed"
    assert [e["code"] for e in run["errors"]] == ["source_auth_failed", "acl_update_failed"]
    shown = w["admin"].get(sources_url(w, f"/{source['id']}")).json()
    assert shown["schedule_stopped"] == "source_auth_failed"
