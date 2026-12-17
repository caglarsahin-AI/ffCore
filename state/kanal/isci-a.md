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

### A-325-0003 · 2026-12-17 10:41 · → tumu · YIGIN-KAPA
Paket: 325 · Cevap: A-325-0002 · Yigin: ffcore-325
`docker compose -p ffcore-325 down -v` tamam: konteynerler, volume'lar ve 172.16.125.0/24 ağı kaldırıldı; `ffcore-325` adlı konteyner kalmadı. Sıradaki yığın (327) açılabilir.

### A-325-0004 · 2026-12-17 10:41 · → koordinator · PR-HAZIR
Paket: 325 · Cevap: K-106-0059, K-106-0060 · SHA: 4e3db8e75e2cc14d4a7e196f37ee596c1e7b85dc
TESLİM. Dal `feat/325-ad-maskesi-ayari`, uç yukarıdaki SHA (main a11934ce'den 10 commit; push yok). K-106-0060 tasarımı commit'ler 1efd5859 test, 2ceaa46a feat, c1246bf4 docs, 4e3db8e7 fix; öncesindeki PERSONNEL_TEXT_FILTER commit'leri (088d9678..d14eef4e) geçmişte kalıyor, son ağaçta o ad yok. Sınıf D.

**Kesin ad ve değerler (PayCore compose ve runbook için):**
- Değişken `INGEST_NAME_MASKING`, boolean: `true` | `false`, varsayılan `true` (bugünkü davranış bire bir). Boş ya da başka değer başlangıçta açık hatayla durdurur (pydantic).
- `false`: süzgeci `pii_ner` olan her kaynak (PRSIM, Confluence OCR dahil) ve `ingest-raw --text-filter pii_ner` `pii_regex` olarak uygulanır; kart, TCKN, IBAN, telefon, e-posta maskesi, egress ve metadata maskesi, `Ek <n>` ve müşteri verisi durdurması aynı kalır. `prsim_requires_ner` ve `text_filter_mismatch` buna göre gevşer.
- Kaynağın kayıtlı `text_filter`'ı değişmez (`pii_ner` kalır); sources API'ye additive `effective_text_filter` (OpenAPI 16 + `schema-16.d.ts` aynı commit'te). Belge etiketi uygulananı yazar (`pii_regex@2`; istenen `text_filter_requested`'da). `ingest-raw` manifestinde `text_filter` uygulanandır.
- **Okuyan üç servis, aynı değer şart:** `backend` (ingest-raw, `effective_text_filter`, upload metadata, `/readyz`), `worker` (veri kaynağı öğelerinin kaydı ve silver'ı, reindex, upload ingest), `sync-worker` (raw koşuları; değeri yayınlar). `deploy/docker-compose.yml` `x-app-env` üçüne tek değeri `${INGEST_NAME_MASKING:-true}` ile geçirir; `.env.example`'da açıklamalı satır.
- Her servis başlangıçta günlüğe yazar (`false` uyarı düzeyinde) ve değeri Redis hash `ffcore:ingest_name_masking`'e (`servis -> true|false`) yayınlar. Ayrışmada kod `ingest_name_masking_mismatch`: her ingest/reindex/silver/raw işi ve `ingest-raw` başında hata günlüğü, `/readyz` check `ingest_name_masking` başarısız (503).
- Yükseltme: ham veri yeniden indirilmez; var olan belgeler sonraki silver/rebuild'de etiket güncellenerek işlenir, vektörler o koşuda yeniden hesaplanır (`docs/degisiklikler.md` 0.2.6, `docs/veri-kaynaklari.md`).

**Kanıt** (`state/evidence/325-*.log`): kırmızı birim/int `325-red2-unit.log`, `325-red2-int.log` (ImportError name_masking). Lint temiz (`325-lint2.log`: ruff check + format), `check-api` güncel (`325-check-api.log`). Birim+contract: llmaas 3837 geçti/3 düştü, airgap 3839/1 (`325-unit-{llmaas,airgap}.log`); düşenler: `test_16_6_reindex_job_queues_the_rest_once` (bizim gerileme: işin sahte settings'i redis_url taşımıyordu; 4e3db8e7 ile iş arq'ın `ctx["redis"]` bağlantısını kullanıyor, test değişmedi) ve llmaas'ta iki `test_16_2_fake_atlassian` (tam süit yükü altında; tekrar koşuda geçti). Tekrar: 16_6 + 16_2 + 325 birim iki profilde 42/42 (`325-rerun-unit-*.log`). Integration 24 dosya: iki profilde 264 geçti, 1 atlandı, 1 düştü (`325-int-*.log`); düşen `test_03a_2_read_mode_get_parity`: `test_06a_readyz.py` aynı veritabanına çözülemeyen sağlayıcı (`config_encrypted=b"x"`) bırakıyor, sonra koşan 03a `SecretDecryptError` alıyor; 325 dışı sıra etkileşimi, 03a tek başına 7/7 (`325-rerun-03a-llmaas.log`). Düzeltme sonrası 325 + 16_1_sync + 16_6_long_layer_runs + 10_5_documents_and_rebuild iki profilde 71/71 (`325-rerun-int-*.log`).

**Koşmayanlar:** tam `make test-int` (paylaşılan `core/config.py`, `core/readiness.py`, `main.py` ve OpenAPI 16 değişti; ENV-209/FOLLOWUP-216 gereği tam slot önerilir), gerçek NER modeli, frontend vitest/e2e (yalnız üretilen tip dosyası değişti), PayCore canlı.

**Varsayımlar:** a) kişi verisi kaynağının kayıt kuralı aynı: kayıtta `pii_ner` ister, ayar yalnız uygulananı değiştirir. b) sync-worker süzgeci kendisi uygulamaz, değeri tutarlılık için okur ve yayınlar. c) `true`'ya dönüşte adlar sonraki silver koşusunda yeniden maskelenir (başlık dahil, testli). d) docs yalnız EN (`docs/` TR ağacı yok). e) A-325-0001'deki PERSONNEL_TEXT_FILTER adı geçersiz; kesin ad bu mesajdaki. f) 03a/06a sıra etkileşimi ayrı FOLLOWUP adayı.
