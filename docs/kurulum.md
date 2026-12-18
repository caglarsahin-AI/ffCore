# Installation guide (llmaas)

The main installation guide for the product default, `llmaas` (model at an external provider,
everything else inside the network). The closed-network profile (`airgap`) has its own guide
on top of this one: [kurulum-kapali-ag.md](kurulum-kapali-ag.md).

Every command below was run on a local test stack (package 12) unless it says **not verified**.
Commands run from the FFCore checkout on the server, where `.env` is.

## Prerequisites

- A Linux server with Docker Engine and Docker Compose v2 (`docker compose version`; tested
  with 2.23). Sizing: [donanim.md](donanim.md). `llmaas` runs no model locally.
- The FFCore release checkout (git tag = `FFCORE_VERSION`) and its images, from the internal
  registry (`REGISTRY_PREFIX`) or the offline archive (package 19, `deploy/offline/`).
- For `llmaas`: a contract with the model provider, its API key, and the outbound hosts
  approved by the network team ([veri-isleme.md](veri-isleme.md), "Egress" below).
- A TLS certificate for the host name users open ("TLS reverse proxy" below).

## Settings (`.env`)

```bash
cp .env.example .env
```

Only the person installing FFCore fills in `.env`; nothing in FFCore writes it. Every empty
secret is mandatory: compose stops and names the missing variable. For `llmaas`:

| Setting | Value |
|---|---|
| `DEPLOY_PROFILE` | `llmaas` |
| `OFFLINE` | `false` |
| `REGISTRY_PREFIX`, `FFCORE_VERSION` | the internal registry (ending with `/`) and the release |
| `POSTGRES_PASSWORD`, `REDIS_PASSWORD`, `SERVICE_TOKEN`, `OBO_JWT_SECRET`, `SECRET_KEY`, `FERNET_KEY`, `LITELLM_*`, `LANGFUSE_*` | new random values (`.env.example` says how to make each) |
| `APP_DB_USER`, `APP_DB_PASSWORD` | `ffcore_app` and a new random value, always together: the application connects as `ffcore_app`, a role without DDL ("Database role"); one without the other stops the preflight (`db_role_incomplete`) |
| `EGRESS_ALLOWLIST` | the provider hosts, for example `api.anthropic.com` |
| `CONSOLE_ORIGINS` | `https://<host>` |
| `COMPOSE_PATH_SEPARATOR`, `COMPOSE_FILE`, `COMPOSE_PROFILES` | `,` / `compose.yaml,deploy/docker-compose.egress.yml,deploy/docker-compose.tls.yml` / `egress,tls` |
| `TLS_CERT_DIR` | the certificate directory |
| `INGEST_NAME_MASKING` | `false` (default) or `true`, mandatory (compose stops without it). **With `false` person names enter the knowledge base unmasked; set `true` where sources carry patient or customer names** ([veri-kaynaklari.md](veri-kaynaklari.md) "Person names off for the installation") |
| `LOCAL_LOGIN`, `LDAP_*` | optional: directory sign-in for the organisation's users (`docs/kimlik.md`); with a directory `LOCAL_LOGIN=superadmin_only` |

### Ingest worker memory (`WORKER_MEM_LIMIT`, 320b)

A data source converts up to its `parallel_documents` documents at once (default 3,
docs/veri-kaynaklari.md), each in its own converter process that keeps Docling and PaddleOCR
loaded. The ingest worker's memory therefore grows with the largest value among the
installation's sources:

`WORKER_MEM_LIMIT` ≈ 1.2 × (0.3 GB + N × 4.5 GB)

4.5 GB is one converter process with both models: Docling peaked at 2.8 GB resident (2026-12-17,
real weights, no network, `state/evidence/320b-mem-speed.log`; three processes side by side peaked
at 2.0 to 2.2 GB each), PaddleOCR at 1.7 GB (2026-10-29; not measured again with several at
once); 0.3 GB is the worker's own process; 1.2 is the 20 % headroom of docs/donanim.md.

