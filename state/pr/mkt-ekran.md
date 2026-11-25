# PR · mkt-ekran

**Paket:** mkt-ekran · **Sınıf:** [A] · **Branch:** feat/mkt-ekran (henüz açılmadı) · **Baz commit:** acc1bdaa (main) · **Rol:** isci-c, lease ffcore-isci-c-mkt

Durum: **PR-HAZIR** (25 Kasım 2026; PLAN-ONAY K-MKT-0001, ağır slot K-MKT-0002). HEAD `fc2560eeadd0252a71a96ea664ecad5dc5cee0fd` (10 commit). Yığınsız kanıt "Uygulama", canlı yığın kanıtı "Canlı koşu" bölümünde (en altta).

## Plan

### 1. Bulunan semboller ve dosyalar

- `backend/tests/fakes/fake_openai.py`: davranış **upstream model id önekiyle** seçiliyor (`fail-*`, `empty-*`, `slow-*`, `tool-*`, gerisi "hello"); compose `fake-llm` servisinde `environment` yok, `./backend/tests/fakes:/fakes:ro` bağlı. Birim testi örneği `backend/tests/unit/test_fake_openai_tool_mode.py`.
- `backend/prompts/platform_rules.md`: "If the sources do not contain the answer, reply exactly: {{unknown_reply}}"; `runtime/definition.py:137` `answer_rules.unknown_reply` (varsayılan İngilizce), `runtime/graph.py:339` hiç parça gelmezse LLM'siz `unknown_reply`, `:712` cevap = `unknown_reply` ise `declined`.
- Onay argümanları guardrail'in maskelediği hâliyle saklanır (`api/approvals_schemas.py:38`); `guardrails/categories.py:48` `TR_IBAN` maskelenebilir kategori.
- Seed deseni: `tests/e2e/scenarios/seed.py` (13b): yalnız `/api/v1` + `python -m ffcore.cli`, `Client.create` 409'da anahtarla arar, `created`/`uploads` sayacı ("ikinci koşu 0 ve 0"), tools konteynerinde koşar (`make seed`). Birim testi deseni `test_13b_seed_unit.py`.
- e2e: `playwright.config.ts` `testDir: "tests/e2e"`, `globalSetup` her koşuda yeni sonekli hesap/proje kurar (idempotent değil, bilerek). `support.ts`: `signIn`, `selectProject`, `setLocale` (`NEXT_LOCALE` çerezi), `useTheme`. `screenshots.ts` `saveScreenshot` (tam sayfa; `E2E_SCREENSHOT_DIR` yoksa yazmaz, dizin yoksa hata). `mcp.ts` `startFakeUpstream` (port 0, `E2E_UPSTREAM_HOST`), 10c3_3 izleme verisini bu sahte upstream'e gerçek çağrıyla üretiyor. `memory.ts`: hafıza açmak NER ister, yoksa 422 `memory_requires_ner` ve açık skip.
- Ekran kurulumları: 10bp2_12 (onay detayı, sihirbaz araç sekmesi), 10c1_6 `gate` (suite'e bağlı, sınavsız ajan → yayınla → `gate-failure`), 14_2 (`/memory`, `memory-used`), 17_6 (`identity-mappings` locator'ı), 10c3_5 (izleme sekmesi), 11_4 (chat).
- Vitest yalnız `tests/unit/**/*.test.*`; tsconfig `**/*.ts` (mkt spec'i typecheck'e girer, istenen).
- Destenin beklediği adlar (`assets/ffcore-sunum/img`, yalnız okundu): `<paket>-<ekran>-<tema>.png`; 14/17'de `<ad>-<tema>-desktop.png` (ör. `14-memory-light-desktop.png`). **Brief'teki `14-memory-desktop` + `-light/-dark` ifadesi gerçek adla aynı değil;** mevcut desteye uyarım: `14-memory-{tema}-desktop`, `17-settings-mappings-{tema}-desktop`, yeniler `11-chat-{tema}-desktop`, `14-chat-used-{tema}-desktop`.

### 2. Kapsam / kapsam dışı

Kapsam: brief 1-3 (kurgusal seed, fake-llm senaryo modu, ayrı Playwright mkt takımı) ve 10 ekran × 2 tema. Kapsam dışı: `assets/**` deste/video/HTML, `docs/images`, ürün kodu (`backend/ffcore/**`, `frontend/app|components|lib/**`), `messages/*.json`, imaj kurma, compose dosyası.

### 3. Değişecek dosyalar ve neden

