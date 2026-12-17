"""FOLLOWUP-267 migration 05a_0002 on a real database: tool_actions.approve_every_call, NOT NULL
with default false (every existing action keeps reusing approved twins), and a round trip."""


def _column(db):
    return db.conn.execute(
        "SELECT is_nullable, column_default FROM information_schema.columns"
        " WHERE table_name = 'tool_actions' AND column_name = 'approve_every_call'"
    ).fetchone()


def test_267_migration_approve_every_call_round_trip(scratch_db):
    db = scratch_db
    heads = [line for line in db.run("heads").splitlines() if line.strip()]
    assert len(heads) == 1 and heads[0].startswith("339_0001")  # FOLLOWUP-273 above it (0.2.3)
    nullable, default = _column(db)
    assert nullable == "NO" and default == "false"
    db.alembic("downgrade", "16_0002")
    assert _column(db) is None
    assert "tool_actions" in db.tables()
    db.alembic("upgrade", "heads")
    assert _column(db) is not None
