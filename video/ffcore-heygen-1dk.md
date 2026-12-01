# FFCore tanıtım videosu · HeyGen · 60 saniye · v4.1

Hedef izleyici: CEO ya da icra kurulu üyesi. Amaç: ilk 16 saniyede "benim sorunum bu" dedirtmek, 45. saniyede
"böyle bir şey mümkün mü" sorusunu doğurmak, 60. saniyede görüşme istetmek.
Ton: yöneticiden yöneticiye; teknik kelime yok, "yapay zekâ" kelimesi azaltılmış, "sohbet botu" ve "çağrı merkezi" yok.
Türkçe için dakikada ~130 kelime; metin 122 kelime, duraklamalarla ~60 saniye.

v4 (26 Kasım 2026): kurgu sunumun 3. slaytına ("Dört gündelik dert, FFCore'un cevabı") hizalandı. Üç genel soru
(dağınık bilgi, ölçülmeyen harcama, onaysız işlem) yerine FFCore'un çözdüğü dört dert: geç gelen cevap, unutulan
iş, dışarı giden kişisel veri, onaylayanı belli olmayan işlem. Harcama ölçümü sorusu çıktı (asansör konuşmasında
öne çıkarılmıyor; Sınav slaytında kanıt). Ürün adı cümlesi ana vaadi taşır (pazarlama/mesaj-cercevesi.md).

v4.1 (27 Kasım 2026): dördüncü dert "onaylayanı belli olmayan işlem" yerine "rakipler hızlanırken şirket içi süreçler
yavaş kalabiliyor" (kullanıcı kararı). FFCore onay programının yerine geçmez; şirketin kendi programlarındaki süreci
tetikler, kritik adımda yetkili kararı ve kayıt FFCore'da; dert başlıkları kesinlik içermez ("gecikebiliyor", "unutulabiliyor").

## Seslendirme metni (TR)

> Dört soru sorayım.
> Bir konuyu sorduğunuzda cevap kaç saatte, kaç günde geliyor?
> Ekibiniz her gün yapacağı işleri kendisi mi hatırlıyor?
> Çalışanlarınız hangi belgeyi hangi yapay zekâ aracına yüklüyor?
> Ve rakipleriniz yapay zekâyla hızlanırken şirket içi süreçleriniz yavaş kalıyor olabilir mi?
>
> Çoğu şirkette cevap aynı: kimse tam bilmiyor.
>
> Biz başka bir şey öneriyoruz. Sorunuzu bir asistana sorun; cevap sistemlerinizden ve belgelerinizden, kaynağıyla ve yalnız yetkinizin gördüğü veriden gelsin.
>
> Her sabah ve akşam size özel bir özet hazırlansın: bugün ne var, ne açık kaldı.
>
> Kişisel veri, bulut modeline giderken bile maskelensin.
>
> İşi asistan hazırlasın, şirketinizin kendi programlarındaki süreci başlatsın; kritik adımda kararı yetkili versin, her adım kayıtlı olsun.
>
> Buna FFCore diyoruz: sistemlerinize entegre YZ asistanları, kontrol sizde.
>
> Altı haftada, iki senaryoyla, sayılarla gösteriyoruz.
>
> Konuşalım.

## Sahne planı

| Sn | Sahne | Ekranda | Alt başlık |
|---|---|---|---|
| 0–16 | Dört soru | Avatar ortada, karanlık zemin; her soruda bir kart belirir: geç cevap · unutulan iş · dışarı giden veri · yavaş süreç (broll-06) | "Cevap ne zaman?" · "Kim hatırlıyor?" · "Veri nereye gidiyor?" · "Süreçler ne kadar hızlı?" |
| 16–19 | Teşhis | Avatar yakın; ekran kararır, tek cümle | "Kimse tam bilmiyor." |
| 19–30 | Hızlı cevap | Kaynaklı cevap ve "bilmiyorum" sohbeti (broll-03 sol) | "Kaynaklı, yetkinize göre cevap" |
| 30–36 | Günlük özet | Özet ve "neden" grafiği (broll-07) | "Size özel sabah ve akşam özeti" |
| 36–41 | Kişisel veri | Veri sınırı diyagramı, AB / kendi sunucu (broll-05) | "Kişisel veri maskeli" |
| 41–48 | Süreç | Konsol onay ekranı: tedarikçi ödemesi 12.400 €, argümanlar maskeli, Onayla/Reddet (broll-04, gerçek ekran) | "Asistan hazırlar, süreci başlatır" · "Kritik adımda karar yetkilinin" |
| 48–54 | Vaat | Platform katmanları (broll-02) | "Entegre YZ asistanları, kontrol sizde" |
| 54–60 | Kapanış | Altı haftalık çizgi (broll-08); son 3 sn kapanış kartı: logo, alt başlık, vaat, fastflowsuite.com · contact@fastflowsuite.com (broll-09; EN sürümde broll-10) | "6 hafta · 2 senaryo · sayılarla" · "Konuşalım." |

