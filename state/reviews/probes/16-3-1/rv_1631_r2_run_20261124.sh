#!/usr/bin/env bash
# 16-3-1 r2: reviewer probes, targeted tests in both profiles, teardown.
set -u
S="$TEMP/claude/9398d5fca5badfb5/72982734-bd08-4b14-b644-1bdc82c93302/scratchpad"
E=/c/ai_paycore/ffcore/state/evidence
cd "$S/p1631r2" || exit 1
export FFCORE_VERSION=0.0.0-rv BACKEND_PORT=18540 FRONTEND_PORT=13540 MSYS_NO_PATHCONV=1
C="docker compose -p ffcore-rv --env-file .env.test"
H="HEAD=c64597149ae1d1fedde2f8b2065c40228c515cb8 stack=ffcore-rv (git archive copy)"
P="tests/unit/test_rv_16_3_probe.py tests/integration/test_rv_16_3_engine_probe.py tests/integration/test_rv_16_3_r2_probe.py"
T="tests/unit/test_16_3_sharepoint.py tests/unit/test_16_3_1_r2_sharepoint.py tests/unit/test_16_2_drivers.py tests/unit/test_16_2_r2.py tests/unit/test_16_2_registry.py tests/unit/test_04a_review_r1_audit_fields.py tests/integration/test_16_3_sharepoint.py tests/integration/test_16_1_api.py tests/integration/test_16_2_atlassian.py tests/integration/test_16_2_r2.py"
G="grep -aE 'RV |passed|failed|^E  |FAILED|ERROR|Error' | cut -c1-700"
{
  echo "$H (+ reviewer probe files $P, not in the branch)"; date -u "+utc now %Y-%m-%d %H:%M"
  echo "cmd: $C up -d --wait --pull never postgres redis"
  $C up -d --wait --pull never postgres redis 2>&1 | grep -c Healthy
  docker compose ls
  for f in $P; do
    echo "cmd: tools pytest $f -q -s (llmaas)"
    $C --profile tools run --rm --no-deps -T tools sh -c "cd backend && timeout 600 pytest $f -q -s -p no:cacheprovider 2>&1 | $G" 2>&1
  done
  date -u "+utc now %H:%M"
} 2>&1 | tee "$E/16-3-1-r2-rv-probe.log"
{
  echo "$H"; date -u "+utc now %Y-%m-%d %H:%M"
  echo "cmd: tools pytest $T -q (llmaas); ruff"
  $C --profile tools run --rm --no-deps -T tools sh -c "cd backend && pytest $T -q -p no:cacheprovider 2>&1 | grep -aE 'passed|failed|^E  |FAILED|ERROR' | cut -c1-220; ruff check ffcore/sources tests/fakes/fake_graph.py; ruff format --check ffcore/sources tests/fakes/fake_graph.py" 2>&1
  date -u "+utc now %H:%M"
  echo "cmd: tools (-e DEPLOY_PROFILE=airgap -e OFFLINE=true) pytest $T -q"
  $C --profile tools run --rm --no-deps -T -e DEPLOY_PROFILE=airgap -e OFFLINE=true tools sh -c "cd backend && pytest $T -q -p no:cacheprovider 2>&1 | grep -aE 'passed|failed|^E  |FAILED|ERROR' | cut -c1-220" 2>&1
  date -u "+utc now %H:%M"
} 2>&1 | tee "$E/16-3-1-r2-rv-targeted.log"
