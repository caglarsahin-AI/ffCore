"""FOLLOWUP-319: a vector made from the first 512 tokens of a chunk is not taken over."""

import asyncio

from ffcore.knowledge import ingest
from ffcore.knowledge.vectorstore.pgvector import PgVectorStore
from tests.integration import test_04b_migrate as base

settings, configured_db = base.settings, base.configured_db


def gold(kb_id, settings, embedder):
    return asyncio.run(
        ingest.reindex_gold(
            kb_id,
            full=True,
            settings=settings,
            store=PgVectorStore(),
            embed_client=ingest.LocalEmbedClient(settings, embedder),
        )
    )


def test_319_only_the_cut_vectors_are_made_again_and_only_once(pg, make_project, settings):
    kb_id, embedder = base.make_kb(pg, make_project()), base.CountingEmbedder()
    base.ingest_docs(
        settings, kb_id, [("a.md", ("analyst",)), ("b.md", ("analyst",))], PgVectorStore(), embedder
    )
    with pg.cursor() as cur:
        cur.execute(
            "SELECT count(*) FROM chunks WHERE kb_id = %s AND embed_max_tokens = 8192", [kb_id]
        )
        assert cur.fetchone()[0] > 1
        # As the old version left them: one chunk over 510 tokens, the others under it.
        cur.execute(
            "UPDATE chunks SET embed_max_tokens = NULL, token_count = 510 WHERE kb_id = %s", [kb_id]
        )
        cur.execute(
            "UPDATE chunks SET token_count = 511 WHERE id = (SELECT id FROM chunks"
            " WHERE kb_id = %s AND embedding IS NOT NULL ORDER BY id LIMIT 1)",
            [kb_id],
        )
        pg.commit()
    assert gold(kb_id, settings, embedder).embedded == 1
    again = gold(kb_id, settings, embedder)
    assert again.embedded == 0 and again.reused > 0


def test_319_migration_round_trip(scratch_db):
    db = scratch_db

    def column():
        return db.conn.execute(
            "SELECT data_type, is_nullable FROM information_schema.columns"
            " WHERE table_name = 'chunks' AND column_name = 'embed_max_tokens'"
        ).fetchone()

    assert column() == ("integer", "YES")
    db.alembic("downgrade", "10_0002")
    assert column() is None
    db.alembic("upgrade", "heads")
    assert column() == ("integer", "YES")
