# mkt-ekran r1 inceleme raporu (hafif; test/araç kodu)

- **Paket:** mkt-ekran: Türkçe arayüzde kurgusal verili pazarlama ekran görüntüleri · **Sınıf:** [A] (ürün kodu yok)
- **SHA:** `a251786da651117dba3f623c3e8d54bde0ecaf35` (dal `feat/mkt-ekran`, baz `c26ccf58`; r1 `fc2560ee` + r2 deltası 5 commit; 17 dosya +1429)
- **İstek:** K-MKT-0004 (+ K-MKT-0007 SHA güncellemesi, gate-1632 boyunca yığınsız) · **İnceleyici:** ffcore-inceleyici-d9b (Opus 5.5) · 25 Kasım 2026
- **Sonuç:** ONAY · **Bulgu: B0 M0 m0 N3**

## Yöntem

| Adım | Nasıl | Kanıt |
|---|---|---|
| Kopya | `git archive a251786d` → scratchpad `pmkt/` (dal dışı) | — |
| Kod okuması | `c26ccf58..a251786d` tam: `backend/tests/fakes/fake_openai.py` + `mkt_tr.json`, `tests/mkt/seed.py`, `tests/mkt/belgeler/*.md`, `tests/mkt/odeme-openapi.yaml`, `frontend/tests/mkt/{data,global-setup,screens.spec}.ts`, `frontend/playwright.mkt.config.ts`, `Makefile seed-mkt`, `docs/onyuz.md` "Marketing screenshots", iki birim test dosyası; bağlam `backend/prompts/{memory_extract,platform_rules}.md`, `runtime/adapters.py` (`unknown_reply` derlemesi), `frontend/tests/e2e/screenshots.ts` (`E2E_SCREENSHOT_DIR`), `playwright.config.ts` (`testDir`), `deploy/docker-compose.yml` e2e ortamı | — |
| Birim testleri + probe | tools imajı, `docker run --network none` (yığın yok): `test_fake_openai_mkt.py`, mevcut `test_fake_openai_tool_mode.py`, **rv probe** `state/reviews/probes/mkt-ekran/test_rv_mkt_probe.py` (P1 gerçek prompt dosyaları, P2 sorular → kural, P3 önek dışı modeller); `tests/mkt/test_mkt_seed_unit.py`; ruff check + format | `state/evidence/mkt-ekran-r1-rv-unit.log` (19 + 11 passed) |
| Önyüz | e2e imajı, `--network none`: normal `playwright test --list`, `-c playwright.mkt.config.ts --list`, `tsc --noEmit`, eslint `tests/mkt` + config | `state/evidence/mkt-ekran-r1-rv-node.log` |
| Görüntü | `.worktrees/feat/mkt-ekran/assets/ffcore-sunum/img/` 20 dosyadan 4'ü açıldı: `11-chat-light-desktop`, `14-chat-used-dark-desktop`, `10bp2-approval-detail-dark`, `10c3-mcp-monitoring-light` | bu rapor |

Yığın açılmadı (gate-1632); canlı seed ve görüntü koşusu işçinin kanıtı (`state/evidence/mkt-r2-up-seed.log`, `mkt-r2-run.log`), yeniden üretilmedi.

## Odaklar

