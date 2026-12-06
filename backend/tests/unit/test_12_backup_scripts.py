"""12-2 (plan/12 7): deploy/backup.sh and deploy/restore.sh, argument handling and refusals.

The scripts run for real with a stub `docker` first on PATH that records every call and
answers nothing (no daemon, no network). The full prova against a stack is the host test
tests/deploy/test_12_backup_restore.py (RUN_BACKUP_TESTS=1).
"""

import hashlib
import os
import re
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
BACKUP = REPO / "deploy" / "backup.sh"
RESTORE = REPO / "deploy" / "restore.sh"


@pytest.fixture
def stub(tmp_path):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    calls = tmp_path / "calls"
    calls.write_text("", encoding="utf-8")
    docker = bin_dir / "docker"
    docker.write_text(
        "#!/usr/bin/env bash\n"
        f'echo "$*" >> {calls}\n'
        'case " $* " in\n'
        '  *" config --services "*)\n'
        '    [ "${STUB_CONFIG_FAIL:-0}" = 1 ] && { echo "stub: no such file" >&2; exit 1; }\n'
        '    for s in $STUB_SERVICES; do echo "$s"; done ;;\n'
        '  *" ps --status running --services "*)\n'
        '    for s in $STUB_RUNNING; do echo "$s"; done ;;\n'
        '  *" exec -T "*VECTOR_BACKEND*)\n'
        '    [ "${STUB_EXEC_FAIL:-0}" = 1 ] && { echo "stub: service not running" >&2; exit 1; }\n'
        '    echo "$STUB_VECTOR_BACKEND" ;;\n'
        "esac\n",
        encoding="utf-8",
    )
    docker.chmod(0o755)
    env = {
        **os.environ,
        "PATH": f"{bin_dir}:{os.environ['PATH']}",
        "STUB_SERVICES": "qdrant ffcore-qdrant",
        "STUB_RUNNING": "qdrant ffcore-qdrant",
        "STUB_VECTOR_BACKEND": "pgvector",
    }
    return env, calls


READS = ("config --services", "ps --status running --services")
VECTOR_QUESTION = 'sh -c echo "${VECTOR_BACKEND-}"'


def _only_reads(calls):
    """A dry run asks only read-only questions (R-023-5, R-023-8): which services are defined,
    which run, and (no Qdrant service) which vector store the backend uses."""
    lines = calls.read_text(encoding="utf-8").splitlines()
    assert all(line.endswith((*READS, VECTOR_QUESTION)) for line in lines), lines
    return lines


def run(script, *args, env):
    return subprocess.run(
        ["bash", str(script), *args], capture_output=True, text=True, env=env, cwd=REPO
    )


@pytest.mark.parametrize("script", [BACKUP, RESTORE])
def test_12_7_help(script, stub):
    env, calls = stub
    result = run(script, "--help", env=env)
    assert result.returncode == 0 and "usage:" in result.stdout.lower()
    assert calls.read_text(encoding="utf-8") == ""


@pytest.mark.parametrize("script", [BACKUP, RESTORE])
def test_12_7_unknown_option_and_no_force(script, stub):
    env, _ = stub
    assert run(script, "--force", env=env).returncode == 2
    assert run(script, env=env).returncode == 2  # --out / --from is required


def test_12_7_backup_refuses_a_non_empty_target(stub, tmp_path):
    env, calls = stub
    out = tmp_path / "out"
    out.mkdir()
    (out / "old").write_text("x", encoding="utf-8")
    result = run(BACKUP, "--out", str(out), env=env)
    assert result.returncode == 1 and "not empty" in result.stderr
    assert calls.read_text(encoding="utf-8") == ""


def test_12_7_backup_dry_run_lists_every_step_and_writes_nothing(stub, tmp_path):
    env, calls = stub
    out = tmp_path / "out"
    result = run(BACKUP, "--out", str(out), "--dry-run", "--with-traces", env=env)
    assert result.returncode == 0, result.stderr
    for step in (
        "pg_dump",
        "ffcore.dump",
        "langfuse.dump",
        "knowledge_storage.tar",
        "counts.json",
        "manifest.sha256",
        "langfuse-clickhouse",
        "langfuse-minio",
    ):
        assert step in result.stdout, step
    assert not out.exists()
    _only_reads(calls)


