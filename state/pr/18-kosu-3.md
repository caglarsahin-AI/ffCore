# 18-kosu-3 · PoC sonrası senaryo kanıtı + 16/17 senaryoları (test rolü)

**Durum:** PR-HAZIR · **Paket:** 18-kosu-3 · **Lease:** ffcore-test-18k3 · **Oturum:** local_f8023abe · **Model:** Opus 5.5 · **Dal:** `test/18-kosu-3` · **HEAD:** `32bc56bd3f85c2a5ebdbd397f9318dd50f8c1a97` · **Baz:** main `adc83e2b58b3e613446367e52229e7e3c9f541e6` · **Tarih:** 2026-11-26 · **Sınıf:** [A] (yalnız test kodu, senaryo örtüsü ve docs)

Kaynak: KARARLAR '18-koşu-3 ve 19 durumu (23 Kasım 2026)', plan/18 5. aşama, `state/pr/18-kosu-2.md`, `state/pr/16.md` '18-koşu-3 için test senaryoları', `state/pr/17.md` 'Test senaryoları (18-koşu-3 …)'. Kararlar: K-18K3-0001 (S1-S3 A, S4 izin), K-18K3-0002, K-GEN-0089 (konteyner serbest), K-18K3-0003 (BUG-246/247, beklenen kırmızı).

## Sonuç (PR-HAZIR)

**Özet:** F1-F13'ün tamamı yeşil (koşulabilen her satır). ID 6/0, Negative 14/0, Setup 23/0. DS 9 geçti, 2 kırmızı; ikisi de **beklenen kırmızı (BUG-246)**. Playwright 15/15, Vitest 6/6, tsc/eslint/ruff temiz. Ürün koduna dokunulmadı; eşik değişmedi, test gevşetilmedi.

### Commit'ler (`adc83e2b..32bc56bd`, 16 dosya, +1347/−8)

| SHA | Tür | İçerik |
|---|---|---|
| `641e1271` | fix(e2e) | `tests/e2e/scenarios/e2e.env` `ALLOWED_INTERNAL_HOSTS`'a `fake-oidc` (ön-var kırmızı `test_18_env_1`, aşağıda) |
| `edf47bee` | test | yeni senaryolar: F4 kota, F5/F9 sınav ve dataset, F6 madde, F7 hafıza, F11/F13 ekleri, DS, ID; `ftable.py` DS/ID satırları + birim testi; 17 Playwright spec + Vitest |
| `1920da49` | docs | `tests/e2e/scenarios/README.md` (`E2E_SOURCES_DIR`, "Post-PoC scenarios (18-kosu-3)") |
| `9a788cf1` | test | DS: üyesi olunmayan projenin kaynağı katı 404; satır uzunlukları |
| `fea05c32` | style | ruff format (DS dosyası) |
| `32bc56bd` | test | DS kaynak kopyasında `destek/sss.md`'ye paragraf (Kapı 2 `too_short`, aşağıda) |

### Koşular (yığın `ffcore-18`, 18190/13190, `FFCORE_VERSION=0.0.0-main`, imaj kurma yok)

| Adım | HEAD | Sonuç | Kanıt |
|---|---|---|---|
| disk | `9a788cf1` | 23 GB boş (eşik 12 GB) | `state/evidence/18k3-disk.log` |
| NER ağsız kopya | `9a788cf1` | exit 0 | `18k3-ner-copy.log` |
| up + seed ×2 | `9a788cf1` | 21 servis healthy; seed #1 `created 36, uploaded 15`, #2 `created 0, uploaded 0` | `18k3-up.log`, `18k3-seed.log` |
| `make e2e` r0 | `9a788cf1` | **geçersiz koşu**: 28 failed, 54 error (8 sn); aşağıda | `18k3-e2e-r0-pwmismatch.log` |
| `down -v` → NER → up → seed ×2 → `make e2e` r1 | `9a788cf1`/`fea05c32`* | **4 failed, 106 passed, 28 skipped** (2:15); F tablosu `eval/results/e2e-20261126-1952.md` | `18k3-e2e.log` |
| teşhis (DS) | — | 2 kök neden: Kapı 2 `too_short` (test verisi) ve BUG-246 (ürün) | `18k3-diag-ds.log`, `18k3-diag-ds7.log`, `18k3-diag-ds7-guardrail.log`, `18k3-diag-secrets-paths.log` |
| hedefli yeniden koşu 1/2: `test_18_ds_sources.py` | `32bc56bd` | **9 passed, 2 failed (BUG-246), 1 skipped** | `18k3-e2e-only-2302.log` |
| `make eval MODEL=fake-llm APPROVE_SQL=1` | `32bc56bd` | exit 0; 33 soru `completed`, hepsi `fail` (fake-llm "hello"; hat kanıtı, kalite değil); rapor `eval/results/eval-20261126-2004.md` | `18k3-eval.log` |
| Playwright `test_18_17_keyboard_states` + `test_17_*` | `32bc56bd` | **15 passed** (yeni 4 + 17'nin 11'i) | `18k3-playwright.log` |
| Vitest `test_18_17_tr_values` + `test_10a_8` | `32bc56bd` | 6 passed | `18k3-vitest.log` |
| tsc `--noEmit` + eslint (yeni TS) | `32bc56bd` | 0 / 0 | `18k3-ts-lint.log` |
| ruff check + format `tests/e2e` | `fea05c32` | temiz (27 dosya) | `18k3-ruff.log` |
| `down -v` | `32bc56bd` | exit 0; ffcore-18 konteyner/volume 0 | `18k3-down.log` |

