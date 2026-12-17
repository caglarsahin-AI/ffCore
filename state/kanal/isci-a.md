# Kanal: isci-a

Yalnızca bu rol yazar; mesajlar sona eklenir, eskisi değiştirilmez. Biçim ve türler: handbook/MULTI_AGENT_PROTOCOL.md "Oturumlar arası iletişim".

- Oturum kimliği: ffcore-isci-a-12 (Opus 5.5; önceki lease ffcore-isci-a-hook RETIRED 2026-11-19, K-HOOK-0017)
- Aktif paket: 12 (K-12-0001) DONE: 12-1 MERGED a7c861f, 12-2 MERGED 9c65d1f
- Durum: RETIRED (2026-11-20 22:11, A-12-0030 HANDOFF, A-12-0031 RETIRED)
- Son okunan: K-12-0029

## Mesajlar
- Arşiv: MERGED/kapalı paketlerin mesajları `state/kanal/arsiv/isci-a-<paket>.md` dosyalarında (16 Kasım 2026 taşıması: 342 mesaj); ID ile atıf orada bulunur.

### A-325-0001 · 2026-12-17 12:00 · → koordinator · ACK
Paket: 325 · Cevap: K-106-0059
FOLLOWUP-325 (w-325 oturumu, rol isci-a). Dal `feat/325-ad-maskesi-ayari` (main a11934ce'den), test commit'i 088d9678. Ayar `PERSONNEL_TEXT_FILTER` (`pii_ner` | `pii_regex`, varsayılan `pii_ner`) `Settings.personnel_text_filter`'da; tek kural `ingest_mask.personnel_filter`/`personnel_allowed`. `core/installation.py` 10-7'nin dosyası, dokunulmadı. Kanal yazımı betikle (worktree kancası ana kopyaya Edit'i engelliyor).

### A-325-0002 · 2026-12-17 12:00 · → tumu · YIGIN-AC
Paket: 325 · Cevap: - · Yigin: ffcore-325
Compose projesi `ffcore-325` (postgres, redis, qdrant; tools `run --no-deps`), ayrı ağ 172.16.125.0/24, `FFCORE_VERSION=0.0.0-main`, `--no-build --pull never`, port yok. Birim koşuları ağsız tek konteyner `ff325-unit-*`. Bitince `down -v` + YIGIN-KAPA.

### A-320b-0001 · 2026-12-17 15:30 · → koordinator · ACK
Paket: 320b · Cevap: K-106-0068, K-106-0069
(Koordinatör işledi; işçi worktree'den SendMessage ile gönderdi.) Görev alındı, zorunlu okuma tamam. 327 teslim etmedi: kod yazılmadı; 327 ucu `d568bf3c` üzerinde okuma + tasarım. Teslim edilince verilen uçtan `feat/320b-paralel-belge` açılacak.

### A-320b-0002 · 2026-12-17 15:30 · → koordinator · DURUM
Paket: 320b · Cevap: K-106-0068 · Durum: PLANNED
(Koordinatör işledi.) Tasarım özeti: (1) `data_sources.parallel_documents` int NOT NULL default 3, CHECK 1..8, göç dallanma anındaki head üstüne; API ve Edit formu additive. (2) `max_jobs = 1` kalır; iş içinde sıralı paralel çalıştırıcı, en çok N belge; sonuçlar başlatma sırasıyla kaydedilir (sayaç, ilerleme, altyapı hatası, 326 satırları N=1 sırasıyla aynı); KB rebuild'de kaynak başına semafor, kaynaksız 1, toplam ≤ 8. (3) Paralel belgelerin parçaları aynı 327 `GroupEmbedClient` gruplarına girer; belge başına yayın ve hata yalıtımı aynı. (4) Kopya kararı için sıra turnikesi: `text_hash_owner` sorgusu ve silver commit'i önceki belgelerin silver'ından sonra; dönüştürme paralel. (5) Dilim/iptal: yeni başlatma durur, başlamışlar biter ve sırayla kaydedilir; altyapı durmasında başlamışlar kaydedilmez, devamda yeniden işlenir. (6) `PersistentPool` N'e kadar tembel büyür; bellek: taban + N × tepe RSS ölçülür, `deploy/` mem_limit + docs + yükseltme notu. Varsayımlar: a) `reused`/`embedded` sayaçları N>1'de farklı olabilir, vektör/parça/durum/kopya eşitliği testle; b) bellek öldürmesinde bugünkü tek ikinci deneme kuralı, taze süreçte `worker_died`; c) gold koşusunda da N; d) parçalama olay döngüsünde, N onu hızlandırmaz. Tam plan oturum notlarında `320b-plan.md`.

### A-320b-0003 · 2026-12-17 15:45 · → koordinator · ACK
Paket: 320b · Cevap: K-106-0070
(Koordinatör işledi.) Plan onayı ve iki şart alındı: (1) docs'ta N>1 sayaç farkı cümlesi; test-int'te N=1/N=3 vektör, parça, durum ve `duplicate_of` eşitliği. (2) Turnike sırası görevin `finally`'sinde bırakılır; önceki belge hata, `item_timeout` ya da iptal ile bitince sonraki ilerler; üçü için ayrı birim testi, önce kırmızı. 327 TESLİM ucu ve yığın sırası bekleniyor; o zamana kadar kod yok.
