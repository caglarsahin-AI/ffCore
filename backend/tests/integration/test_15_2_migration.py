"""15-2 migration 15_0002 on a real database: channel_threads, its unique thread key, round trip."""


def test_15_2_migration_channel_threads_round_trip(scratch_db):
    db = scratch_db
    heads = [line for line in db.run("heads").splitlines() if line.strip()]
    assert len(heads) == 1 and "15_0002" in heads[0]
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
