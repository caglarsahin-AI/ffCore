# Hedefler tools konteynerinde koşar; host'a make/Node kurulmaz (K-00-0003, K-00-0005):
#   docker compose run --rm tools make <hedef>
# Servisleri başlatma/durdurma doğrudan compose ile: docker compose up -d --wait | down | logs -f
# Önyüz lint'i ayrı konteynerde: docker compose run --rm frontend npm run lint

.PHONY: lint format test test-samples test-int seed e2e eval test-models test-ner-latency models models-check smoke pull seed-models render-litellm reindex langfuse-init seed-prompts seed-sql-demo seed-sql-context seed-eval reconvert sync migrate-vectors preflight egress-list

lint:
	ruff check backend scripts data/samples/scripts services tests/deploy
	ruff format --check backend scripts data/samples/scripts services tests/deploy

format:
	ruff check --fix backend scripts
	ruff format backend scripts

# vitest 10a ile eklenecek; 00'da yalnızca pytest.
test:
	cd backend && pytest tests/unit tests/contract

# Sample data generators and their acceptance tests (13a, 18-hazirlik): stdlib unittest, no
# Docker socket, so the opt-in Postgres tests report NOT_RUN here (host: RUN_PG_TESTS=1).
test-samples:
	python -m unittest discover -s data/samples/scripts/tests -v