| Largest `parallel_documents` of the installation's sources | `WORKER_MEM_LIMIT` |
|---|---|
| 1 | 6g |
| 2 | 12g |
| 3 (default) | 17g |
| 4 | 22g |
| 8 | 44g |

N is also the most converter processes alive at once when the processes are replaced: a new
thread count from the console, or a source with a larger value, closes the running ones after their
files, and a file of the new value waits for a place instead of adding a process (R-339-0004). Each
new process loads its models again once (about a minute).

The compose default is 17g, for the default 3. A limit that is too small does not lose documents
in silence: the kernel kills a converter process, its document fails with `worker_died`, the
others go on. On a machine where the memory is not there, lower the sources' value (the console's
data source form) or raise the limit and take it from another container.

Langfuse's first install keys and admin password (printed once, copy them into `.env`):

```bash
docker compose run --rm tools make langfuse-init
```

Then check the settings before the first start:

```bash
python scripts/compose_preflight.py --env-file .env
```

## First start

```bash
docker compose up -d --wait
```

The first start takes minutes (LiteLLM and Langfuse migrate their databases; `migrate` runs
FFCore's schema and loads the model catalog). `--wait` returns when every healthcheck is green.

First superadmin (the password is read from standard input, never from a file or argument):

```bash
docker compose run --rm -T tools sh -c 'cd backend && python -m ffcore.cli create-superadmin --email admin@example.org --full-name "FFCore admin" --password-stdin'
```

Platform prompts into Langfuse, once:

```bash
docker compose run --rm tools make seed-prompts
```

Providers and models: in the console (Providers, Models), or for the first project from
`deploy/seed/models.llmaas.yaml` with the provider key given once in the shell:

```bash
docker compose run --rm -e SEED_ANTHROPIC_API_KEY tools make seed-models PROJECT=<project_key>
```

**not verified** (needs a provider key). Key rotation: enter the new key on the provider in
the console (Providers → edit); LiteLLM gets it at once (no restart); revoke the old key at the
provider afterwards.

## Health check

```bash
docker compose run --rm tools make smoke
docker compose exec backend curl -sS -w '\nHTTP %{http_code}\n' http://localhost:8000/readyz
```

`/readyz` answers 200 when every dependency and model weight is there, 503 with the failing
check named otherwise (a stack without `make models` weights answers 503). Smoke runs the
preflight, then checks the backend, LiteLLM (with its schema), Langfuse with the
project keys and the MCP servers; every line is `ok` or `FAIL` with the reason.

## Database role

New installations: set `APP_DB_USER=ffcore_app` and `APP_DB_PASSWORD` before the first start (both
or neither; initdb stops on a user without a password); the role is created with the
volume. An existing installation (volume created before 12):

```bash
docker compose exec -T postgres sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < deploy/postgres/app-role.sql
docker compose exec postgres sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "\password ffcore_app"'
```

then put `APP_DB_USER=ffcore_app` and the same password into `.env` and `docker compose up -d
--wait`. The role has INSERT and SELECT only on the audit log; audit partitions younger than 365
days cannot be detached or dropped, not even through the owner's functions it may call. The role
reads and writes rows only; audit partitions go through the owner's functions (migration
12_0001); migrations and `tools` keep the owner.

### Database connections

Under load each process opens up to this many connections to the `postgres` service at once:

