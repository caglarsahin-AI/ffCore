# fix/secrets-paths r4 inceleme

**Paket:** fix/secrets-paths (BUG-246) · **Dal:** `claude/secrets-paths-r4` · **SHA:** `6ce951228559ad971deff39c689f71076d89db8e`
**Delta:** `8fd940d2..6ce95122`, 4 commit: `2c6d5291` test, `ef153909` kod, `cac77ace` docs, `6ce95122` test satır bölme
**İstek:** K-SEC-0018 · **İnceleyici:** ffcore-inceleyici-d9b (Opus 5.5) · **Tarih:** 2026-11-28 · **Yığın:** yok

**Sonuç: DEGISIKLIK** · B0 M1 m0 N5

Muafiyet dar ve doğru kurulmuş:
- yalnız `secrets` kuralında, yalnız egress'te çalışıyor;
- yalnız `[n] <ad>` başlık konumunda, satır başında geçerli;
- yalnız bu çalıştırmada egress'ten geçmiş kaynakların adlarını kapsıyor.

Önbellek de güvenli yönde. Ancak ad kümesi yalnız `RunContext` içinde, bellekte tutuluyor. Onay ya da `ask_user` beklemesinden dönen, veya çöküşten sonra kaldığı yerden süren bir çalıştırma yeni bir `RunContext` alıyor. Bu durumda ad kümesi boş başlıyor, ama durumdaki SOURCES mesajı ve arama aracı sonucu adları taşımaya devam ediyor. Model düğümü bu mesajları yeniden egress'ten geçirdiğinde Confluence yolu yine bulgu veriyor ve çalıştırma `guardrail_block` ile düşüyor (MAJOR-1).

## Yöntem

- Kopyalar `git archive` ile alındı: `6ce95122` (yeşil) ve `2c6d5291` (kırmızı).
- Koşular tools imajı `ffcore/tools:0.0.0-rv` içinde, `--network none` ile.
- Prob `state/reviews/probes/fix-secrets-paths/rv_sec_r4_probe.py` dalın dışında duruyor. Gerçek `graph._egress_sources`, `_egress_text`, `_egress_messages`, `_tool_result_text` ve `prompting.user_message` fonksiyonlarını çağırıyor. Guard, `EngineGuard`'ın yaptığı gibi gerçek `engine.evaluate`'i `EvalContext(document_names=…)` ile çağırıyor.
- Kanıt: `state/evidence/fix-secrets-paths-r4-rv-{probe,unit}.log`. İkisi de `HEAD=6ce95122…` satırıyla başlıyor.

## Odaklar

### (1) Muafiyetin kapsamı ve arama aracı yolu

- **Yalnız `secrets`:** `_rule_findings` içinde yalnız `secrets` dalı `_name_spans` kullanıyor. PII, `tool_args` ve öteki kurallar değişmedi.
- **Yalnız egress:** `document_names`'i yalnız `graph._egress_text` dolduruyor. `input.pre`, `tool.post` ve `output.*` çağrıları bu alanı vermiyor; varsayılan değer `()`.
- **Yalnız başlık konumu:** desen `(?m)^\[\d+\] (<ad>)(?=[ ,(]|$)`.
  - `, page N` eki `,` ile karşılanıyor.
  - Girintili satır, iki boşluk ve adın hemen ardından gelen karakter eşleşmiyor; bu durumlar fail-closed (R3).