| Dosya | Neden |
|---|---|
| `backend/tests/fakes/fake_openai.py` (additive) | yeni `mkt-*` öneki → senaryo modu (aşağıda 4) |
| `backend/tests/fakes/mkt_tr.json` (yeni) | senaryo tablosu: anahtar kelime → sabit Türkçe cevap / araç çağrısı; kodla veri ayrı |
| `backend/tests/unit/test_fake_openai_mkt.py` (yeni) | bayrak yok/var, üç cevap türü, akış ve akışsız |
| `tests/mkt/seed.py`, `tests/mkt/__init__.py` (yeni) | kurgusal seed; `tests.e2e.scenarios.seed`'den `Client`, `ensure_superadmin`, `SeedError`, `cli` **import edilir** (kopya yok) |
| `tests/mkt/belgeler/*.md` (yeni, 2 dosya) | kurgusal "İzin ve Uzaktan Çalışma Politikası" ve "Tedarikçi Hizmet Sözleşmesi" (Markdown ağırlıksız indekslenir, FAKE_EMBED=1); `data/samples` dışında (test_13a_8 determinizmi etkilenmez) |
| `tests/mkt/odeme-openapi.yaml` (yeni) | kurgusal "Tedarikçi ödemeleri" OpenAPI'si (`listInvoices`, `createPayment`), 05b ile yayınlanır |
| `tests/mkt/test_mkt_seed_unit.py` (yeni) | seed'in sahte istemciyle idempotentlik ve veri sınırı birim testi |
| `Makefile` (bir hedef) | `seed-mkt: python -m tests.mkt.seed` |
| `frontend/playwright.mkt.config.ts` (yeni) | `testDir: "tests/mkt"`, kendi `globalSetup`'ı, locale `tr-TR`, 1280×800 |
| `frontend/tests/mkt/global-setup.ts`, `frontend/tests/mkt/screens.spec.ts`, `frontend/tests/mkt/data.ts` (yeni) | seed'lenmiş veriyi sabit anahtarlarla okur (yazmaz, MCP çağrıları hariç), 10 ekran × 2 tema |
| `docs/onyuz.md` (bir alt bölüm, birkaç satır) | "Marketing screenshots" komut dizisi |

Normal e2e dosyalarına (`frontend/tests/e2e/**`, `playwright.config.ts`) dokunulmaz; `support.ts`/`screenshots.ts` yalnız **import** edilir.

### 4. fake-llm senaryo modu (tasarım)

- **Seçim model id önekiyle, ortam bayrağı yok** (açık soru S1, önerilen A): mkt projesinin sohbet modeli `model_id: mkt-tr`. fake'in bugünkü sözleşmesi zaten "davranış upstream model id'den"; bayrak compose'a `environment` satırı ister (compose değişikliği) ve tüm fake-llm'i (normal testler dahil) bir yığın boyunca değiştirir. Önek yalnız o modele dokunur; `mkt-` ile başlamayan her istek bugünkü dala gider.
- Son kullanıcı mesajı küçük harfe ve Türkçe karakter katlamasına çevrilir, `mkt_tr.json`'daki kurallar sırayla denenir (her kural: `anahtarlar` listesinin hepsi geçmeli):
  1. **Kaynaklı cevap**: ör. "uzaktan çalışma kaç gün" → "Politikaya göre haftada en fazla iki gün uzaktan çalışılabilir; talep yöneticinin onayıyla İK portalından yapılır [1]." (kaynak kartı ürünün retrieval'ından gelir; fake yalnız `[n]` ile atıf yazar). Sözleşme için bir kural daha (fesih bildirimi).
  2. **Araç çağrısı**: istekte `tools` varsa ve kural `arac` alanı taşıyorsa, adı `__createPayment` ile biten araca sabit argümanlarla bir çağrı (`tutar: 12400`, `para_birimi: "EUR"`, `fatura_no: "F-2026-0412"`, `alici: "Örnek Lojistik A.Ş."`, `iban`: kurgusal IBAN). Son mesaj araç sonucuysa sabit Türkçe onay metni.
  3. **Bilmiyorum**: kural eşleşmezse cevap, sistem mesajındaki "reply exactly: (…)" satırının kendisi (ajanın `unknown_reply`'ı, seed'de "Bu bilgi belgelerde yok."). O satır yoksa (platform kuralı yüklenmemiş) fake 500 + açık mesaj döner (fail-loud; sessizce "hello" yok).
  4. Hafıza çıkarımı isteği (sistem mesajı `memory_extract` istemi) → boş öğe listesi JSON'u (çıkarım hatası gürültüsü ekranlara düşmesin; şekli uygulamada `memory_extract.md`'den okunur).
- Akışlı ve akışsız iki yol da mevcut `_stream`/JSON koduyla; yeni kod yalnız `(text, call)` üretir.

### 5. Seed (API + CLI, idempotent, tek komut)