def _backup_dir(tmp_path, tamper=False, volumes=False):
    src = tmp_path / "bk"
    src.mkdir()
    files = {"ffcore.dump": b"a", "langfuse.dump": b"b", "knowledge_storage.tar": b"c"}
    if volumes:
        files.update(
            {
                "qdrant_storage.tar": b"q",
                "langfuse_clickhouse.tar": b"h",
                "langfuse_minio.tar": b"m",
            }
        )
    files["counts.json"] = b'{"projects": 0}'
    for name, data in files.items():
        (src / name).write_bytes(data)
    lines = [f"{hashlib.sha256(d).hexdigest()}  {n}" for n, d in files.items()]
    (src / "manifest.sha256").write_text("\n".join(lines) + "\n", encoding="utf-8")
    if tamper:
        (src / "ffcore.dump").write_bytes(b"changed")
    return src


def test_12_7_restore_refuses_a_tampered_backup_before_touching_docker(stub, tmp_path):
    env, calls = stub
    result = run(RESTORE, "--from", str(_backup_dir(tmp_path, tamper=True)), env=env)
    assert result.returncode == 1 and "manifest" in result.stderr
    assert calls.read_text(encoding="utf-8") == ""


def test_12_7_restore_refuses_a_directory_without_manifest(stub, tmp_path):
    env, calls = stub
    empty = tmp_path / "empty"
    empty.mkdir()
    result = run(RESTORE, "--from", str(empty), env=env)
    assert result.returncode == 1 and "manifest.sha256" in result.stderr


def test_12_7_restore_dry_run_lists_every_step(stub, tmp_path):
    env, calls = stub
    result = run(RESTORE, "--from", str(_backup_dir(tmp_path)), "--dry-run", env=env)
    assert result.returncode == 0, result.stderr
    for step in ("pg_restore", "fresh", "knowledge_storage.tar", "counts.json", "app-role.sql"):
        assert step in result.stdout, step
    assert calls.read_text(encoding="utf-8") == ""


def test_12_7_restore_is_strict():
    source = RESTORE.read_text(encoding="utf-8")
    assert "--exit-on-error" in source and "--no-owner" in source and "--no-acl" in source
    assert "--force" not in source.replace("no --force", "")
    # --no-acl drops migration 12_0001's REVOKE ... FROM PUBLIC on the owner functions: the
    # restore puts it back whether or not the ffcore_app role exists.
    for function in (
        "ffcore_audit_ensure_partition(date)",
        "ffcore_audit_detach_partition(text)",
        "ffcore_audit_drop_partition(text)",
    ):
        assert f"REVOKE EXECUTE ON FUNCTION {function} FROM PUBLIC" in source


# FOLLOWUP-274: compose service names from FFCORE_SVC_* (defaults: today's names), checked
# before anything runs; a stack started with several -f files, -p and --profile.

SERVICES = {
    "FFCORE_SVC_POSTGRES": "postgres",
    "FFCORE_SVC_LANGFUSE_POSTGRES": "langfuse-postgres",
    "FFCORE_SVC_BACKEND": "backend",
    "FFCORE_SVC_QDRANT": "qdrant",
    "FFCORE_SVC_LANGFUSE_WEB": "langfuse-web",
    "FFCORE_SVC_LANGFUSE_WORKER": "langfuse-worker",
    "FFCORE_SVC_LANGFUSE_CLICKHOUSE": "langfuse-clickhouse",
    "FFCORE_SVC_LANGFUSE_MINIO": "langfuse-minio",
}
PAYCORE_COMPOSE = (
    "docker compose -p paycore --env-file .env -f compose.yaml -f compose.paycore.yml"
    " --profile qdrant --profile langfuse"
)
PAYCORE = {name: f"ffcore-{default}" for name, default in SERVICES.items()}
DEFAULT_TOKEN = re.compile(
    r"(?:^|\s)(" + "|".join(map(re.escape, SERVICES.values())) + r")(?=\s|$)"
)