- **Yalnız egress'ten geçen kaynaklar:** ad kümesine `_egress_sources` döngüsünde, `kept.append` satırından sonra ekleniyor. Bloklanan parçanın adı eklenmiyor; `test_fsp_4_only_sources_that_passed_egress_fill_the_names` bunu sabitliyor.
- **Arama aracı adları gerçekten dolduruyor:**
  - `_search_tool` → `_egress_sources(ctx, hits)` aynı `ctx.document_names`'e ekliyor.
  - Araç sonucu `[{n}] {document_name} ({breadcrumb})` satırlarıyla kuruluyor ve `<tool_result>` zarfına sarılıyor; zarfın ilk satırı ayrı, bu yüzden `[n]` satır başında kalıyor.
  - Sonraki model çağrısında `_egress_messages` → `_egress_text` adları geçiriyor.
  - Prob R1: aynı çalıştırmada `allow`, `names=['confluence/DEMO/2001/2001.md']`.
  - Bkz. MAJOR-1 (devam eden çalıştırma) ve NOTE-2 (`tool.post`).

### (2) Önbellek anahtarında `document_names` yok

Güvenli yönde. Gerekçe:
- **Adlar yalnız büyüyor.** `ctx.document_names` üzerinde yalnız `.add` var; silme ve yeniden atama yok. Daha geniş ad kümesi daha geniş muafiyet demek. Bu yüzden daha dar kümeyle `allow` ya da maske almış bir metin, daha geniş kümeyle de en az o kadar serbest geçer. Önbellekten dönen sonuç hiçbir zaman olması gerekenden gevşek değil.
- **Blok önbelleğe yazılmıyor.** Blokta `StopRun` önbellek satırından önce atılıyor. Prob R2: ad kümesi boşken `StopRun`, `cached=0`; ad eklendikten sonra aynı metin `allow`, `cached=1`.
- **Önbellek çalıştırmaya özgü.** `egress_cache` `RunContext` alanı; çalıştırmalar arasında paylaşılmıyor.
- **Tek ince nokta (NOTE-3):** parça denetimi (`_egress_sources`, `names=()`) aynı önbelleği kullanıyor. Metni daha önce adlarla geçmiş bir mesajla birebir aynı olan bir parça, önbellekten `allow` alıyor; prob R2'de guard hiç çağrılmadı. Taze bağlamda aynı parça bloklanıyor. Yeni bir sızıntı değil: birebir aynı metin zaten dışarı çıkmıştı.

### (3) Parça metnine `[k] <ad>` gömen belge

- Parçanın kendisi önce `names=()` ile denetleniyor. `[1] confluence/DEMO/2001/2001.md` satırı taşıyan bir parça bu denetimde bloklanıyor ve mesaja hiç girmiyor (R3, `kept=0`). Yani muafiyet, parça denetiminden geçmiş metinden fazlasını açamıyor.
- Ad aralığı hesabı (R3):
  - Kendi satırındaki `[7] <ad>`: aralık yalnız adın kendisi, `allow`.
  - `<ad><anahtar>`: eşleşme yok, `block`.
  - `<ad> <anahtar>`: ad muaf, anahtar sayılıyor, `block`.
  - `<ad>/<anahtar>`: eşleşme yok, `block`.
- Muaf olan değer yalnız bu çalıştırmada başlıkta zaten geçen ad. Sınırı taşan bulgu sayılıyor; `test_fsp_4_finding_crossing_the_name_counts` da bunu sabitliyor.

### (4) PII ve öteki kurallar adı görüyor

- Diff yalnız `secrets` dalını değiştiriyor.
- `test_fsp_4_pii_still_sees_the_name` yeşil.
- Probumdaki PII denemesi `builtin` PII politikası veritabanı istediği için burada koşmadı; logda açıkça yazıyor. Bu yüzden dal testine ve kod okumasına dayanıyorum.
- Bir PII maskesi adın içini yeniden yazarsa ad yazıldığı biçimde bulunamıyor ve muafiyet uygulanmıyor (fail-closed). Docs bunu bilinen sınır olarak yazıyor.

### (5) Eşitlik, birim, test-int, ortam kümesi

