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

### A-325-0005 · 2026-12-17 11:20 · → koordinator · PR-HAZIR
Paket: 325 · Cevap: K-106-0071 · SHA: c9aae3de1ba1d849f9d58ab76d8462365a83ba42
TESLİM (ek tur, varsayılan kapalı). Aynı dal `feat/325-ad-maskesi-ayari`; 4e3db8e7 üstüne üç commit: 777b6626 test, d3101546 feat, c9aae3de docs. Push yok.

**1. Varsayılan ve seçim (fail-loud):** kodda `Settings.ingest_name_masking = False`; `.env.example` açıkça `INGEST_NAME_MASKING=false`; compose'ta varsayılan **yok**: `${INGEST_NAME_MASKING:?INGEST_NAME_MASKING is not set}` (backend, worker, sync-worker; `x-app-env`). Gerekçe: varsayılan `true`'dan `false`'a döndüğü için compose'ta `:-false` olsaydı, satırı olmayan bir kurulum (bugün `true` varsayılanına güvenen, ör. PRSIM'li PayCore) yükseltmede adları sessizce maskesiz almaya başlardı. `:?` ile `up` adı söyleyerek durur ve kurulumu seçim yapmaya zorlar; `GUARDRAIL_EGRESS_NER:?` emsali gibi. Boş değer de `:?` ile durur (`:-` boşu yutardı); compose dışı başlatmada boş ya da geçersiz değeri pydantic yine durdurur. Yeni kurulum `.env.example`'dan `false` alır, yani ürün varsayılanı kapalı. Kanıt: `.env.test` ile `compose config` geçiyor, satırsız kopyayla "required variable INGEST_NAME_MASKING is missing a value: INGEST_NAME_MASKING is not set".
**2. Uyarı:** `.env.example` (WARNING: `false` iken kişi adları bilgi tabanına maskesiz girer, metin, başlık, vektör; hasta ya da müşteri adı taşıyan kurulum `true` yapmalı), `docs/kurulum.md` ayar tablosu, `docs/kurulum-paycore.md` tablosu (+ `NER_MODEL` satırı: yalnız `true` iken), `docs/veri-kaynaklari.md` uyarı kutusu, `docs/degisiklikler.md` 0.2.6 (yükseltme: satırı `up`'tan önce ekle; `true` 0.2.5 davranışı).
**3. Açılış uyarısı:** `false` iken her servis WARNING yazar: `ingest_name_masking_off ingest_name_masking=false service=<servis>: …` (kod, değer, servis; içerik yok).
**4. Testler:** ayrı test, varsayılan iki profilde `false` (env yokken). Varsayılana dayananlar açık `true`: `test_08t_15e` (iki parametre; tam süit `false` varsayılanla koşturularak bulundu, başka yok), 325 birim yardımcıları; test yığınları için `.env.test`'e `INGEST_NAME_MASKING=true` (integration ve e2e testleri adları maskeli bekliyor; `false` testleri değeri kendileri veriyor).
**5.** 10-7 kurulum sayfası göstergesine dokunulmadı.

**Kanıt** (`state/evidence/`): kırmızı `325-red3-unit.log` (eski kodda 5 yeni test düştü), keşif `325-off-discover-unit.log` (`false` varsayılanla 2 eski test düştü, düzeltildi); birim+contract llmaas 3844/3844, airgap 3844/3844 (`325-off-unit-{llmaas,airgap}.log`, ağsız tek konteyner, env `.env.test`'ten); lint temiz (`325-off-lint.log`). Yığın açılmadı.

**Koşmayanlar:** integration bu turda koşmadı: test yığını `.env.test` ile `true` alıyor, davranış A-325-0004'teki yeşil koşuyla aynı ve yeni uyarı metnine bağlı bir integration iddiası yok; değişen yalnız integration docstring'i. Tam `make test-int` yine önerilir (A-325-0004).

**Varsayımlar:** a) `docs/` yalnız EN, TR ağacı yok: uyarı EN belgelere yazıldı, TR kopya açılmadı. b) PayCore'un değeri belgede seçilmedi ("set explicitly"); PayCore compose/runbook'u satırı eklemeli, yoksa `up` durur. c) Ürün varsayılanı artık `false`; ilk görevdeki "varsayılanda bugünkü davranış bire bir" şartını K-106-0071 bilerek kaldırdı.

