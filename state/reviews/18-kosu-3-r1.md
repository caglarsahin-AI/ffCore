# 18-kosu-3 r1 inceleme raporu (hafif; test paketi)

- **Paket:** 18-kosu-3 · PoC sonrası senaryo kanıtı + 16/17 senaryoları · **Sınıf:** [A] (yalnız `tests/e2e/**`, `frontend/tests/**`)
- **SHA:** `32bc56bd3f85c2a5ebdbd397f9318dd50f8c1a97` (dal `test/18-kosu-3`, baz `adc83e2b`; 6 commit, 16 dosya +1347 −8)
- **İstek:** K-18K3-0005 · **İnceleyici:** ffcore-inceleyici-d9b (Opus 5.5) · 26 Kasım 2026
- **Sonuç:** ONAY · **Bulgu: B0 M0 m2 N4**

## Yöntem

| Adım | Nasıl | Kanıt |
|---|---|---|
| Kod okuması | `adc83e2b..32bc56bd` tam: `helpers18.py`, `conftest.py` (`superadmin`), `e2e.env`, `ftable.py` + `test_13b_ftable.py`, `test_18_{ds_sources,f4_quota,f5_f9_exam,f6_clause,f7_memory,id_identity}.py`, `test_18_f11_f13_content.py`, `test_18_f4_f9_gateway_feedback.py`, Playwright `test_18_17_keyboard_states.spec.ts`, Vitest `test_18_17_tr_values.test.ts`; bağlam `test_18_env_overlay.py`, `runtime/graph.py` (`sources` olayının yeri) | — |
| İşçi kanıtı | `state/pr/18-kosu-3.md`; `state/evidence/18k3-{e2e,e2e-only-2302,red-ftable,green-ftable,stackless,env-overlay,diag-ds7-guardrail,diag-secrets-paths}.log` | — |
| Yığınsız | `git archive 32bc56bd` kopyası; tools imajı `--network none`: yeni/değişen 8 senaryo dosyasında `--collect-only`, `test_13b_ftable.py` + `test_18_env_overlay.py`, ruff `tests/e2e`; e2e imajı `--network none`: Vitest yeni dosya, yeni spec `--list`, tsc, eslint | `state/evidence/18-kosu-3-r1-rv-stackless.log`, `18-kosu-3-r1-rv-node.log` |

Yığın açılmadı (istek: hafif, yığınsız).

## Odaklar

