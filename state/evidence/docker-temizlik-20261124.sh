#!/usr/bin/env bash
# ENV-235: Docker VM diski %99 (118 GB). Kullanıcı koşturur; her adım geri alınamaz, sırayla ve okuyarak.
# Korunur: ffcore/*:0.0.0-main, -16, -17, -rv (açık işçi/inceleyici yığınları), kullanıcının kendi `ffcore` yığını,
#          volume ffcore_model_cache, ffcore-10a-nm, ffcore-10a-nm-pw, ffengine-*, airflow_*, paycore-* (başka projeler).
# `docker image prune -a` KULLANMA (digest-pinli taban imajları siler, ENV-218).
set -u
echo "== 1. dangling imajlar ve build cache (güvenli)"
# (kaldırıldı 24 Kasım, ENV-238: image prune -f etiketsiz digest-pinli imajları da siler) docker image prune -f
docker builder prune -af
echo "== 2. eski işçi etiketleri (11, 11b, 14, tr2): ~4 x 19 GB"
for t in 0.0.0-11 0.0.0-11b 0.0.0-14 0.0.0-tr2; do
  for r in backend tools frontend e2e; do docker rmi "ffcore/$r:$t" 2>/dev/null; done
done
echo "== 3. eski deneme yığınlarının volume'ları (04a-knowledge-core_*, w08t1b_*) + isimsiz dangling volume'lar"
docker volume ls -q | grep -E '^(04a-knowledge-core|w08t1b)_' | xargs -r docker volume rm
docker volume ls -qf dangling=true | grep -E '^[0-9a-f]{64}$' | xargs -r docker volume rm
echo "== 4. durum"
docker system df
docker run --rm --network none ffcore/tools:0.0.0-main df -h /
