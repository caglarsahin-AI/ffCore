# FFCore tanıtım videosu · HeyGen · dikey · yaklaşık 89 saniye · v5.2

Hedef izleyici: CEO ya da icra kurulu üyesi. Amaç: ilk 22 saniyede "benim sorunum bu" dedirtmek, 60. saniyede
"böyle bir şey mümkün mü" sorusunu doğurmak, 75. saniyede görüşme istetmek.
Ton: yöneticiden yöneticiye; teknik kelime yok, "yapay zeka" kelimesi azaltılmış, "sohbet botu" ve "çağrı merkezi" yok.
Türkçe için dakikada ~130 kelime; metin 154 kelime, duraklamalarla ~89 saniye. Üst sınır 90 saniye.

v5 (6 Aralık 2026, kullanıcı kararı): dört sorun beşe çıktı, süre 60 saniyeden 75 saniyeye uzadı. "İşler unutulabiliyor"
(günlük özet bugün üründe hazır değil) ve "Rakipler hızlanırken süreçler yavaş kalabiliyor" çıktı. Üç yeni sorun girdi:
asistanların tek merkezden takibi, yeni asistanın ekrandan kurulması, model maliyeti ve bütçe. Onay cümlesi "tek merkez"
çözümüne taşındı. Kurgu sunumun "Beş gündelik sorun, FFCore'un çözümü" slaytıyla aynı sırada. Dosya adı aynı kaldı
(`ffcore-heygen-1dk.md`), süre artık 75 saniye.

v5.1 (6 Aralık 2026, kullanıcı kararı): video yalnız telefon için, dikey (9:16, 1080×1920) üretilir; yatay 16:9 sürüm yapılmaz.
Soru sahnesinde konuşmacı üstte, altta her soruda değişen tek büyük kart vardır; kartta yalnız başlık yazar, alt açıklama (soru cümlesi) yoktur.
Beş başlık "-abiliyor" eki olmadan, ad öbeği olarak: Dağınık bilgi, geç cevap · Kontrolsüz veri paylaşımı · Denetimsiz YZ asistanları ·
Her asistana yeni yazılım işi · Görünmeyen model maliyeti (sunumdaki sorun slaydıyla aynı).
Hazır olan: `dikey/tr/` ve `dikey/en/` altında 15'er klip (her sahne ayrı klip; kısa giriş hareketi, sonra son kare durur) ve `dikey/arka-aile.png`.
HeyGen'de her soru ayrı sahnedir; sahnenin süresini ses belirler, klibin fazlası kesilir. Böylece seslendirme süresini önceden bilmek gerekmez.
2. kliptan itibaren her klip bir önceki kartın çıkışıyla başlar; sahneler sırayla dizildiğinde geçiş kesintisiz görünür.
Arka planlar: soru bölümünde sunumdaki ağ görseli (ürün gösterilmez); "Buna FFCore diyoruz" cümlesinden kapanışa kadar konuşmacı sahnelerinde
`arka-aile.png` (üstte ürün ailesi görseli, hafif bulanık). Üretim: `tools/soru_sahnesi_dikey.py --parcali`, `tools/aile_arka_plani_dikey.py`, `tools/kodla_mp4.py`.
Bütün sahnelerin dikey klipleri `dikey/` altında hazırdır; aşağıdaki sahne planı ve HeyGen ayarları dikey düzeni anlatır.
`broll/` altındaki yatay (16:9) kareler artık videoda kullanılmaz; sunum ve site aynı çizimleri kendi kaynaklarından üretir.

v5.2 (6 Aralık 2026, kullanıcı kararı): üç ürünün gücünü anlatan sahne eklendi (veri toplama vurgusuyla): FFEngine toplar ve standartlaştırır,
FF Governance kökenini izler, FFCore asistanlara açar. Onay ekranı sahnesi çıktı. Klipler Türkçe ve İngilizce.

Önceki sürümler: v4 (26 Kasım 2026) dört sorun, sunumun sorun slaytına hizalı; v4.1 (27 Kasım 2026) dördüncü sorun
"yavaş kalan süreç". Ayrıntı git geçmişinde.

## Seslendirme metni (TR)

