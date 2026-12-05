#!/usr/bin/env bash
# FFCore restore (package 12, plan/12 7): puts a deploy/backup.sh directory back on a FRESH
# stack (new volumes: `docker compose down -v` first, or a new server with the same .env).
# Refuses a target that already has FFCore tables; there is no --force.
#
#   deploy/restore.sh --from DIR [--dry-run]
#
# Steps: check manifest.sha256; start only the two Postgres services; refuse a non-fresh
# target; pg_restore both databases (--no-owner --no-acl --exit-on-error); re-apply the
# ffcore_app grants (deploy/postgres/app-role.sql) when that role exists; restore the
# knowledge storage (and the Qdrant / Langfuse trace volumes when the backup has them);
# compare the row and file counts with counts.json (a difference exits 1); start the stack.
# The LiteLLM model list is rebuilt by the backend's start-up reconcile.
#
# FFCORE_COMPOSE overrides the compose command (default: docker compose), split on spaces:
#   FFCORE_COMPOSE="docker compose -p paycore -f compose.yaml -f compose.paycore.yml --profile qdrant"
# FFCORE_SVC_POSTGRES, _LANGFUSE_POSTGRES, _BACKEND, _QDRANT, _LANGFUSE_CLICKHOUSE,
# _LANGFUSE_MINIO name the compose services (default: compose.yaml's names;
# deploy/compose-services.sh). --dry-run prints the resolved names and commands.
set -euo pipefail

from="" dry=0
while [ $# -gt 0 ]; do
    case "$1" in
        --from) from=${2:?--from needs a directory}; shift 2 ;;
        --dry-run) dry=1; shift ;;
        -h|--help)
            echo "usage: deploy/restore.sh --from DIR [--dry-run]"
            sed -n '2,19p' "$0" | sed 's/^# \{0,1\}//'
            exit 0 ;;
        *) echo "restore: unknown option $1 (see --help)" >&2; exit 2 ;;
    esac
done
# shellcheck source=deploy/compose-services.sh
. "$(dirname "$0")/compose-services.sh"
compose_services restore
[ -n "$from" ] || { echo "restore: --from DIR is required (see --help)" >&2; exit 2; }
[ -f "$from/manifest.sha256" ] || { echo "restore: $from/manifest.sha256 not found" >&2; exit 1; }
if ! (cd "$from" && sha256sum --quiet -c manifest.sha256 >&2); then
    echo "restore: $from does not match its manifest.sha256; not restoring" >&2
    exit 1
fi
from=$(cd "$from" && pwd)

PG='psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -At'

step() { echo "restore: $*"; }
run() {
    local what=$1; shift
    step "$what"
    if [ "$dry" = 1 ]; then printf '    %s\n' "$*"; return 0; fi
    "$@"
}
from_file() {  # from_file <file> <command...>: the file on standard input
    local file=$1; shift
    if [ "$dry" = 1 ]; then printf '    %s < %s\n' "$*" "$file"; return 0; fi
    "$@" < "$from/$file"
}
sql() {  # sql <service> <statement>
    "${DC[@]}" exec -T "$1" sh -c "$PG -c \"$2\"" | tr -d '\r'
}

compose_show restore
run "start the Postgres services only" "${DC[@]}" up -d --wait "$SVC_POSTGRES" "$SVC_LANGFUSE_POSTGRES"

step "check the target is fresh (no tables in either database)"
if [ "$dry" = 0 ]; then
    for service in "$SVC_POSTGRES" "$SVC_LANGFUSE_POSTGRES"; do
        tables=$(sql "$service" "SELECT count(*) FROM pg_tables WHERE schemaname = 'public'")
        if [ "$tables" != "0" ]; then
            echo "restore: $service already has $tables tables; restore needs fresh volumes" \
                "(${DC[*]} down -v, then run this again)" >&2
            exit 1
        fi
    done
fi

step "ffcore.dump -> $SVC_POSTGRES (pg_restore)"
from_file ffcore.dump "${DC[@]}" exec -T "$SVC_POSTGRES" sh -c \
    'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --no-owner --no-acl --exit-on-error'
step "langfuse.dump -> $SVC_LANGFUSE_POSTGRES (pg_restore)"
from_file langfuse.dump "${DC[@]}" exec -T "$SVC_LANGFUSE_POSTGRES" sh -c \
    'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --no-owner --no-acl --exit-on-error'