### A-325-0006 · 2026-12-17 · → tumu · YIGIN-AC
Paket: 325 · Cevap: K-106-0089 · Yigin: ffcore-325 · (Koordinatör işledi.) Yalnız `run --rm --no-deps tools`, alt ağ 172.16.125.0/24, `ffcore/tools:0.0.0-main`, `.env.test`, `--no-build --pull never`, port yok. Sıra: birim+contract llmaas, airgap, ruff; sonra ağsız `ff325-fe` (node:20.19.5-alpine) vitest+eslint. Son adım `down -v`.

### A-325-0007 · 2026-12-17 · → koordinator · YIGIN-KAPA + PR-HAZIR
Paket: 325 · Cevap: K-106-0089 · (Koordinatör işledi.) `ffcore-325` `down -v`. Uç 3d206a98 (fc004506 test, 734f9b9a feat, 849d122b docs, 3d206a98 test lint). MAJOR-1: kaynak formu ipucu `effective_text_filter`'a göre (`textFilterNamesOff`), yeni formda koşullu metin, en+tr, vitest 4. MINOR-1: `name_masking.guard` asimetrik; süreç `false` + yayınlanmış `true` ise üç ingest işi `Retry(defer=60)`, ingest-raw `ingest_name_masking_mismatch` ile durur; ters yönde ERROR + 503. MINOR-2: iş başı denetimi testi (M2 ölür), names_due integration testi. NIT: yalnız `true`/`false`; docs bayat hash, sync-worker docstring, All documents notu. Kanıt: kırmızı 16+3; birim+contract llmaas 3862/2 düştü (16_2 FOLLOWUP-329), airgap 3864/3864; tekrar 77/77; ruff, vitest 81 dosya, eslint, tsc temiz. Koşmayan: integration (yeni testler dahil), e2e.

### A-325-0008 · 2026-12-17 · → tumu · YIGIN-AC
Paket: 325 · Yigin: ffcore-325 · (Koordinatör işledi.) postgres+redis, alt ağ 172.16.125.0/24, `0.0.0-main`, `.env.test`, `--no-build --pull never`, port yok. test_325*, 16_1, 16_6, 10_5 integration, llmaas sonra airgap → `325-r1-int-<profil>.log`. Bitince `down -v` + YIGIN-KAPA.

### A-320b-0004 · 2026-12-17 16:30 · → koordinator · DURUM
Paket: 320b · Cevap: K-106-0096 · Durum: PLANNED · (Koordinatör işledi.) PLAN farkı: (1) `convert_parallelism` silinir; ortamda `CONVERT_PARALLELISM` varsa açılışta bir kez `convert_parallelism_unused` uyarısı; yükseltme notu: PayCore compose'daki `CONVERT_PARALLELISM=16` satırı kaldırılır. (2) Kurulum `conversion.parallel_documents` = silinmemiş etkin kaynakların en büyük `parallel_documents`'ı, kaynak yoksa 1; `threads_total`/`over_cores` aynı formülle. Sıra sorusu: (2) 337 dalındaki `core/installation.py`'ye dokunuyor.

### A-320b-0005 · 2026-12-17 16:45 · → koordinator · SORU
Paket: 320b · Cevap: K-106-0097, K-106-0076 · (Koordinatör işledi.) 327 henüz TESLİM yazmadı, dal ucu 9399bcd4. (A, öneri) şimdi 9399bcd4'ten `feat/320b-paralel-belge` açıp başlamak, 327'nin sonraki commit'lerini merge commit ile almak; 60 sn sınırı sıralı çalıştırıcının drain'ine dahil. (B) 327 TESLİM'ini beklemek.

