# Axentra işareti — vektör kaynağı ve paletler (30 Kasım 2026)

**Karar (kullanıcı, 30 Kasım 2026): palet P2 "FF uyumlu".** Bu klasör marka kaynağıdır (tüm paletler, mono dâhil);
siteye yalnız P2 dosyaları kopyalanır (`site/src/img/brand/axentra/`, betiğin sonundaki kopya adımı). Favicon'lar P2'den 16/32/48/180.

Kullanıcının seçtiği raster referans (katlanmış şerit "A", 450×136) elle SVG'ye çizildi;
yapay zekâ görsel üretimi ve dış servis yok. Üretici: `site/tools/make_axentra.py`
(`py -3.12 -X utf8 site/tools/make_axentra.py`; tüm SVG ve PNG'leri tek komutla yeniden üretir).

## Yöntem

- İşaret `viewBox 0 0 100 100`, üç düz poligon: sol bacak (önde, açık gradyan), sağ bacak (arkada,
  koyu gradyan), sağ bacağın alt-dış köşesinden kesilen vurgu üçgeni. Tepe yatay kat çizgisi (y=8);
  katın altında sağ bacağa düşen yumuşak gölge (siyah %35 → 0) kat izini verir. Yatay çubuk yok.
- Mono (P5) sürümde katlar maskeyle açılmış ince saydam boşluklarla okunur.
- Wordmark: "Axentra" 112 px / 800, "TECHNOLOGY" 33 px / 400, harf aralığı 23 px (altyazı üst sözcüğün genişliğine oturur; kullanıcı kararı 1 Aralık 2026, firma adı "Axentra TECHNOLOGY"), büyük harf.
  **Wordmark font'a bağlıdır** (`Inter, 'Segoe UI'`; bu makinede Inter yok, Segoe UI Bold kullanıldı);
  **seçim sonrası outline'a çevrilecek.**
- PNG'ler Playwright chrome-headless-shell ile `--default-background-color=00000000` (şeffaf) render edildi.

## Paletler (hex)

| Palet | Sol bacak | Sağ bacak | Vurgu | Not |
|---|---|---|---|---|
| P1 Referans | #3DB8F7 → #1A46D6 | #0F2FA6 → #1A5FD8 | #46E8F6 | görselden örneklendi |
| P2 FF uyumlu | #1E88E5 → #1565C0 | #1565C0 → #0D47A1 | #FF6B00 | FF rozeti mavisi + turuncusu |
| P3 Lacivert kurumsal | #1E88E5 | #0A192F (koyu zeminde #14305F) | #00E5FF | gradyan yok |
| P4 Tek renk mavi | #1E6BFF | #1446B8 | #1E6BFF | iki ton |
| P5 Mono | #000000 / #FFFFFF | aynı | aynı | kaşe, faks, filigran |

Zeminler: koyu #0A192F, açık #FFFFFF. Wordmark koyu zeminde #F4F1FF, açık zeminde #0A192F.

## Dosyalar

- İşaret: `mark.svg` (P1), `mark-p2.svg`, `mark-p3.svg`, `mark-p3-dark.svg`, `mark-p4.svg`,
  `mark-p5-black.svg`, `mark-p5-white.svg`
- Lockup: `lockup-{p1..p4}-{dark,light}.svg`, `lockup-{p1..p4}-{dark,light}-tech.svg` (altyazılı),
  `lockup-p5-black.svg`, `lockup-p5-white.svg` (altyazılı)
- PNG (şeffaf): `mark-{p1..p4}-{64,192,512}.png`, `lockup-*-900.png` (900×300),
  `favicon-{16,32,48}.png` (P1 işaret)
- Seçim föyü: `pazarlama/logo-taslaklari/palet/sheet.html` + `sheet.png` (1600 genişlik)