## Neden bu kurgu

- Dört soru sunumun 3. slaytındaki dört dertle birebir aynı sırada; video ve sunum aynı hikâyeyi anlatır.
- İlk 16 saniye yalnız soru: CEO kendi şirketini düşünür, ürün adı duymaz.
- Dört dert sırayla cevaplanır: geç cevap → kaynaklı ve yetkiye göre cevap; unutulan iş → kişiye özel özet;
  dışarı giden veri → maskeleme; yavaş süreç → asistan bilgiyi getirir, işi hazırlar, şirketin kendi programındaki süreci başlatır; kritik adımda karar yetkilinin, her adım kayıtlı.
- Cevaplar dilek kipinde ("gelsin", "hazırlansın"): sunum dili, özellik listesi değil. Günlük özet için zamanlı
  çalıştırma ve kanal pilotta eklenir (sunumda konuşmacı notu); videoda bugün hazır özellik gibi anlatılmaz.
- Rakam yalnızca kapanışta ve yalnız pilot vaadi için: altı hafta, iki senaryo.
- "FFCore" adı ~50. saniyede ilk kez geçer; önce sorun ve çözüm, sonra marka.

## HeyGen ayarları

- Avatar: stüdyo avatarı, kurumsal, nötr arka plan. İlk 19 saniye avatar ortada ve yakın; sonra sol %35, B-roll sağ %65.
- Ses: Türkçe, sakin, dakikada ~130 kelime; sorular arasında 0,6 sn duraklama (`<break time="0.6s"/>`), "Kimse tam bilmiyor" öncesi 1 sn.
- Alt yazı: yalnız sahne tablosundaki alt başlıklar, tam metin değil; büyük punto, Brand Kit renkleri (zemin #0d0e12, mavi #4A8FFF, turuncu #FF8A3D).
- Müzik: ilk 19 saniye yok; çözüm sahnesinde girer, düşük; kapanışta yükselir.
- Çıkış: 1080p 16:9; LinkedIn için 1:1 kopya.

## B-roll (video/broll/)

Dosya → içerik:
broll-01 org şeması (v4'te kullanılmıyor; yedek) · broll-02 platform katmanları · broll-03 kaynaklı cevap + onay kartı ·
broll-04 konsol onay ekranı · broll-05 veri sınırı (AB sağlayıcısı ya da kendi sunucunuz) · broll-06 dört dert ·
broll-07 özet ve "neden" grafiği · broll-08 altı haftalık pilot çizgisi · broll-09 kapanış kartı TR · broll-10 kapanış kartı EN.

broll-04 gerçek konsol ekranıdır: Türkçe arayüz, kurgusal veri (mkt-ekran paketi, K-GEN-0081; görüntüler
`ffcore-sunum/img`). Ekran değişince görüntü o paketin spec'iyle yeniden alınır, kare yeniden üretilir.
Kareler `tools/render_broll.py` ile tam 1280×720 alınır.

## EN sürümü (v4.1-EN, 150 kelime, ~60 sn)

Türkçe sürümle aynı sahne planı ve süreler. Ses: İngilizce, sakin, ~150 kelime/dk.

> Four questions.
> When you ask about something, how many hours or days until the answer arrives?
> Does your team remember every daily task on its own?
> Which documents are your people uploading to which AI tools?
> And while competitors speed up with AI, could your internal processes be falling behind?
>
> Usually, nobody quite knows.
>
> Our proposal: ask an assistant, and the answer comes from your systems and documents, with its source, and only from data you are permitted to see.
>
> Every morning and evening, a summary made for you: what's on today, what's still open.
>
> Personal data is masked, even on its way to a cloud model.
>
> The assistant prepares the work and starts the process in your own systems; at critical steps, an authorised person decides. Every step logged.
>
> This is FFCore: AI assistants integrated with your systems, under your control.
>
> Six weeks, two scenarios, measured results.
>
> Let's talk.

Alt başlıklar (EN): "When does the answer come?" · "Who remembers?" · "Where is the data going?" · "How fast are your processes?" ·
"Nobody quite knows." · "Sourced answers, within your permissions" · "Your morning and evening summary" ·
"Personal data masked" · "It prepares and starts the process" · "A person decides at critical steps" · "Every step logged" ·
"Integrated, under your control" · "6 weeks · 2 scenarios · measured" · "Let's talk."

Telaffuz: "FFCore" (ef-ef-core). EN ses sanatçısı ya da HeyGen İngilizce ses; TR avatarla aynı avatar kullanılabilir.