def _clean(env):
    return {
        k: v for k, v in env.items() if not k.startswith("FFCORE_SVC_") and k != "FFCORE_COMPOSE"
    }


def _commands(stdout):
    return [line.strip() for line in stdout.splitlines() if line.startswith("    docker")]


def test_274_backup_dry_run_uses_the_mapped_names_and_the_multi_file_command(stub, tmp_path):
    env, calls = stub
    env = {**_clean(env), "FFCORE_COMPOSE": PAYCORE_COMPOSE, **PAYCORE}
    result = run(BACKUP, "--out", str(tmp_path / "out"), "--dry-run", "--with-traces", env=env)
    assert result.returncode == 0, result.stderr
    assert f"compose command: {PAYCORE_COMPOSE}" in result.stdout
    for name, value in PAYCORE.items():
        assert f"{name}={value}" in result.stdout, name
    commands = _commands(result.stdout)
    assert commands and all(c.startswith(PAYCORE_COMPOSE + " ") for c in commands), commands
    for expected in (
        "exec -T ffcore-postgres sh -c",
        "exec -T ffcore-langfuse-postgres sh -c",
        "exec -T ffcore-backend tar -C /data/storage",
        "stop ffcore-qdrant",
        "--entrypoint tar ffcore-qdrant -C /qdrant/storage",
        "stop ffcore-langfuse-web ffcore-langfuse-worker",
        "--entrypoint tar ffcore-langfuse-clickhouse -C /var/lib/clickhouse",
        "--entrypoint tar ffcore-langfuse-minio -C /data",
        "start ffcore-langfuse-web ffcore-langfuse-worker",
    ):
        assert any(expected in c for c in commands), expected
    for command in commands:
        assert not DEFAULT_TOKEN.search(command[len(PAYCORE_COMPOSE) :]), command
    _only_reads(calls)


def test_274_restore_dry_run_uses_the_mapped_names_and_the_multi_file_command(stub, tmp_path):
    env, calls = stub
    env = {**_clean(env), "FFCORE_COMPOSE": PAYCORE_COMPOSE, **PAYCORE}
    backup = _backup_dir(tmp_path, volumes=True)
    result = run(RESTORE, "--from", str(backup), "--dry-run", env=env)
    assert result.returncode == 0, result.stderr
    assert f"compose command: {PAYCORE_COMPOSE}" in result.stdout
    for name, value in PAYCORE.items():
        assert f"{name}={value}" in result.stdout, name
    commands = _commands(result.stdout)
    assert commands and all(c.startswith(PAYCORE_COMPOSE + " ") for c in commands), commands
    for expected in (
        "up -d --wait ffcore-postgres ffcore-langfuse-postgres",
        "exec -T ffcore-postgres sh -c pg_restore",
        "exec -T ffcore-langfuse-postgres sh -c pg_restore",
        "--entrypoint tar ffcore-backend -C /data/storage -xf -",
        "--entrypoint tar ffcore-qdrant -C /qdrant/storage -xf -",
        "--entrypoint tar ffcore-langfuse-clickhouse -C /var/lib/clickhouse -xf -",
        "--entrypoint tar ffcore-langfuse-minio -C /data -xf -",
    ):
        assert any(expected in c for c in commands), expected
    for command in commands:
        assert not DEFAULT_TOKEN.search(command[len(PAYCORE_COMPOSE) :]), command
    assert calls.read_text(encoding="utf-8") == ""