# Qdrant tests need the qdrant profile up (docker compose --profile qdrant up -d qdrant); the
# defaults are the Compose service, so every run uses the same values (review r1). `$(or)`, not
# `?=`: Compose passes QDRANT_URL to tools as an empty value, which `?=` leaves empty (FOLLOWUP-84).
QDRANT_URL := $(or $(QDRANT_URL),http://qdrant:6333)
RUN_QDRANT_TESTS := $(or $(RUN_QDRANT_TESTS),1)
# SET=airgap: only the files whose expectations depend on the profile, with the airgap values
# (KARARLAR "Tam kapı düzeni"). The files are found by what they read, so a new one joins by itself.
PROFILE_READS := \.deploy_profile ==|get_guardrail_settings\(\)\.guardrail_egress_enabled
test-int:
ifeq ($(SET),airgap)
	cd backend && files=$$(grep -lE '$(PROFILE_READS)' tests/integration/test_*.py) && DEPLOY_PROFILE=airgap OFFLINE=true GUARDRAIL_EGRESS_ENABLED=false pytest $$files
else ifeq ($(SET),)
	cd backend && QDRANT_URL=$(QDRANT_URL) RUN_QDRANT_TESTS=$(RUN_QDRANT_TESTS) pytest tests/integration
else
	@echo "SET=$(SET) is unknown: leave it out (everything) or use SET=airgap" >&2; exit 2
endif

# 04a: real model weights (bge-m3, reranker, Docling, PaddleOCR); required for VERIFIED (S4).
test-models:
	cd backend && RUN_MODEL_TESTS=1 pytest -m models -s tests

# 08 full 1c (ENV-177): the NER latency acceptance (P95 < 300 ms, 1,000 characters, local rules
# and NER) on the target machine, offline; prints the P95. Run before GUARDRAIL_EGRESS_NER=true.
# Its own marker: `make test-models` does not run it (the result depends on the machine).
test-ner-latency:
	cd backend && RUN_MODEL_TESTS=1 RUN_NER_LATENCY=1 pytest -m ner_latency -s tests/models/test_08t_ner_latency.py

# 04a: the one step that downloads model weights (bge-m3, reranker, Docling, PaddleOCR tr) into
# the model_cache volume. It connects out (airgap: HF_ENDPOINT = the internal mirror) and is
# run by the user, once per installation; everything else is offline (r1 MAJOR-6, K-04a-0020).
# FOLLOWUP-262: at the commits deploy/offline/models.txt pins; ONLY=embed,rerank,docling,ner,paddle
# takes a subset (the rest is named as skipped).
models:
	cd backend && HF_HUB_OFFLINE=0 TRANSFORMERS_OFFLINE=0 python -m ffcore.knowledge.models download$(if $(ONLY), --only $(ONLY))

# Every weight and where it is looked for; offline; exit 1 when one is missing.
models-check:
	cd backend && python -m ffcore.knowledge.models check

smoke:
	python scripts/smoke.py

# 12 (FOLLOWUP-35): profiles against overlay files, egress and Ollama settings; smoke runs it
# first. Also runs on the host before `up`: python scripts/compose_preflight.py --env-file .env
preflight:
	python scripts/compose_preflight.py

# 12 (C16): EGRESS_ALLOWLIST as the corporate firewall list (host, port), for the network team.
egress-list:
	python scripts/compose_preflight.py --egress-list

# 04a: make reindex PROJECT=<key> KB=<key> LAYER=silver|gold [FULL=1]. gold never reads raw or
# the source (D3); the worker logs reused=N embedded=M.
reindex:
	cd backend && python -m ffcore.cli reindex --project $(PROJECT) --kb $(KB) --layer $(LAYER) $(if $(FULL),--full,)

# 16: make sync PROJECT=<key> SOURCE=<key> LAYER=raw|silver|gold MODE=full|delta [FORCE_PRUNE=1].
# raw asks the source (then silver for what changed); silver and gold never do. The run is queued
# for the sync or ingest worker; the command prints the run id and waits for nothing.
sync:
	@test -n "$(PROJECT)" -a -n "$(SOURCE)" -a -n "$(LAYER)" -a -n "$(MODE)" || (echo "usage: make sync PROJECT=<key> SOURCE=<key> LAYER=raw|silver|gold MODE=full|delta [FORCE_PRUNE=1]" >&2; exit 2)
	cd backend && python -m ffcore.sources.cli sync --project $(PROJECT) --source $(SOURCE) --layer $(LAYER) --mode $(MODE) $(if $(FORCE_PRUNE),--force-prune,)

# 04b: make reconvert PROJECT=<key> KB=<key> PRESET=encoding|timeout|mhtml|engine:<name>.
# Only the documents that problem hit are reconverted from raw (pipeline step 10).
reconvert:
	@test -n "$(PRESET)" || (echo "usage: make reconvert PROJECT=<key> KB=<key> PRESET=<preset>" >&2; exit 2)
	cd backend && python -m ffcore.cli reindex --project $(PROJECT) --kb $(KB) --layer silver --preset "$(PRESET)"

# 04b: make migrate-vectors PROJECT=<key> FROM=pgvector TO=qdrant [KB=<key>] [DRY_RUN=1] [DROP_TARGET=1].
# Embeddings are not recomputed; exit 1 when a knowledge base's counts differ. The switch is
# VECTOR_BACKEND in .env (the operator's). Source dense vectors and documents never change;
# missing sparse weights of pre-04b chunks are derived and stored in Postgres (additive).
migrate-vectors:
	@test -n "$(PROJECT)" -a -n "$(FROM)" -a -n "$(TO)" || (echo "usage: make migrate-vectors PROJECT=<key> FROM=<driver> TO=<driver> [KB=<key>] [DRY_RUN=1] [DROP_TARGET=1]" >&2; exit 2)
	cd backend && python -m ffcore.cli migrate-vectors --project "$(PROJECT)" --from "$(FROM)" --to "$(TO)" $(if $(KB),--kb "$(KB)",) $(if $(DRY_RUN),--dry-run,) $(if $(DROP_TARGET),--drop-target,)

pull:
	sh deploy/ollama/pull.sh

# 01: first-install providers and models of one project from deploy/seed/models.<profile>.yaml,
# then reconcile LiteLLM. Existing rows are left as they are. Usage: make seed-models PROJECT=<key>
seed-models:
	@test -n "$(PROJECT)" || (echo "usage: make seed-models PROJECT=<project_key>" >&2; exit 2)
	cd backend && python -m ffcore.cli seed-models --project "$(PROJECT)" --path ../deploy/seed/models.$${DEPLOY_PROFILE:?DEPLOY_PROFILE is not set}.yaml
	cd backend && python -m ffcore.cli render-litellm

# 01: make LiteLLM's model list equal to the providers/models tables (no restart, no config file).
# CHECK=1 only reports the difference and exits 1 if there is one.
render-litellm:
	cd backend && python -m ffcore.cli render-litellm $(if $(CHECK),--check,)

# 02: print a new Langfuse key pair and admin password once (copy into .env; nothing is written).
langfuse-init:
	sh deploy/langfuse/init.sh

# 09: the sample exam sets (13a) into a project's Langfuse datasets and suites; idempotent.
# WITHOUT=llm_judge leaves the judge out when EVAL_JUDGE_MODEL is empty (explicit, never silent).
seed-eval:
	@test -n "$(PROJECT)" || (echo "usage: make seed-eval PROJECT=<project_key> [WITHOUT=llm_judge]" >&2; exit 2)
	cd backend && python -m ffcore.cli seed-eval --project "$(PROJECT)" --suite ../data/samples/eval/suite.json --items ../data/samples/eval/sozlesme-33.json $(if $(WITHOUT),--without $(WITHOUT),)
	cd backend && python -m ffcore.cli seed-eval --project "$(PROJECT)" --suite ../data/samples/eval/suite-sql-20.json --items ../data/samples/eval/sql-20.json $(if $(WITHOUT),--without $(WITHOUT),)

# 02: first-install prompts (backend/prompts/*.md) into Langfuse; existing prompts stay.
seed-prompts:
	cd backend && python -m ffcore.cli seed-prompts --path prompts

# 05a: mcp-sql's demo database (13a, synthetic) with its read-only login user; idempotent.
# Needs AGENT_DEMO_DB_PASSWORD in .env.
seed-sql-demo:
	cd backend && python -m ffcore.cli seed-sql-demo --path ../data/samples/schema

# 05a: table descriptions and SQL examples for get_schema, into one project (a reload replaces).
seed-sql-context:
	@test -n "$(PROJECT)" || (echo "usage: make seed-sql-context PROJECT=<project_key> [TOOL=mcp-sql]" >&2; exit 2)
	cd backend && python -m ffcore.cli seed-sql-context --project "$(PROJECT)" --tool "$(or $(TOOL),mcp-sql)" --path ../data/samples/schema

# 13b: the PoC demo and scenario data (plan/18 seed, tests/e2e/scenarios/seed.py), idempotent: a
# second run reports "created 0, uploaded 0". Passwords come from the shell, never a file:
#   docker compose --env-file .env.test --env-file tests/e2e/scenarios/e2e.env --profile test #     run --rm -e E2E_ADMIN_EMAIL -e E2E_ADMIN_PASSWORD -e E2E_PASSWORD tools make seed e2e
seed:
	python -m tests.e2e.scenarios.seed

# mkt-ekran: the fictional demo project of the marketing screenshots (tests/mkt/seed.py),
# idempotent ("created 0, uploaded 0, runs 0" the second time). MKT_PASSWORD from the shell:
#   docker compose -p ffcore-mkt --env-file .env.test --profile test --profile tools run --rm -e MKT_PASSWORD tools make seed-mkt
seed-mkt:
	python -m tests.mkt.seed

# 13b: every API e2e test (plan/18 scenarios + tests/e2e/negative) against the seeded scenario
# stack, with the F table (F1-F13, NOT_RUN reasons) written to eval/results/ (git-ignored). The
# console's Playwright e2e is its own compose service (docker compose --profile e2e run --rm e2e;
# tools has no Docker socket). Same compose command as `seed`, with -e E2E_PASSWORD.
E2E_STAMP := $(shell date -u +%Y%m%d-%H%M)
e2e:
	RUN_E2E_SCENARIOS=1 pytest tests/e2e -rs --f-table eval/results/e2e-$(E2E_STAMP).md

# 13b: an exam set through the run API, report to eval/results/ (scripts/eval_report.py). MODEL
# names what answered (no default: a fake-llm run is reported as a pipeline check, not a result).
# Default set data/samples/eval/sozlesme-33.json; on the PayCore server DATASET=<S1 path>.
# APPROVE_SQL=1 approves each run_sql call (an explicit choice; without it SQL items are NOT_RUN).
# EVAL_OUT=<dir> writes the report there (19: required for a DATASET outside the repository,
# so the S1 report never lands in a checkout; inside the repository only eval/results/).
# EXCLUDE_SOURCES="prsim" leaves out questions whose metadata.sources name it (19: S1 without
# PRSIM, counted n/N in the report); WARMUP=N runs N questions first, reported apart.
#   make eval MODEL=fake-llm [DATASET=...] [PROJECT=hastane-a] [APPROVE_SQL=1] [EVAL_OUT=dir]
eval:
	@test -n "$(MODEL)" || (echo "usage: make eval MODEL=<what answers> [DATASET=path] [APPROVE_SQL=1]" >&2; exit 2)
	python scripts/eval_report.py --model "$(MODEL)" --project "$(or $(PROJECT),hastane-a)" $(if $(DATASET),--dataset "$(DATASET)",) $(if $(APPROVE_SQL),--approve-sql,) $(if $(EVAL_OUT),--out-dir "$(EVAL_OUT)",) $(if $(EXCLUDE_SOURCES),--exclude-sources $(EXCLUDE_SOURCES),) $(if $(WARMUP),--warmup $(WARMUP),)