> Beş soru sorayım.
> Bir konuyu sorduğunuzda cevap kaç saatte, kaç günde geliyor?
> Çalışanlarınız hangi belgeyi hangi yapay zeka aracına yüklüyor?
> Ekipleriniz kendi asistanlarını kurduğunda kim ne yapıyor, takip edebiliyor musunuz?
> Her yeni asistan için yeniden yazılım projesi mi başlatıyorsunuz?
> Ve hangi model size kaça mal oluyor, biliyor musunuz?
>
> Çoğu şirkette cevap aynı: kimse tam bilmiyor.
>
> Biz başka bir şey öneriyoruz. Sorunuzu bir asistana sorun; cevap sistemlerinizden ve belgelerinizden, kaynağıyla ve yalnız yetkinizin gördüğü veriden gelsin.
>
> Kişisel veri, bulut modeline giderken bile maskelensin.
>
> Bütün asistanlar tek merkezde çalışsın; her adım aynı biçimde kayıtlı olsun, kritik adımda kararı yetkili versin.
>
> Yeni asistanı süreci bilen kişi ekrandan kursun; yeniden kod yazılmasın.
>
> Her modelin harcaması tek ekranda görünsün; bütçeyi siz koyun, aşılmadan uyarı gelsin.
>
> Buna FFCore diyoruz: sistemlerinize entegre YZ asistanları, kontrol sizde.
>
> İyi bir asistan iyi veriyle başlar. FFEngine verinizi toplar ve standartlaştırır, FF Governance kökenini izler, FFCore asistanlarınıza açar.
>
> Altı haftada, iki senaryoyla, sayılarla gösteriyoruz.
>
> Konuşalım.

## Sahne planı (dikey, 1080×1920)

Her satır HeyGen'de bir sahnedir (16 sahne). Arka plan olarak o satırdaki klip konur; sahnenin süresini ses belirler, klibin fazlası kesilir.
Süreler seslendirme metninden tahmindir (130 kelime/dk); bağlayıcı değildir.

| # | Yaklaşık sn | Söylenen | Arka plan klibi | Konuşmacı | Ekrandaki yazı |
|---|---|---|---|---|---|
| 1 | 0–2 | Beş soru sorayım. | `01-soru-1.mp4` (ilk kare, kart henüz yok) ya da düz ağ görseli | Üstte, büyük | yok |
| 2 | 2–7 | Bir konuyu sorduğunuzda cevap kaç saatte, kaç günde geliyor? | `01-soru-1.mp4` | Üstte, büyük | Dağınık bilgi, geç cevap |
| 3 | 7–11 | Çalışanlarınız hangi belgeyi hangi yapay zeka aracına yüklüyor? | `01-soru-2.mp4` | Üstte, büyük | Kontrolsüz veri paylaşımı |
| 4 | 11–17 | Ekipleriniz kendi asistanlarını kurduğunda kim ne yapıyor, takip edebiliyor musunuz? | `01-soru-3.mp4` | Üstte, büyük | Denetimsiz YZ asistanları |
| 5 | 17–21 | Her yeni asistan için yeniden yazılım projesi mi başlatıyorsunuz? | `01-soru-4.mp4` | Üstte, büyük | Her asistana yeni yazılım işi |
| 6 | 21–26 | Ve hangi model size kaça mal oluyor, biliyor musunuz? | `01-soru-5.mp4` | Üstte, büyük | Görünmeyen model maliyeti |
| 7 | 26–30 | Çoğu şirkette cevap aynı: kimse tam bilmiyor. | `02-teshis.mp4` | Üstte, büyük | Kimse tam bilmiyor. |
| 8 | 30–41 | Biz başka bir şey öneriyoruz. Sorunuzu bir asistana sorun; … veriden gelsin. | `03-cevap.mp4` (temsili sohbet, baloncuklar sırayla) | Üstte, küçük | Kaynaklı, yetkinize göre cevap |
| 9 | 41–46 | Kişisel veri, bulut modeline giderken bile maskelensin. | `04-veri.mp4` (veri sınırı çizimi) | Üstte, küçük | Kişisel veri maskeli |
| 10 | 46–54 | Bütün asistanlar tek merkezde çalışsın; her adım aynı biçimde kayıtlı olsun, kritik adımda kararı yetkili versin. | `05-tek-merkez.mp4` (konsol genel bakış, gerçek ekran) | Üstte, küçük | Bütün asistanlar tek merkezde |
| 11 | 54–60 | Yeni asistanı süreci bilen kişi ekrandan kursun; yeniden kod yazılmasın. | `06-kurulum.mp4` (konsol asistan kurulumu, gerçek ekran) | Üstte, küçük | Yeni asistan ekrandan kurulur |
| 12 | 60–67 | Her modelin harcaması tek ekranda görünsün; bütçeyi siz koyun, aşılmadan uyarı gelsin. | `07-harcama.mp4` (konsol kullanım ekranı, gerçek ekran) | Üstte, küçük | Harcama tek ekranda, bütçe sizde |
| 13 | 67–73 | Buna FFCore diyoruz: sistemlerinize entegre YZ asistanları, kontrol sizde. | `08-vaat.mp4` (ürün ailesi arka planı) | Ortada | Sistemlerinize entegre YZ asistanları, kontrol sizde |
| 14 | 73–82 | İyi bir asistan iyi veriyle başlar. FFEngine verinizi toplar ve standartlaştırır, FF Governance kökenini izler, FFCore asistanlarınıza açar. | `09-aile.mp4` (üç ürünün logosu ve işi, sırayla belirir) | Üstte, küçük | Üç ürün, tek aile · Veriyi toplar ve standartlaştırır · Verinin kökenini izler · Veriyi YZ asistanlarına açar |
| 15 | 82–86 | Altı haftada, iki senaryoyla, sayılarla gösteriyoruz. | `10-pilot.mp4` (ürün ailesi arka planı) | Ortada | 6 hafta · 2 senaryo, sayılarla gösteriyoruz |
| 16 | 86–89 | Konuşalım. | `11-kapanis.mp4` | Yok | Üç ürün logosu (FFCore, FFEngine, FF Governance), Kurumsal Yapay Zeka Platformu · kontrol sizde, fastflowsuite.com, contact@fastflowsuite.com, Axentra logosu |