def test_274_backup_real_run_calls_docker_with_the_mapped_names(stub, tmp_path):
    """Not a dry run: the stub docker says ffcore-qdrant is defined and runs."""
    env, calls = stub
    env = {**_clean(env), "FFCORE_COMPOSE": PAYCORE_COMPOSE, **PAYCORE}
    out = tmp_path / "out"
    result = run(BACKUP, "--out", str(out), env=env)
    assert result.returncode == 0, result.stderr
    recorded = calls.read_text(encoding="utf-8").splitlines()
    prefix = PAYCORE_COMPOSE.removeprefix("docker ")
    assert recorded and all(line.startswith(prefix + " ") for line in recorded), recorded
    for expected in (
        "exec -T ffcore-postgres sh -c",
        "exec -T ffcore-langfuse-postgres sh -c",
        "exec -T ffcore-backend tar -C /data/storage -cf - .",
        "stop ffcore-qdrant",
        "start ffcore-qdrant",
    ):
        assert any(expected in line for line in recorded), expected
    for line in recorded:
        assert not DEFAULT_TOKEN.search(line[len(prefix) :]), line
    assert (out / "manifest.sha256").exists()


def test_274_defaults_are_unchanged(stub, tmp_path):
    env, calls = stub
    env = _clean(env)
    backup = run(BACKUP, "--out", str(tmp_path / "out"), "--dry-run", "--with-traces", env=env)
    assert backup.returncode == 0, backup.stderr
    assert "compose command: docker compose\n" in backup.stdout
    for name, value in SERVICES.items():
        assert f"{name}={value}" in backup.stdout, name
    commands = _commands(backup.stdout)
    for expected in (
        "docker compose exec -T postgres sh -c",
        "docker compose exec -T langfuse-postgres sh -c",
        "docker compose exec -T backend tar -C /data/storage -cf - .",
        "docker compose stop qdrant",
        "docker compose stop langfuse-web langfuse-worker",
        "docker compose run --rm --no-deps -T --entrypoint tar langfuse-clickhouse",
        "docker compose run --rm --no-deps -T --entrypoint tar langfuse-minio",
    ):
        assert any(c.startswith(expected) for c in commands), expected
    restore = run(RESTORE, "--from", str(_backup_dir(tmp_path, volumes=True)), "--dry-run", env=env)
    assert restore.returncode == 0, restore.stderr
    commands = _commands(restore.stdout)
    for expected in (
        "docker compose up -d --wait postgres langfuse-postgres",
        "docker compose exec -T postgres sh -c pg_restore",
        "docker compose run --rm --no-deps -T --entrypoint tar backend -C /data/storage",
        "docker compose run --rm --no-deps -T --entrypoint tar qdrant -C /qdrant/storage",
        "docker compose up -d --wait",
    ):
        assert any(c.startswith(expected) for c in commands), expected
    assert [line.split(" ", 1)[1] for line in _only_reads(calls)] == list(READS)


@pytest.mark.parametrize("script", [BACKUP, RESTORE])
@pytest.mark.parametrize("name", sorted(SERVICES))
def test_274_every_name_is_checked(script, name, stub, tmp_path):
    env, calls = stub
    env = {**_clean(env), name: "ffcore postgres"}
    flag = (
        ["--out", str(tmp_path / "out")]
        if script == BACKUP
        else ["--from", str(_backup_dir(tmp_path))]
    )
    result = run(script, *flag, env=env)
    assert result.returncode == 2
    assert name in result.stderr and "not a compose service name" in result.stderr
    assert calls.read_text(encoding="utf-8") == ""
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize(
    "value", ["", "a b", "x;rm -rf /", "$(id)", "`id`", "a|b", "a&b", "-p", "a/b", "a\nb", "ä"]
)
@pytest.mark.parametrize("script", [BACKUP, RESTORE])
def test_274_an_invalid_name_is_refused_before_anything_runs(script, value, stub, tmp_path):
    env, calls = stub
    env = {**_clean(env), "FFCORE_SVC_POSTGRES": value}
    flag = (
        ["--out", str(tmp_path / "out")]
        if script == BACKUP
        else ["--from", str(_backup_dir(tmp_path))]
    )
    result = run(script, *flag, "--dry-run", env=env)
    assert result.returncode == 2, result.stdout
    assert "FFCORE_SVC_POSTGRES" in result.stderr and "not a compose service name" in result.stderr
    assert "compose command" not in result.stdout
    assert calls.read_text(encoding="utf-8") == ""


