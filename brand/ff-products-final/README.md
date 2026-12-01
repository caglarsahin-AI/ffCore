# FFEngine ve FF Governance logoları (kullanıcı teslimi, 1 Aralık 2026)

Kaynak: `source-ffengine-ffgov.png` (1774×887, kullanıcının verdiği tek görsel; iki lockup koyu zemin halesiyle).
Türetme (PIL, elle anahtarlama): koyu lacivert hale parlaklığa göre saydamlaştırıldı, görsel ayırıcıdan ikiye bölündü,
sıkı kırpıldı. Açık tema sürümünde beyaz/gri wordmark pikselleri #0A192F'e çevrildi; FF işareti her iki sürümde aynı.

- `ffengine-lockup-{dark,light}.png`, `ffgov-lockup-{dark,light}.png`: siteye kopyalanan dosyalar
  (`site/src/img/brand/`), ürün sayfası hero'sunda tema başına gösterilir (`products.yaml → logo`).
- `ffcore-lockup-{dark,light}.png`: aynı düzende FFCore lockup'ı. Kullanıcı yalnız iki lockup verdiği için 'Core' harfleri
  mevcut wordmark'lardan piksel düzeyinde türetildi: C = G'nin çıkıntısı silinmiş hâli, o = Gov'dan, r = Engine'deki n'nin sol yarısı,
  e = Engine'in son harfi. İşaret FFEngine lockup'ındaki FF. Vektör gelince değiştirilmeli.
- `ffengine-mark.png`, `ffgov-mark.png` (+ `-512`): yalnız FF işareti, kare, şeffaf. İki üründe işaret aynıdır.

## Sözcükler tek fontla yeniden yazıldı (1 Aralık 2026, kullanıcı kararı)

Kaynak görselde Engine ve Gov farklı ölçekteydi (büyük harf ~89 ve ~116 px), Core ise elle birleştirilmişti; üç sözcük aynı
font ve ölçüde değildi. Bindirme denemesi mevcut Engine sözcüğünün **Poppins SemiBold Italic** ile ±2 px örtüştüğünü gösterdi.
`render_words_poppins.py` üç sözcüğü bu fontla, büyük harf yüksekliği 114 px (eski Core ölçüsü), üst y=72, ürün renginde yazar
ve aile işaretiyle (230 px, boşluk 26, yükseklik 268) birleştirir; çıktı buradaki ve `site/src/img/brand/` altındaki
`ff{core,engine,gov}-lockup-{dark,light}.png`. Font dosyası `brand/fonts/poppins/` (Google Fonts, SIL OFL 1.1, lisans yanında).
`recolor_words.py` ve `compose_with_family_mark.py` artık yalnız tarihçe; `source-ffengine-ffgov.png` kullanıcının orijinali.

Not: `render_words_poppins.py` ile her an yeniden üretilebilir; baskı ve tescil için yine vektör (SVG) sürüm istenmeli.
Önceki iki tur taslak (`brand/ff-products*`, `pazarlama/logo-taslaklari/ff-urunler*`) kullanıcı tarafından reddedildi.

## Sözcük renkleri (kullanıcı kararı, 1 Aralık 2026)

Sözcük kısmı ürün renginde, FF işareti ortak: Core turuncu, Engine mavi, Gov mor; ana sayfa hero çipleriyle aynı değişkenler
(koyu tema `--accent-2` #FF8A3D / `--cyan` #22d3ee / `--violet` #8b7cf6; açık tema #e06a1c / #0e9bb8 / #6d5bd0).
Üretici: `recolor_words.py` (bu klasördeki lockup'ları yerinde boyar ve siteye kopyalar; girdi beyaz ya da #0A192F sözcüklü sürümdür,
bu yüzden ikinci kez çalıştırmadan önce sözcük rengi zaten boyalıysa `lum.mean()>128` dalı açık tema dosyasında alfa'yı korur, koyu temada
turuncu/mavi/mor parlaklığı 0.9'un altına düşmediği için sonuç değişmez).

## İşaret: FF aile rozeti (kullanıcı kararı, 1 Aralık 2026)

Lockup'lardaki işaret artık ChatGPT görselinin mavi FF'si değil, sitedeki FF aile rozetidir (`site/src/img/brand/ff-mark-512.png`,
mavi-turuncu; ana sayfa hero kartındakiyle aynı). Üretici: `compose_with_family_mark.py` (rozet 230 px, sözcük satırları aynen taşınır,
ortak taban çizgisi; `ff*-mark*.png` artık aile rozetinin kare kopyası). Sıra: önce `recolor_words.py` (sözcük rengi), sonra bu betik.
`source-ffengine-ffgov.png` yalnız sözcüklerin kaynağı olarak kalır.

## Renk kılavuzu (kullanıcı kararı, 1 Aralık 2026)

İki palet vardır ve karıştırılmaz:

- **Kurumsal palet** (Axentra A işareti ve FF aile rozeti): mavi + turuncu. A'nın köşesindeki turuncu ile FF'nin ikinci F'si aynı
  vurgudur; işaret üründen ürüne değişmez (ikinci F ürün rengine boyanmaz, Engine/Gov'da maviye de çekilmez).
- **Ürün paleti** (yalnız lockup sözcüğü, ürün sayfası şeridi, hero çipleri): Core turuncu, Engine camgöbeği mavi, Gov mor.
  Turuncu iki palette de vardır: çekirdek ürün ailenin vurgu rengini alır; bu bir istisnadır, kural değildir.
  Engine ve Gov A'nın mavilerinden türetilmez: ürünler birbirinden ve işaretin birinci F'sinden ayrılmalı, koyu temada okunmalıdır;
  camgöbeği ve mor Axentra mavisinin renk çemberindeki iki komşusudur, uyum buradan gelir.
- Küçük boyda (favicon, uygulama ikonu, mono) yalnız aile rozeti kullanılır; ürün sözcükten anlaşılır.

Değerlendirilip reddedilen seçenekler: ikinci F ürün renginde (üç ayrı işaret, A köşesinin anlamı kaybolur); Engine/Gov'da iki F mavi
(asimetri, Core ayrıcalıklı); Engine/Gov sözcükleri A'nın mavilerinde (ayrışma ve koyu tema kontrastı gider).
