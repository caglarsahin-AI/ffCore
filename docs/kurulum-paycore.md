# Installation parameters: the PayCore server (consumer example)

The `.env` parameters of FFCore `0.2.3` on its first consumer's server: FFCore runs inside the
consumer's own compose stack, offline, on CPU. Whoever does the next installation of this shape
(an agent or a person) reads here which names go into the consumer's `.env`, which value and why.

- General guides: [kurulum.md](kurulum.md), [kurulum-kapali-ag.md](kurulum-kapali-ag.md). How the two
  repositories connect: [paycore-entegrasyon.md](paycore-entegrasyon.md).
- The step-by-step procedure is the consumer's runbook (paycoreLLM `docs/paycore/m3-sunucu.md`).
  This page does not repeat it.
- **No secret value is on this page**, only names and how to generate them. An agent neither reads
  nor writes the server's `.env`: the user adds the lines; ask for names and command output, never
  for values.

**Status (2026-12-14):** names and values come from the consumer's `compose.ffcore.yml` and runbook
(paycoreLLM `44adaa9`) and were checked against FFCore's `.env.example` and
`scripts/m3_preflight.py`. On the server the
images and models match FFCore's lists, the preflight passed (`0 failed`), all 24 containers are up,
`/readyz` answers `ready` and the smoke test passed. First setup (administrator, models, project
content) is done and a first backup of the still empty system was written. The first
synchronization is still to come; no restore has been tried there.

## Places

| What | Where | Note |
|---|---|---|
| Consumer repository | `/opt/llm/paycorellm` | compose runs here and reads `.env` here |
| Live `.env` | `/opt/llm/paycorellm/.env` | the FFCore lines go here; there is no separate FFCore `.env` |
| `.env` backup | `/home/svc_dwh/config_files/.env` | the copy the Jenkins `clone` mode restores |
| FFCore checkout | `/opt/ffcore` | holds no `.env`; `backup.sh` and `restore.sh` run from here |
| Data | `/opt/data` | bind mounts only, no named volumes: `down -v` deletes no data |

## Settings (not secret)

| Name | Value | Why |
|---|---|---|
| `FFCORE_VERSION` | `0.2.3` | image tag; the deploy script reads the version from here |
| `FFCORE_DIR` | `/opt/ffcore` | the FFCore checkout |
| `DEPLOY_PROFILE` | `airgap` | no outbound network |
| `INFERENCE_BACKEND` | `ollama` | CPU inference |
| `VECTOR_BACKEND` | `qdrant` | FFCore's own `ffcore-qdrant`, not the consumer's |
| `EMBED_DIM` | `1024` | bge-m3 |
| `HF_HUB_OFFLINE` | `1` | the consumer's own services read it and the preflight requires it; FFCore's services have it fixed in compose |
| `GUARDRAIL_EGRESS_ENABLED` | `true` | never `false` on this server |
| `GUARDRAIL_EGRESS_NER` | `true` | start with `false`; `true` once the NER measurement passes (runbook §5). PayCore: P95 144 ms for 1,000 characters, one run, 32 threads; the limit is 300 ms |
| `NER_MODEL` | `akdeniz27/bert-base-turkish-cased-ner` | needed from the start: `pii_ner` ingestion uses it with `INGEST_NAME_MASKING=true`, whatever `GUARDRAIL_EGRESS_NER` says |
| `INGEST_NAME_MASKING` | `true` or `false`, set explicitly | mandatory, compose stops without it; `false` lets person names (PRSIM included) into the knowledge base unmasked, `true` keeps 0.2.5's masking ([veri-kaynaklari.md](veri-kaynaklari.md) "Person names off for the installation") |
| `NER_REVISION` | `99995f7d2be4b3a28c74f0d36ee97f8c04ee0571` | the commit in `deploy/offline/models.txt` |
| `OLLAMA_CONTEXT_LENGTH` | `32768` | same as the consumer's Ollama |
| `LLM_CALL_TIMEOUT_S` | `600` | CPU inference |
| `RUN_TIMEOUT_S` | `900` | CPU inference |
| `LLM_SLOTS` | `1` | CPU inference |
| `CONSOLE_ORIGINS` | `http://localhost:3010` | console through an SSH tunnel |
| `ALLOWED_INTERNAL_HOSTS` | `litellm,langfuse-web,mcp-search,mcp-sql,ffcore-qdrant,ollama,<confluence-fqdn>,<jira-fqdn>` | the fixed list plus exactly the hosts given to the preflight's `--extra-internal-hosts`; order does not matter |
| `FFCORE_OUTBOUND_CA_FILE` | path of a CA PEM file on the server | see "The CA file" below |

