#!/usr/bin/env bash
# 17-2 r1: reviewer probes, 17-2 targeted tests in both profiles, teardown.
set -u
S="$TEMP/claude/9398d5fca5badfb5/d866dade-595b-43f0-b74a-a212bc018d6b/scratchpad"
E=/c/ai_paycore/ffcore/state/evidence
cd "$S/p1631" || exit 1
export FFCORE_VERSION=0.0.0-rv BACKEND_PORT=18540 FRONTEND_PORT=13540 MSYS_NO_PATHCONV=1
C="docker compose -p ffcore-rv --env-file .env.test"
H="HEAD=b0c6add671fe1d9759b6c2f53969436a9b24af30 stack=ffcore-rv (git archive copy)"
T="tests/unit/test_16_3_sharepoint.py tests/unit/test_16_2_drivers.py tests/unit/test_16_2_r2.py tests/unit/test_16_2_registry.py tests/unit/test_04a_review_r1_audit_fields.py tests/integration/test_16_3_sharepoint.py tests/integration/test_16_1_api.py tests/integration/test_16_2_atlassian.py tests/integration/test_16_2_r2.py"
G="grep -aE 'RV |passed|failed|^E  |FAILED|ERROR' | cut -c1-460"
{
  echo "$H (+ reviewer probe files tests/unit/test_rv_16_3_probe.py and tests/integration/test_rv_16_3_engine_probe.py, not in the branch)"; date -u "+utc now %Y-%m-%d %H:%M"
  echo "cmd: $C up -d --wait --pull never postgres redis"
  $C up -d --wait --pull never postgres redis 2>&1 | grep -c Healthy
  docker compose ls
  echo "cmd: tools pytest tests/unit/test_rv_16_3_probe.py -q -s (llmaas)"
  $C --profile tools run --rm --no-deps -T tools sh -c "cd backend && pytest tests/unit/test_rv_16_3_probe.py -q -s -p no:cacheprovider 2>&1 | $G" 2>&1
  echo "cmd: tools pytest tests/integration/test_rv_16_3_engine_probe.py -q -s (llmaas)"
  $C --profile tools run --rm --no-deps -T tools sh -c "cd backend && pytest tests/integration/test_rv_16_3_engine_probe.py -q -s -p no:cacheprovider 2>&1 | $G" 2>&1
  date -u "+utc now %H:%M"
} 2>&1 | tee "$E/16-3-1-r1-rv-probe.log"
{
  echo "$H"; date -u "+utc now %Y-%m-%d %H:%M"
  echo "cmd: tools sh -c 'ls tests/integration/test_17_*.py tests/unit/test_17_*.py'"
  $C --profile tools run --rm --no-deps -T tools sh -c "cd backend && ls tests/integration/test_16_*.py tests/unit/test_16_*.py 2>/dev/null | grep -v test_rv_" 2>&1
  echo "cmd: tools pytest $T -q (llmaas); ruff"
  $C --profile tools run --rm --no-deps -T tools sh -c "cd backend && pytest $T -q -p no:cacheprovider 2>&1 | grep -aE 'passed|failed|^E  |FAILED|ERROR' | cut -c1-220; ruff check ffcore/sources ffcore/api/knowledge.py; ruff format --check ffcore/sources ffcore/api/knowledge.py" 2>&1
  date -u "+utc now %H:%M"
  echo "cmd: tools (-e DEPLOY_PROFILE=airgap -e OFFLINE=true) pytest $T -q"
  $C --profile tools run --rm --no-deps -T -e DEPLOY_PROFILE=airgap -e OFFLINE=true tools sh -c "cd backend && pytest $T -q -p no:cacheprovider 2>&1 | grep -aE 'passed|failed|^E  |FAILED|ERROR' | cut -c1-220" 2>&1
  date -u "+utc now %H:%M"
} 2>&1 | tee "$E/16-3-1-r1-rv-targeted.log"
{
  echo "$H"; date -u "+utc now %Y-%m-%d %H:%M"
  echo "cmd: $C --profile test --profile e2e --profile tools down -v"
  $C --profile test --profile e2e --profile tools down -v 2>&1 | tail -1
  echo "containers=$(docker ps -a --format '{{.Names}}' | grep -c '^ffcore-rv')" "volumes=$(docker volume ls --format '{{.Name}}' | grep -c '^ffcore-rv')" "networks=$(docker network ls --format '{{.Name}}' | grep -c '^ffcore-rv')"
  docker compose ls
} 2>&1 | tee "$E/16-3-1-r1-rv-down.log"
