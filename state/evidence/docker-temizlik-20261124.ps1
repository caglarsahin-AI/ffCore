# ENV-235: Docker VM diski %99 (118 GB). Kullanici kosturur (PowerShell): her adim geri alinamaz, sirayla.
# Korunur: ffcore/*:0.0.0-main, -16, -17, -rv (acik isci/inceleyici yiginlari), kullanicinin kendi `ffcore` yigini,
#          volume ffcore_model_cache, ffcore-10a-nm, ffcore-10a-nm-pw, ffengine-*, airflow_*, paycore-* (baska projeler).
# `docker image prune -a` KULLANMA (digest-pinli taban imajlari siler, ENV-218).

Write-Host "== 1. dangling imajlar ve build cache (guvenli)"
# (kaldırıldı 24 Kasım, ENV-238: image prune -f etiketsiz digest-pinli imajları da siler) docker image prune -f
docker builder prune -af

Write-Host "== 2. eski isci etiketleri (11, 11b, 14, tr2): ~4 x 19 GB"
foreach ($t in @("0.0.0-11", "0.0.0-11b", "0.0.0-14", "0.0.0-tr2")) {
  foreach ($r in @("backend", "tools", "frontend", "e2e")) {
    $img = "ffcore/" + $r + ":" + $t
    docker rmi $img 2>$null
  }
}

Write-Host "== 3. eski deneme yiginlarinin volume'lari (04a-knowledge-core_*, w08t1b_*) + isimsiz dangling volume'lar"
docker volume ls -q | Where-Object { $_ -match '^(04a-knowledge-core|w08t1b)_' } | ForEach-Object { docker volume rm $_ }
docker volume ls -qf dangling=true | Where-Object { $_ -match '^[0-9a-f]{64}$' } | ForEach-Object { docker volume rm $_ }

Write-Host "== 4. durum"
docker system df
docker run --rm --network none ffcore/tools:0.0.0-main df -h /
