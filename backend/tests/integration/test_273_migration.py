"""FOLLOWUP-273 migration 16_0003 on a real database: sync_runs.empty, NOT NULL with default
false (every existing run is an ordinary run), and a round trip."""


def _column(db):
    return db.conn.execute(
        "SELECT is_nullable, column_default FROM information_schema.columns"
        " WHERE table_name = 'sync_runs' AND column_name = 'empty'"
    ).fetchone()


def test_273_migration_sync_run_empty_round_trip(scratch_db):
    db = scratch_db
    heads = [line for line in db.run("heads").splitlines() if line.strip()]
    assert len(heads) == 1 and heads[0].startswith("320b_0001")  # above 05a_0002 (0.2.3), then 320b
    nullable, default = _column(db)
    assert nullable == "NO" and default == "false"
    db.alembic("downgrade", "05a_0002")
    assert _column(db) is None
    assert "sync_runs" in db.tables()
    db.alembic("upgrade", "heads")
    assert _column(db) is not None
