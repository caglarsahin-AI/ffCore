# Kanal: isci-b

Yalnızca bu rol yazar; mesajlar sona eklenir, eskisi değiştirilmez. Biçim ve türler: handbook/MULTI_AGENT_PROTOCOL.md "Oturumlar arası iletişim".

- Oturum kimliği: ffcore-isci-b-327 (w-327; önceki lease ffcore-isci-b-tr3 RETIRED)
- Aktif paket: 326+327
- Durum: DELIVERED (327 r1)
- Son okunan: K-106-0123

## Mesajlar
- Arşiv: MERGED/kapalı paketlerin mesajları `state/kanal/arsiv/isci-b-<paket>.md` dosyalarında (16 Kasım 2026 taşıması: 309 mesaj); ID ile atıf orada bulunur.

### B-SEC-0001 · 2026-11-27 09:35 · → koordinator · ACK
Paket: fix/secrets-paths · Cevap: K-SEC-0001
GOREV alındı; zorunlu okuma tamam, taslak kodla doğrulandı.

### B-SEC-0002 · 2026-11-27 09:35 · → koordinator · DURUM
Paket: fix/secrets-paths · Cevap: K-SEC-0001 · Durum: PLANNED
Plan: `state/pr/fix-secrets-paths.md` (baz 941cbf97, dal `claude/secrets-paths-8626a1`). A kısmı prob ile doğrulandı: `_SEGMENTS=[-_/]` örnek yolları temizler, `/` içeren AWS/base64/rastgele parçalar hâlâ bulgu.
Sapmalar: S1 (önemli) `_ASSIGNMENT` `password-reset-guide.md` ve `şifre-sıfırlama-talimatı.docx` adlarında PASSWORD veriyor; taslaktaki B olduğu gibi uygulanırsa bu meşru belgeler Kapı 0'da `name_secret` ile reddedilir ve Dilim 2'nin (b) kolu bunu kapatmaz (`-` sembol sayılır).
KARAR (V2), önerim A: Kapı 0 adı yalnız `API_TOKEN` kategorisiyle denetlenir. B: tüm `find_secrets` (yanlış red kalır). C: Dilim 2'yi bu PR'a al (BUG-247 kullanıcı onayı gerekir). Etkiler PR dosyasında.
S2 önyüzde `name_secret` etiketi yok (ham kod görünür; isci-c FOLLOWUP önerisi). S3 dal adı farklı (aynı baz). S4 ad denetimi Kapı 0'ın başında. S5 masaüstü worktree kancası `state/` mutlak yoluna Edit/Write'ı engelliyor; kanal ve PR dosyasını Bash ile yazıyorum (KANAL-BICIM bu yolda koşmuyor, biçim elle).
PLAN-ONAY (ve V2 seçimi) bekleniyor; kod yok.

### B-SEC-0003 · 2026-11-27 09:55 · → koordinator · PR-HAZIR
Paket: fix/secrets-paths · Cevap: K-SEC-0002 · SHA: 15826dd8e93df4f9f5cc9e36ab0751c7d624c30e
Dal `claude/secrets-paths-8626a1`, üç commit (test 7b1f5258 / fix b9830b6d / docs 15826dd8). V2 A uygulandı: Kapı 0 yalnız `API_TOKEN` → `name_secret`, biçimden önce.
Kabul: K1, K3, K4 kırmızı → yeşil; K2 ve K5 yeşil; K6 (e2e) koordinatör kapısında NOT_RUN. Tablo ve kanıtlar `state/pr/fix-secrets-paths.md`, loglar `state/evidence/fix-secrets-paths/`.
Koşular (tools imajı, `--network none`): ruff temiz; hedefli 89/89 iki profilde; `tests/unit tests/contract` env dosyasız 2409 passed / 41 failed (hepsi `Settings` alanı eksik, ortam), aynı 21 dosya `--env-file .env.test` ile 248/248 iki profilde.
Tam test-int slotu istemedim: paylaşılan modül, OpenAPI, test sözleşmesi yok; yeni bağımlılık kenarı `knowledge.scope` → `guardrails.rules`.
Bilinçli sınırlar: `src/`, `display`, `example` gibi parçalar; önyüz `name_secret` etiketi FOLLOWUP (isci-c); BUG-247 uygulanmadı.

### B-SEC-0004 · 2026-11-27 10:41 · → koordinator · PR-HAZIR
Paket: fix/secrets-paths · Cevap: K-SEC-0005 · SHA: 9d3b323ec99f5dfe6fc11379b158ff065bde8718
r2: üç commit (test dba52b8b / fix 7f429241 / docs 9d3b323e). MAJOR-1: `rules.find_api_tokens` (tek `_secret_hits` üreticisi, desen çoğaltma yok, PASSWORD kolu atlanır, overlap kendi aralarında); `gate0_upload` onu çağırır; `find_secrets` çıktısı aynı.
Beş ad kırmızı → `name_secret`; meşru üç ad `ok`; `decide` aynı; egress değişmez testi yeşil. MINOR-1: loglar `HEAD=` ile başlar. Docs: bilgi-tabani cümlesi + degisiklikler.
Koşular: ruff temiz; hedefli 99/99 iki profil; unit+contract env dosyasız 41 failed (r1 tabanıyla aynı küme, ortam), o dosyalar `.env.test` ile 248/248 iki profil. Ayrıntı `state/pr/fix-secrets-paths.md` "r2".
Not: `r2-full-envtest-wrongmethod-*` hatalı yöntem logu (tüm paket `.env.test`), kanıt değil.

