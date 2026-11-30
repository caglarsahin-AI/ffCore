# fix/247-assignment · BUG-247 (`_ASSIGNMENT` ayırıcısız düzyazı)

**Paket:** fix/247-assignment · **Sınıf:** [A] (kural davranışı düzeltmesi; sözleşme, şema, yapılandırma değişmez) · **Branch:** `claude/fix-247-assignment-6ce196` (masaüstü worktree `.claude/worktrees/fix-247-assignment-6ce196`; GOREV'deki `fix/247-assignment` yerine) · **Baz commit:** `b6e9ba94c481f5492d812d87982ef4b6c3479714`

Yazan: isci-b (lease `ffcore-isci-b-247`, local_a176f250, Opus 5.5). Temel: `state/pr/fix-secrets-paths.md` "Dilim 2" + S1, koordinatör taslağı `plan_fix_secrets_paths_20261127.md` "Dilim 2", GOREV K-247-0001. Kod b6e9ba94'te okundu; prob `py -3.12` yerel (yalnız `rules.py`, ağsız), betikler isci-b scratchpad'inde `probe_247_20261130.py`, `probe_247_rule_20261130.py`.

## Plan

### 1. Bulunan semboller ve dosyalar

- `backend/ffcore/guardrails/rules.py:43-46` `_ASSIGNMENT`: `(?i)\b(?:password|passwd|pwd|şifre(?:m|si|niz)?|parola(?:m|sı)?)\b(?:\s*(?:[:=]|is))?\s*(?P<value>[^\s,;]{6,})`; ayırıcı isteğe bağlı, değer her zaman bulgu.
- `rules.py:155-159` `_secret_hits(..., passwords=True)`: `_ASSIGNMENT` yalnız `passwords=True` iken; `find_api_tokens` (`passwords=False`, Kapı 0) bu koldan geçmez → Kapı 0 yapısal olarak etkilenmez.
- `backend/tests/unit/test_08t_secrets_linear.py:21-24` `OLD_ASSIGNMENT` (iki `\s*`'lı eski biçim) ve `:102` aynı span eşitliği (3000 rastgele örnek).
- `backend/tests/unit/test_fsp_2_gate0_name.py:59-63` `test_fsp_2_egress_findings_unchanged`: `password-Zx9q…txt`, `Şifre-Zx9q…docx`, `it/password-policy/Zx9q…md` gibi adlarda `find_secrets` → `["PASSWORD"]` bekler; yeni kural bunları korur (prob).
- `backend/tests/unit/test_08_engine.py:165, 344` `Geçici şifre: Bahar6531!` (ayırıcılı; değişmez).
- `tests/e2e/scenarios/test_18_ds_sources.py:31` `SSS = "Şifre sıfırlama talepleri destek portalından açılır"`: BUG-247'nin senaryo kaynağı.
- `docs/guardrail.md:61` `secrets` satırı ("values after a password keyword").

### Doğrulama bulguları (prob, b6e9ba94)

| Girdi | Bugün `find_secrets` | Yeni kural |
|---|---|---|
| `Şifre sıfırlama talepleri…` | PASSWORD `sıfırlama` | yok |
| `şifre yenileme ekranı` | PASSWORD `yenileme` | yok |
| `Parola politikası gereği` | PASSWORD `politikası` | yok |
| `Şifre değiştirme: Ayarlar` | PASSWORD `değiştirme:` | yok |
| `password-reset-guide.md`, `şifre-sıfırlama-talimatı.docx` | PASSWORD | yok |
| `password reset link`, `password policy requires rotation` | yok | yok |
| `şifre: Abc12345!`, `password=Zx9qT2mK`, `parola=xyz789`, `şifre Abc12345!`, `password hunter2` | PASSWORD | PASSWORD |
| `password-Zx9q…txt` (test_fsp_2) | PASSWORD | PASSWORD |
| bağlantı dizesi `postgres://app:Zx9qT2mK@…` | PASSWORD (vendor deseni) | aynı |
| `DB_PASSWORD="Zx9qT2mK"` | **yok** | V2'ye bağlı |

**Sapma S1 (brief çelişkisi):** GOREV kabulü "`DB_PASSWORD="…"` hâlâ PASSWORD" diyor; bugün bulgu **değil**: `_` sözcük karakteri olduğu için `DB_PASSWORD` içinde `\bpassword` eşleşmez (prob). "Hâlâ" tutmaz; ya kural genişler ya kabul düzelir → V2.

### 2. Kapsam / kapsam dışı

**Kapsam (yalnız `rules.py`):**
- `_ASSIGNMENT` ayırıcıyı adlandırılmış grupta tutar: `(?:\s*(?P<sep>[:=]|\bis\b))?\s*`. `is` artık sözcük sınırlı (`password island123` bugün `is` + `land123` okunuyordu; yeni hâliyle ayırıcısız kol, `island123` yine PASSWORD).
- **Kol (a), ayırıcılı:** bugünkü gibi; değer ≥ 6 karakter → PASSWORD (`password: hunter` dahil, bilinçli: açık atama).
- **Kol (b), ayırıcısız:** değer kenarlarındaki `"'()[]{}.:!?-` atılır, kalan `-`/`_`/`.`/`/` ile parçalara bölünür; her parça yalnız harf (Unicode `isalpha`, Türkçe harfler dahil) ya da yalnız rakamsa ve en az bir parça harfse **düzyazı/ad**, bulgu değil. Aksi (harf-rakam karışık parça, başka sembol, yalnız rakam) PASSWORD. S1 eki (`-`/`_`/`.` ile başlayan değer) bu kurala dahildir: `-reset-guide.md` düzyazı, `-Zx9q…txt` hâlâ PASSWORD.
- Bulgu span'i bugünkü `value` span'idir (atılan kenar karakterleri yalnız değerlendirmede; maske daralmaz).
- `_is_word` / `_VOWELS` kullanılmaz, değişmez (taslak madde 45 gereksiz: `isalpha` Türkçe harfleri tanır; `is_plain_identifier`'a yan etki yok).

**Değişmeyen:** `ENTROPY_MIN_*`, `_TOKEN`, `_SHORT_TOKEN`, `_VENDOR`, `is_plain_identifier`, `find_api_tokens`, Kapı 0 (`scope.gate0_upload`, `sources/gate0.py`), egress akışı.

**Kapsam dışı:** ayırıcılı düzyazı (`Şifre: değiştirilmeli` PASSWORD kalır; bilinçli sınır, docs'a yazılır); harf-only parola ayırıcısız (`password hunter` bulgu değil; bilinçli sınır).

### 3. Değişecek dosyalar

- `backend/ffcore/guardrails/rules.py`: `_ASSIGNMENT` + `_is_prose_value` (yeni yardımcı) + `_secret_hits` PASSWORD kolu + yorum.
- `backend/tests/unit/test_f247_assignment.py` (yeni, K1-K4).
- `backend/tests/unit/test_08t_secrets_linear.py`: `OLD_ASSIGNMENT` kopyası yeni desenin iki `\s*`'lı biçimine güncellenir (K5); `_sample` sözcüklerine `DB_PASSWORD` (V2-A ise).
- `docs/guardrail.md` (`secrets` satırı + kısa "Password keyword" notu, bilinçli sınırlar), `docs/degisiklikler.md`.

### 4. Sözleşme, yapılandırma, profil etkisi

Donmuş sözleşme yok; `Finding` alanları, kategori adları, OpenAPI, `.env.example` değişmez. Profil dalı yok; birim testleri `DEPLOY_PROFILE=llmaas` ve `airgap` ile.

### 5. Kabul kriteri → test

| # | Kriter | Test |
|---|---|---|
| K1 | Düzyazı ve adlar bulgu değil: `Şifre sıfırlama talepleri…`, `şifre yenileme`, `password reset link`, `parola politikası`, `Şifre değiştirme: Ayarlar`, `password-reset-guide.md`, `şifre-sıfırlama-talimatı.docx` (kırmızı → yeşil) | `test_f247_prose_and_names_are_not_passwords` (parametrik) |
| K2 | `şifre: Abc12345!`, `password=Zx9qT2mK`, `parola=xyz789`, `şifre Abc12345!`, `password hunter2`, `password: hunter`, bağlantı dizesi → PASSWORD; (V2-A) `DB_PASSWORD="Zx9qT2mK"` → PASSWORD (kırmızı → yeşil) | `test_f247_assignments_still_found` |
| K3 | `find_api_tokens` ve Kapı 0 aynı: K1/K2 girdilerinde ve `test_fsp_2` adlarında `find_api_tokens` sonucu b6e9ba94 ile birebir (sabit beklenen liste) | `test_f247_api_tokens_and_gate0_unchanged` + `test_fsp_2_*` değişmeden |
| K4 | Egress `secrets` enforce: `SSS` cümlesi içeren SOURCES mesajı `allow` (kırmızı → yeşil) | `test_f247_sss_sentence_allowed_at_enforce_egress` |
| K5 | Doğrusallık: yeni desen eski iki-`\s*` kopyasıyla aynı span'leri verir; boşluk testleri oran < 8 | `test_08t_secrets_linear.py` (kopya güncel) |
| K6 | `test_08_*`, `test_08t_*`, `test_fsp_*` yeşil | mevcut dosyalar |
| K7 | `test_18_ds7` (ve `ds1_1`) senaryo yığınında yeşil | koordinatör kapısı / dalga 10 senaryo koşusu |

**`test_18_ds7` ilişkisi:** ds7 analist sorusuyla birleşik egress isteğine kaynak `destek/sss.md` parçası (`SSS` cümlesi) girer; BUG-246 sonrası kalan blok bu cümlenin PASSWORD `sıfırlama` bulgusudur (BULGU-2, `*****lama`). K4 bu cümleyi birim düzeyde enforce egress'te kanıtlar; ds7'nin kendisi senaryo yığınında koşar (bu PR'da yığın açmam).

Kanıt: kırmızı/yeşil hedefli koşular ve ruff, tools imajı `--network none`, iki profil; `tee` + `HEAD=` satırı → `C:\ai_paycore\ffcore\state\evidence\fix-247-assignment\`. Paylaşılan modül değil (yalnız `rules.py`), tam test-int slotu gerekmez (K-247-0001).

### 6. Migration
Yok.

### 7. Geri alma
Tek dosya kural değişikliği; tek revert. Kalıcı veri etkisi yok (bulgu yalnız koşu anında).

### 8. Durma koşulları
K2'den biri ya da `test_fsp_2_egress_findings_unchanged` kırmızıya dönerse, ya da doğrusallık oranı ≥ 8 çıkarsa dur, `KARAR-GEREK`.

### 9. Felsefe kontrolü
- **ARCH-07:** parola/şifre geçen her Türkçe SSS, politika ve destek belgesi enforce iken bloklanıyor (DS-7, pilot BT içeriği); değişiklik bir desen grubu + bir yardımcı, yeni kavram yok.
- **ARCH-09:** yeni katman yok; mevcut `_ASSIGNMENT` ve `resolve_overlaps`.
- **ARCH-10 / ARCH-06:** eşik gevşemez; ayırıcılı atama her zaman bulgu; ayırıcısız kolda kural açık ve belgeli (düzyazı = yalnız harf/rakam parçaları), sınırlar docs'ta. Sessiz atlama yok: bulgu dışı kalan sınıf adlandırılmış.

## Varsayımlar ve koordinatör kararları

- **V1 (dal):** `claude/fix-247-assignment-6ce196` (masaüstü uygulamasının verdiği ad); PR-HAZIR tam SHA ile.
- **V2 (S1, `DB_PASSWORD=`), önerim A:**
  - **A (önerilen):** sol sınır `\b` yerine `(?<![^\W_])` (önünde harf/rakam yoksa; `_` serbest). `DB_PASSWORD="…"`, `POSTGRES_PASSWORD: …` yakalanır; `.env`/compose yapıştırması en gerçekçi sızıntı biçimi, kabul maddesi tutar. Bedel: `user_password = request.form` gibi kod metni yeni PASSWORD bulgusu (bugün `password = request.form` zaten bulgu; tutarlı). Sağ sınır `\b` kalır (`password_hash` bulgu değil).
  - **B:** sol sınır aynı; kabul maddesi "DB_PASSWORD bugün de bulgu değil" diye düzeltilir, genişleme ayrı FOLLOWUP. Bedel: GOREV kabulü değişir, `.env` satırları sızmaya devam eder.
- **V3:** taslak madde 45 (`_VOWELS`'a `ıöü`) uygulanmaz; `_is_word` yeni kolda kullanılmıyor.

## Kalan riskler
- Bilinçli sınırlar: ayırıcılı düzyazı (`Şifre: değiştirilmeli`) bulgu; ayırıcısız harf-only parola (`password hunter`) bulgu değil.
- `test_18_ds7` senaryo doğrulaması bu PR'da yok (K7).

## Uygulama (PLAN-ONAY K-247-0002: V1, V2 A, V3; K2'ye sağ sınır negatifleri)

**HEAD:** `ce7d2bb6b3d82667a83f39be60f8624c4511de35` · dal `claude/fix-247-assignment-6ce196` · baz `b6e9ba94`

| Commit | İçerik |
|---|---|
| `bfd9a293` | test: `test_f247_assignment.py` (K1-K4 + sağ sınır negatifleri; kırmızı) |
| `8d8a62c3` | test: `test_08t_secrets_linear.py` `OLD_ASSIGNMENT` kopyası yeni sınırlarla (iki `\s*` biçimi), `_sample` sözcüklerine `DB_PASSWORD` |
| `f6e113d5` | fix: `rules.py` `_ASSIGNMENT` sol sınır `(?<![^\W_])`, `sep` grubu, `\bis\b`; `_is_prose_value`; `_secret_hits` ayırıcısız düzyazıyı atlar |
| `ce7d2bb6` | docs: `guardrail.md` (tablo + "Password keywords (BUG-247)", bilinçli sınırlar; "Paths" son cümlesi), `degisiklikler.md` (yeni pozitif sınıf `önek_PASSWORD` ayrı madde) |

Not: test commit'leri üç kategoriye uyar, test iki commit (doğrusallık kopyası kodla aynı anda geçerli olur, ayrı tuttum).

## Kabul kriterleri → testler

| # | Kriter | Test | Durum |
|---|---|---|---|
| K1 | düzyazı ve adlar bulgu değil (13 girdi) | `test_f247_prose_and_names_are_not_passwords` | 11 kırmızı → geçti (`password reset link`, `parola_politikasi.pdf` zaten geçiyordu) |
| K2 | atamalar PASSWORD (13 girdi; `DB_PASSWORD="…"`, `POSTGRES_PASSWORD: …`, `export DB_PASSWORD=…` dahil) | `test_f247_assignments_still_found` | 3 kırmızı → geçti, 10 geçti |
| K2 neg | `PASSWORD_MIN_LENGTH=12`, `DB_PASSWORD_FILE=/run/secrets/db`, `password_hash`, `reset_password_url` PASSWORD değil | `test_f247_keyword_inside_a_longer_name_is_not_a_password` | geçti (önce de) |
| K3 | `find_api_tokens` span'leri b6e9ba94 ile birebir (10 girdi); taban adlarda `gate0_upload` aynı | `test_f247_api_tokens_and_gate0_unchanged` + `test_fsp_2_*` | geçti (önce ve sonra) |
| K4 | SSS cümlesi + `şifre yenileme` içeren SOURCES, `secrets` enforce egress → `allow` | `test_f247_sss_sentence_allowed_at_enforce_egress` | kırmızı → geçti |
| K5 | doğrusallık: span eşitliği 3000 örnek, oran < 8 | `test_08t_secrets_linear.py` | geçti (bkz. not) |
| K6 | `test_08*`, `test_fsp_*` | hedefli 857 test | geçti (ortam kümesi `.env.test` ile) |
| K7 | `test_18_ds7`, `ds1_1` | senaryo yığını | NOT_RUN (koordinatör kapısı) |

**Sapma (K2 neg):** `DB_PASSWORD_FILE=/run/secrets/db` b6e9ba94'te de `API_TOKEN` (entropi 4,5, `_TOKEN` kuralı; bu paketin konusu değil). Test "PASSWORD yok" diye yazıldı; `API_TOKEN` K3'te sabit beklenen olarak kayıtlı.

## Çalıştırılan komutlar (tools imajı `ffcore/tools:0.0.0-main`, `docker run --rm --network none`, worktree salt okunur; compose yığını yok)

| Komut | Ortam | Sonuç | Kanıt (`state/evidence/fix-247-assignment/`) |
|---|---|---|---|
| pytest `test_f247_assignment.py` @ `bfd9a293` | llmaas | 15 failed, 26 passed (beklenen kırmızı) | `red-llmaas-20261130.log` |
| pytest `test_f247` + `test_08*` + `test_fsp_*` @ `f6e113d5` | llmaas / airgap | 844 passed 13 failed / 845 passed 12 failed | `green-targeted-{llmaas,airgap}-20261130.log` |
| düşen 7 dosya `--env-file .env.test` | llmaas / airgap | 39 passed / 39 passed | `rerun-envtest-{llmaas,airgap}-20261130.log` |
| ruff check + format --check `backend` | - | All checks passed, 628 files formatted | `ruff-20261130.log` |
| prob (bilinçli sınırlar, yerel `py -3.12`, yalnız `rules.py`) @ `ce7d2bb6` | - | docs'taki sınır örnekleri doğrulandı | `probe-limits-20261130.log` |

Düşenler: 12 dosya-ortam düşüşü iki profilde aynı (`Settings` alanı eksik: 6 validation error; önceki paketteki ortam kümesi), `.env.test` ile yeşil. Ek olarak llmaas'ta bir kez `test_08t_m4_many_spaces_after_a_credential_word_is_linear[token]` oran 9,18 (sınır 8); `token` yolu (`_SHORT_TOKEN`) bu değişiklikte yok, aynı test `.env.test` koşusunda iki profilde geçti: yük dalgalanması olarak değerlendirdim, inceleyici tekrar koşabilir. Docs commit'i kodu değiştirmez (yeşil koşular `f6e113d5`'te).
Tam test-int slotu istenmedi (K-247-0001: yalnız `rules.py`, paylaşılan modül değil).

## Değişen dosyalar
- backend/ffcore/guardrails/rules.py
- backend/tests/unit/test_f247_assignment.py (yeni), backend/tests/unit/test_08t_secrets_linear.py
- docs/guardrail.md, docs/degisiklikler.md

## Bilinçli sınırlar
- Ayırıcılı düzyazı bulgu (`Şifre: değiştirilmeli`); ayırıcısız harf-only parola bulgu değil (`password hunter`); `user_password = request.form` bulgu.
- `test_18_ds7` / `ds1_1` senaryo doğrulaması koordinatör kapısında.

## r2 (r1 DEGISIKLIK, K-247-0005 / `state/reviews/fix-247-assignment-r1.md`)

**HEAD:** `0f31733e7a578f40acc368cdc1bc297cca154a55` · r1 SHA'sı `ce7d2bb6` üstüne üç commit:

| Commit | İçerik |
|---|---|
| `40c78ee8` | test: `test_f247_r2_word_and_number_or_quoted_is_a_password` (9 girdi, inceleyici P1 biçimleri, kendi testim), `test_f247_r2_paths_and_named_numbers_stay_plain` (`pwd /home/user/projects`, `cd $(pwd)/build`, `password-2025-policy.pdf`) |
| `d14a31ab` | fix: `_is_prose_value`: tırnakla (`"`/`'`) başlayan değer asla düzyazı değil; rakam parçası varsa en az iki harf parçası |
| `0f31733e` | docs: `guardrail.md` kural cümlesi + bilinen sınır her alfabede (`hunter`, `Güvenli`, `Пароль`) ve iki sözcük + sayı adı (`Ankara-2025-plan`); `degisiklikler.md` |

**MAJOR-1 (A):** `Summer.2024`, `Ankara-2025`, `Kedi-123`, `Galatasaray_1905`, `Çağlar.1990`, `istanbul.34`, `Wi-Fi şifresi Summer.2024`, `"letmein!"`, `'Sunshine'` → PASSWORD (9 kırmızı → yeşil); K1 hedefleri ve `pwd /home/user/projects` bulgu değil (geçti). NOTE-1/2/4 değişiklik yok; NOTE-3 FOLLOWUP-251.

| Komut | Ortam | Sonuç | Kanıt (`state/evidence/fix-247-assignment/`) |
|---|---|---|---|
| pytest `test_f247_assignment.py` @ `40c78ee8` | llmaas | 9 failed, 44 passed (beklenen kırmızı) | `r2-red-llmaas-20261130.log` |
| pytest `test_f247` + `test_08*` + `test_fsp_*` @ `d14a31ab`, env dosyasız | llmaas / airgap | 857 passed 12 failed / 857 passed 12 failed (r1'deki ortam kümesi; doğrusallık dahil geri kalan yeşil) | `r2-green-targeted-{llmaas,airgap}-20261130.log` |
| düşen 6 dosya `--env-file .env.test` | llmaas / airgap | 32 passed / 32 passed | `r2-rerun-envtest-{llmaas,airgap}-20261130.log` |
| ruff check + format --check `backend` @ `d14a31ab` | - | All checks passed, 628 files | `r2-ruff-20261130.log` |
| prob (docs sınır örnekleri) @ `0f31733e` | - | doğrulandı | `r2-probe-limits-20261130.log` |

Not: önce tüm hedefli kümeyi `.env.test` ile koştum (yanlış yöntem: `test_08t_egress_http.py` 23 setup hatası, `OIDC_ISSUER must be https`; 846 passed); loglar `r2-envtest-all-wrongmethod-{llmaas,airgap}-20261130.log` adıyla duruyor, kanıt sayılmaz. r1 yöntemiyle yeniden koşuldu (yukarıda).

## r3 (r2 ONAY + MINOR-1 A, K-247-0008 / `state/reviews/fix-247-assignment-r2.md`)

**HEAD:** `5b91f040895f6edd3eaef1d18ede25a14d4ee077` · r2 SHA'sı `0f31733e` üstüne üç commit:

| Commit | İçerik |
|---|---|
| `f68acd6a` | test: `test_f247_r3_words_and_number_after_a_space_is_a_password` (`Blue-Horse-42`, `Mavi.At.1923`, `Ankara-2025-plan`, `1905_Galatasaray_SK`); düz listeye `şifre-2026-yenileme-talimatı.docx`, `password correct-horse-battery-staple` |
| `960ec55d` | fix: `_ASSIGNMENT` anahtar sözcüğe `keyword` grubu; `_is_prose_value(value, *, joined)`: rakam parçası yalnız `m.start("value") == m.end("keyword")` iken ve ≥ 2 harf parçasıyla; harf-only çok parçalı bitişiklikten bağımsız |
| `5b91f040` | docs: `guardrail.md` kural cümlesi, `Ankara-2025-plan` sınır cümlesi kaldırıldı, harf-only sınır çok parçalı hâliyle (`correct-horse-battery-staple`); `degisiklikler.md` |

| Komut | Ortam | Sonuç | Kanıt (`state/evidence/fix-247-assignment/`) |
|---|---|---|---|
| pytest `test_f247_assignment.py` @ `f68acd6a` | llmaas | 4 failed, 55 passed (beklenen kırmızı) | `r3-red-llmaas-20261130.log` |
| hedefli küme @ `960ec55d`, env dosyasız | llmaas / airgap | 863 passed 12 failed / 863 passed 12 failed (aynı ortam kümesi; doğrusallık yeşil) | `r3-green-targeted-{llmaas,airgap}-20261130.log` |
| düşen 6 dosya `--env-file .env.test` | llmaas / airgap | 32 / 32 passed | `r3-rerun-envtest-{llmaas,airgap}-20261130.log` |
| ruff check + format --check `backend` @ `960ec55d` | - | temiz, 628 files | `r3-ruff-20261130.log` |
| prob (docs örnekleri) @ `5b91f040` | - | doğrulandı | `r3-probe-limits-20261130.log` |