step "owner functions: no PUBLIC EXECUTE (--no-acl dropped migration 12_0001's revoke)"
if [ "$dry" = 1 ]; then
    printf '    %s exec -T %s psql < REVOKE EXECUTE ... FROM PUBLIC\n' "${DC[*]}" "$SVC_POSTGRES"
else
    "${DC[@]}" exec -T "$SVC_POSTGRES" sh -c "$PG" > /dev/null <<'SQL'
DO $$
BEGIN
    IF to_regprocedure('ffcore_audit_detach_partition(text)') IS NOT NULL THEN
        REVOKE EXECUTE ON FUNCTION ffcore_audit_ensure_partition(date) FROM PUBLIC;
        REVOKE EXECUTE ON FUNCTION ffcore_audit_detach_partition(text) FROM PUBLIC;
        REVOKE EXECUTE ON FUNCTION ffcore_audit_drop_partition(text) FROM PUBLIC;
    END IF;
END
$$;
SQL
fi

step "ffcore_app grants (app-role.sql) when the role exists"
if [ "$dry" = 1 ]; then
    printf '    %s exec -T %s psql -f /ffcore/app-role.sql\n' "${DC[*]}" "$SVC_POSTGRES"
elif [ "$(sql "$SVC_POSTGRES" "SELECT count(*) FROM pg_roles WHERE rolname = 'ffcore_app'")" = "1" ]; then
    "${DC[@]}" exec -T "$SVC_POSTGRES" sh -c "$PG -f /ffcore/app-role.sql" > /dev/null
else
    step "no ffcore_app role on this server: the application connects as the owner"
fi

step "knowledge_storage.tar -> $SVC_BACKEND:/data/storage"
from_file knowledge_storage.tar "${DC[@]}" run --rm --no-deps -T --entrypoint tar "$SVC_BACKEND" \
    -C /data/storage -xf -
# restore_volume <file> <service> <path> <why it may be absent>: the manifest check above already
# refused a backup that lost a file it lists, so an absent file was never backed up.
restore_volume() {
    if [ -f "$from/$1" ]; then
        step "$1 -> $2:$3"
        from_file "$1" "${DC[@]}" run --rm --no-deps -T --entrypoint tar "$2" -C "$3" -xf -
    else
        step "$1 not in the backup: $4"
    fi
}
restore_volume qdrant_storage.tar "$SVC_QDRANT" /qdrant/storage \
    "the backed-up stack had no running qdrant service (pgvector); Qdrant is not restored"
restore_volume langfuse_clickhouse.tar "$SVC_LANGFUSE_CLICKHOUSE" /var/lib/clickhouse \
    "taken without --with-traces; Langfuse traces are not restored"
restore_volume langfuse_minio.tar "$SVC_LANGFUSE_MINIO" /data \
    "taken without --with-traces; Langfuse media are not restored"

step "compare counts.json (before the stack starts: the restored data only)"
if [ "$dry" = 1 ]; then
    printf '    rows per table and storage files against counts.json\n'
else
    COUNTS_SQL="SELECT json_build_object('projects', (SELECT count(*) FROM projects), 'agents', (SELECT count(*) FROM agents), 'knowledge_bases', (SELECT count(*) FROM knowledge_bases), 'documents', (SELECT count(*) FROM documents), 'conversations', (SELECT count(*) FROM conversations), 'runs', (SELECT count(*) FROM runs), 'messages', (SELECT count(*) FROM messages), 'audit_events', (SELECT count(*) FROM audit_events))"
    rows=$(sql "$SVC_POSTGRES" "$COUNTS_SQL")
    files=$("${DC[@]}" run --rm --no-deps -T --entrypoint sh "$SVC_BACKEND" -c 'find /data/storage -type f | wc -l' | tr -d ' \r')
    now=$(printf '{"tables": %s, "storage_files": %s}' "$rows" "$files")
    before=$(tr -d '\r\n' < "$from/counts.json")
    if [ "$now" != "$before" ]; then
        echo "restore: counts differ" >&2
        echo "  backup: $before" >&2
        echo "  now:    $now" >&2
        exit 1
    fi
    step "counts equal: $now"
fi

run "start the stack" "${DC[@]}" up -d --wait
step "done; the backend's start-up reconcile rebuilds LiteLLM's model list"