- **`find_secrets` eşitliği:** `rules.py` diff'i 0 satır (`git diff --numstat` boş), yani `find_secrets` yapısı gereği aynı. İşçinin `r4-probe-find-secrets` logu da bunu gösteriyor.
- **Hedefli birim (benim koşum):** 11 dosya, fsp 1-4 ile 134, 08 ve 06a dokunulan testleri. Sonuç: llmaas 150 passed, airgap 150 passed.
- **Kırmızı:** `2c6d5291` üzerinde `test_fsp_4_egress_names.py` 11 failed, 1 passed (`find_secrets_unchanged`). Bu, işçinin commit edilmemiş ağaçtaki kırmızı logunu (11 failed) bağımsız olarak doğruluyor.
- **Ruff:** değişen 18 Python dosyası temiz.
- **Test-int:** işçinin logu `HEAD=6ce95122… Yigin=ffsecr4` ile başlıyor; sonuç 92 passed, 1 skipped. Log `-q` ile alınmış, dosya listesi yok.
- **Ortam kümesi:** env dosyasız tam koşu iki profilde 41 failed, 2452 passed. `FAILED` kümesi r3 ile aynı (diff 0, iki profil). `.env.test` ile yeniden koşu 248 / 248.
- İşçinin tam, hedefli ve ortam logları `cac77ace` üzerinde alınmış. `6ce95122` yalnız bir test satırını bölüyor; ruff2 ve test-int `6ce95122` üzerinde (NOTE-5).

### (6) Docs

- `guardrail.md` "Document names at egress", `degisiklikler.md`, `bilgi-tabani.md` ve `scope.py` docstring'i kod ile tutarlı.
- Dört bilinen sınır yazılmış: klasördeki sır, modelin ara cevabı, `[k] <ad>` satırı, yeniden yazılmış ad.
- Eksik olan: devam eden çalıştırma. Bu bir docs sınırı değil, MAJOR-1 olarak düzeltilmeli.

## Bulgular

### MAJOR-1 · Devam eden çalıştırmada ad kümesi boş, SOURCES mesajı yine bloklanıyor

**Ne:** `ctx.document_names` yalnız `retrieve` ve `_search_tool` içinde, `_egress_sources` tarafından dolduruluyor. Bu küme `RunContext` alanı ve kalıcı değil.
- `context_factory.build` her denemede yeni `RunContext` kuruyor.
- Onay ya da `ask_user` sonrası devam ettirme yeni bir arq işi (`queue.enqueue(run_id, resume)`).
- Çöküş sonrası sürdürme de checkpoint'ten başlıyor.

Bu üç durumda `retrieve` yeniden koşmuyor. Durumdaki mesajlar ise guard_in'in SOURCES mesajını ve arama aracı sonucunu `[n] <ad>` başlıklarıyla taşıyor. Model düğümü `_egress_messages(ctx, state["messages"])` ile hepsini yeniden egress'ten geçiriyor: önbellek boş, ad kümesi boş, Confluence yolu bulgu veriyor.

**Prob R1 (gerçek graph fonksiyonları, gerçek motor, `secrets` enforce):**

| Yol | Sonuç |
|---|---|
| İlk çalıştırma, model düğümü | `allow` |
| Devam eden çalıştırma, aynı mesajlar | `StopRun(guardrail_block)`, `names=[]` |
| Arama aracı sonucu, aynı çalıştırma | `allow` |
| Arama aracı sonucu, devam eden çalıştırma | `StopRun(guardrail_block)` |

**Etki:**
- `secrets` egress'te enforce edilen bir projede onay isteyen aracı (ya da `ask_user`'ı) olan bir agent, Confluence kaynağıyla onaydan sonra `guardrail_block` ile düşüyor.
- Onaylanan aracın yan etkisi o sırada gerçekleşmiş oluyor.
- Paketin amacı, yani Confluence cevabının enforce'ta geçmesi, bu yollarda sağlanmıyor.
- Bu bir gerileme değil: r3'te ilk çalıştırma da düşüyordu. Ama r4'ün kapattığını söylediği durum bu yollarda açık kalıyor ve hiçbir test bunu yakalamıyor.