`docker compose -p ffcore-mkt --env-file .env.test --profile test --profile tools run --rm -e MKT_ADMIN_EMAIL -e MKT_PASSWORD tools make seed-mkt` (parola kabuktan, dosyaya yazılmaz; `.env.test` tarzı sahte değer). Sıra: `ensure_superadmin` (CLI `create-superadmin --password-stdin`), `seed-prompts` (CLI), sonra API. Her kaynak sabit anahtarlı; 409 → anahtarla bul; koşu sonunda `created N, uploaded N, runs N` basılır.

| Veri | Seed | Kullanan ekran |
|---|---|---|
| proje `demo` ("Örnek Holding · Demo"), açıklama Türkçe | POST /projects | hepsi |
| kurgusal kullanıcılar: `Demo Yönetici` (süperadmin), `Deniz Örnek` (analist, edit), `Ece Kurgu` (admin, edit), `Mert Deneme` (user, read); e-postalar `@example.com` | POST /users + members | `10a-members` |
| sağlayıcı "Kurum içi model sunucusu" (fake-llm), model "Genel sohbet modeli" `model_id: mkt-tr` | POST /providers, /models | tüm koşular |
| BT "İK politikaları" (İzin politikası .md), BT "Tedarikçi sözleşmeleri" (.md) | POST KB + upload, `indexed` beklenir | `10bp1-kb-documents`, chat |
| MCP sunucusu "Tedarikçi ödemeleri" (05b, `odeme-openapi.yaml`), upstream `http://ffcore-mkt-e2e-upstream:8099/api`; araç olarak eklenir, `listInvoices` onaysız, `createPayment` **onaylı** | POST /mcp-servers + tool + discover + action PATCH | `10bp2-agent-wizard-tools`, `10c3-mcp-monitoring` |
| ajan "İK asistanı" (BT `always`, `unknown_reply` TR), yayınlı | POST agents + publish | `11-chat` |
| ajan "Finans asistanı" (sözleşme BT + ödeme aracı), yayınlı | aynı | sihirbaz, onay |
| guardrail: `demo`'da `tool.pre` aşamasında `TR_IBAN` maskeleme | guardrail API | onay detayında maskeli IBAN |
| onay kaydı: Deniz Örnek adına Finans asistanı koşusu "F-2026-0412 faturası için Örnek Lojistik'e 12.400 € ödeme yap" → `createPayment` onay bekler | POST run (SSE sonuna kadar); idempotent: aynı ajanda `pending` onay varsa koşu yok | `10bp2-approval-detail` |
| hafıza: `demo`'da açık (NER ağırlığı yığının `model_cache`'ine kopya, docs/onyuz.md 14 adımı), Deniz Örnek'in öğesi "Tabloları TL cinsinden isterim" | PUT memories/settings + POST /memories (metinle aranır) | `14-memory`, `14-chat-used` |
| sınav: suite "Finans asistanı kabul sınavı" ajana bağlı, üçüncü ajan "Satın alma asistanı" (taslak, sınavı yok) → yayın kapısı reddi | POST eval-suites (agent_id) | `10c1-gate` |
| dizin eşlemesi: `CN=Finans-Analistleri,OU=Gruplar,DC=ornek,DC=local` → `demo` analist/read; bir tane de OIDC grubu `ik-calisanlari` → user/read | POST identity-mappings | `17-settings-mappings` |

Veri sınırı: hiçbir gerçek kişi, kurum ya da PayCore verisi yok; kişi adları kurgusal ("Örnek", "Kurgu", "Deneme"), kurum "Örnek Holding"/"Örnek Lojistik A.Ş.", alan adı `example.com`, IBAN kurgusal. Birim testi seed gövdelerinde `paycore`/`hastane` dizgisi olmadığını ve e-postaların `@example.com` olduğunu kanıtlar.

### 6. mkt spec dizini ve config ayrımı

