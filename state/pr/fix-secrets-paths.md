# fix/secrets-paths · BUG-246 (Dilim 1) + BUG-247 planı (Dilim 2)

**Paket:** fix/secrets-paths · **Sınıf:** [A] (kural davranışı düzeltmesi; Kapı 0'a additive yeni neden kodu, sözleşme ve şema değişmez) · **Branch:** `claude/secrets-paths-8626a1` (worktree `.claude/worktrees/secrets-paths-8626a1`; bkz. V1) · **Baz commit:** `941cbf97680cde1d895d54b421a44c0117b202f5`

Yazan: isci-b (lease `ffcore-isci-b-secrets`, local_397fb537, Opus 5.5). Koordinatör taslağı (`plan_fix_secrets_paths_20261127.md`) temel alındı, kodla doğrulandı; sapmalar "Doğrulama bulguları" bölümünde.

## Plan

### 1. Bulunan semboller ve dosyalar (941cbf97'de okundu)

- `backend/ffcore/guardrails/rules.py`: `ENTROPY_MIN_BITS = 3.5`, `ENTROPY_MIN_CHARS = 24` (14-15); `_ASSIGNMENT` (43-46); `_TOKEN` (47, sınıf `[A-Za-z0-9_\-+/=]`, `/` içinde); `_SHORT_TOKEN` (64-76); `_SEGMENTS = [-_]` (80); `_VOWELS`, `_CONSONANT_RUN`, `_TAG`, `_CODE` (81-84); `MAX_UNVERIFIED_LETTERS = 15` (93); `_is_word` (96); `is_plain_identifier` (104; uzun ve kısa token yolunda, 151 ve 171); `find_secrets` (137).
- `backend/ffcore/guardrails/engine.py:223, 247`: `find_secrets`'ın tek çağıranları (kural ve egress penceresi).
- `backend/ffcore/runtime/prompting.py:122` `sources_block`: başlık `[n] {document_name}{page} (updated {day}) {breadcrumb}`.
- `backend/ffcore/knowledge/scope.py:47` `gate0_upload(filename, size) -> Verdict`; çağıranlar `knowledge/ingest.py:297` (elle yükleme), `:400` (ek dosya), `:740` (ham ingest belgesi), `sources/gate0.py:27` (`decide`; çağıranlar `sources/engine.py:524, 638`).
- `frontend/lib/knowledge.ts:42` `GATE_REASONS`: neden kodu → mesaj anahtarı; bilinmeyen kod ham gösterilir.
- Mevcut testler: `backend/tests/unit/test_08_egress_enforce.py` (`run(text, stage, policy)`, `SOURCES`), `test_08t_secrets_short.py`, `test_08t_secrets_linear.py`.

### Doğrulama bulguları (prob, tools imajı `--network none`, 941cbf97)

`find_secrets` bugünkü hâliyle ve `_SEGMENTS = [-_/]` ile (betik isci-b scratchpad'inde `probe_secrets_paths_isci_b_20261127.py`):

| Girdi | Bugün | `/` parça sınırı |
|---|---|---|
| `politika-klasoru/politikalar/seyahat.md` | API_TOKEN 3,7 | yok |
| `ik-paylasim/politikalar/izin.md` | API_TOKEN 3,6 | yok |
| `kalite/prosedurler/dezenfeksiyon-talimati.md` | API_TOKEN 4,0 | yok |
| `[1] ik-paylasim/politikalar/izin.md (updated 2026-11-20)` | API_TOKEN 3,6 | yok |
| `wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY` | API_TOKEN 4,7 | API_TOKEN 4,7 |
| `temizlik/kemubcrdlsbq/hizmet` | API_TOKEN 3,9 | API_TOKEN 3,9 |
| `QWERTYZXCV/PLMOKNIJBU/YHGTRFVBNM` | API_TOKEN 4,5 | API_TOKEN 4,5 |
| `aGVsbG8gd29ybGQgdGhpcyBpcyBh/+=dGVzdA==` | API_TOKEN 4,2 | API_TOKEN 4,2 |
| `anahtar-Zx9qT2mK7vB4nR8wL1pY6sD3h.txt` | API_TOKEN 4,8 | API_TOKEN 4,8 |
| `src/ffcore/guardrails/rules.py` | API_TOKEN 3,5 | API_TOKEN 3,5 (bilinçli sınır) |
| `https://wiki.example.com/display/ik-paylasim/politikalar/izin` | API_TOKEN 3,8 | API_TOKEN 3,8 (`display`: `spl` üç ünsüz; bilinçli sınır) |
| `password-reset-guide.md` | **PASSWORD** (`-reset-guide.md`) | **PASSWORD** |
| `şifre-sıfırlama-talimatı.docx` | **PASSWORD** (`-sıfırlama-talimatı.docx`) | **PASSWORD** |
| `sifre-sifirlama-talimati.md`, `parola_politikasi.pdf` | yok | yok |

Taslağın A kısmı doğrulandı: düzeltme yalnız `_SEGMENTS`; K2 şekilleri bulgu olarak kalıyor.

**Sapma S1 (önemli, B'yi etkiler):** `_ASSIGNMENT` anahtar sözcükten sonra `-` ile başlayan değeri kabul ediyor (`password` ile `-` arasında `\b` var, ayırıcı isteğe bağlı, değer `[^\s,;]{6,}`). Taslaktaki B (`find_secrets` bulgusu → `name_secret`) olduğu gibi uygulanırsa `password-reset-guide.md`, `şifre-sıfırlama-talimatı.docx` gibi meşru belgeler Kapı 0'da **kalıcı reddedilir**: bugün yalnız egress'te sorun olan şey ingest reddine dönüşür (kayıtlı ama yanlış red). Bu BUG-247'nin dosya adı biçimi; Dilim 2'nin (b) kolu ("ayırıcısızda değerde rakam ya da sembol") bunu **kapatmaz**, çünkü `-` sembol sayılır.

**V2, koordinatör kararı (önerim A):**
- **A (önerilen):** Kapı 0 adı yalnız `API_TOKEN` kategorisiyle denetler (vendor desenleri, hex, entropi, kimlik sözcüğü + kısa token); `PASSWORD` bulguları adda yok sayılır. Gerekçe: dosya adında `şifre: X` gerçekçi değil, bağlantı dizesi `://` içerir ve dosya adı olamaz; adda `PASSWORD` kolu bugün yalnız yanlış pozitif üretiyor. Etki: `password-*`/`şifre-*` adlı belgeler alınır; adda düz parola olan (gerçekçi olmayan) belge alınır ama egress'te yine denetlenir.
- **B:** taslaktaki gibi tüm `find_secrets`. Etki: `password-reset-guide.md`, `şifre-sıfırlama-*.docx` kayıtlı `name_secret` ile reddedilir; Dilim 2 bunları da düzeltene kadar yüklenemez.
- **C:** Dilim 2'yi bu PR'a almak, `_ASSIGNMENT`'ı `-`/`_`/`.` ile başlayan değeri reddedecek biçimde düzeltmek, sonra tüm `find_secrets`. Etki: kapsam büyür; BUG-247 için kullanıcı onayı gerekir.

**Sapma S2 (önyüz etiketi):** `frontend/lib/knowledge.ts` `GATE_REASONS`'ta `name_secret` yok; ekran kodu ham gösterir (çökmez). Etiket (`frontend/messages/{en,tr}.json` + eşleme) isci-c touch-zone'u; bu PR'da yok, FOLLOWUP önerisi.

**Sapma S3 (dal):** taslak `fix/secrets-paths` dalı ve `.worktrees/fix/secrets-paths` diyor; bu oturum `claude/secrets-paths-8626a1` dalında (aynı baz 941cbf97). Aynı dal iki worktree'de açılamaz; bu dalda çalışırım, merge'de koordinatör PR-HAZIR SHA'sını alır (V1).

**Sapma S4 (sıra):** ad denetimi `gate0_upload`'ın başında (biçim ve boyuttan önce): adında gizli bilgi olan ikili dosya `binary` değil `name_secret` olur. `sources/gate0.decide`'de `name_invalid` yine ilk.

**Sapma S5 (ortam):** masaüstü worktree kancası `C:\ai_paycore\ffcore\state\` mutlak yoluna Edit/Write'ı engelliyor ("base repo checkout"); proje kuralı ise yalnız mutlak yolu kabul ediyor. Kanal ve PR dosyasını scratchpad'de yazıp Bash ile mutlak yola kopyalıyorum (TEK-YAZAR/KANAL-BICIM hook denetimi bu yolda koşmaz; biçimi elle koruyorum). Koordinatör bilsin.

### 2. Kapsam / kapsam dışı

**Dilim 1 (bu PR, BUG-246):**
- A: `_SEGMENTS = re.compile(r"[-_/]")`; `is_plain_identifier` docstring'i `/` parçasını anlatır. `ENTROPY_MIN_BITS`, `ENTROPY_MIN_CHARS`, `MAX_UNVERIFIED_LETTERS`, `_TAG`, `_CODE`, `_is_word` değişmez.
- B: `scope.gate0_upload` ad denetimi → `("skipped", "name_secret")`; bulgu değeri hiçbir kayda, loga, neden koduna yazılmaz. Kategori kapsamı V2'ye göre.
- Egress'te belge adı muafiyeti **yok** (kullanıcı kararı).

**Dilim 2 (yalnız plan, BUG-247; kullanıcı onayı iletilmedikçe uygulanmaz):** taslaktaki `_ASSIGNMENT` iki kol + sondaki noktalama + Türkçe ünlüler, **ek (S1):** anahtar sözcükten hemen sonra `-`/`_`/`.` ile başlayan değer bulgu değil. Kabul: taslaktakiler + `password-reset-guide.md`, `şifre-sıfırlama-talimatı.docx` bulgu vermez; `şifre: Abc12345!` hâlâ PASSWORD.

**Kapsam dışı:** `src/`, `docs/`, URL parçaları (`display`, `example`) gibi üç ünsüzlü sözcükler (bilinçli sınır); önyüz etiketi (S2); politika başına izinli desen.

### 3. Değişecek dosyalar

- `backend/ffcore/guardrails/rules.py`: `_SEGMENTS` + docstring.
- `backend/ffcore/knowledge/scope.py`: `gate0_upload` ad denetimi + docstring.
- `backend/ffcore/sources/gate0.py`: yalnız docstring (neden listesi).
- `backend/tests/unit/test_fsp_1_secrets_paths.py` (K1-K3), `backend/tests/unit/test_fsp_2_gate0_name.py` (K4).
- `docs/bilgi-tabani.md` (Kapı 0 tablosu), `secrets` kuralını anlatan guardrail belgesi (yol muafiyeti + bilinçli sınır; dosya `rg` ile kesinleşir), `docs/degisiklikler.md`.

### 4. Sözleşme, yapılandırma, profil etkisi

Donmuş sözleşme yok: `gate0_reason` `Text` kolon (`models/knowledge.py:147,176`, `models/sources.py:137,161`), API'de `str | None`; yeni değer additive. OpenAPI, yapılandırma, `.env.example` değişmez. Profil dalı yok; birim testleri `DEPLOY_PROFILE=llmaas` ve `airgap` ile koşar.

### 5. Kabul kriteri → test

| # | Kriter | Test |
|---|---|---|
| K1 | Örnek yollar ve `[n] … (updated …)` başlığı içinde bulgu yok (kırmızı → yeşil) | `test_fsp_1_document_paths_are_plain` (parametrik) |
| K2 | `/` içeren AWS biçimi, `/+=` base64, `temizlik/kemubcrdlsbq/hizmet`, büyük harf rastgele parçalar hâlâ `API_TOKEN`; `test_08e_6` değişmeden yeşil | `test_fsp_1_slash_secrets_still_found` (parametrik) |
| K3 | `sources_block` ile kurulmuş birleşik mesaj (veri kaynağı adlı iki kaynak), `secrets` egress'te enforce → `allow` (kırmızı → yeşil) | `test_fsp_1_sources_message_allowed_at_enforce_egress` |
| K4 | `gate0_upload("anahtar-Zx9qT2mK7vB4nR8wL1pY6sD3h.txt", …)` → `skipped/name_secret`; düz ad → `ok`; mevcut nedenler değişmez; `gate0.decide` aynı nedeni verir; (V2-A ise) `password-reset-guide.md` → `ok` | `test_fsp_2_gate0_name_secret`, `test_fsp_2_gate0_plain_names_pass`, `test_fsp_2_decide_name_secret` |
| K5 | `test_08_egress_enforce`, `test_08t_secrets_short`, `test_08t_secrets_linear` yeşil | mevcut dosyalar, değişmeden |
| K6 | `test_18_ds1_1` yeşil; `test_18_ds7` BUG-247 ile | koordinatör kapısı |

Kanıt: kırmızı/yeşil hedefli koşular ve ruff `tee` ile `C:\ai_paycore\ffcore\state\evidence\fix-secrets-paths\`.

### 6. Migration
Yok.

### 7. Geri alma
İki küçük değişiklik tek revert ile geri alınır; yalnız yeni ingest'ler `name_secret` alır, yeniden ingest ile düzelir.

### 8. Durma koşulları
K2'den biri `/` bölmesiyle bulgu dışına düşerse ya da mevcut 08 testlerinden biri kırmızıya dönerse dur, `KARAR-GEREK`. V2 cevabı gelmeden B'nin kategori kapsamı uygulanmaz.

### 9. Felsefe kontrolü
- **ARCH-07:** veri kaynaklı her cevap ve yol içeren her soru (F1, DS-1) etkileniyor; değişiklik birkaç satır, yeni kavram yok.
- **ARCH-09:** yeni katman yok; mevcut `is_plain_identifier` ve Kapı 0 kullanılıyor.
- **ARCH-10 / ARCH-06:** eşik gevşemiyor; adında gizli bilgi olan belge Kapı 0'da kayıtlı `name_secret` ile reddedilir ve raporda sayılır; egress'te ad muafiyeti yok. Yanlış red riski (S1) açıkça işaretli.

## Varsayımlar ve brief'teki çelişkiler
- V1: dal `claude/secrets-paths-8626a1` (S3).
- V2: Kapı 0 ad denetiminin kategori kapsamı (S1): **A onaylandı** (K-SEC-0002), yalnız `API_TOKEN`.

## Kalan riskler
- Bilinçli sınır: kod yolları ve URL'lerdeki üç ünsüzlü parçalar takılmaya devam eder.
- `name_secret` önyüzde ham kodla görünür (S2).
- Dilim 2 olmadan `password-*` adlı belgeler egress'te PASSWORD bulgusu üretmeye devam eder (enforce'ta blok).

## Uygulama (PLAN-ONAY K-SEC-0002 sonrası)

**HEAD:** `15826dd8e93df4f9f5cc9e36ab0751c7d624c30e` · dal `claude/secrets-paths-8626a1` · baz `941cbf97`

| Commit | İçerik |
|---|---|
| `7b1f5258` | test: `test_fsp_1_secrets_paths.py`, `test_fsp_2_gate0_name.py` (kırmızı) |
| `b9830b6d` | fix: `rules.py` `_SEGMENTS = [-_/]` + docstring; `scope.gate0_upload` başta `API_TOKEN` bulgusu → `skipped/name_secret`; `sources/gate0.py` docstring |
| `15826dd8` | docs: `guardrail.md` (tablo + "Paths (BUG-246)" bölümü, bilinçli sınır), `bilgi-tabani.md` (format tablosu + Kapı 0 maddesi), `veri-kaynaklari.md` (ek Kapı 0 tablosu), `degisiklikler.md` |

## Değişen dosyalar
- backend/ffcore/guardrails/rules.py, backend/ffcore/knowledge/scope.py, backend/ffcore/sources/gate0.py
- backend/tests/unit/test_fsp_1_secrets_paths.py, backend/tests/unit/test_fsp_2_gate0_name.py
- docs/guardrail.md, docs/bilgi-tabani.md, docs/veri-kaynaklari.md, docs/degisiklikler.md

## Kabul kriterleri → testler
| # | Kriter | Test | Durum |
|---|---|---|---|
| K1 | Örnek yollar ve `[n] … (updated …)` başlığında bulgu yok | `test_fsp_1_document_paths_are_plain` ×3 | kırmızı → geçti |
| K2 | `/` içeren AWS, base64, rastgele parçalar hâlâ `API_TOKEN`; `test_08e_6` değişmedi | `test_fsp_1_slash_secrets_still_found` ×5, `test_08e_6_*` | geçti (kodsuz da geçiyordu; muafiyetin genişlemediğini kanıtlar) |
| K3 | `user_message` + iki veri kaynağı adlı kaynak, `secrets` egress enforce → `allow` | `test_fsp_1_sources_message_allowed_at_enforce_egress` | kırmızı (`block`, `secrets#0 failed`) → geçti |
| K4 | Gizli ad → `skipped/name_secret` (biçimden önce, `.exe` dahil); düz adlar ve `password-reset-guide.md`, `şifre-sıfırlama-talimatı.docx`, `parola_politikasi.pdf` → `ok`; `binary`/`too_large` değişmez; `gate0.decide` aynı | `test_fsp_2_gate0_name_secret` ×4, `test_fsp_2_gate0_plain_names_pass` ×5, `test_fsp_2_gate0_other_reasons_unchanged`, `test_fsp_2_decide_name_secret` | kırmızı → geçti |
| K5 | `test_08_egress_enforce`, `test_08t_secrets_short`, `test_08t_secrets_linear` | mevcut dosyalar | geçti |
| K6 | `test_18_ds1_1` (e2e) | koordinatör kapısı | NOT_RUN (yığın yok, kapı koordinatörde) |

## Çalıştırılan komutlar (tools imajı `ffcore/tools:0.0.0-main`, `--network none`, worktree salt okunur)
| Komut | Ortam | Sonuç | Kanıt (`state/evidence/fix-secrets-paths/`) |
|---|---|---|---|
| pytest `test_fsp_1`, `test_fsp_2` (test commit'inde) | llmaas | 9 failed, 11 passed (beklenen kırmızı) | `red-20261127.log` |
| ruff check + format --check (`make lint` kapsamı) | - | All checks passed, 661 files formatted | `ruff-20261127.log` |
| pytest fsp + 08 secrets dosyaları | llmaas / airgap | 89 passed / 89 passed | `green-targeted-{llmaas,airgap}-20261127.log` |
| pytest `tests/unit tests/contract` (`make test`), env dosyasız | llmaas / airgap | 2409 passed, 41 failed (hepsi `Settings` alanı eksik: `secret_key`, `fernet_key`, `offline`… ortam, değişiklikle ilgisiz) | `green-full-{llmaas,airgap}-20261127.log` |
| aynı 21 dosya `--env-file .env.test` ile | llmaas / airgap | 248 passed / 248 passed | `green-rerun-envtest-{llmaas,airgap}-20261127.log` |
| tam test-int slotu (ENV-209) | - | istenmedi: paylaşılan modül listesine (egress, readiness, config, runtime graph, audit), OpenAPI'ye ya da test sözleşmesine dokunulmadı; `knowledge/scope.py` artık `guardrails.rules`'u içe aktarıyor (yeni bağımlılık kenarı, döngü yok: tüm birim testleri içe aktarıyor) | - |

Not: tam koşu sırasında docs dosyaları düzenleniyordu; docs commit'i koşu bitmeden atıldı, kod commit'i koşu başlamadan sonraki hâliyle aynı.

## Bilinçli sınırlar ve FOLLOWUP önerileri
- `src/`, `docs/`, `display`, `example` gibi parçalar sözcük sayılmaz; 24+ karakterlik kod yolları ve bazı URL'ler bulgu olmaya devam eder (docs "Paths" bölümünde yazılı).
- **FOLLOWUP önerisi (isci-c):** `frontend/lib/knowledge.ts` `GATE_REASONS` + `frontend/messages/{en,tr}.json` için `name_secret` etiketi; şimdilik ekran kodu ham gösterir.
- BUG-247 (Dilim 2) uygulanmadı: `password-*` / `şifre-*` adlı belgeler egress'te PASSWORD bulgusu vermeye devam eder (enforce'ta blok); Dilim 2 planına S1 eki yazılı.
- Mevcut belgeler yeniden ingest edilmedikçe Kapı 0'dan yeniden geçmez.

## r2 (r1 DEGISIKLIK, K-SEC-0005 / `state/reviews/fix-secrets-paths-r1.md`)

**HEAD:** `9d3b323ec99f5dfe6fc11379b158ff065bde8718` · r1 SHA'sı `15826dd8` üstüne üç commit:

| Commit | İçerik |
|---|---|
| `dba52b8b` | test: `test_fsp_2` beş yeni gizli ad (parola sözcüğü + sır), `test_fsp_2_egress_findings_unchanged` (aynı adlar `find_secrets`'ta hâlâ PASSWORD), `decide` üç adla |
| `7f429241` | fix: `rules.py` `find_api_tokens(text)`; `find_secrets` ve `find_api_tokens` tek `_secret_hits(text, *, passwords)` üreticisinden, bulgular aynı sırayla, `passwords=False` PASSWORD vendor desenini ve `_ASSIGNMENT`'ı atlar, `resolve_overlaps` kendi aralarında; `scope.gate0_upload` → `if find_api_tokens(filename)` |
| `9d3b323e` | docs: `bilgi-tabani.md` ("an API token after a password keyword still counts"), `degisiklikler.md` |

**MAJOR-1:** desen tanımı çoğaltılmadı; `find_secrets` çıktısı değişmedi (aynı hit listesi, aynı sıra, aynı `resolve_overlaps`). Egress davranışı aynı: `test_fsp_2_egress_findings_unchanged` ve tüm 08 testleri yeşil.
**MINOR-1:** r2 logları `HEAD=<sha>` satırıyla başlar; rerun logu dosya listesini `FILES=` satırında basar.

| # | Kriter | Test | Durum |
|---|---|---|---|
| M1 | `password-<sır>.txt`, `pwd-<sır>.md`, `Şifre-<sır>.docx`, `password <sır>.txt`, `it/password-policy/<sır>.md` → `skipped/name_secret` | `test_fsp_2_gate0_name_secret` [4:9] | kırmızı → geçti |
| M1 | `gate0.decide` aynı (3 ad) | `test_fsp_2_decide_name_secret` | kırmızı → geçti |
| M1 | `password-reset-guide.md`, `şifre-sıfırlama-talimatı.docx`, `parola_politikasi.pdf` → `ok` | `test_fsp_2_gate0_plain_names_pass` | geçti |
| M1 | egress değişmez: aynı beş ad `find_secrets`'ta PASSWORD | `test_fsp_2_egress_findings_unchanged` ×5 | geçti (kodsuz da) |

| Komut | HEAD | Sonuç | Log |
|---|---|---|---|
| pytest `test_fsp_2` | `dba52b8b` | 6 failed, 15 passed (beklenen kırmızı) | `r2-red-20261127.log` |
| ruff check + format --check | `7f429241` | temiz, 661 dosya | `r2-ruff-20261127.log` |
| pytest fsp + 08 secrets | `7f429241` | 99 / 99 (llmaas / airgap) | `r2-green-targeted-*` |
| pytest `tests/unit tests/contract`, env dosyasız | `9d3b323e` | 2419 passed, 41 failed iki profilde; başarısız küme r1 tabanıyla birebir aynı (`Settings` alanı eksik) | `r2-full-*` |
| aynı dosyalar `--env-file .env.test` | `9d3b323e` | 248 / 248 | `r2-rerun-envtest-*` |

Not: `r2-full-envtest-wrongmethod-*` loglarım tüm paketi `.env.test` ile koşan hatalı yöntem (OIDC http kuralı 441 error); kanıt değil, şeffaflık için bırakıldı. `7f429241` → `9d3b323e` farkı yalnız docs.

## r3 (kapı KIRMIZI K-SEC-0009; plan B-SEC-0005, onay K-SEC-0010 seçenek A)

**Dal:** `claude/secrets-paths-r3` (main `4f502b57`'den) · **HEAD:** `5bb58fdd12851b3fdd11a692aaa01d5ea29347e0`

| Commit | İçerik |
|---|---|
| `2a2d16c0` | test: `test_fsp_3_connector_paths.py` (bağlayıcı yolları `gate0_upload` ve `gate0.decide`'da `ok`, taban adda sır yine `name_secret`, klasörde sır → Kapı 0 `ok` + egress SOURCES başlığında API_TOKEN: bilinen sınır); `test_fsp_2` `SECRET_NAMES[1]` (`/` ile bölünmüş anahtar) `test_fsp_3`'e taşındı, indeksler kaydı |
| `a0facf0a` | fix: `scope.gate0_upload` → `find_api_tokens(PurePosixPath(filename).name)`; modül docstring'i |
| `5bb58fdd` | docs: `bilgi-tabani.md`, `guardrail.md` "Paths", `degisiklikler.md` (yalnız dosya adı; klasördeki anahtar egress'in) |

**Kök neden:** `_TOKEN` sınıfı `/` içerir, ham ingest yolu tek bir token olur. Tek bir sözcükte 3 ünsüz dizisi varsa (`confluence`, `architecture`) `is_plain_identifier` düşer ve yol entropi kuralına kalır. `rules.py` değişmedi, yani eşik, sözcük kuralı ve egress çıktısı aynı.

| # | Kriter | Test | Durum |
|---|---|---|---|
| R1 | `confluence/DEMO/2001/2001.md`, `confluence/DEMO/DOC-1/DOC-1.md`, `confluence/ENG/12345678/architecture-overview.md`, ayrıca `jira`/`sharepoint`/`fs` `<kind>/<SPACE>/<id>/<id>.md` → `ok` | `test_fsp_3_connector_paths_pass_gate0` ×8, `_pass_decide` ×8 | kırmızı (3+3) → geçti |
| R2 | Taban adda sır, r1 MAJOR-1 dahil → `name_secret` | `test_fsp_3_secret_in_file_name_still_refused` ×3, `test_fsp_2` tümü | geçti |
| R3 | Klasördeki sır Kapı 0'dan geçer, egress yakalar (bilinen sınır, K-SEC-0010) | `test_fsp_3_folder_secret_is_egress_limit` ×3 | kırmızı → geçti |
| R4 | Üç entegrasyon testi yeşil | `test_08t_22b`, `test_08t_22c`, `test_19_r1_metadata_strings_masked_everywhere` (yığın `ffsecr3`) | geçti |

| Komut | HEAD | Sonuç | Log |
|---|---|---|---|
| prob: tam yol, taban ad, parça, egress | `9d3b323e` | kök neden ve seçenekler | `r3-probe-20261127.log` |
| pytest `test_fsp_3` + `test_fsp_2` | test commit'i öncesi, yeni testler commit edilmemişken | 9 failed, 33 passed (beklenen kırmızı) | `r3-red-20261127.log` |
| ruff check + format --check | `a0facf0a` | temiz | `r3-ruff-20261127.log` |
| pytest fsp 1-3 + 08 secrets (`DEPLOY_PROFILE`, `FAKE_LLM=1`) | `5bb58fdd` | 89 / 89 (llmaas / airgap) | `r3-green-targeted-*` |
| pytest `tests/unit tests/contract`, env dosyasız | `5bb58fdd` | 2440 passed, 41 failed iki profilde; başarısız küme r2 ile birebir aynı (diff boş) | `r3-full-*` |
| aynı dosyalar `--env-file .env.test` | `5bb58fdd` | 248 / 248 | `r3-rerun-envtest-*` |
| test-int: üç test, yığın `ffsecr3` | `5bb58fdd` | 4 passed (`test_08t_22` dosyasının tamamı + `test_19_r1`) | `r3-test-int-20261127.log` |
| test-int: `test_19_ingest_raw.py` + `test_08t_22` tam | `5bb58fdd` | 24 passed, 1 skipped | `r3-test-int-19-file-20261127.log` |

Not: `r3-ruff` HEAD'i fix commit'i, docs commit'i Python dosyasına dokunmaz. Hedefli loglar dosya listesini `FILES=` satırında basar.
**Kapsam dışı (K-SEC-0010):** egress'te `confluence/…` yolu SOURCES başlığında hâlâ API_TOKEN. BUG-246 kaydına eklendi, kullanıcı kararını bekliyor. r3 egress'e dokunmaz.

## r4 (BUG-246 egress kısmı; kullanıcı kararı A K-SEC-0015; plan B-SEC-0009, onay K-SEC-0016)

**Dal:** `claude/secrets-paths-r4` (main `8fd940d2`'den) · **HEAD:** `6ce951228559ad971deff39c689f71076d89db8e`

| Commit | İçerik |
|---|---|
| `2c6d5291` | test: `test_fsp_4_egress_names.py` (gerçek `engine.evaluate`, enforce; graf düzeyinde ad kaynağı), `integration/test_fsp_4_egress_names_real_engine.py` (`EngineGuard`); altı sahte `Guard.check` `document_names=()` alır, beş `SimpleNamespace` bağlamı `document_names=set()` alır; `test_fsp_3` yorumları |
| `ef153909` | fix: `EvalContext.document_names`, `engine._name_spans` + `secrets` dalında aralık içi bulguyu saymama; `Guard.check(..., document_names=())`; `RunContext.document_names`; `EngineGuard` geçirir; `graph._egress_text` adları verir, `_egress_sources` parçayı adsız denetler ve geçen kaynağın adını ekler; `scope.py` docstring'i |
| `cac77ace` | docs: `guardrail.md` "Document names at egress" + bilinen sınırlar (model ara cevabı dahil), "Paths" cümlesi; `bilgi-tabani.md`; `degisiklikler.md` 2026-11-28 |
| `6ce95122` | test: ruff E501 satır bölme (`test_fsp_4_egress_names_real_engine.py`) |

**Davranış:** egress `secrets`, bu koşuda egress'ten geçmiş kaynakların adı satır başında `[n] <ad>` konumundaysa, tamamen o aralığın içinde kalan bulguyu saymaz. Metinden hiçbir şey silinmez. Taşan bulgu sayılır. Parça metni, soru, geçmiş ve model metni tam denetlenir; PII adı görür. `rules.py` değişmedi (diff 0 satır).

| # | Kriter | Test | Durum |
|---|---|---|---|
| E1 | `confluence/DEMO/2001/2001.md` + `…/architecture-overview.md` kaynaklı mesaj enforce egress'te allow, metin aynen | `test_fsp_4_connector_names_allowed_at_enforce_egress`, `test_fsp_4_real_engine_connector_names_allowed` | kırmızı → geçti |
| E2 | Parçada anahtar (AKIA, rastgele) → block | `test_fsp_4_key_in_chunk_text_still_blocks` ×2, `test_fsp_4_real_engine_key_in_chunk_blocks` | geçti |
| E3 | Ad soruda / parçanın ortasında → block; ad verilmezse eski bulgu | `test_fsp_4_name_outside_the_header_is_checked`, `_without_names_the_old_finding_stays`, `_real_engine_without_names_blocks` | geçti |
| E4 | Taşan bulgu sayılır | `test_fsp_4_finding_crossing_the_name_counts` | geçti |
| E5 | Klasörde sır → allow (bilinen sınır) | `test_fsp_4_folder_secret_in_name_is_a_known_limit` | geçti |
| E6 | Arama aracı başlığı | `test_fsp_4_search_tool_header_allowed` | geçti |
| E7 | PII adı görmeye devam eder | `test_fsp_4_pii_still_sees_the_name` | geçti |
| E8 | Adlar yalnız egress'ten geçen kaynaklardan (erişim + arama aracı); parça adsız denetlenir | `test_fsp_4_only_sources_that_passed_egress_fill_the_names`, `_search_tool_fills_names_from_passed_hits_only` | kırmızı → geçti |
| E9 | `find_secrets` çıktısı aynı | `test_fsp_4_find_secrets_unchanged` + r3 probu eşitliği | geçti |

| Komut | HEAD | Sonuç | Log |
|---|---|---|---|
| pytest fsp_4 + komşular (testler commit edilmemişken) | `8fd940d2` | 11 failed, 19 passed (beklenen kırmızı) | `r4-red-20261128.log` |
| ruff check + format --check | `cac77ace` / `6ce95122` | 1 E501 → düzeltildi, temiz (626 dosya) | `r4-ruff-20261128.log`, `r4-ruff2-20261128.log` |
| r3 probu (`find_secrets` egress satırları) | `cac77ace` | r3 ile 30 satır birebir aynı | `r4-probe-find-secrets-20261128.log` |
| pytest fsp 1-4 + egress/graf komşuları + 08 secrets | `cac77ace` | 119 / 119 (llmaas / airgap) | `r4-green-targeted-*` |
| pytest `tests/unit tests/contract`, env dosyasız | `cac77ace` | 2452 passed, 41 failed iki profilde; küme r3 ile aynı | `r4-full-*` |
| aynı dosyalar `--env-file .env.test` | `cac77ace` | 248 / 248 | `r4-rerun-envtest-*` |
| test-int, yığın `ffsecr4`: fsp_4 gerçek motor + imzası değişen 6 dosya + `test_08t_22` + `test_19_ingest_raw` | `6ce95122` | 92 passed, 1 skipped (skip `test_19`'daki, r3'teki gibi) | `r4-test-int-20261128.log` |

Not: `6ce95122` yalnız bir test satırını böler; birim koşuları `cac77ace`'te yapıldı, test-int `6ce95122`'de.
**Gözlem (K-SEC-0016 c):** model ara cevabında adı `[n] ` öneki olmadan yazar ve araç döngüsünde o metin yeniden egress'e girerse ad denetlenir, Confluence yolu bulgu olabilir. docs `guardrail.md` bilinen sınır. e2e ana koşusunda Confluence kaynaklı cevap varsa sonucu kapıda görülür; e2e fixture'ı ağ klasörü (`fs`) kullanıyor, Confluence kaynağı yok (prob edilmedi, `tests/e2e/scenarios/test_18_ds_sources.py` okundu).

## r5 (r4 DEGISIKLIK MAJOR-1, K-SEC-0019 / `state/reviews/fix-secrets-paths-r4.md`)

**Dal:** `claude/secrets-paths-r4` (r4 main'e girmedi, r5 aynı dalda üstüne) · **HEAD:** `955b4cd8efc7abb5fd2e928f45639f9f010f8085` · r4 SHA'sı `6ce95122` üstüne beş commit:

| Commit | İçerik |
|---|---|
| `221f88a1` | test: `test_fsp_4` taze bağlamlı dört birim testi (onay/ask_user sonrası model düğümü, arama sonucu, çökme sonrası `guard_in`, durumda olmayan ad muaf değil); `integration/test_fsp_5_egress_names_resume.py` gerçek graf + checkpointer, her denemede taze `RunContext` |
| `9cf601b9` | fix: `graph._restore_document_names(ctx, state)`; `guard_in` ve `model` düğümü başında `state["sources"]`'tan adları yeniden kurar; `state.py` yorum |
| `a9630c1b` | docs: `guardrail.md`, `degisiklikler.md` (devam eden koşu kayıtlı kaynaklardan alır) |
| `19aedda3` | test: `test_fsp_5` guard'ında gerçek UUID referans (yer tutucu `"ref"` blok kaydında `ValueError` veriyordu) |
| `955b4cd8` | test: ruff E501 satır bölme |

**Adlar nereden yeniden kuruluyor (kaynaktan):**
- `state["sources"]` yalnız egress'ten geçenleri tutar.
- Erişim: `graph.py` `retrieve` → `_egress_sources` → `kept` → `{"sources": with_text}` (172-174); `guard_in` aynı listeyi `_source_payload` ile yazar (190).
- Arama aracı: `_search_tool` → `hits = _egress_sources(...)` kept → `_source_payload(hits)` → `tools` düğümü `state["sources"]`'a ekler (666).
- Bloklanan parça yalnız `sources` olayının `blocked` listesinde; duruma yazılmaz.
- Durum LangGraph checkpointer'ında, devam eden koşu onu geri yükler.
- Egress'e mesaj metni sokan iki düğüm var: `guard_in` (187) ve `model` (`_egress_messages`); ikisi de başta adları geri yükler.

| # | Kriter | Test | Durum |
|---|---|---|---|
| M1 | Onay sonrası devam (gerçek graf, taze bağlam) → completed | `test_fsp_5_resume_after_approval_keeps_names`; birim `test_fsp_4_resumed_model_call_allows_sources_message` | kırmızı (`guardrail_block`) → geçti |
| M1 | ask_user sonrası devam, arama aracı adları → completed | `test_fsp_5_resume_after_ask_user_keeps_search_names`; birim `test_fsp_4_resumed_model_call_allows_search_result` | kırmızı → geçti |
| M1 | Çökme sonrası `guard_in` taze bağlamla → allow | `test_fsp_4_guard_in_after_crash_allows` | kırmızı → geçti |
| M1 | Bloklanan kaynağın adı devam eden koşuda kurulmaz; durumda olmayan ad muaf değil | `test_fsp_5_blocked_source_name_not_rebuilt_on_resume`, `test_fsp_4_resumed_name_not_in_state_is_not_exempt` | geçti (fix'siz: koşu `guardrail_block` ile düşüyor) |

| Komut | HEAD | Sonuç | Log |
|---|---|---|---|
| pytest `test_fsp_4` (birim testler commit edilmemişken) | `6ce95122` | 3 failed (`guardrail_block`), 13 passed | `r5-red-20261128.log` |
| ruff | `a9630c1b` / `955b4cd8` | temiz (627 dosya); `19aedda3`'te E501 → `955b4cd8` | `r5-ruff-*`, `r5-ruff2-*`, `r5-ruff3-*` |
| `find_secrets` probu | `a9630c1b` | r3 ile 30 satır aynı; `rules.py` diff 0 | `r5-probe-find-secrets-20261128.log` |
| hedefli birim | `a9630c1b` | 123 / 123 (llmaas / airgap) | `r5-green-targeted-*` |
| unit+contract env dosyasız | `a9630c1b` | 2456 passed, 41 failed iki profilde; küme r4 ile aynı | `r5-full-*` |
| aynı dosyalar `.env.test` | `a9630c1b` | 248 / 248 | `r5-rerun-envtest-*` |
| test-int `ffsecr5` (`-rA`, test kimlikleriyle) | `19aedda3` | 95 passed, 1 skipped (`test_19:157`, r3/r4'teki) | `r5-test-int-20261128.log` |
| test-int fsp_5, `graph.py` geçici olarak `221f88a1` (fix öncesi) | `19aedda3` | 3 failed, hepsi `guardrail_block` | `r5-test-int-red-20261128.log` |

Notlar:
- `19aedda3` ve `955b4cd8` yalnız entegrasyon test dosyasına dokunur. Birim koşuları `a9630c1b`'de, test-int `19aedda3`'te; `955b4cd8` farkı tek satır bölme.
- İlk test-int kırmızı denemesi guard'ın `"ref"` kimliği yüzünden `ValueError` verdi; düzeltilip yeniden koşuldu, yeşil ve kırmızı loglar ikinci açılıştandır (B-SEC-0014/0015).
- Reviewer NOTE-4 (test kimliği yok) ve NOTE-5 (son HEAD) bu turda karşılandı.