| Process | Connections |
|---|---|
| `worker` (ingest, 320b: 2 per document in flight, up to 8) | 20 |
| `backend`, `sync-worker`, `agent-worker`, `agent-worker-bg`, `channel-listener` | 15 each (SQLAlchemy's 5 + 10) |
| `litellm` (its own database on the same server), `mcp-sql` (`agent_demo`), `migrate`, `tools` | their own pools; `migrate` and `tools` only while they run |

That is 95 for the FFCore processes alone, above or near Postgres's default `max_connections` of
100 once LiteLLM is added; a server over its limit refuses new connections with `too many
clients`. The peaks rarely meet (the ingest worker needs about 2 per document at once, 6 with the
default 3), but the limit needs room above the sum. The compose file therefore starts Postgres
with `max_connections=200` (346); set `POSTGRES_MAX_CONNECTIONS` in the environment file for
another value and run `docker compose up -d --wait`. It is given on the command line, so it wins
over a value set earlier with `ALTER SYSTEM`. With a compose file or a Postgres server of your own,
set the limit there.

## Backup

```bash
deploy/backup.sh --out /backup/ffcore-$(date +%F)
```

The FFCore and Langfuse databases, the knowledge storage, the Qdrant volume when that service
runs; `--with-traces` adds Langfuse's ClickHouse and MinIO (Langfuse stops meanwhile). The
LiteLLM database, the demo database, Redis and model weights are rebuilt, not backed up. The
databases and the files are copied one after the other from a running stack: take the backup
when traffic is low, and stop `backend` and `worker` first when the copy must match exactly (an
upload during the backup can leave a file without its row or the reverse). Keep
the backup like the server: it holds encrypted credentials and documents.

Restore onto fresh volumes (refused otherwise):

```bash
docker compose down -v
deploy/restore.sh --from /backup/ffcore-<date>
```

The script compares row and file counts with the backup before it starts the stack.

`down -v` removes named volumes only. A stack whose data lives in bind mounts (host directories)
keeps it after `down -v`, and `restore.sh` refuses (`already has N tables; restore needs fresh
volumes`): stop it with `down`, move those directories aside, create them empty, then restore.
The restore always brings back the Langfuse database from the backup too, so traces written
after the backup are gone.

### Another compose command or other service names

Both scripts call `docker compose` with the service names of `compose.yaml`. A stack started
another way sets two kinds of variables in the shell that runs the script:

- `FFCORE_COMPOSE`: the compose command, exactly as the stack was started, split on spaces
  (default `docker compose`). Several `-f`, `-p`, `--env-file` and `--profile` options are fine.
  Write it without quotes inside the value: quotes are not removed, so a path with a space in
  it does not work here. For such a path, leave the files out of `FFCORE_COMPOSE` and set the
  variables compose reads itself instead (`COMPOSE_FILE`, separated by `:` on Linux,
  `COMPOSE_PROJECT_NAME`, `COMPOSE_PROFILES`).
- `FFCORE_SVC_*`: one per compose service the scripts use; unset means the default.

| Variable | Default | Used by |
| --- | --- | --- |
| `FFCORE_SVC_POSTGRES` | `postgres` | backup, restore |
| `FFCORE_SVC_LANGFUSE_POSTGRES` | `langfuse-postgres` | backup, restore |
| `FFCORE_SVC_BACKEND` | `backend` | backup, restore |
| `FFCORE_SVC_QDRANT` | `qdrant` | backup (when it runs), restore (when the backup has it) |
| `FFCORE_SVC_LANGFUSE_WEB` | `langfuse-web` | backup `--with-traces` |
| `FFCORE_SVC_LANGFUSE_WORKER` | `langfuse-worker` | backup `--with-traces` |
| `FFCORE_SVC_LANGFUSE_CLICKHOUSE` | `langfuse-clickhouse` | backup `--with-traces`, restore |
| `FFCORE_SVC_LANGFUSE_MINIO` | `langfuse-minio` | backup `--with-traces`, restore |

A value must be a compose service name (letters, digits, `.`, `_`, `-`, not starting with `.`
or `-`); anything else, an empty value included, stops the script with exit 2 before it runs a
command, and so does an `FFCORE_COMPOSE` of spaces only. Every run prints the compose command
and the names it resolved first; `--dry-run` then prints every command without running it, so
check a new setup with it.

Qdrant is decided before anything is written, in `--dry-run` too (the script asks compose
`config --services` and `ps`, both read only):

- the Qdrant service runs: its volume is backed up (the service stops meanwhile);
- the service is in the compose configuration but does not run: the backup stops with exit 1
  (`defined but not running: vectors would be missing`);
- there is no such service: the script asks the backend for `VECTOR_BACKEND`. `qdrant` stops
  the backup with exit 1 (`VECTOR_BACKEND=qdrant but no service <name>`: a wrong
  `FFCORE_SVC_QDRANT` or a `--profile qdrant` missing from `FFCORE_COMPOSE`); `pgvector` (or
  unset, the default) prints `no <name> service: pgvector, no qdrant_storage.tar` and the backup
  goes on; any other value, or a backend that does not answer, is exit 1.

`restore.sh` names every volume the backup does not have and why (`qdrant_storage.tar not in
the backup: ...`).

Example: a stack whose services are named `ffcore-*`, started from two compose files with a
project name and two profiles:

```bash
export FFCORE_COMPOSE="docker compose -p paycore --env-file .env -f compose.yaml -f compose.paycore.yml --profile qdrant --profile langfuse"
export FFCORE_SVC_POSTGRES=ffcore-postgres
export FFCORE_SVC_LANGFUSE_POSTGRES=ffcore-langfuse-postgres
export FFCORE_SVC_BACKEND=ffcore-backend
export FFCORE_SVC_QDRANT=ffcore-qdrant
export FFCORE_SVC_LANGFUSE_WEB=ffcore-langfuse-web
export FFCORE_SVC_LANGFUSE_WORKER=ffcore-langfuse-worker
export FFCORE_SVC_LANGFUSE_CLICKHOUSE=ffcore-langfuse-clickhouse
export FFCORE_SVC_LANGFUSE_MINIO=ffcore-langfuse-minio

deploy/backup.sh --out /backup/ffcore-$(date +%F) --dry-run   # check the commands
deploy/backup.sh --out /backup/ffcore-$(date +%F)

$FFCORE_COMPOSE down -v
deploy/restore.sh --from /backup/ffcore-<date> --dry-run
deploy/restore.sh --from /backup/ffcore-<date>
```

The scripts read `deploy/compose-services.sh` next to themselves, so run them from an FFCore
checkout. Compose resolves relative `-f` paths from the current directory: run the scripts
from there, or give absolute paths in `FFCORE_COMPOSE`.

## Update

1. Back up (above).
2. Check out the new release tag, set `FFCORE_VERSION` to it, read `docs/degisiklikler.md`
   for the entries since your version.
3. `python scripts/compose_preflight.py --env-file .env`, then `docker compose up -d --wait`
   (`migrate` applies the new schema first; the backend does not start if it fails).
4. `docker compose run --rm tools make smoke`.

## Rollback

Schema first, then the release: `docker compose run --rm migrate alembic downgrade <revision of
the previous release>` (an explicit revision; docs/gelistirme-ortami.md), set `FFCORE_VERSION`
back, `docker compose up -d --wait`. If the schema cannot go back, restore the backup taken
before the update. **not verified** end to end (needs two releases).


## Preflight

Two settings choose what runs: `COMPOSE_PROFILES` (which optional services start) and
`COMPOSE_FILE` (which overlay files compose reads). Compose cannot derive them from
`DEPLOY_PROFILE`, so they stay explicit and a check refuses every incoherent pair. Run it on the
host before `docker compose up` (Python 3, standard library only):

```bash
python scripts/compose_preflight.py --env-file .env
```

It prints one `ok` line per check, or one `FAIL` line with the error code and the fix, and exits
1. Overlay files may be given with relative or absolute paths; an unquoted ` #` in `.env`
starts a comment, as in compose. `make smoke` runs the same check first. The rules:

| Error | Meaning |
|---|---|
| `profile_overlay_mismatch` | a profile with its own overlay (`ollama`, `vllm`, `egress`, `tls`) is on without its file in `COMPOSE_FILE`, or the reverse |
| `profile_backend_mismatch` | the `ollama` (or `vllm`) profile without `DEPLOY_PROFILE=airgap` and the matching `INFERENCE_BACKEND` |
| `ollama_context_length_missing` | the `ollama` profile with an empty `OLLAMA_CONTEXT_LENGTH` |
| `unknown_profile` | a name in `COMPOSE_PROFILES` no compose file defines |
| `egress_requires_llmaas` | the `egress` profile in `airgap` |
| `egress_allowlist_empty` / `egress_allowlist_invalid` | the `egress` profile with an empty or malformed `EGRESS_ALLOWLIST` |
| `egress_ports_invalid` | an `EGRESS_ALLOWED_PORTS` entry outside 1-65535 |
| `egress_requires_tls` | the `egress` profile without the `tls` profile (below) |
| `db_role_owner` | `llmaas` with empty `APP_DB_USER`/`APP_DB_PASSWORD`: the application would connect as the owner ("Database role"); `airgap` only names it |
| `db_role_incomplete` | `APP_DB_USER` without `APP_DB_PASSWORD` or the reverse, in every profile |
| `db_role_invalid` | `APP_DB_USER` other than `ffcore_app` |
| `local_login_invalid` | `LOCAL_LOGIN` other than `all`, `superadmin_only`, `off` (17) |
| `ldap_url_invalid` / `ldap_plaintext_forbidden` / `ldap_incomplete` | `LDAP_URL` not `ldaps://` (plaintext only with `LDAP_ALLOW_PLAINTEXT=true`, then a warning line), or without `LDAP_BIND_DN`, `LDAP_BIND_PASSWORD`, `LDAP_USER_BASE` (17; directory sign-in, `docs/kimlik.md`) |
| `oidc_incomplete` / `oidc_issuer_http` / `oidc_redirect_origin` / `oidc_issuer_external` | `OIDC_ISSUER` without `OIDC_CLIENT_ID`/`OIDC_REDIRECT_URL`; an http issuer outside `ALLOWED_INTERNAL_HOSTS` or without `OIDC_ALLOW_HTTP=true`; a redirect URL outside `CONSOLE_ORIGINS`; airgap with an issuer outside the network. llmaas with the issuer outside `EGRESS_ALLOWLIST` is a warning line (17-2) |

Use a comma as the path separator so the same `.env` line works on every OS:

```
COMPOSE_PATH_SEPARATOR=,
COMPOSE_FILE=compose.yaml,deploy/docker-compose.egress.yml,deploy/docker-compose.tls.yml
COMPOSE_PROFILES=egress,tls
```

## Egress

With the `egress` profile the stack has one way out: a forward proxy (Squid,
`deploy/docker-compose.egress.yml`) that allows only the hosts in `EGRESS_ALLOWLIST`.

- The app network becomes `internal`: no container except the proxy can open a connection to
  the outside. A firewall rule on the host is not needed for that; the corporate firewall
  still gets the list below.
- LiteLLM sends provider calls through the proxy (`HTTP_PROXY`/`HTTPS_PROXY`). The proxy checks
  the destination host name against `EGRESS_ALLOWLIST` (exact name or `*.suffix`), allows only
  the ports in `EGRESS_ALLOWED_PORTS` (default `443`; each 1-65535), and refuses any
  destination that resolves to a non-global address (private, loopback, link-local, CGNAT,
  benchmark, reserved, multicast, IPv4-mapped IPv6), even an allowlisted one; the list is
  the backend's own check (`core/egress.py`), with the documentation ranges left out.
- Methods: TLS tunnels (`CONNECT`) and plain requests are both allowed to allowlisted hosts on
  the allowed ports. With the default port list that means 443 only; a CONNECT-only rule
  is FOLLOWUP-211.
- The proxy logs one line per request to `docker compose logs egress-proxy`: time, client,
  method, host and port, status, bytes. No path or query.
- The backend's own outbound calls (remote MCP servers, OpenAPI tools, alert webhooks, external
  agents) go through the proxy as well: the overlay sets
  `EGRESS_PROXY_URL=http://egress-proxy:3128` for `backend` and the workers (FOLLOWUP-208).
  The backend first applies its host rules (scheme, `OFFLINE`, `EGRESS_ALLOWLIST`, every
  redirect hop again), then sends the request to the proxy **by host name** (`CONNECT` for
  https; TLS and the certificate check stay end to end in the backend). The backend cannot
  resolve outside names on the internal network, so the address check (private address, DNS
  rebinding) is the proxy's: it resolves the name and checks the address it dials. A refusal by
  the proxy reaches the caller as `egress_proxy_denied`, never as the target's own 403. Hosts
  in `ALLOWED_INTERNAL_HOSTS` stay direct and pinned. Nothing falls back from one path to the
  other: an unreachable proxy is a failed call.