| Odak | Bulgu | Durum |
|---|---|---|
| (1) fake-llm `mkt-` dışında aynı | Tek ek dal `if model.startswith("mkt-")`, mevcut `tool`/`empty`/`slow` dallarından sonra; öneki olmayan model hiçbir yeni koda girmez. Mevcut `test_fake_openai_tool_mode.py` yeşil; P3: `ok-model`/`gpt-4o`/`slow-x`/`tool-x` → `hello`, `empty-x` → boş, mkt kuralına uyan Türkçe soruda da. İşçinin `test_01_client` 23/23 kanıtı var. | Temiz |
| (1) kuralsız `mkt-` isteği kodlu | Eşleşme yok → 500 `mkt_scenario_missing` + sorunun ilk 80 karakteri; araç sunulmamışsa aynı kod + sunulan adlar; platform kuralı yoksa `mkt_unknown_reply_missing`. Sessiz varsayılan cevap yok; üçü de birim testinde. | Temiz |
| (2) veri sınırı | Kişiler "Demo Yönetici", "Deniz Örnek", "Ece Kurgu", "Selin Taslak", "Mert Deneme"; kurumlar "Örnek Holding", "Örnek Lojistik A.Ş.", "Örnek Temizlik Ltd."; e-postalar `@example.com`; LDAP DN `DC=ornek,DC=local`; upstream `erp.ornek.local`. Dört belge "Kurgusal örnek belge" uyarısı taşıyor, içerik genel politika metni. IBAN, banka, PayCore, hasta/hastane yok (seed birim testi bunları tarıyor). OpenAPI belgesi "kurgusal örnek" diyor. Ödeme argümanında e-posta guardrail'le maskeli (görüntüde `[EMAIL_ADDRESS]`). | Temiz |
| (3) normal takım ve kapı | Normal config `testDir: "tests/e2e"`; `--list` → **Total 223 tests in 86 files**, mkt satırı 0 (kapının 1+222'siyle aynı). mkt config `--list` → 20 test / 1 dosya. `saveScreenshot` boş `E2E_SCREENSHOT_DIR`'da hiçbir şey yazmıyor, yoksa hata veriyor (FOLLOWUP-221); mkt koşusu yalnız `../assets/ffcore-sunum/img` ile belgelenmiş, `docs/images`'a yol yok. | Temiz |
| (4) seed idempotent, yalnız API/CLI | `seed.py` SQL içermiyor: 13b seed'in `Client`'ı (`/api/v1`) + `create-superadmin` CLI (parola stdin). 409 → anahtarla bul; ajan taslağı `covers` ile karşılaştırılıyor (API varsayılanları değişiklik sayılmıyor); bekleyen ödeme varsa yeni koşu yok; hafıza öğesi metinle aranıyor; `MKT_PASSWORD` yalnız ortamdan. İşçi kanıtı: ikinci seed `created 0, uploaded 0, runs 0`. | Temiz (NOTE-3) |
| (5) görüntüler | 11-chat: Türkçe arayüz, kaynaklı cevap `[1]` + iki kaynak kartı, "Kaynaklarda bulunamadı" + "Bu bilgi belgelerde yok.", tek konuşma, hafıza satırı yok (K-MKT-0005 3). 14-chat-used (koyu): TL tercihli bütçe cevabı + "Hatırladığım 1 maddeyi dikkate aldım" açık, liste iki konuşma (bütçe + seed'in ödemesi). Onay detayı (koyu): `tedarikci-odemeleri__createPayment`, Bekliyor, argümanlar maskeli. İzleme (açık): upstream `http://erp.ornek.local/api`, 6 istek, başarısız 0, son çağrılar 6× `listInvoices` Tamam. | Temiz (NOTE-2) |

## Bulgular

### NOTE-1: fake'in ürün prompt'larına iki bağı dal testlerinde yalnız sabit metinle sabit

`fake_openai.py` hafıza çıkarımını `MEMORY_PROMPT = "You keep a short memory"` ile, "bilmiyorum" cevabını `reply exactly: (.+)` deseniyle ürün prompt'larından tanıyor. Dalın birim testleri bu metinleri kendileri yazıyor (`SYSTEM`, `test_memory_extraction_learns_nothing`), `backend/prompts/` dosyalarını okumuyor. Bugün uyumlu: probe P1 gerçek `memory_extract.md` işaretini buluyor, gerçek `platform_rules.md` seed'in `unknown_reply`'ıyla derlenince fake tam olarak "Bu bilgi belgelerde yok." dönüyor. Prompt metni değişirse birim testleri yeşil kalır, kırılma ancak görüntü koşusunda kodlu hata olarak çıkar (fail-loud korunuyor, yalnız geç). Öneri (isteğe bağlı): birim testi iki prompt dosyasını okusun (P1 deseni).

### NOTE-2: 11-chat kaynak kartları sorunun bölümünü göstermiyor

Uzaktan çalışma cevabının kartları: `[1] izin-ve-uzaktan-calisma-politikasi.md › … · 1. Amaç · 2. Yıllık izin` ve `[2] yan-haklar-yonergesi.md › … · 1. Yemek kartı · 2. Eğitim desteği`. Cevap "3. Uzaktan çalışma" bölümünden; ikinci kart konuyla ilgisiz. Sebep büyük olasılıkla `FAKE_EMBED=1` sıralaması (**doğrulanmamış varsayım**; yığın açılmadı). Ürün davranışı değil, ama pazarlama görüntüsünde dikkatli bir okur fark eder. Öneri (pazarlama/koordinatör kararı): `ik-asistani` için seed'de `top_k: 1` ya da belgeyi bölümlere göre daha kısa tutmak; değilse kırpılmış kare.

### NOTE-3: PR notu seed birim testini olduğundan geniş anlatıyor

`state/pr/mkt-ekran.md` (satır 34 ve 92) `test_mkt_seed_unit.py`'yi "sahte istemciyle idempotentlik … ikinci koşu created 0" diye anlatıyor; dosyada sahte istemci yok, yalnız yardımcı yüklemler (`covers`, `pending_payment`, `known_memory`, `agent_memory_off`, `merge_definition`) ve veri sınırı taranıyor. İdempotentliğin asıl kanıtı canlı iki seed (`mkt-r2-up-seed.log`: ikinci `created 0, uploaded 0, runs 0`), o geçerli. Yalnız PR metni düzeltmesi.

## Testler

| Koşu | Sonuç |
|---|---|
| `test_fake_openai_mkt.py` + `test_fake_openai_tool_mode.py` + rv probe (P1-P3) | 19 passed |
| `tests/mkt/test_mkt_seed_unit.py` | 11 passed |
| ruff check + format (`tests/mkt`, fake, fake testi) | temiz, 9 dosya biçimli |
| normal `playwright test --list` | 223 / 86 dosya, mkt 0 |
| mkt config `--list` | 20 / 1 dosya |
| `tsc --noEmit`, eslint `tests/mkt` + config | temiz |

Tümü `--network none`, compose yığını yok; `ffcore-rv_node_modules` silindi, konteyner 0.

## Bırakılanlar

- Canlı seed, `test_01_client` ve 20 görüntülük Playwright koşusu yeniden üretilmedi (gate-1632; işçi kanıtı + koordinatör VERIFIED K-MKT-0007).
- Görüntülerden 4'ü açıldı; kalan 16'sı işçi ve koordinatör kontrolünde.
- İzleme görüntüsünde kenar çubuğu zemini 800 px'te bitiyor (tam sayfa çekim artefaktı, 17-3 r2 NOTE-2 ile aynı); deste kırpacaksa önemsiz.
