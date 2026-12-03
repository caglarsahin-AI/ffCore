# FFCore genel tanıtım destesi · sürüm 2 (3 Aralık 2026)

Sitedeki 3 Aralık 2026 değişikliklerinin deste karşılığı. Eski sürüm `ffcore-sunum/` değişmedi; karşılaştırma için ikisi yan yana durur.
Farklar: düz görünüm (`style.css`; geçiş, parıltı, gölge yok), kapak sola dayalı ve yeni rozetler, üç yeni slayt (3 konum cümlesi, 5 yönetici soruları, 7 yeteneğin işe karşılığı). Diğer slaytların metni aynı.
Üretim: `py -3.12 deckkit/build.py ffcore-sunum-v2`

---

# FFCore genel tanıtım destesi

- İçerik: `slides.yaml` (22 slayt). Düzenleme burada yapılır; `index.html` üretilmiş çıktıdır, elle düzenlenmez.
- Üretim: `py -3.12 deckkit/build.py ffcore-sunum-v2`
- Sunum: `index.html` çift tıkla açılır (ok tuşları, N notlar, P yazdır, `#12` ile slayta git).
- Görseller: `img/` (gerçek konsol ekranları açık/koyu çift, FFCore logosu, ağ dokusu). Çizimler ortak `deckkit/parts/`.
- Yeni kurum için bu klasörü kopyalayıp `slides.yaml` ve `img/` değiştirilir; ayrıntı `deckkit/README.md`.