# R-023-5: Qdrant is backed up when its service runs, refused when it is defined but stopped,
# skipped by name when the compose config has no such service; never silently.


@pytest.mark.parametrize("dry", [True, False])
def test_274_qdrant_defined_but_stopped_is_refused_before_anything_is_written(stub, tmp_path, dry):
    env, calls = stub
    env = {**_clean(env), **PAYCORE, "STUB_SERVICES": "ffcore-qdrant", "STUB_RUNNING": ""}
    out = tmp_path / "out"
    result = run(BACKUP, "--out", str(out), *(["--dry-run"] if dry else []), env=env)
    assert result.returncode == 1, result.stdout
    assert "ffcore-qdrant defined but not running: vectors would be missing" in result.stderr
    assert "pg_dump" not in result.stdout
    assert not out.exists()
    _only_reads(calls)


@pytest.mark.parametrize("dry", [True, False])
def test_274_wrong_qdrant_name_is_skipped_by_name_not_silently(stub, tmp_path, dry):
    env, calls = stub
    env = {**_clean(env), **PAYCORE, "FFCORE_SVC_QDRANT": "ffcore_qdrant"}
    out = tmp_path / "out"
    result = run(BACKUP, "--out", str(out), *(["--dry-run"] if dry else []), env=env)
    assert result.returncode == 0, result.stderr
    assert "no ffcore_qdrant service: pgvector, no qdrant_storage.tar" in result.stdout
    assert ":/qdrant/storage)" not in result.stdout  # no volume_tar step
    recorded = calls.read_text(encoding="utf-8")
    assert "ffcore_qdrant" not in recorded and "ffcore-qdrant" not in recorded
    if dry:
        _only_reads(calls)
    else:
        assert (out / "manifest.sha256").exists() and not (out / "qdrant_storage.tar").exists()


def test_274_no_qdrant_service_is_a_named_skip(stub, tmp_path):
    env, calls = stub
    env = {**_clean(env), "STUB_SERVICES": "postgres backend", "STUB_RUNNING": "postgres backend"}
    out = tmp_path / "out"
    result = run(BACKUP, "--out", str(out), env=env)
    assert result.returncode == 0, result.stderr
    assert "no qdrant service: pgvector, no qdrant_storage.tar" in result.stdout
    assert "stop qdrant" not in calls.read_text(encoding="utf-8")


def test_274_qdrant_running_is_backed_up_even_outside_the_config_listing(stub, tmp_path):
    """Running but not listed (its profile not given to FFCORE_COMPOSE): still backed up."""
    env, calls = stub
    env = {**_clean(env), "STUB_SERVICES": "postgres", "STUB_RUNNING": "qdrant"}
    result = run(BACKUP, "--out", str(tmp_path / "out"), env=env)
    assert result.returncode == 0, result.stderr
    recorded = calls.read_text(encoding="utf-8")
    assert "compose stop qdrant" in recorded and "compose start qdrant" in recorded


def test_274_a_regex_like_name_does_not_match_another_service(stub, tmp_path):
    """R-023-6: names are compared as fixed strings; ffcore.qdrant is not ffcore-qdrant."""
    env, calls = stub
    env = {**_clean(env), **PAYCORE, "FFCORE_SVC_QDRANT": "ffcore.qdrant"}
    result = run(BACKUP, "--out", str(tmp_path / "out"), "--dry-run", env=env)
    assert result.returncode == 0, result.stderr
    assert "no ffcore.qdrant service: pgvector, no qdrant_storage.tar" in result.stdout


def test_274_a_failing_compose_config_stops_the_backup(stub, tmp_path):
    env, calls = stub
    env = {**_clean(env), "STUB_CONFIG_FAIL": "1"}
    out = tmp_path / "out"
    result = run(BACKUP, "--out", str(out), env=env)
    assert result.returncode == 1
    assert "config --services failed" in result.stderr
    assert not out.exists()


