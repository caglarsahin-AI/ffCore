# FFCore tanıtım videosu · devir notu

Bu klasör tek başına yeterlidir; başka bir klasöre bağımlılığı yalnız yeniden üretimde vardır (aşağıda).

## Ne var

| Dosya | İçerik |
|---|---|
| `ffcore-heygen-1dk.md` | Seslendirme metni v4.1 TR (122 kelime) ve EN (150 kelime); kurgu sunumun 3. slaytındaki dört derde hizalı, mesajlar pazarlama/mesaj-cercevesi.md'den, sekiz sahnelik plan, HeyGen ayarları |
| `broll/broll-01..10.png` | 1280×720 B-roll kareleri, koyu zemin, HeyGen'e "Media" olarak eklenir; 09 TR ve 10 EN kapanış kartı (vaat, fastflowsuite.com, contact@fastflowsuite.com) |
| `broll/broll.html` | Karelerin kaynağı (tarayıcıda `#1`…`#8` ile açılır) |
| `ffcore-logo.png` | Marka ikonu (Brand Kit için) |
| `tools/build_broll.py` | `broll.html`'i üretir; çizimleri önce `ffcore-sunum/parts/`, sonra `deckkit/parts/` içinden okur |
| `tools/render_broll.py` | `broll.html#N` → `broll-0N.png`, Playwright ile tam 1280×720 |

Kare eşlemesi (dosya → içerik, 25 Kasım 2026'da doğrulandı): 01 hedef org şeması · 02 platform katmanları ·
03 kaynaklı cevap + onay kartı · 04 onay ekranı (gerçek konsol, Türkçe, kurgusal veri) ·
05 veri sınırı (AB sağlayıcısı ya da kendi sunucunuz) · 06 üç soru/üç boşluk · 07 haftalık özet ve "neden" grafiği ·
08 altı haftalık pilot çizgisi.

## Marka

Zemin `#0d0e12`, mavi `#4A8FFF`, turuncu `#FF8A3D`, yeşil `#34d27d`, metin `#f4f1ff`; yazı tipi Segoe UI ya da Inter.
Marka adı yazımı "FFCore"; "YZ asistanı" (büyük YZ). "Sohbet botu", "çağrı merkezi", "yapay zekâ ajanı" kullanılmaz.

## Vizyon (metnin arkasındaki fikir)

Şirkette herkesin, CEO'dan çalışana, kendi yetkisiyle çalışan bir asistanı olsun. Asistan kurumun bilgisini bilir,
her cevabında kaynak gösterir, bilmediğinde "bilmiyorum" der; para ve veri hareketini kendisi yapmaz, hazırlar,
kararı insan verir, her adım kayıtlıdır. Veriler kurumun kendi kurulumunda kalır (AB ya da kendi sunucusu).
Video önce CEO'nun üç sorusuyla açılır, ürün adı 47. saniyede ilk kez geçer.

## HeyGen'de yapılacaklar

1. Brand Kit: logo ve renkler. 2. Avatar Video, 16:9, stüdyo avatarı, Türkçe ses, ~130 kelime/dk.
3. Yedi sahne; her sahneye md dosyasındaki ilgili paragraf; sorular arasında 0,7 sn duraklama.
4. İlk 18 saniye avatar ortada ve müziksiz; sonra avatar sol %35, B-roll sağ %65.
5. Alt yazı yalnız sahne tablosundaki kısa başlıklar. 6. Telaffuz kontrolü: "FFCore" (ef-ef-kor), "YZ" (ye-ze).
7. 1080p dışa aktar; LinkedIn için 1:1 kopya (avatar üstte, B-roll altta).

## Yeniden üretim (gerekirse)

```
py -3.12 -X utf8 -I video/tools/build_broll.py          # broll.html'i üretir
py -3.12 -X utf8 -I video/tools/render_broll.py         # kareler, tam 1280×720
```

Metin değişirse yalnız `ffcore-heygen-1dk.md` düzenlenir; kareler metinden bağımsızdır.