- `frontend/playwright.mkt.config.ts`: `testDir: "tests/mkt"`, `globalSetup: "./tests/mkt/global-setup.ts"` (seed'lenmiş `demo` projesi ve kullanıcıları anahtar/e-postayla okur; yoksa "önce `make seed-mkt`" diye düşer), `use.locale: "tr-TR"`, `NEXT_LOCALE=tr` çerezi (`setLocale`), viewport 1280×800, `workers: 1`, `retries: 0`.
- Normal `playwright.config.ts` `testDir: "tests/e2e"` olduğu için mkt spec'ini görmez; kanıt: `npx playwright test --list` (normal) sayısı ve "mkt" geçmemesi; `-c playwright.mkt.config.ts --list` 20 test.
- Komut: `docker compose -p ffcore-mkt … --profile test --profile e2e run --rm --name ffcore-mkt-e2e-upstream -e E2E_SCREENSHOT_DIR=../assets/ffcore-sunum/img e2e npx playwright test -c playwright.mkt.config.ts`.
- Spec, `10c3-mcp-monitoring` için e2e konteynerinde sabit portlu (8099) sahte upstream açar ve `listInvoices` ile iki başarılı, bir hatalı çağrı yapar (10c3_3 deseni; izleme sayıları her koşuda artar, kabul edilebilir). Chat ekranları tarayıcıda canlı: aynı konuşmada bir kaynaklı soru + bir "bilmiyorum" sorusu; `14-chat-used` hafıza öğesini kullanan soru.
- Axe çalıştırılmaz (normal takımın işi); her ekranda beklenen içerik (`toContainText` Türkçe veri) görünmeden görüntü alınmaz.

### 7. Sözleşme, yapılandırma, profil etkisi

Donmuş sözleşme ve ürün kodu değişmez. fake yalnız test yığınında. Profil: mkt koşusu `llmaas` (`.env.test`); iki profil koşusu gerekmez (ürün davranışı değil, görüntü üretimi) — PR notunda varsayım.

### 8. Kabul kriteri → test

| Kabul | Kanıt |
|---|---|
| `mkt-` önekli olmayan istekte fake davranışı aynı | `test_fake_openai_mkt.py::test_non_mkt_models_unchanged` + mevcut `test_fake_openai_tool_mode.py` + `test_01_client.py` (hedefli test-int) yeşil |
| senaryo modu üç cevap türü (kaynaklı, bilmiyorum, araç çağrısı → sonuç) akışlı/akışsız | `test_fake_openai_mkt.py` (6 test) |
| platform kuralı yoksa fail-loud | `test_fake_openai_mkt.py::test_unknown_without_rule_is_500` |
| seed idempotent | `test_mkt_seed_unit.py` (sahte istemci, ikinci koşu created 0) + yığında iki koşu, ikinci çıktı `created 0, uploaded 0, runs 0` (`state/evidence/mkt-seed.log`) |
| veri sınırı | `test_mkt_seed_unit.py::test_fictional_only` |
| 20 görüntü üretildi | mkt koşu logu (`state/evidence/mkt-run.log`, `tee`) + `ls assets/ffcore-sunum/img` listesi |
| normal e2e takımı değişmedi | `npx playwright test --list` mkt'yi listelemez (log); normal config dosyası diff'te yok |

### 9. Migration / geri alma / durma

Migration yok. Geri alma: dalı silmek; görüntüler commit edilmez. Durma: ürün koduna dokunma gereği (SORU), disk < 12 GB, NER kopyası yoksa (14 ekranları açık skip + SORU), yığın izni yokken.

### 10. Felsefe kontrolü

- ARCH-07: çekirdeğe sıfır kalıcı karmaşıklık; değişiklik test fake'i ve ayrı takım. Değer: müşteriye gösterilebilir 20 görüntü, aynı seed canlı demo/HeyGen için de tekrar kullanılır.
- ARCH-09: yeni seed çatısı yok, 13b `Client`'ı import edilir; Playwright'ın `-c` ayrımı kullanılır; "bilmiyorum" ürünün `unknown_reply`'ından.
- ARCH-10/06: senaryo modu açık model id'yle seçilir (gizli global bayrak yok); eşleşmeyen + kural yoksa 500, seed her beklenmeyen cevapta gövdesiyle durur, hafıza NER yoksa açık skip.

## Açık sorular (koordinatöre)

- **S1 · senaryo seçimi.** **A (önerilen):** model id öneki `mkt-` (compose değişmez, fake'in mevcut sözleşmesiyle aynı, yalnız mkt modeli etkilenir). B: brief'teki ortam bayrağı `FAKE_LLM_SCENARIO=mkt-tr` (compose `fake-llm`'e `environment` satırı; yığın boyunca tüm fake isteklerini etkiler, compose dosyası touch-zone'a girer). C: ikisi birden (bayrak + önek) — gereksiz iki yol.
- **S2 · seed dili/yeri.** **A (önerilen):** Python `tests/mkt/seed.py` tools konteynerinde (`make seed-mkt`), 13b `Client` import, CLI erişimi var, sayaçlı idempotentlik. B: TS globalSetup içinde (tek komut ama CLI yok, süperadmin ayrı adım, idempotentlik sayacı yeniden yazılır). C: 13b `seed.py`'ye senaryo olarak eklemek (13b dosyasını değiştirir, hastane senaryosuyla karışır).
- **S3 · dosya adları.** **A (önerilen):** destenin bugünkü adları (`14-memory-{tema}-desktop`, `17-settings-mappings-{tema}-desktop`, yeniler `11-chat-{tema}-desktop`, `14-chat-used-{tema}-desktop`); pazarlama oturumu yeni iki adı bu biçimde bağlar. B: brief'teki yazım (`…-desktop-{tema}`), destede yeniden adlandırma gerekir.
- **S4 · tam sayfa mı ekran mı.** **A (önerilen):** `saveScreenshot` (tam sayfa, normal takımla aynı); slayta sığmayan uzun sayfa olursa yalnız o ekranda viewport görüntüsü ve PR notu. B: hepsi 1280×800 viewport (slayt oranı sabit, alt kısım kesilir).
- Ön koşul (soru değil, bilgi): görüntü koşusu için `ffcore_model_cache` volume'ünde NER ağırlığı olmalı (14 ekranları); yoksa SORU açarım. Yığınsız iş (fake + birim testi + seed birim testi + spec yazımı + typecheck/lint tools/frontend konteynerinde) PLAN-ONAY'dan sonra hemen; tam yığın koşusu ayrı YIGIN-AC izniyle.

## Uygulama (yığınsız kısım, 25 Kasım 2026)

### Commit'ler (feat/mkt-ekran, main c26ccf58 üstüne; test / kod / docs ayrı)

1. db7c2320 test(fakes): fake-llm mkt scenario mode (red) — 9 kırmızı (`state/evidence/mkt-fake-red.log`)
2. 781bae26 test(fakes): format mkt scenario tests
3. 5996b740 feat(fakes): fake-llm mkt-* scenario mode — `fake_openai.py` + `mkt_tr.json`
4. 98332054 test(mkt): fictional seed data and idempotency checks (red) — test + kurgusal belgeler + ödeme OpenAPI'si
5. bdb2a164 test(mkt): stored definition defaults are not a change
6. 14ced301 feat(mkt): fictional demo seed (make seed-mkt) — `tests/mkt/seed.py`, Makefile `seed-mkt`
7. 68e3f350 test(mkt): Playwright marketing screenshot suite — `frontend/playwright.mkt.config.ts`, `frontend/tests/mkt/{data,global-setup,screens.spec}.ts`
8. 88c43b4a docs(onyuz): marketing screenshots run

### Kanıt (konteynerde, `docker run --rm --network none`, adlandırılmış volume yok)

| Kabul | Sonuç | Log |
|---|---|---|
| `mkt-` dışı fake davranışı aynı | `test_fake_openai_mkt.py` + `test_fake_openai_tool_mode.py` 16/16 yeşil; ruff temiz | `state/evidence/mkt-fake-green.log` |
| üç cevap türü + kodlu hatalar (`mkt_scenario_missing`, `mkt_unknown_reply_missing`) | aynı koşu | aynı |
| seed veri sınırı, referans bütünlüğü, idempotentlik yardımcıları | `tests/mkt` 8/8 yeşil; ruff temiz | `state/evidence/mkt-seed-unit.log` |
| normal e2e takımı değişmedi | normal `playwright test --list`: `Total: 223 tests in 86 files` (kapı 1+222 ile aynı), `mkt_spec_files_in_normal_list=0`; mkt config `--list`: 20 test | `state/evidence/mkt-frontend-checks.log` |
| typecheck + lint | `tsc --noEmit` OK, `eslint tests/mkt playwright.mkt.config.ts` OK | aynı |
| seed iki koşuda değişmez (`created 0, uploaded 0, runs 0`) | **bekliyor** (yığın) | `state/evidence/mkt-seed.log` olacak |
| 20 görüntü | **bekliyor** (yığın) | `state/evidence/mkt-run.log` olacak |
| hedefli test-int `test_01_client.py` (fake-llm kullanan) | **bekliyor** (yığın; aynı koşuda) | — |

### Varsayımlar ve brief'ten sapmalar

- **IBAN yok (K-MKT-0001 (1)):** ürünün `TR_IBAN` tanıyıcısı yalnız mod-97 geçerli IBAN'ı maskeler (`guardrails/recognizers/regex.py` `iban_valid`); geçersiz `TR00…` onay ekranında maskesiz görünürdü. "Argümanlar maskeli" kurgusal iletişim e-postasıyla (`muhasebe@example.com`, `EMAIL_ADDRESS`, varsayılan açık) gösterilir; seed `demo`'nun `default` guardrail politikasını `enforce` yapar (13b `seed_guardrails` deseni), spec ekranda e-postanın görünmediğini doğrular.
- **"Bilmiyorum" açık kural:** tablodaki `bilmiyorum` kuralı (soru "yemekhane") ajanın `unknown_reply`'ını sistem mesajından okur; eşleşmeyen her `mkt-` isteği 500 `mkt_scenario_missing` + sorunun ilk 80 karakteri.
- **Dosya adları (S3 A):** `<ekran>-<tema>.png`, 11/14/17 için `<ekran>-<tema>-desktop.png`; `17-settings-mappings` yalnız eşleme kartı (test_17_6 ve destedeki görüntü gibi).
- **13b seed'inden import:** `Client`, `LoginRefused`, `SeedError`, `cli`, `seed_kb`, `seed_prompts`; `ensure_superadmin` kendi sürümü, çünkü 13b'ninki adı "E2E Admin" sabitliyor (ekranın üst köşesinde görünürdü) ve 13b dosyasına dokunmamak için.
- **Taslak ajan idempotentliği:** API kayıtlı tanıma varsayılan ekleyebilir (ör. `min_score: null`); seed `covers()` ile yalnız kendi alanlarını karşılaştırır, ikinci koşu PUT etmez (birim testi).
- **Tek profil:** görüntü koşusu `.env.test` (`llmaas`); ürün davranışı değişmediği için iki profil koşusu yok.
- **İzleme sayıları:** spec her koşuda `listInvoices` ile 3 çağrı yapar (2 başarılı, 1 404), sayılar koşudan koşuya artar; spec yalnız sıfırdan büyük olduğunu bekler.
- **Axe yok:** normal takım ekranları axe ile zaten denetliyor; mkt takımı yalnız seed içeriği görünmeden görüntü almaz.

### Kalan (yığınlı, koordinatör izniyle; tek ağır koşu)

`docs/onyuz.md` "Marketing screenshots" sırası: up (test profili, FAKE_EMBED=1, NER kopyası, `ffcore-mkt-e2e-upstream` izinli) → `make seed-mkt` iki kez (`mkt-seed.log`) → hedefli `test_01_client.py` → mkt spec (`mkt-run.log`) → `ls assets/ffcore-sunum/img` → `down -v`. İlk canlı koşuda API alan adı uyuşmazlığı çıkarsa (seed ya da spec), düzeltme test/kod commit'leri olarak eklenir ve SHA değişir.

## Canlı koşu (ffcore-mkt, 25 Kasım 2026 16:19-16:31, K-MKT-0002)

Yığın `docker compose -p ffcore-mkt --env-file .env.test --profile test` (imaj kurma yok, `0.0.0-main`, FAKE_EMBED=1, NER kopyası `ffcore_model_cache` → `ffcore-mkt_model_cache` salt okunur), sonunda `down -v`; konteyner 0, volume 0, disk 23 GB boş (`mkt-up.log`, `mkt-down.log`).

### Ek commit'ler (yığında bulunan iki sorun)

9. a2210045 test(mkt): expect the stored lower-case LDAP group DN — ilk koşu 6/7'de durdu: ürün LDAP DN'ini küçük harfle saklıyor (harf duyarsız karşılaştırma, 17); spec'in beklentisi büyük harfti (kırmızı: `state/evidence/mkt-run-1.log`). Ürün davranışı doğru, test düzeltildi.
10. fc2560ee fix(fakes): mkt budget answer as plain lines — sohbet ekranı Markdown tablosu işlemiyor, bütçe cevabı ham `|` çizgileriyle görünüyordu (görüntüye bakarak); cevap düz satırlara çevrildi, `14-chat-used` iki test yeniden koşuldu (`mkt-run-3.log`).

### Kanıt

| Kabul | Sonuç | Log |
|---|---|---|
| seed idempotent | 1. koşu `created 29, uploaded 4, runs 1`; 2. koşu `created 0, uploaded 0, runs 0` | `state/evidence/mkt-seed.log` |
| önek dışı fake davranışı aynı (hedefli test-int) | `test_01_client.py` + iki fake birim dosyası 23/23, yığında | `state/evidence/mkt-test01.log` |
| 20 görüntü | mkt spec 20/20 (`run_exit=0`, 2,1 dk); `14-chat-used` ×2 fake düzeltmesinden sonra 2/2 | `state/evidence/mkt-run.log`, `mkt-run-3.log` |
| dosya listesi ve boyut | aşağıda | `state/evidence/mkt-images.log` |

Görüntüler **worktree'de**: `C:\ai_paycore\ffcore\.worktrees\feat\mkt-ekran\assets\ffcore-sunum\img\` (commit edilmedi; `git status`'ta `M`). Ana checkout'taki `assets/ffcore-sunum/img` değişmedi; yerleştirme pazarlama oturumunun.

| Dosya | Bayt |
|---|---|
| 10a-members-{light,dark}.png | 92016 / 93339 |
| 10bp1-kb-documents-{light,dark}.png | 176141 / 179074 |
| 10bp2-agent-wizard-tools-{light,dark}.png | 107149 / 109236 |
| 10bp2-approval-detail-{light,dark}.png | 88373 / 89569 |
| 10c1-gate-{light,dark}.png | 92756 / 94163 |
| 10c3-mcp-monitoring-{light,dark}.png | 197975 / 201297 |
| 11-chat-{light,dark}-desktop.png | 86489 / 91343 |
| 14-chat-used-{light,dark}-desktop.png | 71030 / 77394 (mkt-run-3) |
| 14-memory-{light,dark}-desktop.png | 55965 / 56887 |
| 17-settings-mappings-{light,dark}-desktop.png | 45113 / 45575 |

### Görüntülerde bilinen durumlar (ürün davranışı; ürün koduna dokunulmadı)

- **Proje seçici anahtarı gösterir:** seed projeye ad veriyor ("Örnek Holding"), ama seçici yalnız `key` kullanıyor (`frontend/components/project-switcher.tsx:30`), görünen `demo`. Ad göstermek ürün değişikliği; istenirse ayrı iş. Seed'de anahtar değiştirmek (ör. `ornek-holding`) API ile mümkün, ama brief `demo` diyor; tercih koordinatörde.
- **Saatler UTC:** onay ve konuşma saatleri UTC gösteriliyor (13:21 = 16:21 TSİ); pazarlama için kabul (K-MKT koordinatör notu).
- **Onayın süresi 1 saat:** bekleyen ödeme onayı `expires_at` = istek + 1 saat. Daha sonra yeniden çekim gerekirse süresi dolmuş onay "bekliyor" görünmez ve seed yeni koşu açmaz (`pending` yoksa açar, yani yeni yığında ya da süre dolduktan sonra seed yeniden koşunca yeni onay oluşur). Yeni yığında komut sırası aynen çalışır.
- **Sohbet kenar çubuğu:** aynı kullanıcının önceki koşulardaki konuşmaları listede görünür (her tema bir konuşma açar); temiz bir görüntü için koşudan önce yeni yığın yeterli.

## r2 · pazarlama geri bildirimi (K-MKT-0005, 25 Kasım 2026)

Üç kozmetik not, yığınsız düzeltildi; görüntü koşusu 16-3-2 kapısından sonra izinle. HEAD `2fc40333620ff38988d1095f96bd9dc7bbd446e8`.

| Not | Düzeltme | Kanıt |
|---|---|---|
| (1) sohbet listesinde aynı başlıklı birikmiş konuşmalar | spec, çekimden önce soran kullanıcının **aynı başlıklı** konuşmalarını ürün API'siyle siler (`GET/DELETE /projects/{id}/conversations`); seed'in ödeme konuşması kalır (onay ekranı ondan) | spec (yığında doğrulanacak) |
| (2) izlemede iç upstream adı + 2× 404 | upstream `http://erp.ornek.local/api` (e2e konteynerinin adı, `run --name erp.ornek.local`, port 80; `ALLOWED_INTERNAL_HOSTS` yalnız mkt koşusunda); hatalı çağrı kaldırıldı, üç `listInvoices` çağrısının hepsi 200; spec ekranda `upstream_http_404` olmadığını doğrular. Ürün değişikliği yok | seed birim 11/11 (kırmızı 3: `mkt-r2-seed-red.log`, yeşil: `mkt-r2-seed-unit.log`) |
| (3) İK sohbetinde hafıza satırı | seed `ik-asistani` için ajan düzeyinde hafıza ayarını kapatır (`PUT /memories/settings?agent_id=…`, `enabled: false`; idempotent: ajanın kendi satırı zaten kapalıysa dokunmaz); finans asistanı proje ayarından açık kalır (14-chat-used). Spec İK sohbetinde `memory-used` olmadığını doğrular | aynı |

Commit'ler: f33b36cd test (kırmızı) → 0dca2088 seed → 3cf2e199 spec/config → 2fc40333 docs. Önyüz: typecheck + eslint OK, normal `--list` 223/86 ve mkt dosyası 0, mkt config 20 (`mkt-r2-frontend-checks.log`).

**Risk (yığında görülecek):** noktalı konteyner adının (`erp.ornek.local`) Docker'ın gömülü DNS'inde çözülmesi doğrulanmadı. Çözülmezse yedek ad `erp-ornek` (tek satır seed + docs), aynı koşuda düzeltilir ve PR notuna yazılır.

### r2 canlı koşu (ffcore-mkt, 16:41-16:53, K-MKT-0006)

Yeni yığın (r1'in `down -v`'sinden sonra), NER kopyası, `up --wait`, sonunda `down -v`: konteyner 0, volume 0, disk 23 GB (`mkt-r2-up-seed.log`, `mkt-r2-down.log`). **HEAD `a251786da651117dba3f623c3e8d54bde0ecaf35`** (r2: 5 commit, f33b36cd..a251786d).

- Seed: 1. koşu `created 30, uploaded 4, runs 1` (r1'den +1: İK asistanının hafıza satırı), 2. koşu `created 0, uploaded 0, runs 0`.
- Noktalı ad **çözüldü**: `run --name erp.ornek.local`, upstream `http://erp.ornek.local/api`; izleme özeti 3 istek, 0 hata (yedek `erp-ornek` gerekmedi).
- İlk spec koşusu 4/5'te durdu (`mkt-r2-run-1.log`): `upstream_http_404` metni sayfada vardı ama çağrı değil, izleme sekmesinin sabit açıklama metninde örnek olarak geçiyor (`messages/tr.json` `McpServers…statusNote`). Ürün doğru; spec beklentisi ürünün çağrı özetine (`GET …/mcp-servers/{id}/calls`: `requests > 0`, `errors == 0`) çevrildi → a251786d.
- İkinci koşu **20/20** (`mkt-r2-run.log`, 2,9 dk). Görüntüde kontrol: izleme `http://erp.ornek.local/api`, "Başarısız 0", son çağrılar hepsi "Tamam" (aynı yığında iki koşu: 6 istek); İK sohbeti tek konuşma, hafıza satırı yok, kaynak kartları ve "Bu bilgi belgelerde yok."; finans sohbeti listesinde yalnız bütçe + seed'in ödeme konuşması, hafıza satırı var.
- Görüntüler (worktree `assets/ffcore-sunum/img`, commit edilmedi; bayt `mkt-r2-images.log`): 20 dosya, 45-200 KB.

## r3 · 11-chat kaynak kartı (K-MKT-0009, 25 Kasım 2026)

Yalnız seed, belge ve spec; ürün kodu değişmedi. HEAD `72ac05b8349ebb54571113f240ffa9a7c8053cb0` (391538d5 test kırmızı → 72ac05b8 seed + belge).

| İstek | Ürünün mevcut ayarı | Seed/belge değişikliği | Kanıt |
|---|---|---|---|
| (1) kart yolu ilgili bölümü göstersin | Markdown parçalayıcısı açgözlü paketler: bölümler KB'nin `chunk_size`'ına (alt hedef; üst sınır 1,5 katı) ulaşınca kesilir, kırıntıya parçadaki ilk 3 başlık girer (`knowledge/chunking.py` `_pack`). Varsayılan 400'de kısa belge tek parçaydı, yol "1. Amaç · 2. Yıllık izin" | `ik-politikalari` KB'si `chunk_size: 100`; İK belgesi beş numaralı bölüme genişletildi (kurgusal, kısa). Ürünün parçalayıcısıyla ölçüldü: parçalar `Başlık · 1. Amaç ve kapsam` / `2. Yıllık izin` / **`3. Uzaktan çalışma` (118 token, tek başına)** / `4 · 5` | `test_remote_work_is_its_own_chunk` (gerçek `chunk_markdown`, FAKE_EMBED sayacı) |
| (2) yalnız atıf yapılan kaynak | kaynak listesi getirilen parçalardan kurulur; ajanın `knowledge[].top_k`'ı ürün ayarı | İK asistanı `top_k: 1` | `test_hr_assistant_cites_one_source_with_a_date`; spec: kart sayısı 1 |
| (3) kartta tarih | **var**: sohbet kartı belgenin `updated_at_source`'unu "güncelleme {tarih}" diye gösterir (`components/chat/source-cards.tsx`); seed tarih vermediği için görünmüyordu | her belge yüklemesine kaynak tarihi (politika 2026-01-01, diğerleri 2026-01..03; 13b `seed_kb` tarih desteği) | aynı birim testi; spec: kartta "güncelleme" |

Kırmızı: seed birim 3 (`mkt-r3-seed-red.log`); yeşil 13/13 + ruff (`mkt-r3-seed-unit.log`); önyüz typecheck + eslint OK (`mkt-r3-frontend-checks.log`). Spec iddiası (`11-chat`: tek kart, `› 3. Uzaktan çalışma`, "güncelleme") yığında doğrulanacak. Yeni yığın gerekir: yayınlı İK ajanı ve KB'nin `chunk_size`'ı seed'in "varsa dokunma" kuralıyla eski yığında değişmez.

### r3 canlı koşu (ffcore-mkt, 18:02-18:08, K-GEN-0084)

Yeni yığın, NER kopyası, sonunda `down -v`: konteyner 0, volume 0, disk 23 GB (`mkt-r3-up-seed.log`, `mkt-r3-down.log`). **HEAD `72ac05b8349ebb54571113f240ffa9a7c8053cb0`** (r3'te yığında yeni commit gerekmedi).

- Seed: `created 30, uploaded 4, runs 1` → `created 0, uploaded 0, runs 0`.
- mkt spec **20/20** ilk koşuda (`mkt-r3-run.log`, 2,2 dk); 11-chat iddiaları geçti: tek kaynak kartı, yolda `› 3. Uzaktan çalışma`, kartta "güncelleme". Görüntüde kart: `İK politikaları › izin-ve-uzaktan-calisma-politikasi.md › 3. Uzaktan çalışma · güncelleme 1 Oca 2026`.
- 20 görüntü (worktree `assets/ffcore-sunum/img`, commit edilmedi; bayt `mkt-r3-images.log`); 11-chat 67115 / 68302 bayt (light / dark).