| Odak | Bulgu | Durum |
|---|---|---|
| (1) her senaryoda olumsuz test; assert'ler gerçek | F4: block 429 `quota_exceeded` + fake-llm'e istek yok; olumsuz warn 200 ve istek gidiyor; kapsam izolasyonu; konsol koşusu `failed`. `tokens.max_input: 1` zamanlamadan bağımsız, temizlik fixture'da. F5: `no_exam`, `stale_exam` (sınav geçtikten sonra düzenleme), düşüş `chat-fail` → `passed False` + compare `["regressed"]` + delta < 0, force 403/422; geçen sınavın `eval_run_id`'si sürüm satırında. F9: masking + ham e-posta yanıtta yok, 403, yabancı proje 404. F6: her chunk breadcrumb'ında `Madde `, `Madde 14` token'lı parçalarda; 5 MB `too_large` `gate0` kodlu. F7: 8 PII/ad örneği 400 + liste değişmiyor, sahiplik 403 ×2 + öğe kalıyor, kapalı 409. F11: `injection` kuralı 422 ve listede yok. DS: senkron sayıları kesin (6/5/1), `data_source_id`, olumsuz csv `out_of_scope` + aranamaz, eşleme öncesi analist göremiyor (kontrol) → sonra görüyor, prune refused + kod + metin, force 403/422, `deleted == 3`. ID: aynı 401 gövde, audit'te e-posta yok, geçici parola her uçta 403, aynı parola 400, kapatma oturumu 401 yapar, kendi hesabı 409. Her şeyi kabul eden assert yok; iki yerde gevşeklik (MINOR-1, NOTE-3). | Temiz (MINOR-1, NOTE-3) |
| (2) bayat skip → gerçek test, kırmızı kanıtı | `f4_3` ve `f9_3` skip'leri kaldırılıp ayrı dosyalarda gerçek teste döndü; eski fonksiyonlar yerine yönlendirme yorumu kaldı (çift sayım yok). Bunların "kırmızısı" 18-kosu-2'deki NOT_RUN; özellik var olduğu için klasik kırmızı mümkün değil, PR notu bunu açık yazıyor. `ftable` değişikliğinin kırmızısı gerçek: `18k3-red-ftable.log` `test_13b_ftable_7` `'Other' == 'DS'` ile düşüyor, `green` 6/6. | Temiz (NOTE-4) |
| (3) BUG-246 kırmızıları doğru davranışı bekliyor, eşik gevşetilmemiş | `ds1_1` ve `ds7` koşunun `completed` olmasını ve kaynakta `politikalar/seyahat.md` / SOURCES içinde talimatı bekliyor, doğru ürün davranışı. Ürün koduna ve `gates.py`/guardrail eşiklerine dokunulmamış (diff yalnız test). Teşhis logu kökü gösteriyor: egress `secrets#0` kaynak yollarını (`…/politikalar/seyahat`, 3,7 bit) API_TOKEN sayıyor. Ancak `ds7`'nin bloklanan isteğinde ikinci eşleşme BUG-247 (`sıfırlama`); BUG-246 düzeltmesi tek başına `ds7`'yi yeşile çevirmeyebilir (NOTE-1). | Temiz (NOTE-1) |
| (4) NOT_RUN 28 gerekçesi | r1 logunda 28 SKIPPED, her biri `NOT_RUN:` ile gerekçeli; F tablosu toplamı 28 (F1 2, F2 3, F3 1, F4 1, F5 1, F6 2, F7 1, F11 7, F12 4, F13 3, DS 1, ID 2). DRIFT-244 KARARLAR'da (K-18K3-0001 PLAN-ONAY satırı, 150 ve 488); F6 iki ve F13 bir satırı ona atıf yapıyor. F11_8 gerekçesi "08 tam teslim etmedi" (`LATER_RULE_TYPES`), olumsuzu `f11_8b` koşuyor. F7'nin `memory_requires_ner` skip'i fixture'da açık gerekçeli (bu koşuda NER vardı, 12 geçti). | Temiz |
| (5) `641e1271` e2e.env ve `ftable.py` | `.env.test` 17-3'te `fake-oidc` almış, örtü almamıştı; `test_18_env_1` main'de kırmızı (`18k3-stackless.log`), örtüye `fake-oidc` eklenince yeşil (`18k3-env-overlay.log`); ben de 32bc56bd'de 9/9 yeşil gördüm. Örtü yalnız sıra korunarak `[*base, "fake-llm"]`. `ftable`: `_DS_ROW`/`_ID_ROW` `\d+|_nr` alt çizgiyle bitiyor (`test_18_ds_nr_…` DS'ye, `test_18_f13_5` F13'e); sıralama F → DS → ID → Negative → Setup → Other; birim testi bunları sınıyor. | Temiz |
| (6) r0 yeniden başlatma gerekçesi | PR notunda: betik `E2E_PASSWORD`'ü her çağrıda yeniden üretmiş, seed ve e2e farklı parolayla → bütün üye girişleri 401; seed parola sıfırlamadığı için `down -v` + baştan. r0 logu ayrı adla (`18k3-e2e-r0-pwmismatch.log`), yeniden koşu sayısına katılmamış, düzeltme yazılmış. Tutarlı ve kanıtlı. | Temiz |

## Bulgular

### MINOR-1: `ds2_2`'nin koşu kaynakları olumsuzu boş geçebilir

`test_18_ds2_2_unmapped_folder_stays_hidden` analistin koşusunda `not any("destek/" in n for n in names)` diyor; `sources_of(run)` `sources` olayı yoksa `[]` döner, koşunun durumu ya da kaynak listesinin boş olmadığı sınanmıyor. Soru metni (`SSS` = "Şifre sıfırlama talepleri…") BUG-247'ye takılıyor (`18k3-diag-secrets-paths.log`: `PASSWORD … sıfırlama`), yani bu koşu egress'te `guardrail_block` ile düşüyor olabilir. `runtime/graph.py:167` `sources` olayını retrieval düğümünde, modelden önce yayıyor; bu yüzden bugün olumsuz büyük olasılıkla anlamlı (**doğrulanmamış varsayım**; koşu durumu logda yok). Ama retrieval'dan önce düşen bir koşu (input aşaması, kota, hata) testi yeşil bırakır. Öneri: `assert sources_of(run)` (eşleme sonrası analist `politikalar/`'ı görür) ya da kaynak listesinde en az bir `politikalar/` belgesi; isteğe bağlı olarak soruyu BUG-247'ye takılmayan bir cümleyle değiştirmek.

### MINOR-2: DS hedefli yeniden koşusunun kanıtı 32bc56bd değil, commit edilmemiş ağaç

