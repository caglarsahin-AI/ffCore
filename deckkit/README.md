# deckkit · FF ailesi sunum üreticisi

Klasör tabanlı sunum: her kurum için ayrı bir klasör, içinde `slides.yaml` (içerik), `img/` (görseller),
isteğe bağlı `parts/` (kuruma özel çizimler) ve üretilmiş `index.html` (tek dosya, çift tıkla açılır).

```
assets/
  deckkit/            ortak: build.py, deck.css, deckkit.py (ikonlar, JS), parts/*.svg, README.md
  ffcore-sunum/       genel tanıtım (müşteri adı yok): slides.yaml, img/, index.html
  exporgin-sunum/     Exporgin teklifi: slides.yaml, img/, parts/ (ezen çizimler), index.html, v0.html (eski sürüm)
```

## Üretim

```
py -3.12 deckkit/build.py ffcore-sunum
py -3.12 deckkit/build.py exporgin-sunum
```

Çıktı `index.html`; stil ve SVG'ler gömülür, görseller `img/` altından göreli yolla okunur. Dosyayı taşırken `img/` birlikte taşınır.
Tuşlar: ok tuşları, Home/End, `N` konuşmacı notları, `P` yazdır; `index.html#12` doğrudan slayta açar.

## Yeni kurum destesi

1. `ffcore-sunum/` klasörünü `assets/<kurum>-sunum/` olarak kopyala.
2. `slides.yaml` içindeki `deck:` bölümünü (başlık, marka, altbilgi) ve slaytları kuruma göre düzenle.
3. Kurum logosunu `img/` altına koy; kapakta `logos:` listesine ekle, üst çubukta `brand.logo2` ile göster.
4. Bir çizimi kuruma özelleştirmek için `deckkit/parts/<ad>.svg` dosyasını `<kurum>-sunum/parts/<ad>.svg` olarak kopyalayıp değiştir; aynı ad ortak olanı ezer.
5. Üret, tarayıcıda aç, kontrol et.

## Kontrol (kare alma)

```
CH=/c/Users/<kullanıcı>/AppData/Local/ms-playwright/chromium-*/chrome-win64/chrome.exe
"$CH" --headless=new --disable-gpu --hide-scrollbars --window-size=1280,720 --virtual-time-budget=3000 \
  --screenshot=s01.png "file:///C:/ai_paycore/ffcore-pazarlama/sunum/ffcore-sunum/index.html#1"
```

## slides.yaml şeması

`build.py` dosyasının başındaki açıklama tam listeyi verir. Özet: her slayt `title`, `sub`, `foot`, `notes`, `bg`
ve `body` (blok listesi) taşır; bloklar `card`, `cards`, `grid`, `col`, `split`, `pains`, `callout`, `frame`
(part | img | chat | html), `part`, `steps`, `phases`, `catalog`, `chat`, `html`. Kapak için `cover:`.
Metin alanları HTML kabul eder; virgül, soru işareti ya da iki nokta içeren değerleri tırnakla.

## Okuma maliyeti

Bir oturum metin değiştirecekse yalnız `slides.yaml` okunur (15–20 KB). `index.html` üretilmiş çıktıdır, okunmaz;
başındaki yorum satırı bunu söyler. Çizim değişikliği için yalnız ilgili `parts/*.svg` açılır.
