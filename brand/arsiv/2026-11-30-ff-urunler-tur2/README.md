# FF ürün işaretleri, 2. tur: FFEngine ve FF Governance (konsept taslakları)

Durum: seçim bekleyen taslak (30 Kasım 2026). Seçim föyü: `pazarlama/logo-taslaklari/ff-urunler-v2/sheet.png`.
İlk tur (`brand/ff-products/`) "FF + yanına eklenen öğe" idi ve reddedildi. Bu turda hiçbir öğe eklenmez;
fikri F harflerinin gövdesi, kolları, negatif alanı ya da iki F'nin birbirine ilişkisi taşır.

## Yöntem

- Hepsi elle yazılmış SVG (viewBox `0 0 100 100`). Yapay zekâ görsel üretimi yok, dış servis yok.
- PNG'leri makinede kurulu Playwright Chromium (headless shell) şeffaf zeminde render eder.
- Tek komut her şeyi (SVG, PNG, föy) yeniden üretir:

```
py -3.12 -X utf8 brand/ff-products-v2/make_ff_products_v2.py
```

- Her konsept kendi yerel koordinatında, düz (eğimsiz) çizilir; betik aile italiğini (`skewX(-14)`) uygular, bir kez render edip
  sınır kutusunu ölçer ve işareti 100'lük viewBox'a 86 birim genişlikte ortalar. Böylece sekiz konsept aynı boyutta durur.
- Harf geometrisi aile F'sinden türer (sap 14, üst kol 40 x 12, orta kol 22 x 11, yuvarlak dış köşe, inceltilmiş kol uçları);
  her konsept bu ölçüleri kendi fikri için değiştirir (ağır F, köşeli F, tek kalınlıkta şerit F).
- 32 px kuralı: en ince özellik 6 birim (kanal genişliği 6.5, katman kolu 9, şerit 11); en fazla 3 renk; ince detay yok.
- İşaretlerde harf dışında metin yok.

## Renkler

| Rol | Değer | Kaynak |
|---|---|---|
| Aile mavisi (sol F) | `#1E88E5` → `#1565C0` | ff-mark |
| Aile turuncusu | `#FF8A3D` → `#FF6B00` | ff-mark |
| FFEngine cyan | `#22D3EE` → `#0E9BB8` | `site.css` `--cyan` (koyu tema → açık tema değeri) |
| FF Governance violet | `#8B7CF6` → `#6D5BD0` | `site.css` `--violet` (koyu tema → açık tema değeri) |
| Rozet zemini | `#0F1724` düz, köşe yarıçapı kenarın %21.5'i | `ffcore-icon-512.png` ölçümü |

İki varyant:

- **aile** (`<ürün>-<k>.svg`): sol F mavi, sağ F turuncu.
- **ürün rengi** (`<ürün>-<k>-accent.svg`): sol F aile mavisi (ailenin sabiti), sağ F ürün rengi. FFCore mavi+turuncu,
  FFEngine mavi+cyan, FF Governance mavi+violet olur.

İki harfin birleştiği şeritlerde (Aktarma'nın ortak kolu, Döngü'nün U'su) renk, sol F'nin o noktadaki tonundan sağ F'nin
rengine kısa bir geçişle döner; ek renk yok.

## Konseptler

| Dosya | Fikir |
|---|---|
| `ffengine-a` Aktarma | Sol F'nin orta kolu kesintisiz tek şerit olarak sağ F'nin üst kolu olur: bir akış, iki aşama. |
| `ffengine-b` Kanal | Ağır F'nin içinden açık bir negatif kanal geçer: orta kol ucundan girer, gövdeden iner, ayaktan çıkar; harf borunun kendisi. |
| `ffengine-c` Döngü | Sağ F'nin gövdesi aşağı iner, sol F'nin altından dönüp onun gövdesi olur: tek şerit, iki durak. |
| `ffengine-d` Dallanan akış | Tek kalınlıkta şerit F: üst kol gövdenin kıvrılıp devamı, orta kol gövdeden kavisle ayrılan kol; akış dallanıyor. |
| `ffgovernance-a` Defter | Köşeli kesim, iki kol eşit ve ölçülü; iki harf aynı 20 birimlik satır ızgarasında, sağ F'nin üst kolu sol F'nin orta satırını paylaşır. |
| `ffgovernance-b` Ayna | İkinci F birincinin 180° dönmüşü; iki harf eklemesiz, kapalı ve nokta simetrik bir çerçeve kurar. |
| `ffgovernance-c` Soyağacı | Sağ F sol F'nin gövdesinden çıkar: gövdesi kavisle iner ve ana gövdeye bağlanır; ebeveyn ve çocuk tek soy hattında. |
| `ffgovernance-d` Katmanlar | Sol F bu kez önde ve bir satır yukarıda; dört kol eşit aralıklı dört katman olarak üst üste durur. |

## Dosyalar

Her `<ürün>` ∈ {`ffengine`, `ffgovernance`}, `<k>` ∈ {`a`, `b`, `c`, `d`}, `<v>` ∈ {boş (aile), `-accent`} için:

- `<ürün>-<k><v>.svg`: kaynak işaret, viewBox 0 0 100 100
- `<ürün>-<k><v>-192.png`, `<ürün>-<k><v>-512.png`: şeffaf zemin
- `<ürün>-<k><v>-badge-512.png`: koyu yuvarlak kare rozet (FFCore ikonu oranında), işaret %70
- `make_ff_products_v2.py`: üretici betik

Toplam 16 SVG, 48 PNG. Föy: `pazarlama/logo-taslaklari/ff-urunler-v2/sheet.html` ve `sheet.png` (1600 px).
