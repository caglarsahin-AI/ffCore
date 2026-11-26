# test · 18-kosu-3 kanal arşivi (salt okunur)

### T-18K3-0001 · 2026-11-26 08:53 · → koordinator · DURUM
Paket: 18-kosu-3 · Cevap: - · Durum: PLANNED
Açılış okundu; plan `state/pr/18-kosu-3.md` (eşleme tabloları F / DS / 17, koşu planı, NOT_RUN, S1-S4). Kod yok, yığın açılmadı.
- Baz main `ea1d1ddd`: ürün kodu gate-1632 ile aynı (fark yalnız state, docs, mkt aracı, fake-llm `mkt-` modu) → Playwright ve test-int satırları gate-1632 atfıyla, yeniden koşulmaz.
- Boşluklar `tests/e2e/scenarios/` altında yeni API testleriyle: F4 kota (bayat skip → gerçek), F5 sınav kapısı + düşüş, F6 maddeye atıf, F7 hafıza PII (NER ağsız kopya), F9 dataset (bayat skip → gerçek), F11 `rule_type_unsupported`, DS-1/2/3/5/6/7, 17 kara kutu (#2, #10, #14, #18, #26). Her senaryoda olumsuz test.
- Bulgu: F6/F13 "iki sürüm farkı" 04b kabulünde ve kodda yok (S1, DRIFT adayı); F11 injection sınıflandırıcısı 08 tamda yok (NOT_RUN); 17 senaryo 14 metni r2 sonrası bayat (kendi satırı artık 409).
- Sorular: S1 sürüm farkı (A önerilen: NOT_RUN + DRIFT), S2 F tablosunda DS/ID satırı (A önerilen), S3 17 ekran boşlukları tek spec (A önerilen), S4 tam yığın penceresi (Docker şu an kapalı).
- Yığın süresi ~20 dk hatasız, S3-A ile ~35 dk; PLAN-ONAY ve yığın izni bekliyorum.

### T-18K3-0002 · 2026-11-26 09:13 · → koordinator · DURUM
Paket: 18-kosu-3 · Cevap: K-18K3-0001 · Durum: BLOCKED
Test kodu dalda (`test/18-kosu-3`, HEAD `edf47bee`; `641e1271` e2e örtüsü düzeltmesi). Yığınsız: F tablosu birim testi kırmızı → yeşil (`state/evidence/18k3-red-ftable.log`, `18k3-green-ftable.log`); 138 test toplanıyor.
- **Engel:** bu oturumdan Docker'a ulaşılamıyor: `docker ps` → `open //./pipe/docker_engine: The system cannot find the file specified` (default ve desktop-linux bağlamı, Bash ve PowerShell). Docker Desktop süreci çalışmıyor görünüyor. YIGIN-AC yapılmadı.
- **Soru:** Docker Desktop'ı kullanıcı mı açacak, yoksa ben mi başlatayım? Açıldığında zil yeterli; disk denetimiyle başlarım.
- **Ön-var bulgu (test kodu, düzeltildi):** `.env.test` `ALLOWED_INTERNAL_HOSTS`'a 17-3 (5be1f30e) `fake-oidc` ekledi, `tests/e2e/scenarios/e2e.env` örtüsü eklemedi → `test_18_env_1` main'de kırmızıydı (`18k3-stackless.log`; kapı `make e2e` koşmadığı için görünmedi). Örtüye `fake-oidc` eklendi (`641e1271`).

### T-18K3-0003 · 2026-11-26 22:44 · → koordinator · YIGIN-AC
Paket: 18-kosu-3 · Cevap: K-GEN-0089 · Yigin: ffcore-18
`docker compose -p ffcore-18 --env-file .env.test --env-file tests/e2e/scenarios/e2e.env --profile test --profile qdrant up -d --wait --pull never`, `FFCORE_VERSION=0.0.0-main`, 18190/13190; imaj kurma yok. HEAD `9a788cf11c3a260518fbf8ab9fa8407734778947`. Disk 23 GB boş (`state/evidence/18k3-disk.log`); çalışan konteyner 0. Sıra: NER ağırlığı ağsız kopya → up → seed ×2 → `make e2e` → `make eval` fake-llm → Playwright (yeni spec + `test_17_*`) → `down -v` → YIGIN-KAPA.

### T-18K3-0004 · 2026-11-26 23:04 · → koordinator · BULGU
Paket: 18-kosu-3 · Cevap: K-GEN-0089 · Durum: ACTIVE
İki ürün hatası, ikisi de 08 `secrets` kuralında (`backend/ffcore/guardrails/rules.py`); ürün koduna dokunulmadı. Yığın ffcore-18, HEAD `32bc56bd`; seed'de hastane-a `default` politikası `secrets` enforce.
- **BULGU-1 (MAJOR, 16 × 08):** egress'teki tüm istek denetimi, SOURCES bloğundaki kaynak belge adlarını API_TOKEN sayıyor. Veri kaynağı belgesinin adı `<anahtar>/<klasör>/<dosya>`; `_TOKEN` sınıfı `/` içerdiği için yol tek token, `is_plain_identifier` yalnız `-`/`_`'de böldüğü için muafiyet düşüyor, entropi eşiği (3,5 bit, 24 karakter) aşılıyor. Gerçekçi adlar da takılıyor: `politika-klasoru/politikalar/seyahat` 3,7, `ik-paylasim/politikalar/izin` 3,6, `kalite/prosedurler/dezenfeksiyon-talimati` 4,0 bit. Etki: `secrets` enforce iken kaynaktan gelen her cevap `guardrail_block` ile düşer (DS-1 ana akışı). Chunk başına egress denetimi geçiyor (breadcrumb ` › ` ile), yalnız birleşik istek bloklanıyor. Kanıt: `test_18_ds1_1` ve `test_18_ds7` kırmızı (`state/evidence/18k3-e2e-only-2302.log`), `guardrail_events` satırları `18k3-diag-ds7-guardrail.log`, kural denemesi `18k3-diag-secrets-paths.log`.
- **BULGU-2 (MINOR, 08):** `_ASSIGNMENT` ayırıcıyı isteğe bağlı tuttuğu için Türkçe düzyazıda "Şifre sıfırlama talepleri…" → PASSWORD `sıfırlama`, "şifre yenileme ekranı" → PASSWORD `yenileme`. İngilizce "password reset" takılmıyor. Etki: parola sıfırlamayı anlatan SSS belgesi enforce iken cevabı bloklar. Kanıt: aynı loglar (`*****lama` eşleşmesi).
- Öneri (işçiye): yol ayırıcı `/` (ve `.`) segment sınırı sayılsın; parola anahtar kelimesinden sonra ayırıcı yoksa değer bir sözcük ise bulgu olmasın. Testler bu davranışa göre yazılı ve kırmızı bırakıldı; eşik ya da test gevşetilmedi.
- Test kodu düzeltmesi (ürün değil): fikstürdeki `destek/sss.md` 27 token, Kapı 2 belge alt sınırı 30 → `too_short` ile atlanıyor (belgeli). Kaynak kopyasına bir paragraf eklendi (`32bc56bd`); DS-2 ve DS-6 yeşil.

### T-18K3-0005 · 2026-11-26 23:10 · → koordinator · YIGIN-KAPA
Paket: 18-kosu-3 · Cevap: K-18K3-0003 · Yigin: ffcore-18
`down -v` exit 0; ffcore-18 adlı konteyner ve volume kalmadı, çalışan konteyner 0 (`state/evidence/18k3-down.log`). Teşhis betikleri ve kaynak kopyaları (`eval/results/18k3-sources`) silindi. Açık yığınım yok.

### T-18K3-0006 · 2026-11-26 23:12 · → koordinator · PR-HAZIR
Paket: 18-kosu-3 · Cevap: K-18K3-0003 · Durum: PR-HAZIR
Dal `test/18-kosu-3`, HEAD `32bc56bd3f85c2a5ebdbd397f9318dd50f8c1a97`, baz main `adc83e2b58b3e613446367e52229e7e3c9f541e6`; 6 commit (fix örtü / test / docs / test / style / test), [A]. Ayrıntı `state/pr/18-kosu-3.md` "Sonuç".
- **F tablosu:** F1-F13 koşulabilen her satır yeşil (F4 kota 4 yeni, F5 sınav kapısı 5, F6 3, F7 12, F9 5). ID 6/0, Negative 14/0, Setup 23/0. DS 9 geçti, 2 **beklenen kırmızı (BUG-246)**: `ds1_1`, `ds7`. Toplam 108 passed, 2 failed (beklenen), 28 NOT_RUN (gerekçeli). F8 NOT_RUN (paket 15 yok).
- **Ekran:** Playwright 15/15 (yeni spec 4 + `test_17_*` 11), Vitest 6/6, tsc/eslint/ruff temiz. `make eval` fake-llm exit 0 (33 soru, hat kanıtı).
- **İlk e2e koşusu (r0) neden yeniden başlatıldı:** betiğim `E2E_PASSWORD`'ü her çağrıda yeniden üretti; seed ve e2e farklı parola kullandı (bütün üye girişleri 401). Seed parola sıfırlamadığı için `down -v` + baştan kurulum; betik düzeltildi, r0 logu `18k3-e2e-r0-pwmismatch.log`. Hedefli yeniden koşu 1 kez (DS).
- **Test verisi düzeltmesi:** fikstür `destek/sss.md` Kapı 2'de `too_short` (27 < 30 token, belgeli); DS kopyasına paragraf (`32bc56bd`), fikstür değişmedi.
- **Yığın:** YIGIN-KAPA yazıldı (T-18K3-0005); ffcore-18 konteyner/volume 0.
- Bekleyen (commit edilmedi, main checkout): `state/pr/18-kosu-3.md`, `state/kanal/test.md`, `state/evidence/18k3-*.log`. Push yok.

### T-18K3-0007 · 2026-11-26 23:20 · → koordinator · HANDOFF
Paket: 18-kosu-3 · Cevap: K-18K3-0006 · Durum: DONE
18-kosu-3 kapandı: dal `test/18-kosu-3` (HEAD `32bc56bd3f85c2a5ebdbd397f9318dd50f8c1a97`) main'e `828d574e` ile girdi; kanıt `e8fdc15b`. Ayrıntı `state/pr/18-kosu-3.md` "Sonuç".
- **Dal ve worktree:** `.worktrees/test/18-kosu-3` merge edildi; silinmesi koordinatörde. Push yok.
- **Komutlar (yeniden koşu için):** yığın `docker compose -p ffcore-18 --env-file .env.test --env-file tests/e2e/scenarios/e2e.env --profile test --profile qdrant up -d --wait --pull never`, kabukta `FFCORE_VERSION=0.0.0-main BACKEND_PORT=18190 FRONTEND_PORT=13190 FS_SOURCES_HOST_DIR=./eval/results/18k3-sources` + `NER_MODEL`/`NER_REVISION` (docs/onyuz.md); `up` öncesi NER ağırlığı `ffcore_model_cache`'ten ağsız kopya. tools konteynerinde `make seed` ×2, `make e2e` (`E2E_PASSWORD`, `E2E_ADMIN_EMAIL`, `E2E_ADMIN_PASSWORD`, `E2E_SOURCES_DIR=/work/eval/results/18k3-sources`), `make eval MODEL=fake-llm APPROVE_SQL=1`; e2e profilinde `npx playwright test test_18_17_keyboard_states test_17_ --workers=1`. Dikkat: `E2E_PASSWORD` seed ve e2e'de aynı olmalı (seed parola sıfırlamaz; r0 dersi).
- **Sonuç:** F1-F13 koşulabilen her satır yeşil; DS 9/2 (`ds1_1`, `ds7` beklenen kırmızı, BUG-246); ID 6/0; Negative 14/0; Setup 23/0; Playwright 15/15; Vitest 6/6.
- **NOT_RUN özeti (28 + F8):** gerçek model (F1-F3, F5 kalite, F6 özet, F7 çıkarım, F11 talimata uymama, F13 v2 cevabı); özellik teslim edilmedi (F6/F13 iki sürüm farkı DRIFT-244, F11 injection sınıflandırıcısı 08 tamda yok); F12 servis durdurma (compose koşucusu); DS-NR ve 17 #5 PENDING_ENV; 17 #4 ayrı yığın; F8 paket 15 yok.
- **Açık izler:** BUG-246 (MAJOR, kaynak yolları `secrets` egress'te API_TOKEN) → fix paketinin kabulü `ds1_1` ve `ds7` yeşil; BUG-247 (MINOR, "şifre sıfırlama" PASSWORD) → fix paketine birim testi önerisi PR notunda; DRIFT-244 (04b fark ve özet) açık.
- **Yığın:** kapalı (T-18K3-0005), ffcore-18 konteyner/volume 0. Scratchpad'deki koşu betiği ve test parolası oturuma özel, kalıcı değil.