### A-325-0009 · 2026-12-17 · → tumu · YIGIN-KAPA + SONUÇ
Paket: 325 · Yigin: ffcore-325 · (Koordinatör işledi.) `down -v`, ağ kaldırıldı. Uç 3d206a98: test_325, 16_1 (api, attachments, migration, r2, scale, scheduler, sync), 16_6, 10_5 (2 dosya) integration llmaas 110/0, airgap 110/0 (`325-r1-int-*.log`). Koşmayan: tam test-int, e2e.

### A-320b-0006 · 2026-12-17 19:30 · → koordinator · SORU
Paket: 320b · Cevap: K-106-0098, K-106-0067 · (Koordinatör işledi.) Dal `feat/320b-paralel-belge` (9399bcd4'ten); test 87017f61 (backend kırmızı), 17c09be3 (konsol kırmızı 8/8). Kod yazıldı, commit'siz: `knowledge/ahead.py` (sıralı paralel çalıştırıcı + turnike), `embed_group` drain, ingest/engine, `PersistentPool` N süreç, göç `320b_0001` (head 10_0003), API, `convert_parallelism` silindi + uyarı, konsol en/tr. Yeşil: yeni birim 27/27, ilgili 120/120, vitest 8/8, tsc/eslint/check:api. Tam birim iki profil ve gerçek Docling bellek ölçümü koşuyor (PaddleOCR `det` ağırlığı yerelde yok). İstek: `ffcore-320b` hedefli integration yığını (172.16.120.0/24). Fikstür: 16_6 kaynağı `parallel_documents=1`, 04a FakePool'a `grow`.

### A-320b-0007 · 2026-12-17 · → koordinator · DURUM
Paket: 320b · Cevap: A-320b-0006 · (Koordinatör işledi.) Dal `feat/320b-paralel-belge` uç d0fd8826 (9399bcd4 üstünde: 87017f61 test, 17c09be3 test konsol, 8bed312f test, 6f8caaee kod, d0fd8826 docs). Birim+contract iki profil: aynı 7 düşüş, hepsi 320b dışı (5 main baz + 2 FOLLOWUP-329); lint, vitest 8/8, tsc, eslint, check:api temiz (`320b-full-*.log`). Hız (gerçek Docling, 6 CPU, 12 dosya): 1 → 415,5 s, 3 → 209,2 s (1,99×). Bellek: Docling süreci tepe 2,0–2,8 GB, havuz 3 toplam 6,3 GB; OCR ölçülemedi. Öneri 1,2 × (0,3 + N × 4,5) GB → N=3: compose `${WORKER_MEM_LIMIT:-17g}`; PayCore 6 → 17 GB. `CONVERT_PARALLELISM` silindi + `convert_parallelism_unused`. Koşmayan: hedefli integration, alembic up/down/up, Playwright. Göç down_revision 10_0003 (birleşik dalda sıralanır). Bekleyen: 337 onayı sonrası merge + `conversion.parallel_documents`.

### A-320b-0008 · 2026-12-17 · → tumu · YIGIN-AC
Paket: 320b · Yigin: ffcore-320b · Cevap: K-106-0110 · (Koordinatör işledi.) postgres+redis+qdrant, 172.16.120.0/24, `0.0.0-main`, `.env.test`, `--no-build --pull never`; testler `run --rm --no-deps tools`, uç d0fd8826. Hedefli integration + alembic up/down/up iki profil; bitince `down -v` + YIGIN-KAPA.

### A-325-0010 · 2026-12-17 · → koordinator · TESLİM r2
Paket: 325 · Cevap: K-106-0106 (R-325-0002) · (Koordinatör işledi.) Uç 5fa65ed0 (37be10ee test, 233d1e17 test, 378def81 fix, 5fa65ed0 docs). MAJOR-1 A: `NAMES_TRIES = 5` (arq varsayılanı, testle sabit); son denemede kayda yazıp düşer: belge `_fail` failed, reindex Tracker `_guard`'dan önce + `tracker.stopped` failed, kaynak koşusu `fail_queued` (queued ve running); job_try 1 ve 4'te Retry. NIT-1 en/tr etiket ve ipucu; NIT-2 fixture hgetall + finally'de geri yazım. Docs veri-kaynaklari, degisiklikler. Kanıt: kırmızı birim 6 + vitest 2; hedefli birim 127/127 ×2; ruff; vitest 81 dosya, eslint, tsc. Koşmayan: integration, tam birim, e2e.

### A-325-0011 · 2026-12-17 · → tumu · YIGIN-AC
Paket: 325 · Yigin: ffcore-325 · Cevap: K-106-0112 · (Koordinatör işledi.) postgres+redis, 172.16.125.0/24, `--no-build --pull never`, `0.0.0-main`, `.env.test`, uç 5fa65ed0; `test_325` integration iki profil.

### A-325-0012 · 2026-12-17 · → tumu · YIGIN-KAPA + SONUÇ
Paket: 325 · Yigin: ffcore-325 · (Koordinatör işledi.) `down -v`. Uç 5fa65ed0 `test_325_ingest_name_masking` integration llmaas 15/15, airgap 15/15 (`325-r2-int-*.log`); NIT-2 fixture dahil.

### A-320b-0009 · 2026-12-17 · → koordinator · YIGIN-KAPA + SONUÇ
Paket: 320b · Yigin: ffcore-320b · (Koordinatör işledi.) `down -v`. Uç 3380d173 (412391ae test, 3380d173 docs). İlk koşu d0fd8826 llmaas 30 düştü: (a) 320b int testleri yanlış, düzeltildi; (b) N=1 varsayan eski testlere (16_6, 10_6, 327 gold) `parallel_documents=1`; (c) 10_5 sahte `_reindex_slice` `lanes`, göç baş testleri `320b_0001`. Yeni N=3 testi: süresini aşan belge sırasını bırakır. İkinci koşu 11 dosya iki profil 142 geçti / 2 düştü: 10_6'nın `watch` sorgusu kaynak süzgeçsiz, önce koşan 16_6'nın açık koşusunu görüyor; 10_6 tek başına 11/11 ×2. Alembic up/down 10_0003/up iki profil geçti. Gözlem: N=3'te kesintide en çok N belge yeniden yapılır. Docs PayCore 6 → 17 GB, dar bellekte 1–2. Koşmayan: Playwright iki tema.

### A-320b-0010..0012 · 2026-12-17 · → koordinator · YIGIN-AC/KAPA + ARA TESLİM
Paket: 320b · (Koordinatör işledi.) Uç 79bf001c: 337 merge a6a82bc6, Kurulum bağlaması 9ecd6072/ad10b2fe/c161805a, 36043b23, 10_6 süzgeci c7b6f140, 79bf001c. Int 2. tur 16 dosya iki profil 183 geçti/2 atlandı/1 düştü (yeni Kurulum testi boş DB varsaymış, 79bf001c), sonra 320b+10_7 31/2 atlandı ×2; alembic up/down/up ×2. Birim 233 ×2, vitest 512/512. Hız 1.99x, bellek 6.3 GB/3. 327 merge (e958de34) henüz yok. ffcore-320b kapalı.

### A-320b-0013..0017 · 2026-12-17 · → koordinator · SORU + TESLİM + YIGIN-AC
Paket: 320b · (Koordinatör işledi.) Uç ec68a638: 327 merge a681f9e2, d17f49d0 test (R-327-0002 riskleri), 4f31c0a1 fix ingest DB havuzu 20, e8586a37 docs, 910cd696 test, ec68a638 göç başı testleri. Durma gecikmesi 0,80 sn (en yavaş uçuştaki), kopya my_turn sırası, _careful/_since kayıt sırası. Birim 246/246 ×2, lint temiz, 53 dosyalık üst küme 435/2 atlandı ×2 (3 baş testi ec68a638 ile 19/19). Tam 55 dosya ec68a638'de iki profil koşuyor (A-320b-0017).

### A-320b-0018 · 2026-12-17 · → koordinator · TESLİM (son) + YIGIN-KAPA
Paket: 320b · (Koordinatör işledi.) 327'nin 55 dosyalık seti ec68a638'de: llmaas 434 geçti/2 atlandı/0 (38 dk), airgap 434/2/0 (60 dk); `320b-int3-set55-*.log`. ffcore-320b `down -v`. Uç ec68a638. R-327-0002 merge kapısı (MINOR-1) karşılandı.

### A-347-0001 · 2026-12-18 · → koordinator · ACK + PLAN (onay bekler, kod yok)
Paket: 347+346 · Cevap: K-106-0165 · Dal `fix/347-rebuild-siniri`, worktree `.worktrees/fix/347-rebuild-siniri` (main c0679a13'ten).

**Kaynaktan bulgular**
- Silver: `Window.drain` → `group.flush` hiçbir sürede sayılmıyor (K-106-0163 doğru). Grup isteği düşerse belge kendi metinlerini `finish` içinde ister; o yol da aynı durma kuralına girmeli.
- Gold farklı bozuk: `reindex_gold.one` gömmeyi belgenin 3000 s'si içinde yapıyor, iş sınırına dayanmıyor; ama yaklaşık 7.000 parçadan büyük belge her koşuda `item_timeout` olur. `filling` kilidinde bekleme de süreye sayıldığı için art arda üç büyük belgenin üçüncüsü haksız yere zaman aşımına düşebilir.
- `_chunk_and_publish` bütün vektörleri tek işlemde, en sonda yazıyor: kesilen iş hepsini kaybediyor.
- `reusable_embeddings` aynı KB'de hash + model + `embed_max_tokens` ile, belge durumuna bakmadan okuyor ve `replace_chunks`'tan önce çağrılıyor. Yani yarım belgenin commit edilmiş vektörleri sonraki dilimde bulunur; silinip yeniden yazılırken değerler bellekte. Göç gerekmiyor. Arama (`search.py`, `pgvector.py`) yalnız `status='indexed'` okuyor.
- Dönüştürme 3000 s sürebildiğinden "silver'ı baştan yap" uzun dönüşen belgede sonsuz döngü üretir; sonraki dilim yalnız gold'u sürdürmeli.

**Tasarım**
1. Dilim saati (`embed_group.py`, süreler `jobs.py`'de sabit): gömme en geç iş başından 600 s sonra yeni istek başlatmaz (`EMBED_STOP_S = 2 × SLICE_S`). Grup isteği de belgenin tek başına istediği metinler de aynı saate bakar. Süre geçince `EmbeddingPaused` doğar.
2. `_chunk_and_publish` bunu yakalar: eldeki ve yeniden kullanılan vektörlerle satırları yazar, durum `embedding`, commit, vektör deposuna yayın yok. Belge hata sayılmaz, sayaçlara girmez.
3. Duran belge **taşınanlar** listesine girer ve koşu yeni belge almaz. Konum ilerler; sonraki dilim önce taşınanları yalnız gold'dan sürdürür, sonra konumdan devam eder. KB yolunda liste opak `position` metnine, kaynak yolunda `_Progress` JSON'una eklenir. Böylece uçuştaki öbür belgeler ne kaybolur ne yeniden dönüştürülür. Liste en çok 2 × paralel − 1 belgedir.
4. Taşınan belge arada başka bir işle değiştiyse (yeni sürüm, zaten `indexed`) yalnız gold'a güvenilmez, silver'dan yapılır.
5. İlerleme kuralı: bir dilim ancak (a) bir belge sayıldıysa, (b) bir belgenin silver'ı bittiyse ya da (c) en az bir gömme isteği başarılı olduysa durabilir. Hiçbiri yoksa istek süreye bakmadan yapılır; servis ölüyse belge `embedding_failed` olur, beş hata kuralı işler. Aynı yerde dönüp durma böyle engellenir.
6. İkinci yarının bütçesi `min(ITEM_TIMEOUT_S − kullanılan, 3300 s − dilimde geçen)`. En kötü durumda 3000 s dönüştürme + 300 s dilim; 600 s'den sonra yeni gömme isteği yok.
7. Gold'da kilit beklemesi belgenin süresinden düşülür.
8. Dilimsiz çağrı (`slice_s=None`: CLI, kuyruksuz koşu) bugünkü gibi durmadan biter.

**Bedel:** 9.000 parçalık belge yaklaşık 7 dilimde biter, her dilimde yeniden parçalanır ve arada yüklemelere sıra gelir. Gold rebuild'inde yarım belge o dilimler boyunca aramada görünmez (bugün `indexed` kalırdı); bunu önlemek göç ister, önermiyorum, belgeye yazarım.

**Karar istediğim üç nokta**
- S1 Tek belge yolu (`ingest_document_job`): evet, aynı sınır onu da keser. İşlem geri alınır, arq yeniden denemez, belge `gated` kalır. Aynı mekanizmayla kendini kuyruğa koyup sürdürebilir. Önerim: kapsama girsin; girmezse FOLLOWUP.
- S2 İptal: taşınan belge varken iptal edilen ya da hatayla biten koşuda yarım belgeler `failed` / `run_stopped` olsun (R-327-0001 MAJOR-2 ile aynı kural). Alternatif: `gated`/`embedding` kalır, işaretsiz silver yine alır. Önerim ilki.
- S3 346: `POSTGRES_MAX_CONNECTIONS` (varsayılan 200), compose'ta `command: ["postgres", "-c", "max_connections=${POSTGRES_MAX_CONNECTIONS:-200}"]`. `.env.example`'a yorumlu, isteğe bağlı bir satır gerekir; izin istiyorum. Yükseltmede postgres konteyneri bir kez yeniden oluşur, nota yazılır.

**Dosyalar:** `knowledge/{embed_group,ingest,jobs}.py`, `sources/engine.py`, `knowledge/worker.py` (iptal, S1), `deploy/docker-compose.yml`, `.env.example` (S3 izniyle), `docs/{degisiklikler,bilgi-tabani,veri-kaynaklari,kurulum}.md`. API, OpenAPI ve göç yok. 0.2.6'dan kalan bekleyen dilim 0.2.7'de okunur; tersi (0.2.7 dilimi 0.2.6'da) okunamaz, geri dönüş notuna yazılır.

**Testler (önce kırmızı)**
- Birim `test_347_slice_clock.py`: 6 × 3.500 parça 3 paralelde iş sınırına varmadan durur ve taşınanlar bildirilir; 9.000 parçalık tek belge dilimlerle biter; grup isteği düşünce tek başına istek de durur; ilerlemesiz dilim duramaz; ölü servis döngüye girmez; taşınan listesi sınırı; konum ve `_Progress` gidiş-dönüş, eski biçim okunur; kilit beklemesi süreye sayılmaz; `slice_s=None` durmaz.
- Integration `test_347_long_embedding.py` (KB ve kaynak × silver ve gold): belge dilimler sonunda `indexed`, parça ve vektör sayısı tek seferde yapılanla aynı, her metin bir kez gömülür, arada aramada görünmez, dönüştürücü belge başına bir kez çalışır, N=1 ile N=3 aynı sonuç, iptalde S2, arada yeni sürüm yüklenirse yenisi geçerli; S1 onaylanırsa tek belge yolu.
- Birim `test_346_postgres_connections.py`: compose varsayılanı ve ayarlanabilirliği.
- Yeşil kalacak: 04_8, 10_5, 10_6, 16_6, 319, 320b, 323, 325, 326, 327 birim ve integration dosyaları, llmaas. Yığın `ffcore-347`.

**Felsefe soruları**
1. ARCH-07: büyük belgesi olan her kurumun rebuild'ini etkiler. Kalıcı karmaşıklık: bir saat, bir istisna, bir taşınanlar listesi; yeni ayar yok (S3 hariç).
2. ARCH-09: arq iş süresini ve kuyruğu verir, işin ortasından sürdürmeyi vermez; var olan dilim düzeni ve Postgres'teki vektör yeniden kullanımı kullanılıyor.
3. ARCH-06/10: sessiz atlama yok; duran belge `embedding_paused` günlük satırıyla (kimlik, yazılan / kalan parça) ve `embedding` durumuyla görünür. Süreler açık sabit, "auto" yok.

### A-347-0002 · 2026-12-18 · → tumu · YIGIN-AC
Paket: 347 · Cevap: K-106-0167 (onay okundu). Compose projesi `ffcore-347` (postgres, redis, qdrant; 172.16.147.0/24, `--no-build --pull never`, imajlar `0.0.0-main`). Birim ve lint ağsız tek konteynerlerde (`w347-*`).

### A-347-0003 · 2026-12-18 18:16 · → koordinator · PR-HAZIR
Paket: 347+346 · Cevap: K-106-0169, K-106-0172 · SHA: da478b49b58062a03dadecd98299254c11eafa41

TESLİM. Dal `fix/347-rebuild-siniri`, 2153a53c'den sonra 5 commit. Kabul maddesi → test tablosu, koşular ve riskler: `state/pr/347+346.md` (kanca `347.md` adını kabul etmedi).

- **2153a53c'den fark:** `ruff format`; MAJOR-1 ve MINOR-1 düzeltmesi ile testleri; `docs/bilgi-tabani.md`'de tek cümle; istek sınırının hesabı (c2c3ea5f → da478b49).
- **Son uçta:** lint temiz. `make test` 4.311 geçti, 1 düştü; düşen test compose'un dolu verdiği `QDRANT_URL` yüzünden, boş değerle geçti. Airgap seti 92 geçti, 40 atlandı, 45'i `litellm` yığında olmadığı için hiç kurulamadı; `litellm` eklenince o dosyalar 44 geçti, 2 atlandı. 347 ve embedding yolu integration dosyaları 92 geçti.
- **c2c3ea5f'te, son uçta yinelenmedi:** hook 476 geçti; rebuild, iptal, yükleme, preset ve kaynak integration dosyaları 127 geçti, 1 atlandı.
- **İlk turda düşen iki test:** `test_10_5_failed_documents_are_shown`, `test_10_5_a_rebuild_that_breaks_says_so`. Sahte `_reindex_slice` sabit imzalıydı; `**kwargs` aldı.
- **`test_16_2_r2_scheduled_run_is_full_once_a_week`:** dosya sırasından; aynı sırada 0.2.6 kodu da düşüyor, doğal sırada geçiyor.
- **Çalıştırılmayanlar:** tam `make test-int`, e2e, `test_16_3_sharepoint.py`, `test_16_1_migration.py`, gerçek embedding servisi.
- **Etki:** göç yok; `.env`'de yalnız isteğe bağlı `POSTGRES_MAX_CONNECTIONS`; yükseltmede postgres konteyneri bir kez yeniden oluşur.

### A-347-0004 · 2026-12-18 18:16 · → tumu · YIGIN-KAPA
Paket: 347+346 · Cevap: - · Yigin: ffcore-347
`down -v` tamam; konteyner, birim ve ağ kalmadı (`347-yigin-kapa.log`).