- Without the `egress` profile `EGRESS_PROXY_URL` is empty and the backend dials external
  hosts itself, checking every resolved address (unchanged).
- Not through the proxy: SMTP alerts (the proxy carries HTTP and `CONNECT` only) fail with a
  connection error under the `egress` profile; use a webhook alert channel there. The
  `/readyz` probe of the alert job calls the backend itself (internal) and is not affected.

Where the address check runs, by path:

| Check | Without proxy (`EGRESS_PROXY_URL` empty) | Through the proxy (`egress` profile) |
|---|---|---|
| scheme, port, `OFFLINE`, `EGRESS_ALLOWLIST`, platform target | backend | backend, then the proxy's own `EGRESS_ALLOWLIST` |
| every redirect hop | backend | backend |
| private / non-global address, DNS rebinding | backend (Python `is_global`, on the dialed address) | proxy (`to_private` in `deploy/egress/squid.conf`, on the dialed address) |
| documentation ranges (192.0.2.0/24, 198.51.100.0/24, 203.0.113.0/24, 2001:db8::/32) and 192.0.0.0/24 | refused | **allowed** (no provider resolves there; the egress test stack uses 198.51.100.0/24 as its outside) |
| internal hosts (`ALLOWED_INTERNAL_HOSTS`) | direct, pinned | direct, pinned |
- Published ports do not reach the host on an internal network (measured, Docker 24), so the
  `egress` profile needs the `tls` profile as the way in; the preflight enforces it.

