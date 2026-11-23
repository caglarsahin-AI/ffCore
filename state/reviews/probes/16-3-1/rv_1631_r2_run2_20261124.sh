#!/usr/bin/env bash
# 16-3-1 r2: rerun of probes A and C (request log sliced after /_state, which clears it).
set -u
S="$TEMP/claude/9398d5fca5badfb5/72982734-bd08-4b14-b644-1bdc82c93302/scratchpad"
E=/c/ai_paycore/ffcore/state/evidence
cd "$S/p1631r2" || exit 1
export FFCORE_VERSION=0.0.0-rv BACKEND_PORT=18540 FRONTEND_PORT=13540 MSYS_NO_PATHCONV=1
C="docker compose -p ffcore-rv --env-file .env.test"
{
  echo "HEAD=c64597149ae1d1fedde2f8b2065c40228c515cb8 stack=ffcore-rv (git archive copy; probe A/C rerun, slicing fixed)"; date -u "+utc now %Y-%m-%d %H:%M"
  for k in a_resolution c_graph_supplied; do
    echo "cmd: tools pytest tests/integration/test_rv_16_3_r2_probe.py -k $k -q -s (llmaas)"
    $C --profile tools run --rm --no-deps -T tools sh -c "cd backend && timeout 600 pytest tests/integration/test_rv_16_3_r2_probe.py -k $k -q -s -p no:cacheprovider 2>&1 | grep -aE 'RV |passed|failed|^E  |FAILED' | cut -c1-900" 2>&1
  done
  date -u "+utc now %H:%M"
} 2>&1 | tee "$E/16-3-1-r2-rv-probe2.log"
