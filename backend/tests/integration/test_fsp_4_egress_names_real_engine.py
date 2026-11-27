"""fix/secrets-paths r4 on the real adapter (`EngineGuard`, Postgres events, Redis token store):
a SOURCES message whose sources are Confluence paths passes enforce egress `secrets`; the same
message with a key in a chunk fails the run `guardrail_block` (K-SEC-0015, K-SEC-0016)."""

import asyncio
import os
from types import SimpleNamespace

import pytest
import redis.asyncio as aioredis

from ffcore.core import db
from ffcore.guardrails.schemas import PolicySpec, ResolvedPolicy, Rule
from ffcore.runtime.adapters import EngineGuard
from ffcore.runtime.events import RunEventWriter
from ffcore.runtime.graph import _egress_text
from ffcore.runtime.prompting import Source, user_message
from ffcore.runtime.state import StopRun
from tests.integration.runtime_support import definition, seed_run

CONFLUENCE = "confluence/DEMO/2001/2001.md"
ARCHITECTURE = "confluence/ENG/12345678/architecture-overview.md"
PLAIN = "Yıllık izin talepleri en az iki hafta önce yöneticiye iletilir."


def _source(n, name, text=PLAIN):
    return Source(
        n=n,
        kb_key="kb",
        chunk_id=f"c{n}",
        document_id=f"d{n}",
        document_name=name,
        page=None,
        breadcrumb="Politikalar > İzin",
        text=text,
        updated_at_source="2026-11-20T00:00:00Z",
        rerank_score=None,
    )


def _check(database_url, run_id, project_id, message, names):
    rule = Rule(type="secrets", action="block", stages=["egress"])
    policy = ResolvedPolicy(key="p", spec=PolicySpec(rules=[rule], mode="enforce"))

    async def go():
        db.configure(database_url, pooled=False)
        client = aioredis.from_url(os.environ["REDIS_URL"])
        try:
            async with db.session_scope() as session:
                writer = RunEventWriter(session, client, run_id, ttl_s=60)
                await writer.start()
                guard = EngineGuard(
                    session,
                    client,
                    writer,
                    policy,
                    run_id=run_id,
                    project_id=project_id,
                    egress_enabled=True,
                    token_ttl_s=60,
                )
                ctx = SimpleNamespace(guard=guard, egress_cache={}, document_names=set(names))
                try:
                    return await _egress_text(ctx, message)
                finally:
                    await session.commit()
        finally:
            await client.aclose()
            db.reset()

    return asyncio.run(go())


def test_fsp_4_real_engine_connector_names_allowed(database_url, pg, make_project):
    project_id = make_project()
    run_id = seed_run(pg, project_id, definition())
    message = user_message("İzin?", [_source(1, CONFLUENCE), _source(2, ARCHITECTURE)])
    assert _check(database_url, run_id, project_id, message, [CONFLUENCE, ARCHITECTURE]) == message


def test_fsp_4_real_engine_key_in_chunk_blocks(database_url, pg, make_project):
    project_id = make_project()
    run_id = seed_run(pg, project_id, definition())
    keyed = _source(1, CONFLUENCE, "Erişim AKIAIOSFODNN7EXAMPLE burada.")
    sources = [keyed, _source(2, ARCHITECTURE)]
    message = user_message("İzin?", sources)
    with pytest.raises(StopRun) as raised:
        _check(database_url, run_id, project_id, message, [CONFLUENCE, ARCHITECTURE])
    assert raised.value.code == "guardrail_block"


def test_fsp_4_real_engine_without_names_blocks(database_url, pg, make_project):
    project_id = make_project()
    run_id = seed_run(pg, project_id, definition())
    message = user_message("İzin?", [_source(1, CONFLUENCE)])
    with pytest.raises(StopRun) as raised:
        _check(database_url, run_id, project_id, message, [])
    assert raised.value.code == "guardrail_block"