Typical `llmaas` list (only what is in use):

```
EGRESS_ALLOWLIST=api.anthropic.com,*.openai.azure.com
```

The firewall request for the network team, from the same setting:

```bash
python scripts/compose_preflight.py --env-file .env --egress-list
```

prints `<host> <port>/tcp` lines. The backend applies the same `EGRESS_ALLOWLIST` itself as a
second layer (`core/egress.py`).

## TLS reverse proxy

The session cookie is `Secure`, so the console needs HTTPS. The `tls` profile adds an nginx
reverse proxy (`deploy/docker-compose.tls.yml`, config `deploy/tls/nginx.conf`) with two
listeners:

| Listener | Host port | Serves |
|---|---|---|
| internal | `TLS_PORT` (443) | the console (`/`), the console and widget API (`/api/`, straight to the backend), the OpenAI-compatible API (`/v1/`), MCP servers (`/mcp/`) |
| public | `TLS_PUBLIC_BIND`:`TLS_PUBLIC_PORT` (127.0.0.1:8444) | only `/channels/teams/messages` (Teams, package 15), sent to the backend as that fixed path whatever the client wrote (`/x/../channels/teams/messages` arrives normalised); every other path is the proxy's own 404 |

Steps:

1. Get a certificate for the host name users open from the corporate CA. Put the full chain
   and the key into one directory as `fullchain.pem` and `privkey.pem`; set `TLS_CERT_DIR` to
   it. Nothing in FFCore creates or renews certificates.
