"""15-2 migration 15_0002 on a real database: channel_threads, its unique thread key, round trip."""


def test_15_2_migration_channel_threads_round_trip(scratch_db):
    db = scratch_db
    heads = [line for line in db.run("heads").splitlines() if line.strip()]
    assert (
        len(heads) == 1 and "339_0001" in heads[0]
    )  # 16_0002 above 15_0002, 05a_0002 and 16_0003 above it
    assert "channel_threads" in db.tables()
    indexes = {
        r[0]
        for r in db.conn.execute(
            "SELECT indexname FROM pg_indexes WHERE tablename = 'channel_threads'"
        ).fetchall()
    }
    assert "uq_channel_threads_thread" in indexes
    db.alembic("downgrade", "15_0001")
    assert "channel_threads" not in db.tables()
    assert "channels" in db.tables()  # 15_0001 stays
    db.alembic("upgrade", "heads")
    assert "channel_threads" in db.tables()


def _alert_kinds(db) -> str:
    return db.conn.execute(
        "SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conname = 'ck_alert_rules_kind'"
    ).fetchone()[0]


def test_15_2_r2_migration_thread_per_person_and_listener_alert(scratch_db):
    """r2 MINOR-1: a thread row per person (and whether it is a direct message); MINOR-3: the
    `channel_listener_failed` alert kind, every earlier kind kept, gone again on downgrade."""
    db = scratch_db
    columns = {
        r[0]: r[1]
        for r in db.conn.execute(
            "SELECT column_name, is_nullable FROM information_schema.columns"
            " WHERE table_name = 'channel_threads'"
        ).fetchall()
    }
    assert columns["user_id"] == "NO" and columns["direct"] == "NO"
    index = db.conn.execute(
        "SELECT indexdef FROM pg_indexes WHERE indexname = 'uq_channel_threads_thread'"
    ).fetchone()[0]
    assert "(channel_id, external_thread_id, user_id)" in index
    kinds = _alert_kinds(db)
    assert "channel_listener_failed" in kinds and "channel_identity_unmatched" in kinds
    db.alembic("downgrade", "15_0001")
    kinds = _alert_kinds(db)
    assert "channel_listener_failed" not in kinds and "channel_identity_unmatched" in kinds
    db.alembic("upgrade", "heads")


def test_15_2_r2_migration_downgrade_refuses_with_rules(scratch_db):
    db = scratch_db
    db.conn.execute(
        "INSERT INTO alert_rules (id, kind, channel, is_active, created_by)"
        " VALUES (gen_random_uuid(), 'channel_listener_failed', 'ui', true, 'test')"
    )
    done = db.alembic("downgrade", "15_0001")
    assert done.returncode != 0 and "15_0002 downgrade refused" in (done.stderr + done.stdout)
    assert "channel_threads" in db.tables()
