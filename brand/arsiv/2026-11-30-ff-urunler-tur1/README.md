# FF ürün işaretleri: FFEngine ve FF Governance (konsept taslakları)

Durum: seçim bekleyen taslak (30 Kasım 2026). Seçim föyü: `pazarlama/logo-taslaklari/ff-urunler/sheet.png`.

## Yöntem

- Hepsi elle yazılmış SVG (viewBox `0 0 100 100`). Yapay zekâ görsel üretimi yok, dış servis yok.
- PNG'leri makinede kurulu Playwright Chromium (headless shell) şeffaf zeminde render eder.
- Tek komut her şeyi (SVG, PNG, föy) yeniden üretir:

```
py -3.12 -X utf8 brand/ff-products/make_ff_products.py
```

- Harf geometrisi: tek bir italik F yolu (`skewX(-14)`; sap 14, üst kol 40 x 12, orta kol 22 x 11, yuvarlak dış köşe, kol uçları inceltilmiş). Sol F yukarıda, sağ F aşağıda ve önde; ff-mark'ın ritmi. Her konsept bu FF'ye ürüne özgü tek bir öğe ekler.
- 32 px kuralı: öğelerin en ince kalınlığı 4.2 birim (32 px'te ~1.3 px), çoğu 6 birim ve üstü; en fazla 3 renk.

## Renkler

| Rol | Değer | Kaynak |
|---|---|---|
| Aile mavisi (sol F) | `#1E88E5` → `#1565C0` | ff-mark |
| Aile turuncusu | `#FF8A3D` → `#FF6B00` | ff-mark |
| FFEngine cyan | `#22D3EE` → `#0E9BB8` | `site.css` `--cyan` (koyu tema → açık tema değeri) |
| FF Governance violet | `#8B7CF6` → `#6D5BD0` | `site.css` `--violet` (koyu tema → açık tema değeri) |
| Rozet zemini | `#16213A` → `#0F1724`, köşe yarıçapı kenarın %21.5'i | `ffcore-icon-512.png` ölçümü |

İki varyant:

- **aile** (`<ürün>-<k>.svg`): mavi + turuncu harfler; öğe FFEngine'de turuncu, FF Governance'ta mavi.
- **ürün rengi** (`<ürün>-<k>-accent.svg`): sol F aile mavisi (ailenin sabiti), sağ F ve öğe ürün rengi. FFCore mavi+turuncu, FFEngine mavi+cyan, FF Governance mavi+violet olur; 32 px'te ürün renkten ayırt edilir.

## Konseptler

| Dosya | Fikir |
|---|---|
| `ffengine-a` Akış çizgileri | Sol F'nin iki koluna aynı yükseklikte iki akış çizgisi girer: veri harfin içinden akıyor. |
| `ffengine-b` Boru hattı | Tek bir şerit iki harfin içinden boydan boya geçer ve sağ F'nin orta koluyla birleşir: hat. |
| `ffengine-c` Görev düğümleri | İki üst kol birer düğümde biter, düğümler bir kenarla bağlanır: Airflow DAG'ındaki görev zinciri. |
| `ffgovernance-a` Halka | İnce bir halka iki harfi tek çerçevede tutar: tüm hat görünür alanda. |
| `ffgovernance-b` Köşe çerçevesi | Dört köşe parantezi harfleri hizalı, kontrol edilmiş bir alana oturtur. |
| `ffgovernance-c` Durum noktası | Sağ F'nin açık köşesinde tek bir durum noktası: her çalışmanın durumu bir bakışta. |

## Dosyalar

Her `<ürün>` ∈ {`ffengine`, `ffgovernance`}, `<k>` ∈ {`a`, `b`, `c`}, `<v>` ∈ {boş (aile), `-accent`} için:

- `<ürün>-<k><v>.svg`: kaynak işaret, viewBox 0 0 100 100
- `<ürün>-<k><v>-192.png`, `<ürün>-<k><v>-512.png`: şeffaf zemin
- `<ürün>-<k><v>-badge-512.png`: koyu yuvarlak kare rozet (FFCore ikonu oranında), işaret %70
- `make_ff_products.py`: üretici betik

Toplam 12 SVG, 36 PNG. Föy: `pazarlama/logo-taslaklari/ff-urunler/sheet.html` ve `sheet.png` (1600 px).