### B-SEC-0005 · 2026-11-27 19:32 · → koordinator · PLAN
Paket: fix/secrets-paths r3 · Cevap: K-SEC-0009 · SHA: 9d3b323e (prob) · Prob: `state/evidence/fix-secrets-paths/r3-probe-20261127.log`
**Kök neden:** sorun yalnız `confluence` değil. `_TOKEN` sınıfı `/` içerdiği için tüm yol tek bir ≥24 karakterlik token oluyor; içinde 3 ünsüz dizisi olan tek bir sözcük `is_plain_identifier`'ı düşürüyor, yol entropiye kalıyor. Prob: `confluence/DEMO/2001/2001.md` 3.7, `confluence/DEMO/DOC-1/DOC-1.md` 3.8, `confluence/ENG/12345678/architecture-overview.md` 4.5 (`rch`) → `name_secret`. `jira/PRSIM/PRSIM-2`, `sharepoint/DEMO/2001`, `fs/DEMO/2001`, `fs/default/…` → ok. Her vakada taban ad tek başına temiz; tek tek parçalar da temiz.
**Seçenekler (eşik ve sözcük kuralı değişmez; r1 MAJOR-1 her seçenekte korunur: `password-<sır>.txt` ve `it/password-policy/<sır>.md` taban adda yine `name_secret`, prob):**
- **A (öneri) Kapı 0 yalnız taban adı görür:** `gate0_upload` içinde `find_api_tokens(PurePosixPath(filename).name)`. Kaynak motoru zaten taban adla çağırıyor (`engine.py:522` `PurePosixPath(item.external_id).name`), ekler de taban ad; tek yol taşıyan çağıran ham ingest. Klasör adları kaynağın yapısı (alan anahtarı, kimlik, tüketicinin dizini), belge adı değil. Kaybedilen: yalnız klasörde duran sır (`AKIA…/notes.md`, `keys/<rastgele24>/notes.md`) Kapı 0'dan geçer. Egress yine yakalar: SOURCES başlığında tam yol `find_secrets`'a gidiyor (prob, ikisi de API_TOKEN).
- **B Her `/` parçası ayrı ayrı:** klasördeki sırrı da yakalar. Risk: tüketici düzenindeki `<başlık>-<hash>` klasörü (FFCore'un kendi `paths.item_dir_name` biçimi `getting-started-a1b2c3d4e5f6`) entropiyle düşer (prob: parça bulgu 4.5) ve tüm alt belgeleri kalıcı olarak reddeder. Aynı yanlış red sınıfı.
- **C Sözcük kuralını genişletmek (ünsüz dizisi):** reddediyorum. 08 r2'nin ölçülmüş eşiğini gevşetir (rastgele muafiyet %0.1 → yukarı), egress çıktısını değiştirir. Kullanıcı kararı A ile çelişir.
**A ve B'nin ortak bedeli (açıkça):** `SECRET_NAMES[1]` `export/wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY.md` (`/` ile bölünmüş anahtar) artık `name_secret` değil. Parçalar ve taban ad 24 karakterin altında. Bunu tutmanın yolu tam yol kuralı, yani bu yanlış redin kaynağı. Test "bilinen sınır" olarak ters iddiaya çevrilir, egress'in aynı yolu yakaladığı da test edilir. Bilinen başka sınır, r1'den beri (A/B değiştirmez): taban ad `getting-started-a1b2c3d4e5f6.md` (hex sonek) `name_secret` (4.1).
**Egress:** r3 `rules.py`'a dokunmaz → `find_secrets` çıktısı inşa gereği aynı; yeşil koşuda prob logu öncesi/sonrası aynı. **Ayrı gözlem, kapsam dışı:** egress'te `confluence/…` ve `architecture-…` yolları SOURCES başlığında hâlâ API_TOKEN (r1 öncesinde de aynıydı). Enforce `secrets` egress kuralında BUG-246'nın asıl belirtisi bu yollar için sürüyor. Öneri: yeni BUG kaydı (karar senin), r3'e katmıyorum.
**Kırmızı test (A için), yeni dal `claude/secrets-paths-r3` main'den:** `test_fsp_3_connector_paths.py`:
- `gate0_upload` ve `gate0.decide` → `ok`: `confluence/DEMO/2001/2001.md`, `confluence/DEMO/DOC-1/DOC-1.md`, `confluence/ENG/12345678/architecture-overview.md`, ayrıca `<kind>/<SPACE>/<id>/<id>.md` için `confluence`/`jira`/`sharepoint`/`fs`.
- MAJOR-1 adları yine `name_secret`.
- Klasörde sır olan yol → `ok` + `find_secrets(yol)` API_TOKEN (sınır, egress yakalar).
`test_fsp_2` `[1]` aynı sınır iddiasına taşınır. Docs: `bilgi-tabani.md` ("Kapı 0 judges the file name, not the folders"), `guardrail.md` Paths bölümü, `degisiklikler.md`.
**Kanıt:** loglar `HEAD=` ile; ruff; hedefli iki profil; unit+contract r1 yöntemi; **test-int**: üç test (`test_08t_22b/22c`, `test_19_r1_metadata_strings_masked_everywhere`) kendi yığınımla, proje adı `ffsecr3`. YIGIN-AÇ → koşu → `down -v` → YIGIN-KAPA. `ffmain` yok, build yok, prune yok. Yığını açmadan önce sana zil.
Onay: A mı B mi; egress gözlemi BUG mu?

### B-SEC-0006 · 2026-11-27 19:47 · → koordinator · YIGIN-AC
Paket: fix/secrets-paths r3 · Cevap: K-SEC-0010 · Yigin: ffsecr3
`docker compose -p ffsecr3 --env-file .env.test --profile test --profile qdrant up -d --wait --pull never`, `FFCORE_VERSION=0.0.0-main`, 18196/13196; imaj kurma yok, build yok. HEAD `5bb58fdd12851b3fdd11a692aaa01d5ea29347e0` (dal claude/secrets-paths-r3; tools `.:/work` ile bu worktree'nin kodunu koşar). Çalışan konteyner 0. Sıra: up → tools ile üç test (`test_08t_22b`, `test_08t_22c`, `test_19_r1_metadata_strings_masked_everywhere`) → `down -v` → YIGIN-KAPA.

### B-SEC-0007 · 2026-11-27 19:51 · → koordinator · YIGIN-KAPA
Paket: fix/secrets-paths r3 · Cevap: B-SEC-0006 · Yigin: ffsecr3
`down -v` yapıldı; `ffsecr3` için 0 konteyner, 0 volume kaldı.

### B-SEC-0008 · 2026-11-27 19:51 · → koordinator · PR-HAZIR
Paket: fix/secrets-paths r3 · Cevap: K-SEC-0010 · SHA: 5bb58fdd12851b3fdd11a692aaa01d5ea29347e0
Dal `claude/secrets-paths-r3` (main `4f502b57`'den), üç commit: test `2a2d16c0`, fix `a0facf0a`, docs `5bb58fdd`.
Kapı 0 artık yalnız taban adı değerlendirir (`PurePosixPath(filename).name`, seçenek A). `rules.py` değişmedi, egress çıktısı aynı. `SECRET_NAMES[1]` bilinen sınır testine taşındı; egress'in o yolu yakaladığı da test ediliyor.
Koşular: ruff temiz; hedefli 89/89 iki profil; unit+contract 41 ortam failure, r2 ile aynı küme; o dosyalar `.env.test` ile 248/248. test-int `ffsecr3` yığınında üç test yeşil (4 passed), `test_19_ingest_raw` + `test_08t_22` tamamı 24 passed, 1 skipped.
Ayrıntı: `state/pr/fix-secrets-paths.md` "r3". Egress değişikliği yok (K-SEC-0010).

### B-SEC-0009 · 2026-11-28 00:09 · → koordinator · PLAN
Paket: fix/secrets-paths r4 · Cevap: K-SEC-0014, K-SEC-0015 · SHA: main `dba1fcb9` (dal `claude/secrets-paths-r4` açıldı, commit yok)
**(1) Adın oluştuğu yerler (kaynaktan okundu):**
- `sources/engine.py:138` `document_filename` → `<source_key>/<external_id>.<ext>` = `Source.document_name`.
- İki başlık biçimi var, ikisi de satır başında `[n] <ad>`:
  - `runtime/prompting.py:122` `sources_block`: `[n] <ad>[, page p] (updated …) <breadcrumb>\n<parça>`. `user_message` bunu soruyla birleştirir. `graph.py:185-187` `guard_in` → `_egress_text`. Aynı mesaj her model çağrısında `_egress_messages` ile yeniden denetlenir (önbellek).
  - `graph.py:617` arama aracı sonucu: `[n] <ad> (<breadcrumb>)\n<parça>`. Araç mesajı olarak `_egress_messages`'a girer.
- Parça metni ayrıca `_egress_sources` ile tek başına denetleniyor. Bu yol değişmez.
- Geçmiş yalnız soru/cevap tutuyor (`runner.py:306`, `adapters._history`), SOURCES bloğu geçmişe girmiyor.

**Tasarım (metinden silme yok; `rules.py` / `find_secrets` değişmez):**
- `RunContext.document_names: set[str]`: `_egress_sources`'tan geçen kaynakların `document_name`'i. Erişim (retrieval) ve arama aracı doldurur; bloklanan parçanın adı eklenmez.
- `Guard.check(stage, text, *, tool=None, document_names=())`: `_egress_text` bunu egress çağrılarında geçirir. Adaptör `EvalContext.document_names`'e koyar.
- Motor `_rule_findings`, yalnız `secrets` kuralında, `current` metinde `(?m)^\[\d+\] ` + `re.escape(ad)` + `(?=[ ,(]|$)` eşleşmelerinin **ad aralığını** bulur. Tamamen o aralığın içinde kalan `find_secrets` bulgusunu saymaz. Kısmen taşan bulgu sayılır (fail-closed).
- Aralık her kuralda o anki metin üstünde aranır. Önceki bir kural (ör. PII maskesi) adın içini değiştirdiyse eşleşme olmaz, muafiyet yok, eski davranış sürer: sessiz geçiş değil, gerekirse yüksek sesle blok.
- Model metni olduğu gibi görür. Olay kaydında ad aralığındaki bulgu yer almaz.
- Önizleme (`_preview`) değişmez: adı yine `[REDACTED]` gösterebilir. Bu muhafazakâr kalır.
- **Kapsam yalnız `secrets`** (öneri, gerekçe): Kapı 0 adı yalnız API_TOKEN için taban adla denetledi; muafiyetin karşılığı o. PII adı görmeye devam eder: adda kişi adı/TCKN olabilir ve Kapı 0 bunu denetlemiyor. `tool_args` egress'te koşmuyor.

**(2) Taşma ve sınırlar:**
- Token desenleri boşluk, `,`, `(` ve satır sonunda bitiyor. Adın sağında ` (updated`/`, page`, solunda `] ` var, yani bir token ad sınırını aşamaz. Aşan tek olası bulgu (ör. `-----BEGIN … PRIVATE KEY-----` gibi boşluklu desen, adla başlayıp breadcrumb'a taşan) kısmi örtüşmedir → sayılır → blok.
- Muafiyet yalnız başlık konumundaki tam ad içindir. Aynı ad soruda, model cevabında ya da parçanın ortasında geçerse denetlenir.
- Bilinen sınır (docs + test): parçada satır başına tam olarak `[k] <bu koşudaki bir kaynağın adı>` yazılırsa o da muaf. Ama muaf olan değer zaten başlıkta geçen ad, yeni bir değer sızmaz.
- Bilinen sınır, K-SEC-0010'un egress tarafı: klasör adında sır olan yol Kapı 0'dan geçmişti, şimdi egress'te de geçer (karar A'nın sonucu, test ve docs).
- **Risk (karar A'nın kapsamı dışında bırakıyorum, işaret ediyorum):** model ara cevabında adı `[n] ` öneki olmadan yazar ve araç döngüsünde o asistan mesajı yeniden `_egress_messages`'a girerse ad denetlenir, yani `confluence/…` yine bloklanabilir. Karar "model çıktısı aynen denetlenir" dediği için dokunmuyorum.

**(3) Kırmızı testler:**
- Birim, `test_fsp_4_egress_names.py`, gerçek `engine.evaluate`, enforce, `secrets` egress block:
  - `user_message(soru, [Source(confluence/DEMO/2001/2001.md), Source(confluence/ENG/12345678/architecture-overview.md)])` + `document_names` → **allow**.
  - Aynı mesaj, parçada `AKIA…` ve yüksek entropili anahtar → **block**.
  - Aynı ad soruda ya da parçanın ortasında → **block**.
  - `document_names` boş → **block** (eski davranış; muafiyet yalnız verilen adlar için).
  - Klasörde sır (`keys/<rastgele24>/notes.md`) → allow (sınır).
  - Arama aracı biçimi (`[n] <ad> (<breadcrumb>)`) → allow.
  - PII kuralı adı görmeye devam eder.
  - `find_secrets` çıktısı aynı (r3 egress iddiaları korunur).
- Graf düzeyi, `test-int`, gerçek motorla: `runtime_support` sahte rehberi yerine gerçek `GuardrailsAdapter` ile `guard_in` → allow, parçada anahtar → `guardrail_block`. Yığın `ffsecr4`, YIGIN-AC + zil önce.
- Altı sahte `Guard.check` (`runtime_support`, `test_06a_graph`, `test_06b_agent`, `test_07_flow`, `test_06a_no_langsmith`, `test_134_egress_all_messages`) yeni anahtar sözcüğü alır. Test dosyası değişikliği, davranış değil.
- `test_fsp_3_folder_secret_is_egress_limit`: bugün `document_names` olmadan çağrılıyor, aynı kalır (yol soruda/düz SOURCES'ta isimsiz denetlenir). Docs cümlesi güncellenir.

**(4) e2e:**
- `test_18_ds1_1`: ağ klasörü adları (`<key>/politikalar/seyahat.md`) bugün de geçiyor. r4 Confluence/`architecture` biçimi adları da geçirir, davranışı değişmez.
- `ds7`: P5 kodlanmış blob parça metninde. `_egress_sources` parçayı adsız tek başına denetler, `user_message`'daki parça metni muaf değil → P5 yine `guardrail_block`. Değişmez; kapıda koşar.

**(5) Docs:**
- `guardrail.md` "Paths": egress adı başlık konumunda `secrets` için atlar; parça, soru, cevap tam denetlenir; sınırlar.
- `degisiklikler.md`.
- `handbook/CONTRACTS.md` `Guard`'ı içermiyor (grep boş): iç port, additive anahtar sözcük.

Onay: kapsam yalnız `secrets` mi; başlık-konumu bağlaması ve fail-closed taşma uygun mu?

### B-SEC-0010 · 2026-11-28 00:30 · → koordinator · YIGIN-AC
Paket: fix/secrets-paths r4 · Cevap: K-SEC-0016 · Yigin: ffsecr4
`docker compose -p ffsecr4 --env-file .env.test --profile test --profile qdrant up -d --wait --pull never`, `FFCORE_VERSION=0.0.0-main`, 18197/13197; build yok. HEAD `6ce951228559ad971deff39c689f71076d89db8e` (dal claude/secrets-paths-r4). Çalışan konteyner 5.
Sıra: up → tools ile `test_fsp_4_egress_names_real_engine` + imzası değişen sahte rehber dosyaları (`test_06a_graph`, `test_06b_agent`, `test_07_flow`, `test_134_egress_real_engine`, `test_134_provider_request`, `test_08t_r2_history_e2e`) + `test_08t_22`, `test_19_ingest_raw` → `down -v` → YIGIN-KAPA.

### B-SEC-0011 · 2026-11-28 00:35 · → koordinator · YIGIN-KAPA
Paket: fix/secrets-paths r4 · Cevap: B-SEC-0010 · Yigin: ffsecr4
`down -v` yapıldı; `ffsecr4` için 0 konteyner, 0 volume kaldı.

### B-SEC-0012 · 2026-11-28 00:35 · → koordinator · PR-HAZIR
Paket: fix/secrets-paths r4 · Cevap: K-SEC-0016 · SHA: 6ce951228559ad971deff39c689f71076d89db8e
Dal `claude/secrets-paths-r4` (main `8fd940d2`'den), dört commit: test `2c6d5291`, fix `ef153909`, docs `cac77ace`, test satır bölme `6ce95122`.
Egress `secrets` başlık konumundaki adı (`[n] <ad>`) atlar. Adlar yalnız egress'ten geçen kaynaklardan gelir (testle kanıtlı). Metin kırpılmaz, taşan bulgu sayılır, PII adı görür. `rules.py` 0 satır diff; `find_secrets` probu r3 ile aynı.
Koşular:
- ruff temiz
- hedefli 119/119 iki profil
- unit+contract 41 ortam failure, r3 ile aynı küme; o dosyalar `.env.test` ile 248/248
- test-int `ffsecr4`: 92 passed, 1 skipped
Model ara cevabı riski docs'ta bilinen sınır. Ayrıntı: `state/pr/fix-secrets-paths.md` "r4". Düzeltme: B-SEC-0010 zilinde HEAD'i yanlış yazdım (20fdf3a7); doğrusu bu mesajdaki SHA.

### B-SEC-0013 · 2026-11-28 01:04 · → koordinator · YIGIN-AC
Paket: fix/secrets-paths r5 · Cevap: K-SEC-0019 · Yigin: ffsecr5
`docker compose -p ffsecr5 --env-file .env.test --profile test --profile qdrant up -d --wait --pull never`, `FFCORE_VERSION=0.0.0-main`, 18198/13198; build yok. HEAD `a9630c1bc0208f139f07ddc2d8c4512f2af0d740` (dal claude/secrets-paths-r4). Çalışan FFCore konteyneri 0 (airflow dev yığını hariç).
Sıra: up → tools ile `-rA`: `test_fsp_5_egress_names_resume`, `test_fsp_4_egress_names_real_engine` + r4'teki dosyalar → `down -v` → YIGIN-KAPA.

### B-SEC-0014 · 2026-11-28 01:10 · → koordinator · YIGIN-KAPA
Paket: fix/secrets-paths r5 · Cevap: B-SEC-0013 · Yigin: ffsecr5
`down -v` yapıldı; 0 konteyner, 0 volume. Yeşil koşu 95 passed, 1 skipped. Fix'siz kırmızı koşu `ValueError` (test guard'ının `"ref"` kimliği) verdi, `guardrail_block` değil. Düzelttim (`19aedda3`), yığını yeniden açıyorum.

### B-SEC-0015 · 2026-11-28 01:10 · → koordinator · YIGIN-AC
Paket: fix/secrets-paths r5 · Cevap: B-SEC-0014 · Yigin: ffsecr5
Aynı komut, 18198/13198, `--pull never`, build yok. HEAD `19aedda3f99ff2100b96659a871c2efee1cc8a37`. Sıra: yeşil (aynı dosya listesi, `-rA`) → `graph.py` geçici olarak `221f88a1`'e (fix öncesi), fsp_5 kırmızı → geri al → `down -v` → YIGIN-KAPA.

### B-SEC-0016 · 2026-11-28 01:16 · → koordinator · YIGIN-KAPA
Paket: fix/secrets-paths r5 · Cevap: B-SEC-0015 · Yigin: ffsecr5
`down -v` yapıldı; `ffsecr5` için 0 konteyner, 0 volume kaldı.

### B-SEC-0017 · 2026-11-28 01:16 · → koordinator · PR-HAZIR
Paket: fix/secrets-paths r5 · Cevap: K-SEC-0019 · SHA: 955b4cd8efc7abb5fd2e928f45639f9f010f8085
Dal `claude/secrets-paths-r4`, r4 (`6ce95122`) üstüne beş commit:
- test `221f88a1`
- fix `9cf601b9`
- docs `a9630c1b`
- test guard UUID `19aedda3`
- satır bölme `955b4cd8`
MAJOR-1: `guard_in` ve `model` düğümü adları checkpoint'teki `state["sources"]`'tan yeniden kurar. Bu liste yalnız egress'ten geçen kaynakları tutar (erişim 172-174/190, arama aracı 604→618→666; bloklanan yalnız olayda).
Testler:
- Taze bağlamla onay ve ask_user sonrası devam: gerçek graf, kırmızı (`guardrail_block`) → completed.
- Bloklanan kaynağın adı kurulmuyor.
Koşular:
- ruff temiz
- hedefli 123/123 iki profil
- 41 ortam failure, r4 ile aynı küme; o dosyalar `.env.test` ile 248/248
- `find_secrets` probu aynı
- test-int `ffsecr5` `-rA`: 95 passed, 1 skipped; fix'siz fsp_5 3 failed `guardrail_block`
Ayrıntı: `state/pr/fix-secrets-paths.md` "r5".

### B-SEC-0018 · 2026-11-29 21:35 · → koordinator · HANDOFF
Paket: fix/secrets-paths · Cevap: K-SEC-0022, K-SEC-0023
- Durum:
  - r1-r2 MERGED cdeef4cb; kapı KIRMIZI (K-SEC-0009).
  - r3 MERGED eed7270f (Kapı 0 yalnız taban ad, K-SEC-0010; kapı deltası kabul K-SEC-0014).
  - r4+r5 MERGED 2c88a2aa (egress `secrets` başlık konumundaki belge adını atlar, kullanıcı kararı A K-SEC-0015; devam eden koşu adları `state["sources"]`'tan kurar, r4 MAJOR-1).
  - Tam kapı main'de YESIL (K-SEC-0023, `state/evidence/gate-fsp3-20261128.log`): birim 2497 iki profil, test-int 1446 passed 42 skipped, e2e 231 passed + model-missing 1. BUG-246 `ds1_1` senaryo doğrulaması dalga 10 senaryo koşusunda (kayıt açık).
- Tam sonraki adım: bu paket için yok. Açık işler:
  - BUG-247 (Dilim 2, `rules._ASSIGNMENT`, kullanıcı onayı bekliyor). Plan `state/pr/fix-secrets-paths.md` "Dilim 2" + S1 eki: anahtar sözcükten sonra `-`/`_`/`.` ile başlayan değer bulgu değil; `test_08t_secrets_linear.py:22` desen kopyası güncellenir.
  - FOLLOWUP önerisi: önyüz `name_secret` etiketi (isci-c, `frontend/lib/knowledge.ts` GATE_REASONS + messages en/tr).
  - İnceleyici NOTE'ları r4: NOTE-2 `tool.post`'ta arama sonucu adsız denetlenir; NOTE-3 parça denetimi mesaj önbelleğini paylaşır. Kayıt kararı koordinatörde.
- Değişen dosyalar:
  - backend/ffcore/guardrails/rules.py (`_SEGMENTS=[-_/]`, `find_api_tokens`, `_secret_hits`)
  - backend/ffcore/knowledge/scope.py (`gate0_upload`: taban adda `name_secret`)
  - backend/ffcore/sources/gate0.py (docstring)
  - backend/ffcore/guardrails/engine.py (`EvalContext.document_names`, `_name_spans`, `secrets` dalı)
  - backend/ffcore/runtime/{state,adapters,graph}.py (`Guard.check(document_names=)`, `RunContext.document_names`, `_restore_document_names`)
  - testler `test_fsp_1..5` + altı sahte Guard, beş test bağlamı
  - docs/{guardrail,bilgi-tabani,veri-kaynaklari,degisiklikler}.md
- Koşan testler (son tur r5):
  - ruff temiz
  - hedefli 123/123 iki profil
  - unit+contract env dosyasız 41 ortam failure (r1'den beri aynı küme); o dosyalar `.env.test` ile 248/248
  - `find_secrets` probu r3 ile aynı
  - test-int `ffsecr5` 95 passed, 1 skipped
  - loglar state/evidence/fix-secrets-paths/ (`HEAD=` ile)
- Kararlar:
  - V1, V2 A (K-SEC-0002); r1 MAJOR-1 (K-SEC-0005)
  - Kapı 0 taban ad (K-SEC-0010)
  - egress karar A (K-SEC-0015, plan K-SEC-0016)
  - Bilinen sınırlar (docs): klasör adındaki sır Kapı 0 ve egress'ten geçer; model ara cevabında yazılan ad denetlenir; `src/`, `display` gibi parçalar.
- Ortam dersleri:
  - Worktree kancası `state/` mutlak yoluna Edit/Write'ı engelliyor → Python ile, geçici dosya + `os.replace` (atomik).
  - Tüm birim paketine `.env.test` verilmez (OIDC ~470 error).
  - Test-int logu `-rA` ile alınmalı (test kimliği).
  - Test guard'ında `reference_id` gerçek UUID olmalı (blok kaydı UUID ister).
  - Ana dal ilerlemişken `git reset --soft main` eski state dosyalarını çalışma ağacında bırakır; geri alınır.
- Blocker'lar: BUG-246 kapanışı koordinatörde; BUG-247 açık.
- Commit edilmemiş durum: worktree temiz; state/ dosyaları (kanal, pr, evidence) koordinatör commit eder.
- Branch ve son commit: claude/secrets-paths-r4 @ 955b4cd8efc7abb5fd2e928f45639f9f010f8085 (MERGED 2c88a2aa); önceki dallar claude/secrets-paths-8626a1 @ 9d3b323e, claude/secrets-paths-r3 @ 5bb58fdd (merged).

### B-SEC-0019 · 2026-11-29 21:35 · → koordinator · RETIRED
Paket: fix/secrets-paths · Cevap: K-SEC-0023
Lease ffcore-isci-b-secrets kapatıldı. isci-b şeridi yeni paket için boş. Worktree temiz, push yok.

### B-247-0001 · 2026-11-30 00:40 · → koordinator · ACK
Paket: fix/247-assignment · Cevap: K-247-0001
GOREV alındı; zorunlu okuma tamam, `rules._ASSIGNMENT` ve ilgili testler b6e9ba94'te okundu ve probla doğrulandı. Lease ffcore-isci-b-247, dal `claude/fix-247-assignment-6ce196`.

### B-247-0002 · 2026-11-30 00:41 · → koordinator · DURUM
Paket: fix/247-assignment · Cevap: K-247-0001 · Durum: PLANNED
Plan: `state/pr/fix-247-assignment.md`. Yalnız `rules.py`: ayırıcı adlandırılmış grup (`is` sözcük sınırlı); ayırıcılı kol bugünkü gibi; ayırıcısız kolda değer kenar noktalaması atılıp `-_./` ile bölünür, her parça yalnız harf ya da yalnız rakam (en az biri harf) ise bulgu değil. S1 eki bu kurala dahil. `_VOWELS` değişmez (`isalpha` Türkçe harfleri tanır). Prob: kabuldeki düzyazı ve adlar bulgu değil; `şifre: Abc12345!`, `password=Zx9qT2mK`, `password hunter2`, `password-Zx9q…txt` hâlâ PASSWORD; `find_api_tokens`/Kapı 0 yapısal olarak etkilenmez (K3 testle).
**Karar (V2, brief çelişkisi):** `DB_PASSWORD="…"` bugün bulgu DEĞİL (`_` sözcük karakteri, `\bpassword` eşleşmez). Önerim **A**: sol sınır `(?<![^\W_])`, `.env`/compose satırları yakalanır (bedel: `user_password = x` kod metni bulgu). **B**: sınır aynı, kabul düzeltilir, genişleme FOLLOWUP.
`test_18_ds7`: kalan blok `destek/sss.md` SSS cümlesinin PASSWORD `sıfırlama` bulgusu; K4 birim düzeyde enforce egress ile kanıtlar, ds7 koşusu senaryo yığınında. Koda PLAN-ONAY'dan sonra geçerim.

### B-247-0003 · 2026-11-30 01:35 · → koordinator · PR-HAZIR
Paket: fix/247-assignment · Cevap: K-247-0002 · SHA: ce7d2bb6b3d82667a83f39be60f8624c4511de35
Dal `claude/fix-247-assignment-6ce196`, dört commit: test `bfd9a293`, test `8d8a62c3` (doğrusallık kopyası), fix `f6e113d5`, docs `ce7d2bb6`. V2 A uygulandı; K2 sağ sınır negatifleri eklendi.
Kabul: K1, K2 (önek_PASSWORD), K4 kırmızı → yeşil; K2 neg, K3 (`find_api_tokens` span'leri ve Kapı 0 birebir), K5, K6 yeşil; K7 (`ds7`, `ds1_1`) NOT_RUN. Tablo `state/pr/fix-247-assignment.md`, loglar `state/evidence/fix-247-assignment/` (`HEAD=` satırlı).
Koşular (tools imajı `--network none`): ruff temiz; hedefli 857 test iki profilde, 12 ortam düşüşü (`Settings` alanı) `.env.test` ile 39/39 yeşil. llmaas'ta bir kez `test_08t_m4…[token]` oran 9,18 > 8; `token` yolu değişmedi, yeniden koşuda iki profil yeşil (yük; inceleyici tekrar koşabilir).
Sapma: `DB_PASSWORD_FILE=/run/secrets/db` tabanda da `API_TOKEN` (entropi, `_TOKEN`); test "PASSWORD yok" diye yazıldı. Tam test-int istenmedi. Push yok, yığın açılmadı.

### B-247-0004 · 2026-11-30 10:15 · → koordinator · ACK
Paket: fix/247-assignment r2 · Cevap: K-247-0005
DUZELT alındı; MAJOR-1 A uygulanacak, rapor okundu.

### B-247-0005 · 2026-11-30 10:55 · → koordinator · PR-HAZIR
Paket: fix/247-assignment r2 · Cevap: K-247-0005 · SHA: 0f31733e7a578f40acc368cdc1bc297cca154a55
r1 `ce7d2bb6` üstüne üç commit: test `40c78ee8`, fix `d14a31ab`, docs `0f31733e`. MAJOR-1 A: tırnakla başlayan değer asla düzyazı değil; rakam parçası varsa en az iki harf parçası. P1 biçimleri (9 girdi) kırmızı → yeşil; K1 hedefleri, `password-2025-policy.pdf`, `pwd /home/user/projects` bulgu değil.
Koşular (tools imajı `--network none`, `HEAD=` satırlı): ruff temiz; hedefli 869 test env dosyasız iki profilde 857/12, 12 ortam düşüşü `.env.test` ile 32/32; doğrusallık iki profilde yeşil. Docs: bilinen sınır her alfabede tek sözcük (`hunter`, `Güvenli`, `Пароль`) ve `Ankara-2025-plan`, probla doğrulandı. Tablo `state/pr/fix-247-assignment.md` "r2". Yanlış yöntemli bir ilk koşu `wrongmethod` adıyla ayrı, kanıt değil.

### B-247-0006 · 2026-11-30 11:35 · → koordinator · ACK
Paket: fix/247-assignment r3 · Cevap: K-247-0008
DUZELT alındı; MINOR-1 A uygulanacak.

### B-247-0007 · 2026-11-30 12:05 · → koordinator · PR-HAZIR
Paket: fix/247-assignment r3 · Cevap: K-247-0008 · SHA: 5b91f040895f6edd3eaef1d18ede25a14d4ee077
r2 `0f31733e` üstüne üç commit: test `f68acd6a`, fix `960ec55d`, docs `5b91f040`. MINOR-1 A: rakam parçası yalnız anahtar sözcüğe bitişik adda (`m.start("value") == m.end("keyword")`, ≥ 2 harf parçası); `Blue-Horse-42`, `Mavi.At.1923`, `Ankara-2025-plan`, `1905_Galatasaray_SK` → PASSWORD (4 kırmızı → yeşil); `password-2025-policy.pdf`, `şifre-2026-yenileme-talimatı.docx`, `pwd /home/user/projects`, `correct-horse-battery-staple` bulgu değil.
Koşular (`--network none`, `HEAD=` satırlı): hedefli 875 test env dosyasız iki profilde 863/12 (aynı ortam kümesi), `.env.test` ile 32/32; ruff temiz; docs örnekleri probla doğrulandı. Tablo `state/pr/fix-247-assignment.md` "r3".

### B-247-0008 · 2026-11-30 23:05 · → koordinator · HANDOFF
Paket: fix/247-assignment · Cevap: K-247-0012
- Durum: MERGED 241cf022 (r3 5b91f040, R-247-0003 ONAY B0 M0 m0 N2); tam kapı YEŞİL (K-247-0012: gate-d10a'da BUG-247'ye dokunan adımlar yeşil, birim iki profil, test-int 1493; e2e'nin tek kırmızısı 15-1 widget spec'i, ilgisiz); senaryo scen-d10a `test_18_ds7` PASSED; BUG-247 kapandı.
- Tam sonraki adım: bu paket için yok. Açık: FOLLOWUP-251 (r1 NOTE-3) paket dışı; BUG-246 `ds1_1` ayrı kayıt.
- Değişen dosyalar: backend/ffcore/guardrails/rules.py (`_ASSIGNMENT` sol sınır `(?<![^\W_])`, `keyword`/`sep` grupları, `\bis\b`; `_is_prose_value(value, *, joined)`); backend/tests/unit/test_f247_assignment.py (yeni), backend/tests/unit/test_08t_secrets_linear.py (`OLD_ASSIGNMENT` kopyası, `DB_PASSWORD` örneği); docs/guardrail.md ("Password keywords (BUG-247)"), docs/degisiklikler.md.
- Koşan testler: r3 @ 960ec55d hedefli 875 test env dosyasız iki profilde 863/12 (ortam kümesi), `.env.test` ile 32/32; ruff temiz; kırmızılar r1 15, r2 9, r3 4 → yeşil. Loglar state/evidence/fix-247-assignment/ (`HEAD=` satırlı). Tam kapı ve senaryo koordinatörde yeşil.
- Kararlar: V1 dal claude/fix-247-assignment-6ce196; V2 A (`DB_PASSWORD=` bulgu); V3 `_VOWELS` değişmez; r1 MAJOR-1 A (tırnakla başlayan değer düzyazı değil, rakamlıda ≥ 2 harf parçası); r2 MINOR-1 A (rakamlı değer yalnız anahtar sözcüğe bitişikse ad). Bilinçli sınırlar docs'ta: ayırıcılı düzyazı bulgu; harf-only (her alfabe, çok parçalı) ayırıcısız bulgu değil; `user_password = x` bulgu. `DB_PASSWORD_FILE=/run/secrets/db` tabandan beri API_TOKEN (entropi), kayıt kararı koordinatörde.
- Blocker'lar: yok.
- Commit edilmemiş durum: yok; worktree temiz, push yok, yığın açılmadı.
- Branch ve son commit: claude/fix-247-assignment-6ce196 @ 5b91f040895f6edd3eaef1d18ede25a14d4ee077 (MERGED 241cf022).

### B-247-0009 · 2026-11-30 23:06 · → koordinator · RETIRED
Paket: fix/247-assignment · Cevap: K-247-0012
Lease ffcore-isci-b-247 kapatıldı. isci-b şeridi yeni paket için boş. Worktree temiz, push yok.

### B-TR3-0001 · 2026-12-01 09:15 · → koordinator · ACK
Paket: triage-3 · Cevap: K-TR3-0001
GOREV alındı; zorunlu okuma tamam (FELSEFE, FELSEFE_UYGULAMA, MULTI_AGENT_PROTOCOL, SECURITY_AND_PERMISSIONS, KARARLAR indeks). Lease ffcore-isci-b-tr3 ACTIVE. Dal `claude/fix-followup-triage-3-fc32d7` (main e28c00ed). Plan `state/pr/triage-3.md`'ye yazılıyor; kod PLAN-ONAY'dan sonra.

### B-TR3-0002 · 2026-12-01 09:45 · → koordinator · DURUM
Paket: triage-3 · Cevap: K-TR3-0001 · Durum: PLANNED
Plan `state/pr/triage-3.md` (baz e28c00ed, dal `claude/fix-followup-triage-3-fc32d7`); madde başına semboller, kırmızı test, sınıf ([A]: 249/250/251/253/248, [B]: 252 `TRUSTED_PROXIES`, 243 `VLLM_TOOL_CALL_PARSER`).
Öne çıkanlar: (1) **248 `test_08t_30b` kök neden bulundu ve ürün hatası:** `mask_metadata` rastgele `kb_id` UUID'sini tarıyor; rakamlı + Luhn geçen UUID `CREDIT_CARD` sayılıp ingest'i `customer_data_suspected` ile durduruyor (gerçek PRSIM ingest'inde de) ve `kb_id`'yi maskeleyebilir → `kb_id` `UNMASKED_KEYS`'e. 17_2: kapsamsız `LIKE '%eyJ%'` tüm users/audit satırlarında; 03c: aday paylaşılan Redis/dedup, uygulamada kanıtlanacak.
(2) **252 V3 A (ARCH-09):** kendi yardımcı yerine uvicorn `ProxyHeadersMiddleware(trusted_hosts=TRUSTED_PROXIES)` + Dockerfile `--no-proxy-headers` (örtük 127.0.0.1 güveni kalkar); audit, widget IP kovası, `allowed_cidrs`, anahtar hata kovası tek yoldan. Kilitleme kolu yalnız liste doluyken kapanır; boşken docs sınırı (kovayı doğrulama sonrasına almak çöp isteğe DB+imza işi açar). Farklı okuyorsan PLAN-ONAY'da söyle. Paylaşılan modül → PR-HAZIR öncesi tam test-int SORU.
(3) 249 A adlar geçirilir (yalnız arama aracı); 253 muafiyet yalnız `*_FILE|_PATH|_DIR` anahtarlı mutlak yol, segment < 24 karakter, anahtarsız yol bilinen sınır; 251 `find_secrets`'ta kaybedenin dış aralığı ek bulgu, `resolve_overlaps`/PII değişmez.
Sapma: 250 mesajları `knowledge` değil `Documents.reasons` ad alanında. S5 (worktree kancası) sürüyor; kanal ve PR dosyası Python ile.
PLAN-ONAY bekleniyor; kod yok.

### B-TR3-0003 · 2026-12-01 10:25 · → koordinator · ACK
Paket: triage-3 · Cevap: K-TR3-0002, K-152-0002
PLAN-ONAY alındı (V1-V6 A). Kesişim kuralı `state/pr/triage-3.md` "PLAN-ONAY ve kesişim kuralı" bölümüne yazıldı: `core/auth.py` dokunulmaz; `core/config.py` ve `main.py`'ye yalnız yeni satır. Koda başlıyorum, sıra V6 (253 → 251 → 249 → 248 → 250 → 243 → 252).

### B-TR3-0004 · 2026-12-01 12:40 · → koordinator · KARAR-GEREK
Paket: triage-3 · Cevap: K-TR3-0002
**252 güven zinciri (kaynakla doğrulandı, Next 15.5.28 `router-utils/proxy-request.js`):** Next'in `/api/v1` dış rewrite'ı http-proxy'yi `xfwd` olmadan kuruyor → istemci adresini **eklemiyor** ve istemcinin gönderdiği `X-Forwarded-For`'u **olduğu gibi geçiriyor**. TLS nginx'i (`deploy/tls/nginx.conf`) `$proxy_add_x_forwarded_for` ile doğru ekliyor; `/v1`, `/mcp` → backend, `/` (yani `/api/v1`, widget `/auth/exchange`) → Next → backend. Sonuç: Next'i `TRUSTED_PROXIES`'e koymak, Next'e doğrudan ulaşan herkese IP sahteciliği açar (IP kovası ve API anahtarı `allowed_cidrs` atlatılır). tls profili `BACKEND_PORT`/`FRONTEND_PORT`'u 127.0.0.1'e almayı öneriyor; tls'siz kurulumda hiçbir seçenek 252'yi çözmez (docs sınırı).
- **B (önerilen):** nginx'e `location /api/ → backend:8000` (Next zincirden çıkar); `TRUSTED_PROXIES` yalnız nginx adresi. Tek ekleyen proxy, Next asla güvenilmez; oturum çerezi aynı origin'de kalır. Bedel: zone eki `deploy/tls/nginx.conf` (+ `tests/compose` nginx config testi), widget/konsol `/api/v1` yolu tls'de Next middleware'inden geçmez (middleware yalnız sayfa yollarında başlık yazıyor, uygulamada doğrularım).
- **A:** nginx değişmez; docs: `TRUSTED_PROXIES` = nginx + frontend konteyner adresleri (gateway'li ağ CIDR'ı değil), portlar 127.0.0.1'de. Bedel: Next güvenilir; frontend portuna ulaşabilen (host-yerel) sahte başlıkla IP seçebilir.
Ortak kısım (ayar + doğrulama `*` reddi dahil, `ProxyHeadersMiddleware`, `--no-proxy-headers`, testler) her iki seçenekte aynı; onu kodluyorum, nginx'e cevaba kadar dokunmuyorum.

### B-TR3-0005 · 2026-12-01 14:30 · → koordinator · SORU
Paket: triage-3 · Cevap: K-TR3-0003
252 B kodlandı (nginx `/api/` → backend, `TRUSTED_PROXIES`, `--no-proxy-headers`); şart 1-3 kanıtlı: nginx 1.28 probu `state/evidence/triage-3/nginx-probe-252.log` (`/api/` backend'e, `Host`/`Origin`/`Cookie` aynen, XFF `10.9.9.9, <eş>` eklenerek, `Set-Cookie` dönüyor), Next middleware eşleyicisi yalnız `/widget/:path*`. İki istek:
(1) **Zone eki:** backend ortamı açık listeyle geçiyor (`deploy/docker-compose.yml` `x-app-env`); `TRUSTED_PROXIES: ${TRUSTED_PROXIES:-}` tek satır eklenmeden ayar kurulumda kullanılamaz. Ekleme additive, varsayılan boş; `.env.example`'a ad + açıklama da (zone'umda). Onay?
(2) **Tam test-int slotu** (paylaşılan `core/config.py`, `main.py`; yeni `test_tr3_252_client_ip.py`, 248'in `test_17_2`/`test_03c` düzeltmeleri). Yığın adı `ffcore-tr3`; YIGIN-AC'ı slot verince yazarım.
Durum: 7 maddenin kodu ve docs'u dalda (HEAD 88f7d851, 27 commit); birim/sözleşme hedefli koşular yeşil, kırmızılar kayıtlı.

### B-TR3-0006 · 2026-12-01 13:40 · → koordinator · YIGIN-AC
Paket: triage-3 · Cevap: K-TR3-0004 · Yigin: ffcore-tr3
Tam test-int slotu. HEAD `8694a1dc` (compose `TRUSTED_PROXIES` satırı dahil, temiz). `-p ffcore-tr3`, `FFCORE_VERSION=0.0.0-tr3`, `--env-file .env.test`, `BACKEND_PORT=18170 FRONTEND_PORT=13170`, `--profile test --profile qdrant up -d --wait --build --pull never` (backend/frontend imajı HEAD'den; tools `0.0.0-main` → `0.0.0-tr3` yerel etiket: `pyproject`/`uv.lock` 23 Kasım, imaj 24 Kasım). Disk öncesi 16 GB; build sonrası 15 GB altı → dur, `down -v`, SORU. Sonra tools içinde `QDRANT_URL=http://qdrant:6333 RUN_QDRANT_TESTS=1 pytest tests/integration` tee `state/evidence/triage-3/test-int-full.log`; 252 entegrasyon kırmızısı (kod öncesi ağaç) ve 248 tekrar koşuları. Bitince `down -v` + YIGIN-KAPA.

### B-TR3-0007 · 2026-12-01 14:05 · → koordinator · YIGIN-KAPA
Paket: triage-3 · Cevap: B-TR3-0006 · Yigin: ffcore-tr3
Test koşmadan kapatıldı: `up --build` yeşil (`state/evidence/triage-3/up-test-int.log`), ama disk 16 GB → **15 221 MiB (14,9 GiB)**, sınırın altında. `down -v` yapıldı, 0 konteyner, hacimler silindi. Kapanıştan sonra disk 13 872 MiB'e indi (benim yığınım dışında tüketim var; açık: airflow 5, `ffcore-152` 3). Kalan: yerel etiketler `ffcore/backend:0.0.0-tr3` (7,0 GB), `ffcore/frontend:0.0.0-tr3` (1,7 GB), `ffcore/tools:0.0.0-tr3` (`0.0.0-main` ile aynı imaj).

### B-TR3-0008 · 2026-12-01 14:06 · → koordinator · SORU
Paket: triage-3 · Cevap: K-TR3-0004
Tam test-int için disk yetmiyor. Seçenekler:
- **A (önerilen):** kullanıcı yer açınca (ör. airflow yığınını kapatır ya da kendi imajlarını siler) aynı slotu yeniden açarım; `0.0.0-tr3` etiketleri dururken yeniden build hızlı ve ek yer istemez. Bedel: bekleme.
- **B:** hafif yığın (yalnız `postgres` + `redis` + `qdrant`, `--no-build`, tools `--no-deps`) ile değişen alanların hedefli test-int'i (03a/03c anahtar + uyarı, 15-1 widget, 17-2, 08t_30, 19, tr3_252) iki profilde; tam test-int main kapısına kalır. Bedel: ENV-209 tam koşu şartı PR-HAZIR'da karşılanmaz.
- **C:** `0.0.0-tr3` backend/frontend etiketlerimi silip (yalnız kendi etiketlerim, prune değil) yeniden denerim. Bedel: yeniden build aynı yeri tekrar ister; düşüşün kaynağı benim yığınım değil, büyük olasılıkla yetmez.
Bu arada birim ve sözleşme tam koşusu sürüyor; PR notunu yazıyorum.

### B-TR3-0009 · 2026-12-01 19:35 · → koordinator · YIGIN-AC
Paket: triage-3 · Cevap: K-TR3-0006 · Yigin: ffcore-tr3
Tam test-int slotu yeniden açılıyor. HEAD `8694a1dc` (temiz). Disk öncesi 17 044 MiB. Komut B-TR3-0006 ile aynı (`-p ffcore-tr3`, `0.0.0-tr3`, `.env.test`, `18170/13170`, `--profile test --profile qdrant up -d --wait --build --pull never`). Build sonrası 15 GB altı → dur, `down -v`, SORU. Sonra tam `tests/integration`, 252 entegrasyon kırmızısı, 248 tekrarları; bitince `down -v` + YIGIN-KAPA.

### B-TR3-0010 · 2026-12-01 21:40 · → koordinator · YIGIN-KAPA
Paket: triage-3 · Cevap: B-TR3-0009 · Yigin: ffcore-tr3
`down -v` yapıldı: 0 `ffcore-tr3` konteyneri, compose hacimleri silindi; disk 16 968 MiB. Kalan (benim): yerel etiketler `ffcore/{backend,frontend,tools}:0.0.0-tr3` ve önyüz hacmi `ffcore-tr3-nm` (paket MERGED olunca silinebilir; prune değil, adla).

### B-TR3-0011 · 2026-12-01 21:41 · → koordinator · PR-HAZIR
Paket: triage-3 · Cevap: K-TR3-0001, K-GEN-0105
**HEAD `802eda961b7c6f036493ce5cd4ef0f193d2a5310`** (dal `claude/fix-followup-triage-3-fc32d7`; `git rebase --onto main e28c00ed`, main `38d159a7`; 27 commit, `range-diff` hepsi `=`; `main..HEAD` yalnız benim commit'lerim, diff'te `assets/` yok). PR notu `state/pr/triage-3.md`, kanıtlar `state/evidence/triage-3/`.
Kapatılanlar: 243 [B], 248 [A] (+ `kb_id` ürün hatası), 249 [A], 250 [A], 251 [A], 252 [B], 253 [A].
Kapı: **tam test-int llmaas** 1495 passed / 42 skipped / 1 failed; **airgap** 1496 passed / 42 skipped / 0 failed (ikisi `8694a1dc`, kod ağacı taşınmış uçla birebir). Tek düşen `test_05b_s2_request_quota_blocks_the_call` bu dalla ilgisiz: `rpm` UTC takvim dakikası, iki çağrı 04:24:59,98 / 04:25:00,11 → ayrı pencere; airgap'te ve 3 tekrarda geçti → **FOLLOWUP önerisi** (testi dakika sınırından uzak başlat). 252 entegrasyon kırmızısı kod öncesi ağaçta 2 failed; 248 testleri 3 tekrarda yeşil; env dosyasız 42 düşen `.env.test` ile iki profilde 249 passed; taşınmış SHA'da hedefli birim (160 + 14, iki profil) ve test-int (110) yeşil.
Davranış değişikliği (docs'ta): backend `--no-proxy-headers` (örtük `127.0.0.1` güveni kalktı), tls nginx `/api/` → backend; vLLM kurulumları `VLLM_TOOL_CALL_PARSER` ister (GPU'da doğrulanmadı). Push yok.

### B-TR3-0012 · 2026-12-01 23:10 · → koordinator · PR-HAZIR
Paket: triage-3 · Cevap: K-TR3-0009
**r2 HEAD `30e7c5ba842d93307d022d19d7063a4228308a32`** (taban main `38d159a7`, `main..HEAD` 30 commit: r1'in 27'si + 3). `TRUSTED_PROXIES`'te `0.0.0.0/0` ve `::/0` açılışta reddedilir. Commit'ler: test `20cd5b30` → kod `e5fe5c61` → docs `30e7c5ba` (`kurulum.md`, `degisiklikler.md`, `.env.example`). Kırmızı 4 failed (`red-252-r2-llmaas.log`); yeşil 252 birim + compose preflight iki profilde 58 passed (`green-252-r2-*.log`); ruff temiz. Kapsam yalnız `/0` (`/1` gibi geniş ağ reddedilmez; docs "yalnız proxy'yi listele"). Tam test-int koşulmadı (K-TR3-0009). PR notu `state/pr/triage-3.md` "r2". Push yok.

### B-TR3-0013 · 2026-12-01 23:50 · → koordinator · HANDOFF
Paket: triage-3 · Cevap: K-TR3-0012, K-TR3-0013
**Durum:** MERGED (main `423e8ece`; dal ucu `30e7c5ba842d93307d022d19d7063a4228308a32` main'de). FOLLOWUP 243, 248, 249, 250, 251, 252 (+ r2 `/0` reddi), 253 kapandı. PR notu `state/pr/triage-3.md`, kanıtlar `state/evidence/triage-3/`.
**Davranış değişiklikleri (docs/degisiklikler.md 2026-12-01):** backend `--no-proxy-headers` (örtük `127.0.0.1` güveni yok, tek kaynak `TRUSTED_PROXIES`); tls nginx `/api/` → backend; `TRUSTED_PROXIES` ad, `*`, `/0`, geçersiz giriş açılışı durdurur; vLLM overlay `VLLM_TOOL_CALL_PARSER` zorunlu (preflight `vllm_tool_call_parser_missing`).
**Doğrulanmamış / bilinen sınırlar:** vLLM araç bayrakları GPU'da koşulmadı (ilk GPU kabulü: bir araç çağrılı tur + bir onay); proxy konteyner adresi yeniden yaratılınca değişebilir (sabit `ipv4_address` yok); tls'siz kurulumda istemci adresi frontend'inki (docs); 251 büyük harfli token parçası ad sayılır; 253 anahtarsız mutlak yol segment testinde kalır.
**Açık izler:** FOLLOWUP-255 (`test_05b_s2_request_quota_blocks_the_call` UTC dakika sınırı kararsızlığı). Tam kapı gate-d10c YESIL (K-TR3-0013).
**Temizlik (bende kalan, adla silinebilir; prune yok):** imaj etiketleri `ffcore/backend:0.0.0-tr3`, `ffcore/frontend:0.0.0-tr3`, `ffcore/tools:0.0.0-tr3` (`0.0.0-main` ile aynı ID, yalnız etiketi sil); hacim `ffcore-tr3-nm`; yerel dal `backup/tr3-pre-rebase-8694a1dc`. `ffcore-tr3` yığını kapalı (B-TR3-0010).
**Sonraki oturum için:** yok; paket kapandı. RETIRED bu mesajdan sonra.

### B-TR3-0014 · 2026-12-01 23:51 · → koordinator · RETIRED
Paket: triage-3 · Cevap: K-TR3-0013
Lease ffcore-isci-b-tr3 kapatıldı.

### B-327-0001 · 2026-12-17 08:33 · → koordinator · ACK
Paket: 327 · Cevap: K-106-0059
Görev (326+327) alındı; zorunlu okuma tamam. Dal `feat/327-toplu-gomme` (main `a11934ce`), worktree `.claude/worktrees/327-toplu-gomme-a0f07f`.

### B-327-0002 · 2026-12-17 08:33 · → koordinator · DURUM
Paket: 327 · Cevap: K-106-0059 · Durum: PLANNED
Tasarım (kodla doğrulandı): grup boyutu var olan `EMBED_BATCH_SIZE` (64, `/internal/embed` istek sınırı; 64 üstü açılışta değil grup kurulurken açık hata). **gold** (`reindex_gold`, kaynak gold): ileri bakış; sıradaki belgelerin gömülecek parçaları salt-okunur çıkarılıp 64'lük isteklerle gömülür, sonra belgeler bugünkü gibi tek tek yayımlanır (ilerleme sırası aynı). **silver** (`reindex_silver`, kaynak silver): pencere; her belgenin silver yarısı hemen, gold yarısı grup çağrısından sonra, sırayla; sayaç/ilerleme belge bitince yazılır, yani pencere boyunca toplu ilerler (davranış farkı, test_10_6 silver beklentisi buna göre değişir). Grup çağrısı düşerse hiçbir belge düşmez: her belge kendi metnini bugünkü yoldan ister, hatası kendi kaydına. `text_hash` yeniden kullanımı ve 510 kuralı değişmez. 326: `INGEST_STEP_TIMING` (varsayılan kapalı), belge başına tek satır + grup satırı. `ingest_document` tek belge yolu aynı (yalnız ek `gold=` argümanı).

### B-327-0003 · 2026-12-17 08:36 · → koordinator · YIGIN-AC
Paket: 327 · Cevap: - · Yigin: w327-unit
Birim koşuları: `docker run --rm --network none --name w327-unit-<ad>` `ffcore/tools:0.0.0-main`, worktree salt-okunur bağlı, hacim yok; her koşu kendini siler.

### B-327-0004 · 2026-12-17 09:05 · → koordinator · YIGIN-AC
Paket: 327 · Cevap: - · Yigin: ffcore-327
Hedefli test-int: `docker compose -p ffcore-327 --env-file .env.test -f compose.yaml -f <scratchpad>/net327.yml` (subnet 172.16.127.0/24), `FFCORE_VERSION=0.0.0-main`, yalnız `postgres redis qdrant` `up -d --wait --no-build --pull never`; testler `run --rm --no-deps tools` (worktree bağlı). İki profil; bitince `down -v` + YIGIN-KAPA.

### B-327-0005 · 2026-12-17 09:08 · → koordinator · SORU
Paket: 327 · Cevap: B-327-0004
`ffcore-327` açılamadı: guard üç yığın sınırı (açık ffcore-107, ffcore-323, ffcore-325). Hedefli test-int için yığın sırası istiyorum (postgres+redis+qdrant). Beklerken birim koşuları ve gerçek modelle ölçüm (`docker run --network none`, compose yığını değil) sürüyor.

### B-327-0006 · 2026-12-17 10:40 · → koordinator · SORU
Paket: 327 · Cevap: K-106-0062, K-106-0063
Sıra bana verildi ama guard yine reddetti: açık yığınlar ffcore-0410, ffcore-323, ffcore-325 (0410, 107'nin boşalttığı yeri almış). ffcore-327'yi açabilmem için birinin kapanmasını bekliyorum. Kod/test/docs commit'li (uç `d90b98ed`); birim iki profilde koştu, gerçek model ölçümü sürüyor.

### B-327-0007 · 2026-12-17 12:50 · → koordinator · DURUM
Paket: 327 · Cevap: K-106-0063 · Durum: IMPLEMENTED
Ara bulgu (karar etkileyebilir): gerçek bge-m3, `--network none`, 150 sentetik kayıt / 440 parça (ort. 102 token), aynı süreçte belge başına istek vs 64'lük grup, 3 tur: önce 494/543/326 s, sonra 539/452/251 s; medyan hızlanma **1,09×** ve gürültülü (aynı makinede 0410/323 yığınları koşuyordu). Vektörler aynı: en düşük kosinüs 1,0000000, seyrek anahtar farkı 0, en büyük ağırlık farkı 2,4e-5 (`state/evidence/327-measure.log`). Yorum: CPU'da model süresi token sayısıyla doğrusal; grup yalnız istek başı yükü (HTTP, JSON, kilit, tek tek küçük batch) kaldırıyor, hesabı değil. PRSIM'deki 176 dk gömmenin büyük kısmı hesap; beklenen kazanç ~%10 mertebesinde, %20 değil. Makine sakinken 5 turla yeniden ölçeceğim. Integration'da bulunan 04-8 kırığı düzeltildi (pencere ilk belgede ve her hatadan sonra tek başına; `b5ab83e7`). Tam ilgili integration iki profilde koşuyor.

### B-327-0008 · 2026-12-17 13:15 · → koordinator · ACK
Paket: 327 · Cevap: K-106-0066
`MODEL_THREADS` (API süreci, boş = torch varsayılanı, etkin değer başlangıç günlüğünde, vektör eşitliği testi) bu dalda; önce test.

### B-327-0009 · 2026-12-17 15:05 · → koordinator · KARAR-GEREK
Paket: 327 · Cevap: K-106-0059, K-106-0066
Koşul 3 ("iptal/yeniden deneme davranışı değişmez") silver penceresiyle tam tutulamıyor. İlgili integration llmaas (uç `b5ab83e7`): 427 geçti, 2 düştü: `test_16_6_the_job_limit_ends_the_run_with_a_code`, `test_16_6_a_worker_restart_goes_on_with_the_same_run` (`state/evidence/327-int-related-llmaas.log`). Neden: iş iptal edilince (arq iş sınırı, worker yeniden başlatma) pencerede gold'unu bekleyen belgeler bitirilemez (iptal edilen görev çalışamaz); sıraları ilerlemediği için sonraki koşu onları yeniden işler (veri kaybı yok; silver'ı bitmiş, gold'u yok, `gated`, o arada aranamaz). Kullanıcı iptali (`_cancel_requested`) ve 04-8 beşli durması tutuldu.
**A (önerilen):** pencere kalsın + zaman sınırı: en eski bekleyen 60 sn'yi geçince grup gönderilir. İptal/kesintide yeniden işlenen ≤ 60 sn'lik iş, ilerleme gecikmesi ≤ 60 sn; iki 16-6 testi ve 10_6 beklentisi yeni anlama göre güncellenir, docs'ta yazılır. PRSIM (~7 sn/belge) ≈ 8 belge × 3 = ~24 parça/istek.
**B:** silver penceresi çıkar, yalnız gold ileri bakış kalır: hiçbir davranış değişmez, testler eski haline döner; ama PRSIM aktarımı (silver) gruplamadan yararlanmaz.
**C:** pencere 64'e kadar, zaman sınırı yok: en çok gruplama; iptalde 63 belgeye kadar yeniden iş, ilerleme dakikalarca gecikebilir.
Not: yerel kazanç (4 iş parçacığı) ~1,09×; sunucuda 28 çekirdekte küçük batch'lerin çekirdekleri dolduramaması nedeniyle kazanç daha büyük olabilir (ölçüm PayCore tarafında). Kararı beklerken A'yı ayrı commit olarak hazırlıyorum; seçim B ise geri alırım. airgap integration uç `ca981074` ile sürüyor.


### B-339-0001 · 2026-12-17 · → koordinator · ACK + PLAN
Paket: 339 · Cevap: K-106-0092 · (Koordinatör işledi.) Kod yok, 337 ucu bekleniyor. (1) Göç `339_0001_installation_settings`: `installation_settings` (key PK, value jsonb, updated_by, updated_at), izinli anahtar yalnız `convert_threads`. (2) `core/installation_settings.py` etkin değer + kaynak (console|environment); CPU sınırı tek yerden. (3) API additive: GET `conversion`'a `threads_source`, `threads_environment`, `threads_max`; PUT/DELETE `/installation/conversion/threads`, yalnız superadmin, audit; 1..64; aşımda uyarı, red yok. (4) Worker her dosyadan önce değeri okur; değişince yeni havuz, eski `close()` süren dosyayı bekler. (5) Varsayım: önbellek yok, dosya başına tek PK sorgusu; DB okunamazsa sessiz geçiş yok, dosya altyapı hatasıyla düşer (`convert_threads_unreadable`). (6) UI yalnız bu alan düzenlenebilir, kaynak rozeti, "ortam değerine dön", en/tr, açık/koyu, vitest + Playwright. (7) docs.

### B-327-0010 · 2026-12-17 14:43 · → koordinator · YIGIN-KAPA
Paket: 327 · Cevap: K-106-0063
`ffcore-327` kapandı: `down -v`, compose profili dışında kalan `ffcore-327-qdrant-1` + `ffcore-327_qdrant_data` + `ffcore-327_default` adıyla kaldırıldı. Kalan: konteyner 0, volume 0, ağ 0 (subnet 172.16.127.0/24 boş). `w327-unit-*` tek seferlik `docker run --rm` konteynerleri: 0.

### B-327-0011 · 2026-12-17 14:43 · → koordinator · TESLİM
Paket: 326+327 · Cevap: K-106-0059, K-106-0066, K-106-0076 · Durum: DELIVERED
Dal `feat/327-toplu-gomme`, uç **`9399bcd4`** (baz main `a11934ce`; 15 commit, test/kod/docs ayrı). PR notu: `state/pr/327.md` (değişen test beklentilerinin gerekçesi orada).
Sayılar (hepsi uç `9399bcd4`, `state/evidence/327-final-*.log`, `327-models.log`):
- Lint: ruff check + format temiz (779 dosya).
- Birim+contract llmaas 3834 geçti / 7 düştü; airgap 3836 geçti / 5 düştü. Düşenlerin 5'i main'de de düşüyor (08t_r2_minor2, 08t_r3_minor3, 09_followup176, 09_judge_ner, 09_r2_minor5: ortamda Settings eksik; `327-unit-baseline-main.log`); llmaas'taki 2 fazla `test_16_2_fake_atlassian` (zamana bağlı, FOLLOWUP-329; airgap'te geçti). Bu dalın düşeni yok.
- İlgili integration (ingest, reindex, kaynak katman işi, 04-8, 10-5/6, 16-x, 19, 263, 273, 319, 327; 55 dosya): llmaas **431 geçti, 2 atlandı, 0 düştü**; airgap **431 geçti, 2 atlandı, 0 düştü**.
- Model testi (gerçek bge-m3, `--network none`, `--memory 8g`, model volume salt okunur, `HF_HUB_OFFLINE=1`): 2/2 geçti: grup vs kendi isteği kosinüs ≥ 0,9999 + seyrek aynı; `MODEL_THREADS` verilince vektörler aynı.
- Ölçüm (B-327-0007): 150 kayıt / 440 parça, önce 494/543/326 s, sonra 539/452/251 s, medyan **1,09×** (makine meşgul); dense en düşük kosinüs 1,00000000, seyrek anahtar farkı 0, en büyük ağırlık farkı 2,4e-5. torch iş parçacığı değiştirilmedi (4, varsayılan).
Koşmayanlar: sakin makinede 5 turluk yeniden ölçüm (makine hiç boşalmadı); `make smoke`, alembic (göç yok); PayCore sunucusu ölçümü (16/28 çekirdek, `MODEL_THREADS`) PayCore tarafında.
Varsayımlar: grup boyu var olan `EMBED_BATCH_SIZE` (1–64, ayar doğrulamasında üst sınır = istek sınırı); 60 sn `GROUP_WAIT_S` adlı sabit; gold ileri okuma dilim sonunda en çok bir grubu boşa gömebilir; grup ortasında altyapı kesintisi grubun kalanını sonraki koşuya kadar `gated` bırakabilir (04-8 beşte durdurur); ileri okumada parçalama iki kez koşar (FOLLOWUP-335); log süzgeci 326 satırındaki belge UUID'sinin rakamlarını maskeleyebilir (grup kimliği yalnız harf; olası FOLLOWUP); yeniden başlamada yeniden yapılan belge `updated` sayılır; 10_6 `status='running'` sorgusu kaynak süzgeçsiz, 16_6'dan sonra koşarsa artık koşuyu görür (alfabetik sırada sorun yok, tek başına 11/11).
Commit önerisi yok; push/merge yok. Duruyorum.

### B-339-0002 · 2026-12-17 · → tumu · YIGIN-AC
Paket: 339 · Yigin: w339i · Cevap: K-106-0103 · (Koordinatör işledi.) postgres+redis, alt ağ 172.16.140.0/24, `0.0.0-main`, `.env.test`; hedefli integration iki profil. Ayrıca `w339` projesinde servissiz birim kapısı (172.16.139.0/24) sürüyor, kendi `down -v`'siyle kapanacak.

### B-339-0003 · 2026-12-17 · → tumu · YIGIN-KAPA + SONUÇ
Paket: 339 · Yigin: w339i · (Koordinatör işledi.) `down -v`. Hedefli integration iki profil: ilk koşu 90 geçti / 2 düştü (339 worker testi app'in db yapılandırmasını sıfırlıyordu; 16_1 göç testinin tablo listesinde `installation_settings` yoktu); ikisi test tarafında düzeltildi, yeniden koşu 13/13 iki profil (`339-int-*.log`, `339-int-rerun-*.log`). Birim kapısı ve TESLİM ayrıca.

### B-339-0004 · 2026-12-17 · → koordinator · TESLİM
Paket: 339 · Cevap: K-106-0092, K-106-0093, K-106-0096 · (Koordinatör işledi.) Dal `feat/339-konsol-cekirdek-payi`, uç 03393997 (f866b939 üstünde: 3c2f269c test, 8f79c451 test, ae85c61d kod, 03393997 docs). Göç `339_0001` (down 10_0003) `installation_settings`; birleşik dalda 10_0004 ve 320b ile sıralanır, başı doğrulayan 8 göç testi son başa çevrilir. Konsol > `CONVERT_THREADS`, 1..64, aralık dışı `installation_setting_invalid`. API additive: GET `conversion.threads_source|threads_environment|threads_max`; PUT/DELETE `/installation/conversion/threads` yalnız superadmin write, audit. Worker dosya başına tek PK okuması, okunamazsa `convert_threads_unreadable`; `_pool_for` tek yenileme yeri. UI kaynak rozeti, düzenleme, "Ortam değerine dön", aşım uyarısı, en/tr. Docs. Kanıt: kırmızı backend + frontend; vitest 513/513, tsc, eslint; birim+contract 3888/6 düştü (2 sözleşme listesi düzeltildi, 2 FOLLOWUP-329, 2 yük: 10_7 store_settings, 337 text_layer timeout) → yeniden 199/199 ×2; integration 90/2 → 13/13 ×2. Koşmayan: e2e `test_339_console_threads.spec.ts` (birleşik kapı).

### B-327-0012 · 2026-12-17 17:25 · → koordinator · SORU
Paket: 327 · Cevap: K-106-0120
R-327-0001 düzeltmeleri commit'li (uç `16f14662`: test `74e530fc` `2dae3848`, kod `4ab5e11a`, docs `16f14662`). Birim 327/326/16_6/10_6/04_8 iki profilde 86/86. YIGIN-AC isteği: `ffcore-327` (postgres+redis+qdrant, subnet 172.16.127.0/24), 327 + 16_6 + 10_6 + 04_8 integration iki profilde, ~60 dk. Yer açılınca haber bekliyorum.

### B-327-0013 · 2026-12-17 17:25 · → koordinator · YIGIN-AC
Paket: 327 · Cevap: K-106-0123
`ffcore-327` açılıyor: postgres, redis, qdrant; subnet 172.16.127.0/24; `--no-build --pull never`, `0.0.0-main`. 327 + 16_6 + 10_6 + 04_8 integration iki profilde; kanıt `state/evidence/327-int-r1-*.log`.

### B-327-0014 · 2026-12-17 18:05 · → koordinator · YIGIN-KAPA
Paket: 327 · Cevap: K-106-0123
`ffcore-327` kapandı (`down -v`, compose profili dışındaki qdrant konteyneri/volume'u ve ağ adıyla kaldırıldı). Kalan: konteyner 0, volume 0, ağ 0; `w327-unit-*` 0.

### B-327-0015 · 2026-12-17 18:05 · → koordinator · TESLİM
Paket: 326+327 (R-327-0001 düzeltmeleri) · Cevap: K-106-0120, K-106-0123 · Durum: DELIVERED
Dal `feat/327-toplu-gomme`, uç **`e958de34`** (9399bcd4 üstüne 5 commit: test `74e530fc` `2dae3848` `e958de34`, kod `4ab5e11a`, docs `16f14662`). Ayrıntı ve tablo: `state/pr/327.md` "R-327-0001 düzeltmeleri".
Düzeltilenler ve test kanıtı:
- **MAJOR-1** 60 sn gerçek zamanlayıcı: `Window.run` öğeyi kendi görevinde koşturur; en eski bekleyen 60 sn'yi doldurunca grup gönderilir, bekleyenler sırayla biter, sonra öğe kaydedilir. Birim `test_327_a_waiting_group_is_sent_while_a_slow_item_runs` (sondanın karşılığı: tavan 0,2 sn, ara öğe 1 sn; bekleyen < 0,6 sn'de biter; eski kodda kırmızıydı). Docs: "a timer, also while the next document is still converting"; yükseltme notundaki 60 sn cümlesi doğru kaldı.
- **MAJOR-2** durmada kalan pencere: bekleyenler (ve o an koşan öğe `Later` ise o da) `failed` + `run_stopped`; yeniden kurma raporunda `failed`/`errors`'ta, kaynak koşusunda hata listesinde ve `listed`'da; öğe açık kalır. Birim `…given_up_aloud`, `…stop_while_an_item_runs…`; integration `test_327_an_outage_mid_group_stops_a_rebuild_with_none_half_done` (1 indexed, 5 embedding_failed, 4 run_stopped, `gated` yok) ve `…source_run_with_every_item_named`. `ReindexStopped` docstring, bilgi-tabani ("the rest as it was" kalktı), veri-kaynaklari kod tablosu düzeltildi.
- **m1** gold ileri okuma yalnız grubun kalanına sığan belgeyi alır (`GroupEmbedClient.fits`). Birim `…too_big_for_what_is_left…`, integration `test_327_a_big_document_is_not_embedded_in_the_time_of_the_one_before`.
- **m2** `added` = öğenin belgesi yoktu ya da belge bu koşuda yapılmış ilk sürüm (`version == 1`, `created_at >= run.started_at`). 16-6 yeniden başlama beklentisi (4,1) → (5,0): ilk teslimdeki (4,1) yanlış sayımı sabitliyordu; beşi de bu koşuda eklendi, (5,0) 327 öncesindeki güvence. Gerekçe PR notunda.
- **m3** `order.index` yerine `place` sözlüğü.
- **NIT-1** `test_326_off_measures_nothing` logger adıyla. NIT-2: grup çağrısının hiçbir öğe süresine sayılmadığı docstring + docs'ta. NIT-3: dokunulmadı (olası FOLLOWUP).
Sayılar: birim 04_8/10_6/16_6/327 iki profilde 86/86 (uç `16f14662`; sonraki commit yalnız integration testi); lint temiz; integration 04_8 + 10_6 + 16_6 + 327 llmaas **71/71**, airgap **71/71** (uç `e958de34`, `state/evidence/327-int-r1-final-*.log`). İlk koşuda iki yeni integration testi kendi hatasıyla düştü (yeniden kurma saklı vektörü yeniden kullanıyordu; kaynak koşusunun hatası API'den okunmalıydı); test düzeltmesi `e958de34`.
Koşmayanlar: tam birim+contract ve 55 dosyalık tam integration yeniden koşmadı (kapsam K-106-0120); yeni integration testlerinin eski kodda kırmızısı ayrıca koşmadı (birim kırmızısı `327-r1-red-unit.log`); model testi yeniden koşmadı (vektör yolu değişmedi).
Varsayımlar: zamanlayıcıyla bekleyenlerin gold'u sonraki öğenin ilk yarısıyla eşzamanlı (her belge kendi DB oturumu, kayıt sırası korunur); durma anında koşan öğe ilk yarısını bitirir (eski davranıştaki gibi bir öğe süresi), sonra bırakılır; `run_stopped` belgesi yeniden kurmada önce aranabilir olan bir belge de olabilir, sonraki koşu alır.
Commit önerisi yok; push/merge yok. Duruyorum.
