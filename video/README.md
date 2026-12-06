# FFCore tanıtım videosu · devir notu

Bu klasör tek başına yeterlidir; başka bir klasöre bağımlılığı yalnız yeniden üretimde vardır (aşağıda).

## Ne var

| Dosya | İçerik |
|---|---|
| `ffcore-heygen-1dk.md` | Seslendirme metni v5 TR (136 kelime) ve EN (165 kelime), ~75 saniye; kurgu sunumun "Beş gündelik sorun, FFCore'un çözümü" slaytına hizalı, mesajlar pazarlama/mesaj-cercevesi.md'den, dokuz sahnelik plan, HeyGen ayarları |
| `broll/broll-01..13.png` | 1280×720 B-roll kareleri, koyu zemin, HeyGen'e "Media" olarak eklenir; 09 TR ve 10 EN kapanış kartı (vaat, fastflowsuite.com, contact@fastflowsuite.com); 11-13 video v5 kareleri |
| `broll/broll.html` | Karelerin kaynağı (tarayıcıda `#1`…`#8` ile açılır) |
| `dikey/tr/*.mp4`, `dikey/en/*.mp4`, `dikey/arka-aile.png` | Dikey (1080×1920) videonun bütün sahne klipleri (iki dilde 14'er klip) ve ürün ailesi arka planı; video yalnız telefon için dikey üretilir (6 Aralık 2026). Sahne planı `ffcore-heygen-1dk.md` içinde |
| `ffcore-logo.png` | Marka ikonu (Brand Kit için) |
| `tools/build_broll.py` | `broll.html`'i üretir; çizimleri önce `ffcore-sunum/parts/`, sonra `deckkit/parts/` içinden okur; logo bu klasördeki `ffcore-logo.png` |
| `tools/soru_sahnesi_dikey.py`, `tools/sahneler_dikey.py`, `tools/aile_arka_plani_dikey.py`, `tools/kodla_mp4.py` | Dikey soru kliplerini ve ürün ailesi arka planını üretir, kareleri MP4'e çevirir (PyAV; Manim sanal ortamında kurulu) |
| `tools/render_broll.py` | `broll.html#N` → `broll-0N.png`, Playwright ile tam 1280×720 |

Kare eşlemesi (dosya → içerik, 25 Kasım 2026'da doğrulandı): 01 hedef org şeması · 02 platform katmanları ·
03 kaynaklı cevap + onay kartı · 04 onay ekranı (gerçek konsol, Türkçe, kurgusal veri) ·
05 veri sınırı (AB sağlayıcısı ya da kendi sunucunuz) · 06 beş sorun · 07 özet ve "neden" grafiği (v5'te kullanılmıyor) ·
08 altı haftalık pilot çizgisi · 09 kapanış kartı TR · 10 kapanış kartı EN. 01 v4'te kullanılmıyor (yedek).
11 konsol genel bakış · 12 asistan kurulum ekranı · 13 konsol kullanım ekranı (üçü de gerçek konsol, kurgusal veri).
02, 05, 06, 09 ve 10 6 Aralık 2026'da yeniden üretildi; 11-13 aynı gün eklendi.

## Marka

Zemin `#0d0e12`, mavi `#4A8FFF`, turuncu `#FF8A3D`, yeşil `#34d27d`, metin `#f4f1ff`; yazı tipi Segoe UI ya da Inter.
Marka adı yazımı "FFCore"; "YZ asistanı" (büyük YZ). "Sohbet botu", "çağrı merkezi", "yapay zeka ajanı" kullanılmaz.

## Vizyon (metnin arkasındaki fikir)

Şirkette herkesin, CEO'dan çalışana, kendi yetkisiyle çalışan bir asistanı olsun. Asistan kurumun bilgisini bilir,
her cevabında kaynak gösterir, bilmediğinde "bilmiyorum" der; para ve veri hareketini kendisi yapmaz, hazırlar,
kararı insan verir, her adım kayıtlıdır. Veriler kurumun kendi kurulumunda kalır (AB ya da kendi sunucusu).
Video önce beş soruyla açılır (geç gelen cevap, dışarı giden kişisel veri, dağınık asistanlar, her asistanın yeni yazılım işi olması,
model maliyeti), ürün adı yaklaşık 63. saniyede ilk kez geçer.

## HeyGen'de yapılacaklar

1. Brand Kit: logo ve renkler. 2. Avatar Video, 16:9, stüdyo avatarı, Türkçe ses, ~130 kelime/dk.
3. Dokuz sahne; her sahneye md dosyasındaki ilgili paragraf; sorular arasında 0,6 sn, "Kimse tam bilmiyor" öncesi 1 sn duraklama.
4. İlk 25 saniye avatar ortada ve müziksiz; sonra avatar sol %35, B-roll sağ %65.
5. Alt yazı yalnız sahne tablosundaki kısa başlıklar. 6. Telaffuz kontrolü: "FFCore" (ef-ef-kor), "YZ" (ye-ze).
7. 1080p dışa aktar; LinkedIn için 1:1 kopya (avatar üstte, B-roll altta).

## Yeniden üretim (gerekirse)

```
py -3.12 -X utf8 -I video/tools/build_broll.py          # broll.html'i üretir
py -3.12 -X utf8 -I video/tools/render_broll.py         # kareler, tam 1280×720
```

Metin değişirse yalnız `ffcore-heygen-1dk.md` düzenlenir; kareler metinden bağımsızdır.
