#!/usr/bin/env bash
# FFCore backup (package 12, plan/12 7). Run on the server from the FFCore checkout, with the
# stack up. Writes one directory: Postgres dumps, the knowledge storage, row counts and a
# SHA-256 manifest. deploy/restore.sh puts it back on a fresh stack. docs/kurulum.md "Backup".
#
#   deploy/backup.sh --out DIR [--with-traces] [--dry-run]
#
# What is in it: the FFCore database (projects, agents, documents and chunks, run history,
# audit), the Langfuse database (prompts, projects), the knowledge storage volume (raw and
# silver files) and, when the qdrant compose service runs, its volume (stopped for the copy).
# --with-traces adds Langfuse's ClickHouse and MinIO volumes (Langfuse is stopped meanwhile).
# Left out on purpose, rebuilt instead: the LiteLLM database (the backend reconciles it from
# FFCore's tables at start), the agent_demo database (synthetic, make seed-sql-demo), Redis
# (queues), model weights (offline archive, package 19), an external Qdrant (its owner's).
# The backup holds sensitive data (encrypted credentials, hashed keys, documents): keep it
# like the server itself.
#
# FFCORE_COMPOSE overrides the compose command (default: docker compose), split on spaces:
#   FFCORE_COMPOSE="docker compose -p paycore -f compose.yaml -f compose.paycore.yml --profile qdrant"
# FFCORE_SVC_POSTGRES, _LANGFUSE_POSTGRES, _BACKEND, _QDRANT, _LANGFUSE_WEB, _LANGFUSE_WORKER,
# _LANGFUSE_CLICKHOUSE, _LANGFUSE_MINIO name the compose services (default: compose.yaml's
# names; deploy/compose-services.sh). --dry-run prints the resolved names and commands.
set -euo pipefail

usage() {
    sed -n '2,22p' "$0" | sed 's/^# \{0,1\}//'
}

out="" traces=0 dry=0
while [ $# -gt 0 ]; do
    case "$1" in
        --out) out=${2:?--out needs a directory}; shift 2 ;;
        --with-traces) traces=1; shift ;;
        --dry-run) dry=1; shift ;;
        -h|--help) echo "usage: deploy/backup.sh --out DIR [--with-traces] [--dry-run]"; usage; exit 0 ;;
        *) echo "backup: unknown option $1 (see --help)" >&2; exit 2 ;;
    esac
done
# shellcheck source=deploy/compose-services.sh
. "$(dirname "$0")/compose-services.sh"
compose_services backup
[ -n "$out" ] || { echo "backup: --out DIR is required (see --help)" >&2; exit 2; }
if [ -e "$out" ] && [ -n "$(ls -A "$out" 2>/dev/null)" ]; then
    echo "backup: $out is not empty; give a new directory" >&2
    exit 1
fi

PG='psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -At'

step() { echo "backup: $*"; }
# run <description> <command...>: print in --dry-run, run otherwise.
run() {
    local what=$1; shift
    step "$what"
    if [ "$dry" = 1 ]; then printf '    %s\n' "$*"; return 0; fi
    "$@"
}
to_file() {  # to_file <file> <command...>
    local file=$1; shift
    if [ "$dry" = 1 ]; then printf '    %s > %s\n' "$*" "$file"; return 0; fi
    "$@" > "$out/$file"
}
# listed <name> <lines>: a whole line, compared as a fixed string (a "." is not a wildcard).
listed() { printf '%s\n' "$2" | grep -qxF -- "$1"; }
running() {  # running <service>; a failing compose ps stops the backup
    local names
    names=$("${DC[@]}" ps --status running --services) \
        || { echo "backup: ${DC[*]} ps --status running --services failed" >&2; exit 1; }
    listed "$1" "$names"
}
volume_tar() {  # volume_tar <service> <path in container> <file>: service stopped meanwhile
    local service=$1 path=$2 file=$3
    run "stop $service" "${DC[@]}" stop "$service"
    step "$file ($service:$path)"
    to_file "$file" "${DC[@]}" run --rm --no-deps -T --entrypoint tar "$service" -C "$path" -cf - .
    run "start $service" "${DC[@]}" start "$service"
}

compose_show backup

