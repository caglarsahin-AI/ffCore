# mkt-ekran · Türkçe arayüzde temsili verili pazarlama ekran görüntüleri

Durum: GOREV (25 Kasım 2026, kullanıcı onayı "A: şimdi, paralel"; istek "FFCore pazarlama içeriği" oturumundan). Sınıf [A] (yalnız test/araç kodu; ürün kodu değişmez). Rol isci-c, dal `feat/mkt-ekran` (main'den).

## Amaç

Sunum (`assets/ffcore-sunum/img`) ve video B-roll'u için müşteriye gösterilebilir ekran görüntüleri: Türkçe arayüz, kurgusal ama gerçekçi veri, gerçek ürün ekranları. Bugünkü görüntüler İngilizce ve test verili ("E2E agent", "e2e-alpha-…", fake-llm "hello").

## Kapsam

1. **Kurgusal seed** (kişi verisi yok; ad gerekiyorsa açıkça kurgusal, örn. "Deniz Örnek"): proje anahtarı `demo`; YZ asistanları "İK asistanı" ve "Finans asistanı"; Türkçe bilgi tabanı (kurgusal İK politikası, kurgusal tedarikçi sözleşmesi); bir onay kaydı (tedarikçi ödemesi 12.400 €, fatura F-2026-0412, argümanlar maskeli); bir hafıza öğesi ("Tabloları TL cinsinden isterim"); bir sınav suite'i ve sınavsız sürüm reddi (kapı); bir dizin grubu → rol eşlemesi. Seed yalnız ürünün API'si ve CLI'si üzerinden (doğrudan SQL yok), tek komutla tekrarlanabilir ve idempotent.
2. **fake-llm senaryo modu** (`backend/tests/fakes/fake_openai.py`, additive, ayrı ortam bayrağı örn. `FAKE_LLM_SCENARIO=mkt-tr`): soruya göre sabit Türkçe cevap; kaynaklı cevap, "bilmiyorum" reddi, onay gerektiren bir araç çağrısı. Bayrak yokken davranış birebir aynı; mevcut testler değişmez.
3. **Playwright pazarlama spec'i** ayrı dizinde ve ayrı config ile (`frontend/tests/mkt/`, normal e2e takımına ve kapıya **girmez**): locale `tr`, açık + koyu tema, 1280×800 masaüstü, `saveScreenshot` ile `E2E_SCREENSHOT_DIR` → `assets/ffcore-sunum/img`. `docs/images`'a dokunmaz (FOLLOWUP-221). Tek komut (`docs/onyuz.md`'ye bir satır).

## Ekranlar (dosya adı = destenin beklediği ad, `-light`/`-dark` çifti)

`10bp2-approval-detail` (ödeme onayı), `10a-members` (rol + erişim modu), `10bp2-agent-wizard-tools` (araç başına onay), `10bp1-kb-documents`, `10c3-mcp-monitoring`, `10c1-gate` (sınavsız sürüm reddi), `17-settings-mappings-desktop` (dolu eşleme satırı), `14-memory-desktop` (dolu); yeni: `11-chat-desktop` (kaynaklı cevap + "bilmiyorum"), `14-chat-used-desktop` (hafızadan tercih kullanıldı).

## Kurallar

- `assets/` altındaki deste ve video dosyaları pazarlama oturumunun; işçi yalnız görüntü dosyalarını üretir, deste/video/HTML'ye dokunmaz, görüntüleri commit etmez (yerleştirme ve commit pazarlama oturumu + koordinatör).
- İmaj kurma yok: yığın `FFCORE_VERSION=0.0.0-main` mevcut imajlarla (fake'ler ve önyüz kaynağı bağlı volume'dan gelir). Backend ürün koduna dokunmak gerekirse dur, SORU.
- Yığın `ffcore-mkt` (18180/13180). Tam yığın görüntü koşusu ağır sayılır: K-GEN-0047 + ENV-240 (kullanıcı yığınları kapalı, aynı anda tek ağır koşu), koordinatör izni ile.
- UI metni zaten `messages/tr.json`'da; spec yalnız locale seçer, yeni metin eklemez.

## Kabul → test

| Kabul | Kanıt |
|---|---|
| `FAKE_LLM_SCENARIO` yokken fake-llm davranışı aynı | mevcut `test_01_*` + fake kullanan hedefli test-int yeşil; yeni birim testi bayrak yok/var |
| senaryo modu üç cevap türünü üretir | birim testi (kaynaklı, bilmiyorum, araç çağrısı) |
| seed idempotent | aynı yığında iki kez koşu, ikinci koşu değişiklik yapmaz (çıktı sayımı) |
| 20 görüntü (10 × iki tema) üretildi, normal e2e takımı değişmedi | spec koşu logu + dosya listesi; `playwright test` (normal config) mkt spec'ini listelemez |
