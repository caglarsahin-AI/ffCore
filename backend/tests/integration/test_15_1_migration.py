"""15 migration 15_0001 on a real database: one head, the three tables and their constraints,
and a clean round trip (additive: no existing table changes)."""


def _checks(db, table) -> set[str]:
    rows = db.conn.execute(
        "SELECT conname FROM pg_constraint WHERE conrelid = %s::regclass AND contype = 'c'",
        (table,),
    ).fetchall()
    return {r[0] for r in rows}


def _columns(db, table) -> set[str]:
    rows = db.conn.execute(
        "SELECT column_name FROM information_schema.columns WHERE table_name = %s", (table,)
    ).fetchall()
    return {r[0] for r in rows}


def test_15_1_migration_schema_and_roundtrip(scratch_db):
    db = scratch_db
    heads = [line for line in db.run("heads").splitlines() if line.strip()]
    # 15_0002 (15-2, channel_threads) sits above 15_0001, 16_0002 (FOLLOWUP-263) above it and
    # 05a_0002 (FOLLOWUP-267) and 16_0003 (FOLLOWUP-273) above that: one head.
    assert len(heads) == 1 and "339_0001" in heads[0]
    assert {"channels", "channel_bindings", "channel_identities"} <= db.tables()
    assert {"ck_channels_kind", "ck_channels_status"} <= _checks(db, "channels")
    assert {"ck_channel_bindings_scope", "ck_channel_bindings_room"} <= _checks(
        db, "channel_bindings"
    )
    assert "email" not in _columns(db, "channel_identities")
    assert {"email_hash", "email_hint", "external_user_id"} <= _columns(db, "channel_identities")
    kinds = _alert_kinds(db)
    # K-15-0004 A: the new kind, every earlier kind kept.
    assert "channel_identity_unmatched" in kinds and "identity_sync_refused" in kinds
    assert "budget_threshold" in kinds and "checkpoint_purge_overdue" in kinds
    db.alembic("downgrade", "17_0001")
    assert not {"channels", "channel_bindings", "channel_identities", "channel_threads"} & (
        db.tables()
    )
    kinds = _alert_kinds(db)
    assert "channel_identity_unmatched" not in kinds and "identity_sync_refused" in kinds
    db.alembic("upgrade", "heads")
    assert "channels" in db.tables()


def test_15_1_migration_downgrade_refuses_with_rules(scratch_db):
    db = scratch_db
    db.conn.execute(
        "INSERT INTO alert_rules (id, kind, channel, is_active, created_by)"
        " VALUES (gen_random_uuid(), 'channel_identity_unmatched', 'ui', true, 'test')"
    )
    done = db.alembic("downgrade", "17_0001")
    assert done.returncode != 0 and "15_0001 downgrade refused" in (done.stderr + done.stdout)
    assert "channels" in db.tables()


def _alert_kinds(db) -> str:
    return db.conn.execute(
        "SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conname = 'ck_alert_rules_kind'"
    ).fetchone()[0]