PR notu "hedefli yeniden koşu 1/2: `test_18_ds_sources.py` | `32bc56bd` | 9 passed, 2 failed" diyor; `18k3-e2e-only-2302.log` ilk satırı `HEAD=fea05c32…`, saat 23:02:26. `32bc56bd` 23:04:06'da commit edilmiş. Yani koşu `fea05c32` + commit edilmemiş `SSS_PROSE` değişikliğinde yapılmış ve log bunu söylemiyor (aynı paketteki `red-ftable`/`stackless` logları "+ uncommitted" diye doğru yazıyor). İçerik büyük olasılıkla aynı (`32bc56bd` yalnız +10 satır o paragraf), ama kanıt satırı yanlış SHA'yı gösteriyor. Öneri: PR tablosunda satırı "`fea05c32` + commit edilmemiş 32bc56bd farkı" diye düzeltmek; ya da kapıda DS'yi 32bc56bd'de yeniden görmek.

### NOTE-1: `ds7` yalnız BUG-246 değil, BUG-247'ye de bağlı

`18k3-diag-ds7-guardrail.log`: `ds7`'nin koşusu (`0c6239e2`) egress'te iki eşleşmeyle düştü: kaynak yolu (BUG-246) ve `*****lama` (sss.md parçasındaki "Şifre sıfırlama", BUG-247). PR notu `ds7`'yi "beklenen kırmızı: BUG-246" diye etiketliyor ve "fix paketinde yeşile dönmeleri gerekir" diyor. BUG-246 düzeltmesi tek başına `ds7`'yi yeşile çevirmeyebilir (admin `destek/` belgesini görüyor, SOURCES'a girebilir). Öneri: fix paketinin kabulüne "`ds1_1` BUG-246 ile, `ds7` BUG-246 + BUG-247 ile yeşil" yazılsın ya da BUG-247 aynı pakette düzeltilsin.

### NOTE-2: yığınsız ön-var kırmızı kanıtı host Python'unda koşmuş

`18k3-stackless.log` traceback'leri Windows yolları (`tests\e2e\…`, `C:\Users\…\Python312\…subprocess.py`) gösteriyor; `test_13b_6` host'ta `make` olmadığı için düşüyor. `test_18_env_1` kırmızısı doğru bulgu, ama koşu tools konteynerinde değil. Bilgi; bir sonraki yığınsız kanıt tools imajında `--network none` olsun.

### NOTE-3: iki assert olabileceğinden gevşek

- `test_18_f6_2_run_sources_carry_the_clause` yalnız her kaynağın breadcrumb'ında `Madde ` olduğunu sınıyor; sorulan `token(7)` için `Madde 7`'nin kaynaklarda olduğu sınanmıyor (`f6_1` aynı şeyi aramada `Madde 14` için yapıyor). FAKE_EMBED sıralaması yüzünden bilinçli olabilir; öyleyse yorumda yazılsın.
- `test_18_id2_1` audit'te `len(reasons) >= 2` diyor; üç ret beklenen nedenlerle eşlenmiyor (ör. pasif + yanlış parola'nın `bad_password` sayılması doğru mu). Beklenen neden kümesi yazılırsa daha sıkı olur.

### NOTE-4: skip → gerçek testlerin kırmızısı NOT_RUN geçmişi

`f4_3` ve `f9_3` için "önce kırmızı" kanıtı 18-kosu-2'deki NOT_RUN satırı; özellik main'de olduğu için test ilk koşuda yeşil. PR notu bunu açık yazıyor; K-18K3-0001 ile tutarlı. Bilgi.

## Testler (yığınsız, `--network none`)

| Koşu | Sonuç |
|---|---|
| `--collect-only` 8 senaryo dosyası | 76 test toplandı, hata yok |
| `test_13b_ftable.py` + `test_18_env_overlay.py` | 9 passed |
| ruff check + format `tests/e2e` | temiz, 27 dosya biçimli |
| Vitest `test_18_17_tr_values.test.ts` | 2 passed |
| Playwright `--list` yeni spec | 4 test / 1 dosya |
| `tsc --noEmit`, eslint (yeni TS) | temiz |

`ffcore-rv_node_modules` silindi, konteyner 0, volume 0.

## Bırakılanlar

- Canlı senaryo koşusu yeniden üretilmedi (istek yığınsız); işçinin `18k3-e2e.log` (r1 4/106/28) ve `18k3-e2e-only-2302.log` (DS 9/2/1) kanıtına dayanıldı.
- `ds2_2` analist koşusunun gerçek durumu (`failed`/`completed`) logda yok; MINOR-1'deki varsayım buna bağlı.
