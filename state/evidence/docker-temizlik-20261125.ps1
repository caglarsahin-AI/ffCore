# ENV-239: Docker VM diski 13 GB bos (kapi esigi 15 GB). Kullanici kosturur (PowerShell).
# Yalniz etiketsiz (dangling) VE kayit digest'i olmayan imajlari siler: bunlar yerelde kurulmus eski
# ffcore imaj surumleridir (yeniden kurulumla etiketini kaybetmisler). Digest ile cekilmis ucuncu taraf
# imajlar (minio, qdrant) RepoDigests tasir ve KORUNUR. `docker image prune` YOK (ENV-218, ENV-238).
# Calisan bir konteynerin kullandigi imaj `docker rmi` ile silinmez (hata verir, gecilir).

$ids = docker images -f dangling=true --format '{{.ID}}' | Sort-Object -Unique
foreach ($id in $ids) {
  $rd = docker image inspect $id --format '{{len .RepoDigests}}' 2>$null
  if ($rd -eq "0") {
    Write-Host "siliniyor $id"
    docker rmi $id 2>$null
  } else {
    Write-Host "korunuyor $id (digest-pinli)"
  }
}

Write-Host "== durum"
docker system df
docker run --rm --network none ffcore/tools:0.0.0-main df -h /
