# shellcheck shell=bash
# Sourced by deploy/backup.sh and deploy/restore.sh (FOLLOWUP-274): the compose command and the
# compose service names the scripts drive. Each name comes from its FFCORE_SVC_* variable, by
# default the name in compose.yaml; a stack that names its services otherwise (for example
# ffcore-postgres) sets them. docs/kurulum.md "Backup".
#
# FFCORE_COMPOSE is split on spaces into words, without quote handling: a value such as
# "docker compose -p paycore -f compose.yaml -f compose.paycore.yml --profile qdrant" works; a
# path with a space in it does not (set COMPOSE_FILE / COMPOSE_PROJECT_NAME / COMPOSE_PROFILES,
# which compose reads itself, instead).
#
# compose_services <script name>: sets DC (array) and SVC_* or exits 2 naming the variable.

compose_services() {
    local script=$1 pair var value
    local -a pairs=(
        FFCORE_SVC_POSTGRES=postgres
        FFCORE_SVC_LANGFUSE_POSTGRES=langfuse-postgres
        FFCORE_SVC_BACKEND=backend
        FFCORE_SVC_QDRANT=qdrant
        FFCORE_SVC_LANGFUSE_WEB=langfuse-web
        FFCORE_SVC_LANGFUSE_WORKER=langfuse-worker
        FFCORE_SVC_LANGFUSE_CLICKHOUSE=langfuse-clickhouse
        FFCORE_SVC_LANGFUSE_MINIO=langfuse-minio
    )
    local LC_ALL=C
    SERVICE_LINE=""
    for pair in "${pairs[@]}"; do
        var=${pair%%=*}
        value=${!var-${pair#*=}}  # unset: the default; set (even empty): checked below
        # A compose service name ([a-zA-Z0-9._-]), not starting with "-" or ".": no space,
        # quote or shell metacharacter can reach a command line.
        if ! [[ $value =~ ^[A-Za-z0-9][A-Za-z0-9._-]*$ ]]; then
            printf '%s: %s=%q is not a compose service name (letters, digits, ".", "_", "-")\n' \
                "$script" "$var" "$value" >&2
            exit 2
        fi
        printf -v "SVC_${var#FFCORE_SVC_}" '%s' "$value"
        SERVICE_LINE+="${SERVICE_LINE:+ }$var=$value"
    done
    read -ra DC <<< "${FFCORE_COMPOSE:-docker compose}"
    if [ "${#DC[@]}" = 0 ]; then
        echo "$script: FFCORE_COMPOSE is blank; unset it for docker compose, or give the command" >&2
        exit 2
    fi
}

# compose_show <script name>: the resolved command and names, first lines of every run.
compose_show() {
    echo "$1: compose command: ${DC[*]}"
    echo "$1: services: $SERVICE_LINE"
}