**Öneri (işçinin kararı):** Ad kümesini kalıcı durumdan kurmak. `state["sources"]` yalnız egress'ten geçen kaynakların `public()` alanlarını, `document_name` dahil, tutuyor. `retrieve` → `guard_in` yolu `_source_payload(kept)` ile, arama aracı da `new_sources` ile bu alanı dolduruyor.
- Model düğümü `_egress_messages`'tan önce `ctx.document_names |= {s["document_name"] for s in state.get("sources") or []}` yapabilir.
- Ya da context kurulurken aynı işlem yapılabilir.
- Böylece "yalnız egress'ten geçenler" koşulu korunur.

**Test:** taze `RunContext` ile, aynı `state["messages"]` ve `state["sources"]` üzerinden `_egress_messages` (ya da `model` düğümü) çağrılmalı ve sonuç `allow` olmalı. Aynı test anahtar taşıyan bir parçayla `block` vermeli.

### NOTE-1 · Klasördeki sır artık egress'ten de geçiyor

`keys/<anahtar>/notes.md` gibi bir ad Kapı 0'dan (yalnız dosya adı) ve egress'ten (başlıktaki ad muaf) geçiyor. K-SEC-0015 kullanıcı kararı A bunu kabul ediyor; docs "passes both Kapı 0 … and egress" diyor. Bilgi olarak not edildi.

### NOTE-2 · `tool.post`'ta arama aracı sonucu adsız denetleniyor

`tools` düğümü her araç sonucunu, arama aracı dahil, `guard.check("tool.post", text, tool=name)` ile ad vermeden denetliyor. Yerleşik politikada `secrets` `_TEXT_STAGES` aşamalarında, yani `tool.post` dahil, tanımlı.
- Yerleşik politika monitor kipinde, dolayısıyla sorun çıkmıyor.
- Bir proje `secrets`'ı enforce ederse arama sonucu `tool.post`'ta bloklanıyor ve model `BLOCKED_TOOL_TEXT` görüyor. Prob R4: `block`.
- Bu r4'ten önce de vardı ve kullanıcı kararı A egress'le sınırlı. Kapsam dışı; koordinatör isterse ayrı bir FOLLOWUP açabilir.

### NOTE-3 · Parça denetimi mesaj önbelleğini paylaşıyor

Bkz. (2). Metni daha önce adlarla geçmiş bir mesajla birebir aynı olan bir parça, kendi `names=()` denetimini atlıyor. Aynı metin zaten dışarı çıktığı için yeni bir sızıntı yok; yalnız "parça metni asla muaf değil" yorumunun bir istisnası. Bilgi.

### NOTE-4 · Test-int logu `-q` ile alınmış

92 passed / 1 skipped PR notuyla tutuyor, ancak logda dosya ve test kimliği yok. r3 NOTE-4 ile aynı durum.

### NOTE-5 · Tam, hedefli ve ortam logları `cac77ace` üzerinde

`6ce95122` yalnız `test_fsp_4_egress_names_real_engine.py`'de bir satırı bölüyor ve ürün kodu değişmiyor. Benim hedefli koşum `6ce95122` üzerinde yapıldı. Kanıt zinciri tamam.

## Koşulan komutlar

| Komut | SHA | Sonuç |
|---|---|---|
| Prob R1-R4 | `6ce95122` | tablolar yukarıda |
| pytest, 11 hedefli dosya | `6ce95122` | llmaas 150 passed, airgap 150 passed |
| pytest `test_fsp_4_egress_names.py` | `2c6d5291` | 11 failed, 1 passed (beklenen kırmızı) |
| ruff check ve format --check (18 dosya) | `6ce95122` | temiz |
| `git diff --numstat` `rules.py` | `8fd940d2..6ce95122` | 0 satır |
| r3 / r4 tam koşu `FAILED` diff | işçi logları | 0 (iki profil) |

Koşu sonunda açık `ffcore-rv` konteyneri 0, volume'u 0.