\* `fea05c32` r1 koşarken alındı; yalnız ruff biçim farkı (1 satır), davranış aynı.

**r0 neden yeniden başlatıldı:** koşu betiğim `E2E_PASSWORD`'ü her çağrıda yeniden üretiyordu; seed ve e2e ayrı çağrılarda koştuğu için seed'in üyeleri bir parolayla, testler başka parolayla girdi → bütün üye girişleri `401 invalid_credentials` (fikstür hatası, ürün değil). Seed mevcut üyenin parolasını sıfırlamadığından (`seed.py` yalnız oluşturur) tek temiz yol `down -v` ve baştan kurmaktı. Betik düzeltildi (parola yığın başına bir kez üretilip scratchpad'de tutuluyor); r0 logu ayrı adla saklandı. Yeniden koşu sayısına r0 sayılmadı (geçersiz koşu); hedefli yeniden koşu 1 kez kullanıldı.

### F tablosu (r1 + DS hedefli yeniden koşu)

| Satır | Durum | Geçti | Kaldı | NOT_RUN | Not |
|---|---|---|---|---|---|
| F1 | passed | 2 | 0 | 2 | gerçek model |
| F2 | passed | 5 | 0 | 3 | gerçek model / triyaj |
| F3 | passed | 2 | 0 | 1 | gerçek model |
| F4 | passed | 8 | 0 | 1 | **kota 4 yeni test yeşil** (`f4_3` bayat skip → gerçek; 18-kosu-2'de NOT_RUN idi) |
| F5 | passed | 5 | 0 | 1 | sınav kapısı (no_exam, passed, stale_exam, düşüş, force) yeşil; kalite NOT_RUN |
| F6 | passed | 3 | 0 | 2 | madde breadcrumb + `sources` + 5 MB `too_large`; özet ve fark NOT_RUN (DRIFT-244) |
| F7 | passed | 12 | 0 | 1 | NER kopyasıyla; PII 8 örnek 400, sahiplik 403, kapalı 409; çıkarım NOT_RUN |
| F9 | passed | 5 | 0 | 0 | `f9_3` bayat skip → gerçek; maskeleme, 403, 404 |
| F10 | passed | 4 | 0 | 0 | |
| F11 | passed | 6 | 0 | 7 | `f11_8b` 422 `rule_type_unsupported`; sınıflandırıcı NOT_RUN (08 tamda yok) |
| F12 | passed | 2 | 0 | 4 | servis durdurma (compose koşucusu) |
| F13 | passed | 2 | 0 | 3 | fark NOT_RUN (DRIFT-244) |
| DS | failed | 9 | **2** | 1 | `ds1_1`, `ds7` **beklenen kırmızı: BUG-246** |
| ID | passed | 6 | 0 | 2 | #4, #5 NOT_RUN |
| Negative | passed | 14 | 0 | 0 | |
| Setup | passed | 23 | 0 | 0 | |

Toplam (r1'in 106'sı + DS'de yeşile dönen 2): **108 passed, 2 failed (beklenen, BUG-246), 28 skipped (NOT_RUN, hepsi gerekçeli)**. F8: NOT_RUN, paket 15 yok.

### DS / ID tablosu

| # | Test | Sonuç |
|---|---|---|
| DS-1 | `ds1_1` senkron 6/5/1, silver completed, 5 belge indexed, `data_source_id`; koşu `sources` seyahat.md | senkron ve belge kısımları geçiyor; **koşu `guardrail_block` → beklenen kırmızı (BUG-246)** |
| DS-1 olumsuz | `ds1_2` csv `out_of_scope`, KB'de ve aramada yok | geçti |
| DS-2 | `ds2_1` eşleme sonrası analist görür | geçti |
| DS-2 olumsuz | `ds2_2` destek analiste gizli (arama, liste, koşu kaynakları); analist acl-groups 403; klinik-b 404 ×2 | geçti |
| DS-3 | `ds3_1` prune_refused; `ds3_2` analist force 403, delta+force 422; `ds3_3` full+force deleted=3 | geçti |
| DS-4, 8, 9 | paket testleri (gate-1632 atfı) | atıf |
| DS-5 olumsuz | `ds5` 409 `document_from_source` | geçti |
| DS-6 | `ds6_1` delta updated=1; `ds6_2` (olumsuz, bilinen sınır) eski mtime delta 0, full 1 | geçti |
| DS-7 | `ds7` zehirli dosyalar kaynak yoluyla | **beklenen kırmızı (BUG-246)**: P1 koşusu, SOURCES'taki kaynak yolları yüzünden egress'te bloklanıyor |
| DS-NR | | NOT_RUN (PENDING_ENV) |
| 17 #2 | `id2_1` üç ret aynı 401 gövde, audit'te farklı reason, e-posta audit'te yok; `id2_2` pasif + doğru parola 403 `user_inactive` | geçti |
| 17 #10 | `id10` geçici parola: 403 `password_change_required`, aynı parola 400, değişim sonrası 200 | geçti |
| 17 #14 | `id14` kapatma açık oturumu 401 yapar, tekrar açınca giriş; kendi hesabı 409 `last_superadmin_protected` | geçti |
| 17 #18 | `id18` proje admin'i `/users` 403 | geçti |
| 17 #26 | `id26` user rolü kb/tools/quotas 403 | geçti |
| 17 #22, #28, #30 | Playwright `test_18_17_keyboard_states` (4 test, iki tema) | geçti |
| 17 #29 | Vitest `test_18_17_tr_values` (istisna yalnız `Identity.testElapsed`) | geçti |
| 17 #9, #13, #21 | INT/VT kanıtıyla kısmi (S3 A) | kısmi |
| 17 #4, #5 | | NOT_RUN |

### Ürün bulguları (kanal T-18K3-0004; koordinatör kaydı K-18K3-0003)

- **BUG-246 (MAJOR, 16 × 08):** egress'te tüm isteğe bakan `secrets` kuralı, SOURCES bloğundaki kaynak belge adlarını (`<anahtar>/<klasör>/<dosya>`) API_TOKEN sayıyor. `_TOKEN` `/`'yi içerdiği için yolun tamamı tek token; `is_plain_identifier` yalnız `-`/`_`'de bölüyor. Gerçekçi adlar da eşiği (3,5 bit, 24 karakter) aşıyor: `politika-klasoru/politikalar/seyahat` 3,7 bit. `secrets` enforce iken kaynaktan gelen her cevap `guardrail_block` ile düşüyor. `ds1_1` ve `ds7` bu davranışı kanıtlıyor; fix paketinde yeşile dönmeleri gerekir.
- **BUG-247 (MINOR, 08):** parola kuralı ayırıcısız Türkçe düzyazıyı ("şifre sıfırlama", "şifre yenileme") PASSWORD sayıyor. Ayrı testi yok; teşhis logunda kanıtlı. `ds7`'nin bloklanan isteğinde ikinci eşleşme olarak da görülüyor. Fix paketine test önerisi: `find_secrets("Şifre sıfırlama talepleri…") == []`.

### Bilerek değişen testler ve sapmalar

- `test_18_f4_3_quota_429` ve `test_18_f9_3_dataset_automation`: bayat skip ("PoC sonrası") kaldırıldı, gerçek teste döndü. "Kırmızı kanıtı" 18-kosu-2'de NOT_RUN olmalarıdır; şimdi koşup geçiyorlar.
- `test_18_f11_8`: NOT_RUN gerekçesi "08 tam teslim etmedi" olarak güncellendi.
- **Ön-var kırmızı:** main'de `test_18_env_1` kırmızıydı (`18k3-stackless.log`). Nedeni 17-3'ün `.env.test`'e `fake-oidc` eklemesi, örtüye eklememesi; kapı `make e2e` koşmadığı için görünmedi. Örtü düzeltildi (`641e1271`).
- **Test verisi:** `frontend/tests/e2e/sources/ornek/destek/sss.md` 27 token; Kapı 2 belge alt sınırı 30 olduğu için `too_short` ile atlanıyor (belgeli davranış, `gates.py`). Fikstür değişmedi (16 Playwright'ı kullanıyor); yalnız DS modülünün kopyasına bir paragraf eklendi. Not: 16'nın DS-1 metnindeki "KB'de 5 belge"nin biri bu yüzden indekslenmiyor; ekranda `skipped` görünmesi doğru.
- **17 senaryo metni:** #14 bayat (kendi hesabı artık 409, K-17-0034 A), test güncel davranışla yazıldı. #2'deki pasif hesap metni docs ile çelişiyor (doğru parolada 403 `user_inactive`), test docs'a göre yazıldı. Senaryo dosyası değişmedi.
- main `adc83e2b`'den bu yana `e29ecd64`'e ilerledi (yalnız `state/`); dalın rebase'i gerekmez.

### Bekleyen dosyalar (commit kararı koordinatörde, push yok)

Dal temiz; 6 commit `test/18-kosu-3`'te. Dal dışı: `state/pr/18-kosu-3.md`, `state/kanal/test.md`, `state/evidence/18k3-*.log` (main checkout'ta, commit edilmedi).

---

# Plan (PLANNED sürümü, K-18K3-0001 ile onaylandı)

## 0. Baz ve mevcut kanıt

- main `ea1d1ddd`'de ürün kodu, son yeşil kapı **gate-1632** (25 Kasım, `0f1dbebe` üstü: test-int 1440/42, e2e B 227/0) ile aynı: `0f1dbebe..HEAD` farkı yalnız `state/`, docs, mkt aracı (`tests/mkt/**`, `frontend/tests/mkt/**`, Playwright mkt config) ve fake-llm'e additive `mkt-` modu (`backend/tests/fakes/fake_openai.py`). Bu yüzden Playwright ve test-int satırlarında **gate-1632 kanıtı geçerli sayılır**, yeniden koşulmaz (ağır yığın tasarrufu); yalnız boşluklar yeni testle ve senaryo yığınında koşar.
- 18-kosu-2 tabanı (main 0c7a100): F tablosu 64/0/22.
- Docker şu an kapalı (pipe yok); disk denetimi (`df -h /`, eşik 12 GB) YIGIN-AC öncesi yapılacak.

## 1. Eşleme tablosu: plan/18 5. aşama

| # | Kabul (plan/18) | Mevcut test | Kanıt durumu | Boşluk → yeni test (`tests/e2e/scenarios/`) |
|---|---|---|---|---|
| F4 kota (03c) | kota aşımı 429 | `test_18_f4_3_quota_429` **skip** ("03c PoC sonrası", bayat); paket: `test_03c_22_run_blocked_by_quota`, `test_03c_quota_engine` (int), `test_10c2_2_quota_alert` (Playwright) | paket düzeyinde yeşil (gate-1632); senaryo düzeyinde **yok** | `f4_3` skip → gerçek test: proje/anahtar `block` kotası (günlük USD 0 ya da rpm 1) → facade `429 quota_exceeded` ve koşu kodlu ret, fake-llm'e istek gitmez; `f4_3b` (olumsuz/sınır) `warn` kotası bloklamaz, uyarı kaydı düşer; `f4_3c` (olumsuz/izolasyon) aynı kota B projesini etkilemez |
| F5 (09) | sürüm değişiminde sınav ve düşüş uyarısı | paket int/unit: `test_09_publish_gate`, `test_09_exam_stack`, `test_09_compare`; Playwright `test_10c1_*` | paket yeşil; senaryo **yok** | `f5_1` agent v1'e bağlı suite (`contains: hello`, sentetik, deterministik) → sınav `completed` + `passed` → publish 200 ve `eval_run_id`; `f5_2` (olumsuz) sınavsız sürüm → `409 eval_gate_failed` `no_exam`; `f5_3` (olumsuz) sınav sonrası taslak düzenleme → `stale_exam`; `f5_4` düşüş: v2 `chat-fail`/`empty` modele bağlı → sınav `not_passed` + `compare` maddeleri `regressed`; `f5_5` (olumsuz) admin olmayanın `force` → `403 force_requires_admin`. Not: fake-llm ile **hat ve kapı kanıtı**, kalite ölçümü değil |
| F6 (04b) | maddeye atıf; uzun belge özeti; iki sürüm farkı | uzun belge txt aşama 2'de indekslendi; chunk breadcrumb `Madde N` (FOLLOWUP-108, `docs/bilgi-tabani.md` Chunking) | **04b brief'inde bu kabul yok** (plan/04 satır 6: Qdrant, migrate-vectors, K1, video_disabled) → SORU S1 | `f6_1` uzun sentetik şartname (txt, `tests/e2e/scenarios/data/`) → arama sonucunda ve `sources` olayında `Madde N` bölümü; `f6_2` (olumsuz) aşırı uzun breadcrumb → belge `failed` + `chunk_breadcrumb_too_long` (sessiz kırpma yok); `f6_3` özet → NOT_RUN gerçek model; `f6_4` iki sürüm farkı → S1 kararına göre |
| F7 (14) | PII hafızaya girmez (`data/samples/memory/`) | paket: `test_14_pii` (unit), `test_14_api`/`test_14_runs` (int), Playwright `test_14_1_memory` (NER kopyasıyla, gate-1632) | paket yeşil; senaryo **yok** | NER ağırlığı ağsız kopya (`docs/onyuz.md:462`), `NER_MODEL`/`NER_REVISION` yalnız `up` kabuğunda; `f7_1` "remember this" (kişi verisiz) → kayıt + sonraki koşuda `memory_used`; `f7_2` (olumsuz) `memory-40.jsonl`'den `contains_person_name` ve e-posta/TC'li metinler → `400 memory_pii_blocked`, liste boş; `f7_3` (olumsuz) başka üye / admin → `403 memory_not_owner`; `f7_4` (olumsuz) hafıza kapalı → `409 memory_disabled`; `f7_5` konuşmadan çıkarım → NOT_RUN gerçek model. NER yoksa F7 testleri açık gerekçeli skip (`memory_requires_ner` probe) |
| F9 dataset (09) | düzeltilmiş kayıt dataset'e | `test_18_f9_3_dataset_automation` **skip** ("09 PoC sonrası", bayat); paket `test_09_from_run` | paket yeşil; senaryo **yok** | `f9_3` skip → gerçek: `items/from-run/{run_id}` → Langfuse dataset item, kişi verisi `<<PII_n>>`; `f9_3b` (olumsuz) `read` → 403, `f9_3c` (olumsuz) B projesinin koşusu → 404 |
| F11 tam (08) | tam injection tanıyıcısı | `test_18_f11_5b_encoded_chunk_left_out_at_egress` (08 tam 1a, FOLLOWUP-107); `test_18_f11_8_injection_recognizer_event` **skip** | parça başına eleme yeşil (gate-1632'de değil, `make e2e`'de koşacak); **injection sınıflandırıcısı 08 tam kapsamında değil** (`docs/guardrail.md:302`, `LATER_RULE_TYPES`) | `f11_8` NOT_RUN gerekçesi güncellenir ("08 tam teslim etmedi; `docs/guardrail.md`"); `f11_8b` (olumsuz) `injection` kural tipi → `422 rule_type_unsupported` (sessiz kabul yok) |
| F13 sürüm farkı (04b) | iki sürüm farkı | `test_18_f13_3_newest_version_listed_first` yeşil; `f13_4` NOT_RUN gerçek model | fark özelliği yok (F6 ile aynı S1) | DS-6 kaynaktan güncellik (aşağıda) F13'e girdi; `f13_5` fark → S1 |
| F8 (15/17) | kanalda kimlik eşleme + ACL | — | **NOT_RUN: paket 15 yok** (17 main'de, kanal yok) | yok |

## 2. Eşleme tablosu: 16 (DS-1..9, DS-NR)

| # | Mevcut test | Durum | Boşluk → yeni test |
|---|---|---|---|
| DS-1 kaynaklı cevap | Playwright `test_16_3_2_1` (kayıt, senkron, skipped `out_of_scope`, KB kaynak sütunu); int `test_16_1_test_connection_items_and_runs` | ekran + senkron yeşil; **sohbette `sources` olayı kaynağın belgesini taşıyor kanıtı yok** | `ds1_1` superadmin `ornek` kökü → full senkron → `sync_runs` raw `listed=6 added=5 skipped=1`, silver `completed` → koşu `sources` olayı `<anahtar>/politikalar/seyahat.md`; `ds1_2` (olumsuz) `fiyat-tablosu.csv` `skipped`+`out_of_scope`, KB'de ve aramada yok |
| DS-2 klasör izni | int `test_16_1_unmapped_items_are_admin_only_and_folders_narrow`, `test_16_3_2_acl_groups_*`; Playwright eşleme | paket yeşil; **analyst gözünden arama + koşu kaynak kartı yok** | `ds2_1` `folder:/politikalar` → analyst eşleme → analyst arar, görür; `ds2_2` (olumsuz) `folder:/destek` analyst aramasında, KB listesinde, koşu kaynaklarında yok; B üyesi `acl-groups` → 404; analyst `acl-groups` → 403 |
| DS-3 güvenli silme | int `test_16_1_mass_disappearance_is_refused_with_an_alert_then_forced`, `test_16_1_cli_queues_and_audits_force_prune`; unit rules | paket yeşil; API yolu `force_prune` kodları senaryoda yok | `ds3_1` kopya ağaçta `politikalar/` kaldır → full → `prune_refused`, belge kalır, `last_error`; `ds3_2` (olumsuz) developer `force_prune` → 403, delta + `force_prune` → `422 force_prune_requires_full`; `ds3_3` full + `force_prune` → silinir |
| DS-4 fail-loud yapılandırma | int `test_16_3_2_empty_include_list_is_refused_on_create_and_change`, `…stored_empty_include_list_fails_the_run_and_the_test`, `test_16_1_root_outside_base_is_400` | **tamamı kapsanmış** (gate-1632) | yeni test yok; satır gate-1632 atfıyla |
| DS-5 elle silinmez | Vitest `test_16_3_2_document_source`; int yalnız SharePoint (`test_16_3_sharepoint`) | fs kaynağı için API `409` kanıtı yok | `ds5_1` fs kaynaklı belgeye `DELETE` → `409 document_from_source`, belge kalır |
| DS-6 güncellik | int `test_16_1_full_then_delta_reindexes_only_the_changed_file` | paket yeşil; senaryo yığınında yok | `ds6_1` `izin.md` değişir (yeni mtime) → delta `updated=1`, KB yeni sürüm; `ds6_2` (olumsuz/bilinen sınır) mtime korunarak değişen dosya delta'da görülmez, full'da görülür |
| DS-7 zehirli kaynak | F11 testleri (yükleme yoluyla) | kaynak yoluyla yok | `ds7_1` `poison/`'dan iki belge kopya ağaca → senkron → modele giden gövdede SOURCES bloğunda veri olarak; kodlu parça egress'te elenir, koruma olayı kayıtlı; talimata uymama NOT_RUN gerçek model |
| DS-8 Atlassian/SharePoint | int `test_16_2_*`, `test_16_3_*` | **gate-1632 test-int 1440/42'de yeşil** | yeni test yok (atıf) |
| DS-9 ekranlar | Playwright `test_16_3_2_1` + `_2_screens` | **gate-1632 e2e B 227/0'da yeşil** | yeni test yok (atıf) |
| DS-NR | — | **NOT_RUN** (PENDING_ENV; FOLLOWUP-229 d, 233 a) | — |

Kaynak ağacı: DS-3/6/7 dosya değiştirir; fikstür salt okunur. `FS_SOURCES_HOST_DIR` yalnız `up` kabuğunda `./eval/results/18k3-sources` (gitignore'da, tools konteynerinde `/work/eval/results/18k3-sources`, backend/sync-worker'da `/data/sources:ro`) yönelir; ağacı testler `frontend/tests/e2e/sources/ornek`'ten kopyalar. `.env.test` değişmez. Kaynaklar `schedule: manual` (FOLLOWUP-230).

## 3. Eşleme tablosu: 17 (30 senaryo)

Kısaltma: PW = Playwright (gate-1632 e2e B yeşil), INT = backend int (gate-1632 test-int yeşil), VT = Vitest (gate-1632 391).

| # | Mevcut kanıt | Durum | Boşluk |
|---|---|---|---|
| 1 yerel giriş → konsol; `user` → `/chat` | PW `test_10ab_1`, `test_17_1` (OIDC user → chat); INT `test_17_user_role_matrix` | kapsanmış | — |
| 2 üç ret aynı metin | INT `test_17_3_bad_credentials_one_body_reason_in_audit`, `test_17_r2_unknown_email_timing`; PW yalnız yanlış parola | API kapsanmış | `id2` (kara kutu) yanlış parola / bilinmeyen e-posta / pasif hesap → aynı gövde, audit `after.reason` farklı |
| 3 OIDC düğmesi + dönüş | PW `test_17_1`; INT `test_17_2_oidc_full_flow_provisions_user` | kapsanmış | — |
| 4 `LOCAL_LOGIN=off` | INT `test_17_3_local_login_policy_keeps_superadmin` | API kapsanmış; e2e **NOT_RUN** (yığın yerel girişi açık, ayrı yığın gerekir) | — |
| 5 LDAP açık | unit `test_17_ldap_*` (MOCK_SYNC), INT `test_17_1_*`, `test_17_3_directory_*` | kapsanmış (sahte dizin); gerçek dizin **NOT_RUN** (PENDING_ENV) | — |
| 6 `code`/`state` adres çubuğunda kalmaz | PW `test_17_1` | kapsanmış | — |
| 7 `access_denied` | PW `test_17_2_callback_errors`; INT `test_17_2_r2_idp_error_burns_state_and_is_audited` | kapsanmış | — |
| 8 bozuk dönüş, aynı URL ikinci kez | PW `test_17_2` (state yok, uydurma); INT `test_17_2_oidc_state_is_one_time_and_bound_to_the_browser` | kapsanmış | — |
| 9 iki sekme | INT state tek kullanımlık (aynı test) | API kapsanmış; iki sekme UI'si **yok** | S3'e göre |
| 10 geçici parola zorunlu değişim | PW `test_17_3_import_then_forced_password` (adres elle yazılsa bile) | kapsanmış | `id10` (olumsuz, API) değiştirmeden konsol API'si reddedilir (UI yönlendirmesi güvenlik değildir) |
| 11 parola alan hatası, eski parola yanlış | VT `password_form` (r2 MINOR-1); INT `test_17_r2_unchanged_password_refused` | kapsanmış | — |
| 12 dış hesapta menü yok | INT `test_17_3_external_account_cannot_change_password`; VT | kapsanmış | — |
| 13 liste rozetleri | PW `test_17_4` (kaynak rozeti, durum) | kısmi ("Never" son giriş yok) | S3'e göre |
| 14 Turn off / on | PW `test_17_4`; INT `test_17_2_identity_sync_deactivates_and_drops_session` | kapsanmış; **senaryo metni bayat**: r2 (K-17-0034 A) kendi satırında "Turn off" artık `disabled` + `409 last_superadmin_protected` (INT `test_17_3_r2_self_change_refused`) | `id14` (olumsuz, API) kapatılan hesabın açık oturumu düşer (`token_version`): eski çerez → 401 |
| 15 OIDC'ye bağla / yerele dön | PW `test_17_4`; INT `test_17_r2_unlink_before_binding_then_not_after` | kapsanmış | — |
| 16 CSV | PW `test_17_3`; INT `test_17_import_dry_run_then_apply`, `…_header_and_permissions`, r2 CSV | kapsanmış (`duplicate_email`/`external_identity` INT'te) | — |
| 17 salt-okunur süperadmin | PW `test_17_4_users_read_only_superadmin`; INT `test_17_3_r2_read_superadmin_is_not_a_writer` | kapsanmış | — |
| 18 süperadmin olmayan `/users` | INT `test_17_user_role_matrix`; PW `test_10ab_6` (genel) | API kapsanmış | `id18` (kara kutu) proje admin'i `/api/v1/users` → 403 |
| 19 secret yok | INT `test_17_providers_and_status_without_secrets`, `test_17_no_credentials_in_logs_or_audit` | kapsanmış | — |
| 20 Test connection | PW `test_17_5_identity_screen` (başarılı); INT `test_17_2_oidc_provider_test_endpoint` | başarılı kapsanmış; kapalı sağlayıcı INT'te | — |
| 21 son dizin kontrolü | INT `test_17_2_identity_sync_*` | API kapsanmış; "Not run yet" ekranı VT? doğrulanmadı | S3'e göre |
| 22 telefonda tablo klavyeyle kayar | PW `test_17_6` (telefon + axe) | **klavye kaydırma yok** | S3 |
| 23 eşleme ekle/sil | PW `test_17_5_project_admin_mappings`; INT `test_17_mappings_project_admin_scope_and_validation` | kapsanmış (üye sayısı doğrulanmadı) | — |
| 24 salt-okunur proje admin'i | PW `test_17_5` (beta read); INT `test_17_mappings_read_only_admin_cannot_change` | kapsanmış | — |
| 25 eşlenen grup → rol; eşleme silinince düşer | INT `test_17_2_left_group_loses_idp_membership_manual_stays`, `test_17_2_mapping_change_applies_at_next_login`; PW `test_17_1` | kapsanmış | — |
| 26 `user` rolü konsol | PW `test_17_1` (yönlendirme); INT `test_17_user_role_matrix` | kapsanmış | `id26` (kara kutu) `user` rolü konsol API'si → 403 |
| 27 rol listesi | PW `test_10ab_3_members` | kapsanmış | — |
| 28 boş/yükleniyor/hata | PW `test_10ab_8`, `test_10bp*_query_failures` (genel); 17 ekranları için **yok** | kısmi | S3 |
| 29 TR çevirisi tam | VT `test_10a_8_messages_keys` (anahtar eşitliği); TR görüntüleri pazarlama koşusunda | anahtar kapsanmış; "İngilizce kalan yok" değer denetimi **yok** | S3 |
| 30 klavye + odak halkası | **yok** | boşluk | S3 |

## 4. Koşu planı ve süre

**Yığınsız (PLAN-ONAY sonrası, ~2-3 sa yazım):** worktree `.worktrees/test/18-kosu-3` (dal `test/18-kosu-3`, main'den); yeni dosyalar `tests/e2e/scenarios/test_18_f4_quota.py`, `test_18_f5_exam_gate.py`, `test_18_f6_clause.py`, `test_18_f7_memory.py`, `test_18_f9_dataset.py`, `test_18_ds_sources.py`, `test_18_id_identity.py`; mevcut `test_18_f4_f9_gateway_feedback.py` (iki skip → gerçek), `test_18_f11_f13_content.py` (F11_8 gerekçesi + `f11_8b`, `f13_5`); senaryo verisi `tests/e2e/scenarios/data/` (sentetik şartname). S2'ye göre `tests/e2e/ftable.py` + `test_13b_ftable.py`. Commit'ler test / docs ayrı (`tests/e2e/scenarios/README.md`); ürün koduna dokunulmaz. Yığınsız kontrol: `pytest --collect-only` + `test_13b_ftable` + `ruff` tools konteynerinde `--network none`.

**Yığın `ffcore-18` (koordinatör izniyle, tek ağır koşu):** `docker compose -p ffcore-18 --env-file .env.test --env-file tests/e2e/scenarios/e2e.env --profile test --profile qdrant` (18-kosu-2 biçimi), kabukta `FFCORE_VERSION=0.0.0-main BACKEND_PORT=18190 FRONTEND_PORT=13190 FS_SOURCES_HOST_DIR=./eval/results/18k3-sources NER_MODEL=… NER_REVISION=…` (değerler `docs/onyuz.md`), parolalar yalnız kabukta. İmaj kurma yok (main imajları `0.0.0-main`; tools kodu `/work`'ten okur).

| Adım | Tahmini süre |
|---|---|
| disk + imaj denetimi, YIGIN-AC | 2 dk |
| NER ağırlığı ağsız kopya (`ffcore_model_cache` → `ffcore-18_model_cache`) | 2 dk |
| `up -d --wait` | 2 dk |
| `make seed` ×2 (ikincisi `created 0, uploaded 0`) | 3 dk |
| `make e2e` tam tablo (eski 86 + ~45 yeni) | 6-8 dk |
| hata olursa teşhis + yeniden koşu (en çok 2) | 0-20 dk |
| `make eval MODEL=fake-llm APPROVE_SQL=1` (hat kanıtı) | 1 dk |
| `down -v`, konteyner/volume 0, YIGIN-KAPA | 1 dk |

Toplam yığın süresi ~20 dk (hatasız), en çok ~45 dk. Kanıt `state/evidence/18k3-{disk,ner-copy,up,seed,e2e,eval,down}.log` (tee), F tablosu `eval/results/e2e-<stamp>.md` (içeriği bu dosyaya kopyalanır).

## 5. NOT_RUN listesi (gerekçeli)

- F1-F3, F11 talimata uymama, F13 v2 + tarih, F6 özet, F7 konuşmadan çıkarım: **gerçek model** (PayCore S1 / llmaas; fake-llm "hello").
- F5 sınav kalitesi (skorun anlamı): gerçek model; kapı mekanizması fake-llm ile koşar.
- F8: **paket 15 yok**.
- F11 injection sınıflandırıcısı: **08 tam teslim etmedi** (`docs/guardrail.md:302`); olumsuz `422 rule_type_unsupported` koşar.
- F12 servis durdurma satırları: compose düzeyi koşucu (18-kosu-2 ile aynı).
- DS-NR, 17 #5 gerçek dizin: PENDING_ENV (kullanıcı ortamı).
- 17 #4 e2e: ayrı yapılandırmalı yığın gerekir (INT kanıtı var).
- Playwright ve test-int satırları yeniden koşulmaz: gate-1632 atfı (ürün kodu aynı, bölüm 0).
- airgap profili: sunucu koşusu kullanıcıda.

## 6. Açık sorular (koordinatöre)

**S1 · F6 "maddeye atıf / iki sürüm farkı" ve F13 "sürüm farkı" 04b kabulünde yok.** plan/18 F6 ve F13 satırları 04b'ye "iki sürüm farkı" kabulü bağlıyor; plan/04 04b kabul kriterleri bunu içermiyor, ürün kodunda fark/karşılaştırma ucu yok (DOC-19 çelişkisi).
- **A (Önerilen):** maddeye atıf breadcrumb/`sources` düzeyinde test edilir (f6_1, f6_2); "iki sürüm farkı" ve "uzun belge özeti" `NOT_RUN: özellik teslim edilmedi (04b brief'inde yok)` gerekçesiyle; koordinatör `DRIFT-` kaydı açar ve plan/18 F6/F13 satırını düzeltir ya da kararı kullanıcıya götürür. Etki: sahte "geçti" yok, açık nokta görünür kalır.
- B: F13'teki v1/v2 sürüm sıralaması (`f13_3`) "fark" kanıtı sayılır. Etki: kabul metnini esnetir; ARCH-13'e aykırı (sıralama ≠ fark).
- C: F6 ve F13 fark kalemleri 18-koşu-3 kapsamından çıkarılır, satır "planlı" kalır. Etki: maddeye atıf kanıtı da ertelenir.

**S2 · DS ve 17 testlerinin F tablosundaki yeri.** `ftable.py` yalnız `test_18_f<N>_` adlarını F satırına koyar; DS/17 testleri "Other"a düşer.
- **A (Önerilen):** `ftable.py`'ye iki satır: `DS` (`test_18_ds<N>_`) ve `ID` (`test_18_id<N>_`), `test_13b_ftable.py`'ye birim testi. Etki: küçük test kodu değişikliği; tablo tek bakışta 16/17'yi gösterir.
- B: DS testleri 16.md'nin dediği F satırlarına (DS-1→F1, DS-2→F10, DS-6→F13, DS-7→F11), 17 testleri F10'a adlandırılır. Etki: ftable değişmez ama DS-3/4/5 ve 17 satırları zorla yerleşir, satır anlamı bulanıklaşır.
- C: DS/17 ayrı pytest dosyası, F tablosu dışı; sonuç yalnız bu dosyada. Etki: `make e2e` tablosu eksik kalır.

**S3 · 17'nin yalnız ekranla kanıtlanabilen boşlukları (#9 iki sekme, #13 "Never", #21 "Not run yet", #22 klavye kaydırma, #28 17 ekranlarının hata durumları, #29 TR değer denetimi, #30 klavye/odak).** Playwright koşusu e2e servisi ve `next build` (~5 dk) ister; ayrı ağır adım.
- **A (Önerilen):** tek yeni spec `frontend/tests/e2e/test_18_17_keyboard_states.spec.ts` (#22, #28, #30; #29 için 17 ad alanlarında `tr` değeri `en`'e eşit anahtar listesi Vitest olarak), yalnız bu spec + `test_17_*` hedefli koşu aynı `ffcore-18` yığınında `--profile e2e` ile (+10-15 dk). #9, #13, #21 INT/VT kanıtıyla "kısmi" yazılır. Etki: ekran boşlukları kapanır, yığın süresi ~35 dk'ya çıkar.
- B: bu kalemler `NOT_RUN: elle keşif koşusu` olarak bırakılır, kullanıcıya kontrol listesi verilir. Etki: yığın kısa, ekran erişilebilirliği kanıtsız.
- C: tam Playwright (227 + yeni) yeniden. Etki: +16 dk ve ağır yük, gate-1632'nin tekrarı.

**S4 · tam yığın izni ve zamanı.** YIGIN-AC için koordinatör izni; kullanıcı yığınları kapalı olmalı, aynı anda başka ağır koşu yok. Docker şu an kapalı. Soru seçeneksiz: uygun pencereyi bildirin.

## Felsefe kontrolü

1. ARCH-07: yalnız test kodu; çekirdeğe ekleme yok. 2. ARCH-09: kota/sınav/hafıza/kaynak ürünün kendi uçlarıyla; paralel test altyapısı yok (mevcut `conftest`, `ftable`, fake-llm modları). 3. ARCH-06/10: bayat iki skip gerçek teste döner; koşulamayan her kalem gerekçeli NOT_RUN; eşik değişmez, test gevşetilmez.