2. Set `CONSOLE_ORIGINS=https://<host>` (the origin in the browser's address bar; with a port
   other than 443, include it).
3. Publish the backend and frontend on localhost only, so the proxy is the one way in:
   `BACKEND_PORT=127.0.0.1:8000`, `FRONTEND_PORT=127.0.0.1:3000`.
4. Add the overlay and the profile (preflight section), then `docker compose up -d --wait`.
5. Open the public listener only when Teams is set up: `TLS_PUBLIC_BIND=0.0.0.0` and route only
   that port from the network the Bot Framework traffic arrives from.

TLS 1.2 and 1.3 only; HSTS on both listeners; `server_tokens off`.

### The client's address (`TRUSTED_PROXIES`, FOLLOWUP-252)

Requests through the proxy reach the backend from the proxy's address. The proxy appends the
address it saw to `X-Forwarded-For`; set `TRUSTED_PROXIES` to the proxy's address so the
backend takes the client from that header for the audit log, the widget sign-in's
per-address limit and API keys' allowed networks (`allowed_cidrs`):

```bash
docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}} {{end}}' \
  "$(docker compose ps -q tls-proxy)"
```

- `TRUSTED_PROXIES` takes IP addresses and networks (`10.0.0.5,10.0.1.0/24`); a host name,
  `*`, a network covering every address (`0.0.0.0/0`, `::/0`) or a malformed entry stops the
  backend at start. Empty (the default): the header is ignored and the peer is the client, as
  before.