def test_274_restore_names_the_volumes_the_backup_does_not_have(stub, tmp_path):
    env, calls = stub
    result = run(RESTORE, "--from", str(_backup_dir(tmp_path)), "--dry-run", env=_clean(env))
    assert result.returncode == 0, result.stderr
    assert (
        "qdrant_storage.tar not in the backup: the backed-up stack had no running qdrant"
        " service (pgvector); Qdrant is not restored" in result.stdout
    )
    assert "langfuse_clickhouse.tar not in the backup: taken without --with-traces" in result.stdout
    assert "--entrypoint tar qdrant" not in result.stdout


# R-023-7: a blank FFCORE_COMPOSE is refused by name.


@pytest.mark.parametrize("script", [BACKUP, RESTORE])
def test_274_a_blank_compose_command_is_refused(script, stub, tmp_path):
    env, calls = stub
    env = {**_clean(env), "FFCORE_COMPOSE": "   "}
    flag = (
        ["--out", str(tmp_path / "out")]
        if script == BACKUP
        else ["--from", str(_backup_dir(tmp_path))]
    )
    result = run(script, *flag, "--dry-run", env=env)
    assert result.returncode == 2, result.stdout
    assert "FFCORE_COMPOSE is blank" in result.stderr
    assert calls.read_text(encoding="utf-8") == ""


# R-023-8: no Qdrant service, so the backend says which vector store it uses; an incomplete
# backup never exits 0.


@pytest.mark.parametrize("dry", [True, False])
def test_274_backend_on_qdrant_without_a_qdrant_service_is_refused(stub, tmp_path, dry):
    env, calls = stub
    env = {**_clean(env), **PAYCORE, "FFCORE_SVC_QDRANT": "ffcore_qdrant"}
    env["STUB_VECTOR_BACKEND"] = "qdrant"
    out = tmp_path / "out"
    result = run(BACKUP, "--out", str(out), *(["--dry-run"] if dry else []), env=env)
    assert result.returncode == 1, result.stdout
    assert (
        "VECTOR_BACKEND=qdrant but no service ffcore_qdrant: fix FFCORE_SVC_QDRANT / --profile"
        in result.stderr
    )
    assert "pg_dump" not in result.stdout
    assert not out.exists()
    lines = _only_reads(calls)
    assert any(f"exec -T ffcore-backend {VECTOR_QUESTION}" in line for line in lines), lines


@pytest.mark.parametrize("value", ["pgvector", ""])
def test_274_backend_on_pgvector_without_a_qdrant_service_is_the_named_skip(stub, tmp_path, value):
    """Empty: the backend's default, pgvector (core/config.py vector_backend)."""
    env, calls = stub
    env = {**_clean(env), "STUB_SERVICES": "postgres", "STUB_RUNNING": "postgres"}
    env["STUB_VECTOR_BACKEND"] = value
    out = tmp_path / "out"
    result = run(BACKUP, "--out", str(out), env=env)
    assert result.returncode == 0, result.stderr
    assert "no qdrant service: pgvector, no qdrant_storage.tar" in result.stdout
    assert f"exec -T backend {VECTOR_QUESTION}" in calls.read_text(encoding="utf-8")
    assert (out / "manifest.sha256").exists()


def test_274_an_unknown_vector_backend_is_refused(stub, tmp_path):
    env, calls = stub
    env = {**_clean(env), "STUB_SERVICES": "postgres", "STUB_RUNNING": "postgres"}
    env["STUB_VECTOR_BACKEND"] = "milvus"
    out = tmp_path / "out"
    result = run(BACKUP, "--out", str(out), "--dry-run", env=env)
    assert result.returncode == 1
    assert "VECTOR_BACKEND=milvus" in result.stderr


def test_274_a_failing_vector_backend_question_stops_the_backup(stub, tmp_path):
    env, calls = stub
    env = {**_clean(env), "STUB_SERVICES": "postgres", "STUB_RUNNING": "postgres"}
    env["STUB_EXEC_FAIL"] = "1"
    out = tmp_path / "out"
    result = run(BACKUP, "--out", str(out), "--dry-run", env=env)
    assert result.returncode == 1
    assert "could not ask backend for VECTOR_BACKEND" in result.stderr
    assert not out.exists()