**Not in `.env`:** the consumer's compose fixes `OFFLINE`, `EGRESS_ALLOWLIST`, `QDRANT_URL`,
`OUTBOUND_CA_FILE`, `FFCORE_TEST_HOOKS`, `RETENTION_DRY_RUN`, `RETENTION_AUDIT_DROP_ENABLED`,
`TRANSFORMERS_OFFLINE`, `LOCAL_LOGIN` and `VIDEO_TRANSCRIPT_ENABLED`.

## Secrets

Write the output only into `.env`: never into a chat, a command argument, a log or another file.
Every name gets its own value.

| Names | How |
|---|---|
| `FFCORE_POSTGRES_PASSWORD`, `FFCORE_REDIS_PASSWORD`, `FFCORE_LITELLM_SALT_KEY`, `SERVICE_TOKEN`, `OBO_JWT_SECRET`, `SECRET_KEY`, `AGENT_DEMO_DB_PASSWORD` | command 1 |
| `FFCORE_LITELLM_MASTER_KEY`, `FFCORE_LITELLM_INTERNAL_KEY` | command 2: both **start with `sk-`** (`.env.example`) |
| `FERNET_KEY` | command 3 |
| `FFCORE_LANGFUSE_PUBLIC_KEY`, `FFCORE_LANGFUSE_SECRET_KEY` | the keys of a new project for FFCore in the consumer's Langfuse |
| `LANGFUSE_ENCRYPTION_KEY` (exactly 64 hexadecimal characters), `LANGFUSE_POSTGRES_PASSWORD`, `LANGFUSE_CLICKHOUSE_PASSWORD`, `LANGFUSE_MINIO_PASSWORD`, `LANGFUSE_REDIS_PASSWORD`, `LANGFUSE_NEXTAUTH_SECRET`, `LANGFUSE_SALT` | Langfuse's own, mandatory in compose; command 1 if not set yet |

Command 1:

```bash
openssl rand -hex 32
```

Command 2. LiteLLM refuses to register or accept `FFCORE_LITELLM_INTERNAL_KEY` without the prefix.
The preflight checks only that the value is present and long enough, not the prefix:

```bash
echo "sk-$(openssl rand -hex 32)"
```

Command 3 (32 bytes, url-safe base64; needs no image):

```bash
python3 -c "import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())"
```

Once data is written, never change `FFCORE_LITELLM_SALT_KEY`, `FERNET_KEY`,
`LANGFUSE_ENCRYPTION_KEY` or `LANGFUSE_SALT`: what they protect becomes unreadable.

## Check

