# Axentra · FF ürün ailesi web sitesi (geçici adres fastflowsuite.com)


> **Depo dışı (1 Aralık 2026):** `site/` ve diğer pazarlama klasörleri (`brand`, `deckkit`, `*-sunum`, `pazarlama`, `video`) git'te izlenmez (`.gitignore`); yalnız diskte durur, yedeği kullanıcıda. `dist/` yine yayın köküdür, barındırmaya elle kopyalanır.

Statik site. İçerik YAML'da, üretici Python'da, çıktı `dist/` klasöründe (yayın kökü; `file://` ile de açılır).
Çatı marka **Axentra** (kullanıcı kararı 30 Kasım 2026), ürün ailesi rozeti **FF** (açılımı yazılmaz). Üç ürün: FFCore, FFEngine, FF Governance (kısa ad FFGov).
"FastFlow" görünen metinde ve görsellerde kullanılmaz; üretici bunu hata sayar (TÜRKPATENT 2025/113814 engeli). Mesajların tek kaynağı `pazarlama/mesaj-cercevesi.md`.

## Klasör

```
content/site.yaml           alan adı, e-posta, form uç noktası, nav, altbilgi (yer tutucular), arayüz metinleri
content/products.yaml       üç ürün: ad, slug, kategori, tek cümle, hedef kitle, CTA, vurgu rengi; iletişim formu seçenekleri
content/pages/*.yaml        home, engine, governance, core, contact, privacy (her metin {en, tr})
src/site.css, src/site.js   tek CSS (deckkit tokenları + açık tema), küçük JS (tema, menü, form ön seçimi)
src/img/                    logolar, ekran görüntüleri, OG kartları   ·   src/parts/   siteye özgü SVG çizimler
build.py                    üretici + lint          check.py   headless Chromium kareleri (shots/, git'e girmez)
dist/                       üretilmiş site: /, /engine/, /governance/, /core/, /contact/, /privacy/, /tr/…, sitemap.xml, robots.txt, 404.html
```

## Üretim ve kontrol

```
py -3.12 -X utf8 site/build.py            # geliştirme: eksik çeviri ve yer tutucu uyarı verir
py -3.12 -X utf8 site/build.py --release  # yayın: uyarı, boş form uç noktası ve yer tutucu hata verir
py -3.12 -X utf8 site/check.py            # her sayfa × dil × tema × 1280/390 kareleri → shots/
py -3.12 -m http.server -d site/dist 8080 # kök yol davranışı ve /tr/ bağlantıları
```

Gereksinim: Python 3.12 + PyYAML (`requirements.txt`). Chromium `~/AppData/Local/ms-playwright/chromium-*`.

## İçerik kuralları

- Metin alanları `{en: …, tr: …}`; satır içi HTML serbest (`<b>`, `<span class="accent">`). Virgül, iki nokta ya da soru işareti içeren
  değerler tırnaklanır.
- Bağlantılar site köküne göre yazılır (`contact/?product=ffcore`, `governance/`); üretici dil önekini ve göreli yolu ekler.
- Yasaklı sözler (TR, görünen metin): ajan, sohbet botu, çağrı merkezi, dijital çalışan, kiralayın, devrim, sorunsuz; "bağlı" yerine
  "entegre". EN'de "Enterprise AI Agent Platform" serbesttir.
- `status: available | pilot | target` etiket üretir; `status: roadmap | verification_required` bölümü yayından düşer (uyarıyla).
- Rakam vaadi yok; pilot "altı hafta, iki senaryo, kapsam ve kabul kriterleri birlikte" diye anlatılır.
- Model yeri hep iki seçenekli: sağlayıcıdan (AB bölgesi) ya da kendi sunucunuz / bulut hesabınız.

## Yayından önce doldurulacaklar

1. `content/site.yaml → form.endpoint` (Formspree form adresi). Boşken form gizlidir, yalnız e-posta görünür.
2. Altbilgi: `footer.legal.address` boş bırakıldı, adres gösterilmez (kullanıcı kararı 30 Kasım 2026); istenirse `{en, tr}` doldurulur. Şirket adı "Axentra Teknoloji A.Ş." (kullanıcı teyidi 30 Kasım 2026); MERSİS kontrolü sonrası gerekirse `legal_name` ve `footer.legal` düzeltilir.
3. `content/pages/privacy.yaml`: köşeli parantezli yer tutucular (tarih, adres, işleyenler, saklama süresi).
4. `src/img/og/`: 1200×630 paylaşım kartları (og-axentra, og-ffengine, og-ffgovernance, og-ffcore); Axentra işareti `tools/make_axentra.py` (kaynak `brand/axentra/`, siteye yalnız P2); FF rozeti `src/img/brand/ff-mark.png`. `py -3.12 -X utf8 site/tools/make_og.py` ile üretilir (PIL).

5. **Alan adı ve e-posta:** `site.domain`, `base_url`, `email` geçici olarak fastflowsuite.com'dadır. Axentra alan adı alınınca üçü değişir, OG kartları
   (`tools/make_og.py` → `DOMAIN`) ve video kapanış kartları (`video/tools/build_broll.py` → `SITE, MAIL`) yeniden üretilir.

`--release` bu listedeki eksiklerde derlemeyi durdurur.

## Yayın

`dist/` olduğu gibi GitHub Pages, Netlify, Cloudflare Pages ya da bir Nginx köküne kopyalanır.

**Alan adı geçişi** (karar 30 Kasım 2026, A seçeneği): site Axentra alan adına taşınır; fastflowsuite.com yalnız yönlendirme olarak kalır, `/*` ve `www.`
kalıcı (301) olarak yeni adrese yönlenir, sonra bırakılır. fastflowtech.com.tr kararı düştü. Kurulum barındırma/DNS tarafında: Cloudflare "Redirect Rule"
ya da Netlify `_redirects`; Nginx için `return 301 https://<yeni-alan-adı>/;`. Geçiş süresince iki alan adı için TLS gerekir. Canonical ve sitemap
`site.base_url`'den üretilir, alan adı değişince kendiliğinden yeni adresi gösterir. Alt yollar klasör + `index.html`
olduğu için ek yönlendirme kuralı gerekmez; 404 için `404.html` (EN) ve `tr/404.html`.