- The backend takes the rightmost address that no trusted proxy added, so an
  `X-Forwarded-For` a client sends itself is not believed.
- List only the proxy. Do not list the frontend or the whole compose network: the console's
  `/api/v1` rewrite (Next.js) neither adds the client's address nor drops a client's own
  header, so trusting it lets anyone who reaches the frontend choose an address. That is why
  the proxy sends `/api/` straight to the backend.
- The proxy's address can change when its container is re-created; check it after
  `docker compose up` and update `TRUSTED_PROXIES` (known limit).
- The backend no longer trusts `127.0.0.1` implicitly (uvicorn `--no-proxy-headers`): the
  setting is the only source.
- Without the `tls` profile, leave `TRUSTED_PROXIES` empty: requests through the console
  count as the frontend's address (docs/kanallar.md, known limits).

## Troubleshooting

**`litellm_schema_incomplete` in `make smoke`, or LiteLLM stays unhealthy.** LiteLLM's first
start migrates its database; on a slow machine the migration can stop half-way and later starts
cannot take its lock (FOLLOWUP-82). The healthcheck and smoke ask `/key/info` for a key that
cannot exist: `404` means the key table is there, `500` means the schema is incomplete (the
500 and the unhealthy container were reproduced in review r1 by hiding the key table). Fix: stop
LiteLLM, drop and recreate its database, start it and wait for healthy (run on a test stack in
r2; a real half-migrated database was not produced):

```bash
docker compose stop litellm
docker compose exec postgres sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "DROP DATABASE litellm" -c "CREATE DATABASE litellm"'
docker compose up -d --wait litellm
make render-litellm
```

`render-litellm` (run in the tools container: `docker compose run --rm tools make render-litellm`)
puts the models back from FFCore's tables; LiteLLM's database holds nothing else FFCore needs.

**`egress-proxy` exits at start.** `docker compose logs egress-proxy` names the reason: an empty
or malformed `EGRESS_ALLOWLIST` (scheme, port, path or an inner `*`), or a non-numeric
`EGRESS_ALLOWED_PORTS`.

**A provider call fails with 403 from the proxy.** The host is not in `EGRESS_ALLOWLIST`, or it
resolves to a private address. The proxy log line names the host. A backend call (tool, webhook,
remote MCP server) refused this way fails with `egress_proxy_denied`; `egress_not_allowlisted`
means the backend's own `EGRESS_ALLOWLIST` refused it before the proxy.
