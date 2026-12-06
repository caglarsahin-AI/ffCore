# FFCore genel tanıtım destesi

- İçerik: `slides.yaml` (21 slayt: 19 ana akış, iletişim, Ek · Mimari). Düzenleme burada yapılır; `index.html` üretilmiş çıktıdır, elle düzenlenmez.
- Görünüm: `style.css` ortak `deckkit/deck.css`'in üstüne yüklenir (düz tasarım, 3 Aralık 2026: renk geçişi, parıltı, gölge yok; vurgu tek renk).
- Üretim: `py -3.12 deckkit/build.py ffcore-sunum`
- Sunum: `index.html` çift tıkla açılır (ok tuşları, N notlar, P yazdır, `#12` ile slayta git).
- Görseller: `img/` (gerçek konsol ekranları açık/koyu çift, FFCore logosu, ağ dokusu). Çizimler ortak `deckkit/parts/`.
- Yeni kurum için bu klasörü kopyalayıp `slides.yaml` ve `img/` değiştirilir; ayrıntı `deckkit/README.md`.
- Geçmiş: 3 Aralık 2026'ya kadarki 19 slaytlık, geçişli görünümlü sürüm git geçmişinde (`git show de1cc152:ffcore-sunum/slides.yaml`).