Konuşmacının yeri: "üstte, büyük" karenin üst %60'ı (yaklaşık 110–1120. piksel arası); "üstte, küçük" üst %40'ı (70–850); "ortada" ürün ailesi
görselinin altı (560–1200). Tahmini toplam süre 89 saniye; ürün ailesi sahnesi (kullanıcı kararı 6 Aralık 2026) yaklaşık 9 saniye ekledi, 90 saniye sınırının hemen altında.
Arka plan kuralı: 1–12. sahnelerde sunumdaki ağ görseli (ürün adı ve logosu görünmez); 13 ve 15'te ürün ailesi görseli; 14 ve 16'da düz zemin.
Klipler iki dilde aynı adla durur: `dikey/tr/` ve `dikey/en/`. Onay ekranı sahnesi yoktur (kullanıcı kararı 6 Aralık 2026); "kritik adımda kararı yetkili versin"
cümlesi genel bakış klibinin üstünde söylenir.

## Neden bu kurgu

- Beş soru sunumun sorun slaytındaki beş sorunla birebir aynı sırada; video ve sunum aynı hikayeyi anlatır.
- İlk 22 saniye yalnız soru: CEO kendi şirketini düşünür, ürün adı duymaz.
- Sıra: önce herkesin hissettiği iki sorun (geç cevap, dışarı giden veri), sonra asistanları yönetmenin üç sorunu (takip, kurulum, maliyet).
- Beş sorun sırayla çözülür: geç cevap → kaynaklı ve yetkiye göre cevap; dışarı giden veri → maskeleme; dağınık asistanlar → tek merkez,
  aynı biçimde kayıt, kritik adımda yetkili kararı; her asistan yeni yazılım işi → ekrandan kurulum; model maliyeti → tek ekranda harcama, bütçe ve uyarı.
- Çözümler dilek kipinde ("gelsin", "çalışsın"): sunum dili, özellik listesi değil. Beşi de bugün üründe var; videoda hazır olmayan özellik yok.
- Rakam yalnızca kapanışta ve yalnız pilot vaadi için: altı hafta, iki senaryo.
- "FFCore" adı ~63. saniyede ilk kez geçer; önce sorun ve çözüm, sonra marka.

Sınırlar (mesaj çerçevesiyle aynı): "verimlilik takibi" denmez; "kod yazmadan" yalnız asistanın kurgusu için söylenir; asistan başına
harcama söylenmez (ekran güne ve modele göre gösterir).

## HeyGen ayarları

- Biçim: dikey 9:16, 1080×1920. Yatay sürüm üretilmez (kullanıcı kararı 6 Aralık 2026).
- Avatar: stüdyo avatarı, kurumsal. Arka planı kaldırılmış olmalı; arka planı klipler verir. Avatar her sahnede tablodaki yere konur.
- Her sahne ayrı: arka plana tablodaki MP4 yüklenir, metin o sahnenin cümlesidir. Klip sahneden uzunsa kesilir (klipler 8–14 sn, sahneler 2–11 sn).
- Ses: Türkçe, sakin, dakikada ~130 kelime; sorular arasında 0,6 sn duraklama (`<break time="0.6s"/>`), "Kimse tam bilmiyor" öncesi 1 sn.
- Alt yazı: ekrandaki yazı kliplerin içindedir; ayrıca tam metin alt yazısı eklenmez.
- Müzik: ilk 30 saniye yok; çözüm bölümünde girer, düşük; kapanışta yükselir.
- Çıkış: 1080×1920.
- Paketi almadan önce doğrulanacaklar (denenmedi): dikey 1080p dışa aktarma, sahne arka planına video yükleme, avatar arka planını kaldırma, Türkçe ses, 80 saniyelik video.

## Klipler (video/dikey/tr ve video/dikey/en)

