# mkt-ekran r3 inceleme raporu (kısa; test/araç kodu)

- **Paket:** mkt-ekran · **Sınıf:** [A] (ürün kodu yok)
- **SHA:** `72ac05b8349ebb54571113f240ffa9a7c8053cb0` (delta `a251786d..72ac05b8`: `391538d5` test kırmızı, `72ac05b8` seed; 4 dosya +68 −17)
- **İstek:** K-MKT-0011 · **İnceleyici:** ffcore-inceleyici-d9b (Opus 5.5) · 25 Kasım 2026
- **Sonuç:** ONAY · **Bulgu: B0 M0 m0 N2**

## Yöntem

Delta tam okundu: `tests/mkt/seed.py`, `tests/mkt/belgeler/izin-ve-uzaktan-calisma-politikasi.md`, `tests/mkt/test_mkt_seed_unit.py`, `frontend/tests/mkt/screens.spec.ts`. Bağlam: `tests/e2e/scenarios/seed.py` (`seed_kb`, `existing_upload`, `Client.create`), `backend/ffcore/api/knowledge_schemas.py`, `knowledge/chunking.py`, `knowledge/ingest.py` (`_chunks_for`), `knowledge/embed.py` (FAKE_EMBED sayacı), `components/chat/source-cards.tsx`, `docs/onyuz.md` "Marketing screenshots". İki SHA `git archive` ile kopyalandı (dal dışı); testler `--network none`, yığın yok. rv probe: `state/reviews/probes/mkt-ekran/test_rv_mkt_r3_probe.py`.

## Odaklar

| Odak | Bulgu | Durum |
|---|---|---|
| (1) yalnız ürün ayarları | `git diff --stat a251786d..72ac05b8 -- backend frontend/src frontend/components frontend/messages` boş; ürün koduna dokunulmamış. `chunk_size` ürünün KB create şemasında (`ge=50, le=4000`, varsayılan 400), ingest `ChunkSettings.from_kb(kb.chunk_size, …)` ile kullanıyor; probe R2: seed gövdesi `{key, name, chunk_size}` şemadan geçiyor. `top_k` asistan bilgi ayarı (r1'de de vardı, 5→1). Belge tarihi 13b'nin `seed_kb` üçüncü öğesi → ürünün `updated_at_source` form alanı (FOLLOWUP-101); `existing_upload` tarihi de karşılaştırıyor, idempotentlik korunuyor. | Temiz |
| (2) veri sınırı | Belge hâlâ "Kurgusal örnek belge" uyarılı; eklenenler genel İK politika metni (izin devri, ulaşılabilirlik, VPN, cihaz kaybı bildirimi), kurum adı yalnız "Örnek Holding". Kişi adı, IBAN, banka, PayCore, hasta yok; seed birim testinin yasak taraması yeşil. | Temiz |
| (3) spec iddiaları | `toHaveCount(1)` + `toContainText("› 3. Uzaktan çalışma")` sıkı ve gerçek: probe R1 ürünün chunker'ıyla `chunk_size=100`'de HR belgesini 4 parçaya ayırıyor (`1. Amaç ve kapsam` 107, `2. Yıllık izin` 91, `3. Uzaktan çalışma` 118, `4 · 5` 104 token; hepsi ≥20 kapı eşiği), aynı belge 400'de tek parça (420, yol `… · 2. Yıllık izin`, r2 kartının sebebi). Birim testinin sayacı ingest'in FAKE_EMBED sayacıyla aynı (`embed.py:155`). Tarih iddiası gevşek (NOTE-1). Kırmızı commit `391538d5`'te üç test kırmızı, `72ac05b8`'de yeşil. | Temiz (NOTE-1) |
| (4) 11-chat görüntüsü | Açık ve koyu (`.worktrees/feat/mkt-ekran/assets/ffcore-sunum/img/11-chat-{light,dark}-desktop.png`, worktree HEAD `72ac05b8`): tek kart `[1] izin-ve-uzaktan-calisma-politikasi.md`, yol `İK politikaları › izin-ve-uzaktan-calisma-politikasi.md › 3. Uzaktan çalışma · güncelleme 1 Oca 2026`; cevap "haftada en fazla iki gün … [1]" bölümle tutarlı; ikinci soru "Kaynaklarda bulunamadı" + "Bu bilgi belgelerde yok."; tek konuşma, hafıza satırı yok; iki temada da okunur. r1 NOTE-2 kapandı. | Temiz |

## Bulgular

### NOTE-1: tarih iddiası yalnız "güncelleme" sözcüğünü arıyor

`screens.spec.ts:147` `trText("RunCards.sourceUpdated").replace(" {date}", "")` ile yalnız `güncelleme` sözcüğünü arıyor; tarihin değeri (`1 Oca 2026`) sınanmıyor. `source-cards.tsx:68` sözcüğü yalnız tarih varken yazdığı için "kartta bir tarih var" kanıtlanıyor, ama seed başka bir tarih gönderse (ör. yanlış belgeye ait) iddia yeşil kalır. Görüntüde değer doğru. Öneri (isteğe bağlı): `"güncelleme 1 Oca 2026"` ya da `seed` tarihinden biçimlenmiş metin.

### NOTE-2: var olan KB'nin `chunk_size`'ı yeniden seed'de güncellenmiyor

`Client.create` 409'da mevcut KB'yi döndürüyor, ayarlarını karşılaştırmıyor (ajanlardaki `covers` benzeri yok). r3 öncesi seed edilmiş bir yığında `make seed-mkt` HR KB'sini 400'de bırakır, `created 0` der. Sessiz kalmıyor: spec'in `toHaveCount(1)` ve bölüm yolu iddiaları görüntü koşusunda kırmızı olur; `docs/onyuz.md` de her koşuyu taze yığın + `down -v` ile tarif ediyor. Yalnız bilgi; düzeltme gerekmez.

## Testler

| Koşu | Sonuç |
|---|---|
| `tests/mkt/test_mkt_seed_unit.py` + rv probe (R1, R2) @72ac05b8 | 15 passed |
| aynı birim test @391538d5 (kırmızı commit) | 3 failed, 10 passed (beklenen) |
| ruff check + format (`seed.py`, birim test) | temiz |
| mkt config `--list` / normal `--list` | 20 / 1 dosya · 223 / 86 dosya |
| `tsc --noEmit`, eslint `tests/mkt` | temiz |

Kanıt: `state/evidence/mkt-ekran-r3-rv-unit.log`, `mkt-ekran-r3-rv-node.log`. Tümü `--network none`; `ffcore-rv_node_modules` silindi, konteyner 0.

## Bırakılanlar

- Canlı seed ve görüntü koşusu yeniden üretilmedi (istek yığınsız); görüntüler işçinin koşusu, koordinatör VERIFIED (C-MKT-0020 cevabı).
