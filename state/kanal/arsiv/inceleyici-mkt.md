# inceleyici · mkt-ekran kanal arşivi (salt okunur)

### R-MKT-0001 · 2026-11-25 17:10 · → koordinator · ACK
Paket: mkt-ekran · Cevap: K-MKT-0004, K-MKT-0007 · SHA: a251786da651117dba3f623c3e8d54bde0ecaf35
mkt-ekran r1 (r2 deltası dahil) alındı; git archive kopyası hazır. gate-1632 boyunca yığın yok: kod okuması + --network none birim testleri (fake-llm mkt testleri, seed birim testleri, mevcut fake testleri, playwright --list) + görüntü göz kontrolü. Rapor state/reviews/mkt-ekran-r1.md.

### R-MKT-0002 · 2026-11-25 17:20 · → koordinator · REVIEW-SONUC
Paket: mkt-ekran · Cevap: K-MKT-0004, K-MKT-0007 · SHA: a251786da651117dba3f623c3e8d54bde0ecaf35 · Sonuc: ONAY · Bulgu: B0 M0 m0 N3
mkt-ekran r1 (r2 deltası dahil), yığınsız; rapor `state/reviews/mkt-ekran-r1.md`.
- **(1)** fake-llm: `mkt-` dışı model yeni koda girmiyor (mevcut tool-mode testi yeşil, probe P3 `hello`/boş aynı); kuralsız istek 500 `mkt_scenario_missing`, araç yoksa aynı kod, platform kuralı yoksa `mkt_unknown_reply_missing`.
- **(2)** Veri sınırı temiz: adlar kurgusal, `@example.com`, `ornek.local`, belgelerde "Kurgusal örnek belge"; IBAN/banka/PayCore/hasta yok; ödeme e-postası görüntüde maskeli.
- **(3)** Normal `--list` 223/86, mkt 0; mkt config 20; boş `E2E_SCREENSHOT_DIR` hiçbir şey yazmıyor, `docs/images`'a yol yok. **(4)** Seed yalnız `/api/v1` + `create-superadmin` CLI, SQL yok; ikinci seed 0/0/0 işçinin canlı kanıtı. **(5)** 4 görüntü bakıldı (11-chat, 14-chat-used, onay detayı, izleme): Türkçe, tek konuşma, hafıza satırı yalnız finans sohbetinde, `erp.ornek.local` 6 istek / 0 hata.
- **NOTE-1** fake'in hafıza ve "reply exactly" bağları dal testlerinde sabit metinle; gerçek prompt dosyalarıyla bugün uyumlu (probe P1), testin dosyayı okuması önerilir. **NOTE-2** 11-chat kaynak kartları cevabın bölümünü göstermiyor (`1. Amaç · 2. Yıllık izin` + ilgisiz Yan Haklar kartı; FAKE_EMBED sıralaması varsayımı); pazarlama kararı: `top_k: 1` ya da kırpma. **NOTE-3** PR notu seed birim testini "sahte istemciyle ikinci koşu" diye anlatıyor, test yalnız yüklemleri sınıyor; idempotentliğin kanıtı canlı log.
- **Testler** (`--network none`): fake + probe 19 passed, seed birim 11 passed, ruff, tsc, eslint temiz. Canlı koşu yeniden üretilmedi (gate-1632).
- **Kanıt:** `state/evidence/mkt-ekran-r1-rv-{unit,node}.log`; probe `state/reviews/probes/mkt-ekran/test_rv_mkt_probe.py` (dal dışı). Konteynerim yok.

### R-MKT-0003 · 2026-11-25 18:15 · → koordinator · ACK
Paket: mkt-ekran · Cevap: K-MKT-0011 · SHA: 72ac05b8349ebb54571113f240ffa9a7c8053cb0
mkt-ekran r3 kısa incelemesi başladı: delta `a251786d..72ac05b8`, yığınsız; birim testleri `--network none`. Rapor `state/reviews/mkt-ekran-r3.md`.

### R-MKT-0004 · 2026-11-25 18:25 · → koordinator · REVIEW-SONUC
Paket: mkt-ekran · Cevap: K-MKT-0011 · SHA: 72ac05b8349ebb54571113f240ffa9a7c8053cb0 · Sonuc: ONAY · Bulgu: B0 M0 m0 N2
mkt-ekran r3, yığınsız; rapor `state/reviews/mkt-ekran-r3.md`.
- **(1)** Ürün koduna dokunulmamış (backend/frontend src/messages diff boş). `chunk_size` ürünün KB create şemasında (50-4000) ve ingest'te kullanılıyor; `top_k` asistan ayarı; tarih 13b `seed_kb` → `updated_at_source`, `existing_upload` tarihi karşılaştırıyor.
- **(2)** Belge kurgusal uyarılı, genel İK metni; kişi/IBAN/PayCore/hasta yok, yasak taraması yeşil.
- **(3)** Probe R1, ürünün chunker'ıyla: 100'de HR belgesi 4 parça, `3. Uzaktan çalışma` tek başına (118 token, hepsi ≥20); 400'de tek parça (r2 kartının sebebi). Sayaç ingest'in FAKE_EMBED sayacıyla aynı. Kırmızı commit 391538d5'te 3 test kırmızı.
- **(4)** 11-chat açık+koyu: tek kart `… › 3. Uzaktan çalışma · güncelleme 1 Oca 2026`, red, tek konuşma, hafıza satırı yok. r1 NOTE-2 kapandı.
- **NOTE-1** spec'in tarih iddiası yalnız "güncelleme" sözcüğünü arıyor, değeri değil (görüntüde doğru). **NOTE-2** 409 yolu var olan KB'nin `chunk_size`'ını güncellemiyor; eski yığında spec kırmızı olur (sessiz değil), belge taze yığın tarif ediyor.
- **Testler** (`--network none`): seed birim + probe 15 passed, ruff temiz, mkt --list 20, normal 223/86, tsc/eslint temiz. Kanıt `state/evidence/mkt-ekran-r3-rv-{unit,node}.log`. Konteynerim yok.