`compose.yml` also needs `PAYCORE_LLM_VERSION`. It is not in `.env`: the deploy job passes it, and
a manual run exports it first (the number in the running consumer image's tag):

```bash
export PAYCORE_LLM_VERSION=<number>
```

Every mandatory variable filled? This prints no value and names the first missing one. Keep the
file order of the deploy script:

```bash
cd /opt/llm/paycorellm && docker compose -f compose.yml -f compose.ffcore.yml -f compose.server.yml --profile server --profile ffcore config --quiet
```

Then the preflight. It prints `OK`/`FAIL` with names only; the last line must be
`m3 preflight: OK (0 failed)`:

```bash
cd /opt/llm/paycorellm && python3 /opt/ffcore/scripts/m3_preflight.py --env-file .env --stack paycore --extra-internal-hosts <confluence-fqdn>,<jira-fqdn>
```

The preflight of tag `0.2.3` needs Python 3.10 or newer: on this server (3.9) it stops with
`TypeError: unsupported operand type(s) for |`. Later FFCore commits run on Python 3.8 and newer.
With `0.2.3`, run the script in the FFCore backend image, with `scripts/` and `.env` mounted
read-only.

The smoke test needs the Ollama overlay named, because here Ollama runs in the consumer's
`compose.yml` and not in FFCore's overlay. Pass it
`COMPOSE_FILE=deploy/docker-compose.yml:deploy/docker-compose.ollama.yml` together with
`COMPOSE_PROFILES=ollama`; without it the test stops with `profile_overlay_mismatch`. The value
only satisfies that check and does not describe the consumer's stack.

## Learned on site

### The CA file

A corporate CA file is not always needed. See who issued the Atlassian server's certificate:

```bash
openssl s_client -connect <confluence-fqdn>:443 -servername <confluence-fqdn> </dev/null 2>/dev/null | openssl x509 -noout -issuer
```

- **A public CA** (PayCore: GlobalSign): nobody has to supply a file. FFCore adds `OUTBOUND_CA_FILE`
  to the image's system trust store and never replaces it (`backend/ffcore/core/egress.py`). The
  consumer's compose still makes the variable mandatory, so point it at the server's own bundle:
  `/etc/pki/ca-trust/extracted/pem/tls-ca-bundle.pem` on the RHEL family (the PayCore server),
  `/etc/ssl/certs/ca-certificates.crt` on Debian and Ubuntu.
- **An internal CA:** the system team puts the PEM file on the server.

If the path does not exist on the server, docker stops before FFCore starts
(`create_host_path: false`). If the file is not PEM, FFCore stops with `outbound_ca_file_invalid`.

### The deploy job can delete `.env`

The consumer's Jenkins `clone` mode deleted the repository directory, cloned it again and copied
`.env` back from the backup, without backing up the live file first. FFCore lines added by hand
would have been lost at the next `clone`. The user added this line before the delete:

```bash
if [ -f /opt/llm/paycorellm/.env ]; then cp -p /opt/llm/paycorellm/.env /home/svc_dwh/config_files/.env; fi
```

On every new installation, first read what the deploy job does to `.env`.

### Backup

The service names differ from FFCore's own, so `backup.sh` and `restore.sh` need `FFCORE_COMPOSE`
and the eight `FFCORE_SVC_*` names (`deploy/compose-services.sh`). The first lines of the output
show the names they use; check them with `--dry-run`. In tag `0.2.3` the two files are not
executable (`Permission denied`): start them with `bash`, for example
`bash /opt/ffcore/deploy/backup.sh`.

### Langfuse first

The two `FFCORE_LANGFUSE_*` keys come from a running Langfuse, but `compose.ffcore.yml` starts no
service while they are empty. Before the first start, look for an old Langfuse container: on the
PayCore server a single-container `langfuse:2` held port 3000. On this server Langfuse v3 was
started first (six services, health 200) and the user created the FFCore project and its keys in
it. If Langfuse v3 has never run:

1. fill in Langfuse's own secrets;
2. give the two FFCore keys a temporary value;
3. start only the Langfuse services and create the project for FFCore;
4. write the real keys into `.env`, then start FFCore.

### The consumer's image is not FFCore's image

The consumer's build job produces only the consumer's image. The FFCore images come from a separate
Jenkins job (paycoreLLM `deploy/jenkins/Jenkinsfile.ffcore`); on the server
`deploy/jenkins/ffcore-deploy.sh` does the work and ends with `verify: OK`.

Every run of that job rebuilds `ffcore/backend` and `ffcore/frontend`, also when it is run only to
mirror the third-party images (`MIRROR_THIRD_PARTY=true`). The image ids can change and the `0.2.3`
tags move to the new images. After each run, commit the new ids to `deploy/offline/images.txt` and
give the deploy script that commit; with the old one, `verify.sh` fails on the ids.

### The server's Docker uses the containerd image store

There `docker image inspect` gives the manifest digest, not the config digest that `images.txt`
lists. `verify.sh` of the `0.2.3` tag therefore failed with `id differs` on all 11 images, with
nothing wrong in the images. Use `verify.sh` from a later FFCore commit. The fix has not run on a
containerd server yet. On the PayCore server the ids were compared by hand through the registry
(local manifest digest, `docker manifest inspect <repo>@<digest>`, its `config.digest` against
`images.txt`): all 11 match. The preflight and the smoke test do not compare image ids.

### Registry and disk

The internal registry (Nexus) did not proxy the third-party images: the image job mirrored all of
them. The backend image alone needs about 9.3 GB on the server. `/var` was too small at 49 GB and
was enlarged to 100 GB; check the free space before the first pull.