`01-soru-1..5.mp4` soru kartları · `02-teshis.mp4` · `03-cevap.mp4` temsili sohbet · `04-veri.mp4` veri sınırı çizimi · `05-tek-merkez.mp4` konsol genel bakış ·
`06-kurulum.mp4` konsol asistan kurulumu · `07-harcama.mp4` konsol kullanım ekranı · `08-vaat.mp4` · `09-aile.mp4` üç ürün · `10-pilot.mp4` · `11-kapanis.mp4` kapanış kartı.
`dikey/arka-aile.png` ürün ailesi arka planı (klipsiz konuşmacı sahnesi gerekirse; dilden bağımsız).

İki dilde 15'er klip. İngilizce kliplerde bütün yazılar, veri sınırı çizimi (`ffcore-sunum/parts/veri-siniri-en.svg`) ve 05–07'deki konsol ekranları
İngilizcedir (İngilizce arayüz ve İngilizce sorularla ayrı çekim; koordinatör, 6 Aralık 2026). Videoda para birimi dolardır; Türkçe ekranlar da dolarla
yeniden çekildi, genel bakış kesiti koşu listesini tam gösterir. İngilizce kullanım ekranında model adları hâlâ Türkçe kimliklerdir (`demo.genel-sohbet`).

Sohbet örneği (03, temsili) açıklama gerektirmeyen bir İK sorusudur: "Evlilik izni kaç gün?" → "Evlilik izni 3 iş günüdür." (kaynaklı); ikinci soru
"Bayram ikramiyesi ne zaman yatacak?" kaynaklarda olmadığı için cevaplanmaz. İngilizcesi: marriage leave / holiday bonus.

05–07 gerçek konsol ekranından kesittir: kurgusal veri (mkt-ekran paketi, K-GEN-0081; görüntüler `ffcore-sunum/img`). Rakamlar kurgusaldır (ör. 281,97 $);
gerçek fiyat ya da müşteri verisi değildir. Bütçe uyarısının kendi klibi yok (Uyarılar ekranının ayrıntı sütunu ham metin, FOLLOWUP-276); açık uyarı sayısı
05'te görünür. Telefonda konsol ekranlarındaki küçük yazılar okunmaz; mesajı alt başlık taşır.

Üretim (sunum worktree kökünden; MP4 için PyAV gerekir, bu makinede Manim sanal ortamında):
```
py -3.12 -X utf8 -I video/tools/aile_arka_plani_dikey.py <site worktree>/docs video/dikey/arka-aile.png
py -3.12 -X utf8 -I video/tools/soru_sahnesi_dikey.py <kareler> --parcali --dil tr|en
py -3.12 -X utf8 -I video/tools/sahneler_dikey.py <kareler> --dil tr|en
<manim ortamı>/python.exe video/tools/kodla_mp4.py <kareler>/<sahne> video/dikey/<dil>/<sahne>.mp4 <toplam_sn>
```
`--onizleme` konuşmacının yerini işaretli gösterir.

Eski yatay kareler `broll/` altında durur (broll-01..13.png, `tools/build_broll.py`, `tools/render_broll.py`); videoda kullanılmaz.

## EN sürümü (v5-EN, 192 kelime, ~89 sn)

Türkçe sürümle aynı sahne planı ve süreler. Ses: İngilizce, sakin, ~150 kelime/dk.

> Five questions.
> When you ask a question, how long until the answer arrives?
> Which documents are your people uploading to which AI tools?
> When teams build their own assistants, can you track who is doing what?
> Does every new assistant start a new software project?
> And do you know what each model is costing you?
>
> Usually, nobody quite knows.
>
> Our proposal: ask an assistant. The answer comes from your systems and documents, with its source, limited to what you may see.
>
> Personal data is masked, even on its way to a cloud model.
>
> All assistants run in one place, every step logged the same way; at critical steps, a person decides.
>
> A new assistant is set up on screen by the person who knows the process. No new code.
>
> Model spending on one screen; you set the budget and get warned before it runs out.
>
> This is FFCore: AI assistants integrated with your systems, under your control.
>
> A good assistant starts with good data. FFEngine collects and standardises your data, FF Governance tracks where it came from, and FFCore opens it to your assistants.
>
> Six weeks, two scenarios, measured results.
>
> Let's talk.

Alt başlıklar (EN): "When does the answer come?" · "Where is the data going?" · "Who is doing what?" · "Another software project?" ·
"What does each model cost?" · "Nobody quite knows." · "Sourced answers, within your permissions" · "Personal data masked" ·
"All assistants in one place" · "A person decides at critical steps" · "New assistants, set up on screen" ·
"Spending on one screen, your budget" · "Integrated, under your control" · "6 weeks · 2 scenarios · measured" · "Let's talk."

Telaffuz: "FFCore" (ef-ef-core). EN ses sanatçısı ya da HeyGen İngilizce ses; TR avatarla aynı avatar kullanılabilir.