# Qdrant, decided before anything is written, in --dry-run too (every question only reads):
# backed up when its service runs; a service in the compose config that does not run stops
# the backup (the vectors would be missing). No such service: the backend says which vector
# store it uses (VECTOR_BACKEND, default pgvector, core/config.py); qdrant stops the backup,
# pgvector is a named skip. An incomplete backup never exits 0.
defined=$("${DC[@]}" config --services) \
    || { echo "backup: ${DC[*]} config --services failed" >&2; exit 1; }
if running "$SVC_QDRANT"; then
    qdrant=1
elif listed "$SVC_QDRANT" "$defined"; then
    echo "backup: qdrant service $SVC_QDRANT defined but not running: vectors would be missing" \
        "(start it, or check FFCORE_SVC_QDRANT and FFCORE_COMPOSE)" >&2
    exit 1
else
    vector=$("${DC[@]}" exec -T "$SVC_BACKEND" sh -c 'echo "${VECTOR_BACKEND-}"') \
        || { echo "backup: could not ask $SVC_BACKEND for VECTOR_BACKEND (is it running?)" >&2; exit 1; }
    vector=$(printf '%s' "$vector" | tr -d '\r\n')
    case "${vector:-pgvector}" in
        pgvector) qdrant=0 ;;
        qdrant)
            echo "backup: VECTOR_BACKEND=qdrant but no service $SVC_QDRANT:" \
                "fix FFCORE_SVC_QDRANT / --profile" >&2
            exit 1 ;;
        *)
            echo "backup: VECTOR_BACKEND=$vector in $SVC_BACKEND is neither pgvector nor qdrant" >&2
            exit 1 ;;
    esac
fi

[ "$dry" = 1 ] || mkdir -p "$out"

step "ffcore.dump (pg_dump -Fc of the FFCore database)"
to_file ffcore.dump "${DC[@]}" exec -T "$SVC_POSTGRES" sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc'
step "langfuse.dump (pg_dump -Fc of the Langfuse database)"
to_file langfuse.dump "${DC[@]}" exec -T "$SVC_LANGFUSE_POSTGRES" sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc'
step "knowledge_storage.tar ($SVC_BACKEND:/data/storage)"
to_file knowledge_storage.tar "${DC[@]}" exec -T "$SVC_BACKEND" tar -C /data/storage -cf - .

if [ "$qdrant" = 1 ]; then
    volume_tar "$SVC_QDRANT" /qdrant/storage qdrant_storage.tar
else
    step "no $SVC_QDRANT service: pgvector, no qdrant_storage.tar" \
        "($SVC_BACKEND reports VECTOR_BACKEND=${vector:-unset, default pgvector})"
fi
if [ "$traces" = 1 ]; then
    langfuse=("$SVC_LANGFUSE_WEB" "$SVC_LANGFUSE_WORKER")
    run "stop ${langfuse[*]}" "${DC[@]}" stop "${langfuse[@]}"
    volume_tar "$SVC_LANGFUSE_CLICKHOUSE" /var/lib/clickhouse langfuse_clickhouse.tar
    volume_tar "$SVC_LANGFUSE_MINIO" /data langfuse_minio.tar
    run "start ${langfuse[*]}" "${DC[@]}" start "${langfuse[@]}"
fi

step "counts.json (rows per table and storage files, compared by restore.sh)"
COUNTS_SQL="SELECT json_build_object('projects', (SELECT count(*) FROM projects), 'agents', (SELECT count(*) FROM agents), 'knowledge_bases', (SELECT count(*) FROM knowledge_bases), 'documents', (SELECT count(*) FROM documents), 'conversations', (SELECT count(*) FROM conversations), 'runs', (SELECT count(*) FROM runs), 'messages', (SELECT count(*) FROM messages), 'audit_events', (SELECT count(*) FROM audit_events))"
if [ "$dry" = 1 ]; then
    printf '    %s exec -T %s psql ... > counts.json\n' "${DC[*]}" "$SVC_POSTGRES"
else
    rows=$("${DC[@]}" exec -T "$SVC_POSTGRES" sh -c "$PG -c \"$COUNTS_SQL\"")
    files=$("${DC[@]}" exec -T "$SVC_BACKEND" sh -c 'find /data/storage -type f | wc -l' | tr -d ' \r')
    printf '{"tables": %s, "storage_files": %s}\n' "$rows" "$files" > "$out/counts.json"
fi

step "manifest.sha256"
if [ "$dry" = 1 ]; then
    printf '    sha256sum * > manifest.sha256\n'
else
    (cd "$out" && sha256sum -- * > manifest.sha256)
    step "done: $out ($(du -sh "$out" | cut -f1))"
fi
