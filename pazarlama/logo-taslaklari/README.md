# Axentra logo işareti taslakları

Tarih: 30 Kasım 2026. Çatı marka (Axentra) için 8 sade işaret; ürün ailesi rozeti (FF, `site/src/img/brand/ff-mark.png`) ayrı kalır.

## Taslaklar

| # | Dosya | Ad | Gerekçe |
|---|-------|----|---------|
| A1 | `a1-negatif-a.svg` | Negatif alanlı A | Tek yekpare üçgen; A'yı sayaç boşluğu ve ayak açıklığı çizer, 16 px'te bile blok olarak okunur. Renkli sürümde dikey ikiye bölünmüş (lacivert/mavi). |
| A2 | `a2-koseli-monogram.svg` | Köşeli monogram | Dik ayaklar üstüne 90° çatı: mimari, kurumsal ve kapı/portal çağrışımı; her yerde köşeli durur. |
| A3 | `a3-kesik-a.svg` | Kesik çizgili A | Çubuk sağ bacağı delip dışarı çıkar: "kesinlik, denetim" mesajı; kesik küçükte kaybolsa da A kalır. |
| A4 | `a4-cift-cubuk-a.svg` | Çift çubuklu A | İki paralel çubuk denge ve katmanlı güvence anlatır; çift çizgi sade ama ayırt edici bir imza. |
| A5 | `a5-zirve.svg` | Soyut zirve | Çatı + temel bloğu: koruma altındaki çekirdek; harf değil form, bu yüzden dil bağımsız. |
| A6 | `a6-ax-monogram.svg` | Ax monogramı | A'nın çubuğu çapraz bir payandaya dönüşüp sağ bacakla x yapar: "Ax" isme bağlı, tek jestle fark yaratır. |
| A7 | `a7-kare-a.svg` | Kare içinde A | Yuvarlak köşeli karo içinde negatif A: uygulama ikonu ve favicon için en güvenli zemin. |
| A8 | `a8-nokta-a.svg` | Nokta tabanlı A | 1-2-3 nokta dizilimi A'yı ve veri noktalarını aynı anda söyler; tepe noktası küçük vurgu alanı. |

Her işaret için üç dosya: `aN-<ad>.svg` (iki renk, viewBox 100×100), `aN-<ad>-mono.svg` (tek renk siyah), `aN-lockup.svg` (işaret + "axentra" wordmark, viewBox 520×120).

## Kurallar

- Renk: lacivert `#0A192F` birincil, mavi `#1E88E5` ikincil; turuncu `#FF6B00` yalnız küçük vurgu (yalnız A8 tepe noktası). Gradyan yok.
- Her işaret tek renkte çalışır; renk ikinci katman. Koyu zeminde beyaz tek renk kullanılır.
- İnce çizgi yok: en ince eleman 100 birimlik kutuda ≥ 11 birim (16 px'te ≈ 2 px).
- Kaçınılanlar: swoosh/yörünge, düğüm-çizgi ağ, dalga/akış, çubuk grafik, saydam katman yığını, üçten fazla renk.
- Wordmark: "axentra", küçük harf, ağırlık 800, `Inter, 'Segoe UI', Arial, sans-serif`. Inter kurulu olmadığı için föy Segoe UI ile çizilmiştir; metin SVG içinde yazı olarak durur, nihai seçimde outline'a çevrilmeli.

## Yöntem

- Yapay zekâ görsel üretimi ve dış servis yok; her işaret elle yazılmış SVG geometrisidir (polygon, path, mask/clipPath).
- Üretici betik tek Python dosyasıdır (scratchpad; çıktı bu klasör). Kontak föyü `sheet.html` 3 sütun: açık ve koyu zeminde lockup, 16/32 px favicon önizlemesi, gerekçe.
- `sheet.png` headless Chromium ile alındı: `chrome.exe --headless=new --disable-gpu --hide-scrollbars --window-size=1600,1600 --screenshot=sheet.png file:///.../sheet.html`, sonra PIL ile içerik yüksekliğine kırpıldı (1600×1434).

## Bilinen sınırlar

- A8'in 16 px sürümü nokta kümesi olarak okunur, A olarak zor; favicon için A7 ya da A1 tercih edilmeli.
- A3'teki kesik 16 px'te kaybolur (A kalır); A6'nın tek renk sürümü "çizgili A" gibi okunur.
- Lockup metni yazı tipine bağımlıdır; farklı makinede Inter/Segoe UI yoksa Arial ile çizilir.
