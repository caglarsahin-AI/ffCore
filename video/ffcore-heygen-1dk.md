# FFCore tanıtım videosu · HeyGen · dikey · yaklaşık 84 saniye · v6

Hedef izleyici: CEO ya da icra kurulu üyesi. Amaç: ilk 20 saniyede "benim sorunum bu" dedirtmek, 60. saniyede
"böyle bir şey mümkün mü" sorusunu doğurmak, 75. saniyede görüşme istetmek.
Ton: yöneticiden yöneticiye; teknik kelime yok, "yapay zeka" kelimesi azaltılmış, "sohbet botu" ve "çağrı merkezi" yok.
Metin 166 kelime; HeyGen'de üretilen Türkçe sürüm 83,5 saniye (sondaki 4 saniyelik duraklama dahil). Üst sınır 90 saniye.

v7 (8 Aralık 2026, kullanıcı kararı): YouTube Shorts düzeni. Yayındaki v6'da alt üçte birlik kart ve altyazı Shorts arayüzünün (kanal adı, başlık, sağdaki düğme
sütunu, alt şerit) altında kalıyordu. Türkçe video yeni düzenle yeniden üretildi: HeyGen kaydı `f71a3e9c152c4593ae449ec39b18ca5b`, "FFCore tanıtım - Kurt (TR, v7)", 83,5 sn.
- Güvenli bant: Shorts kaplaması sol altta yüksekliğin yaklaşık %73'ünden, sağ sütunda %50'sinden başlar (kullanıcının telefon ekran görüntüsünden ölçüldü). Kart %45–60 bandında, sağda boşluklu; altyazı %68'de.
- Konuşmacı: Kurt'un aynı stüdyoda ayakta çekilmiş dikey görünümü (30 görünümden biri); yüz üst üçte birde. Beş konuşmacı sahnesi (1, 2, 6, 9, 11) bu görünümdedir.
  "Apply to other scenes" avatarı ekran sahnelerine de ekler; kullanılmaz, görünüm sahne sahne seçilir.
- Kartlar yeniden yüklenmedi: v6 kayıt "Edit as New" ile kopyalandı, her kart Position & Size'da W 950, X 482, Y 601 yapıldı (merkez koordinatı); zaman işaretleri korunur.
  `tools/bindirme_dikey.py` artık kartı doğrudan bu bantta basar (sonraki kurulumlar için); `dikey/tr|en/bind-*.png` yeniden üretildi.
- Altyazı: Captions panelinde Y 1310, "Apply to all scenes".
- Üretilen videoda bakılan kareler: 3, 14,5, 19,5, 40, 56,7, 71 ve 75,5. saniyelerde kart göğüs hizasında ve altyazı kartın altında; 30, 54, 59, 65. saniyelerde ekran klipleri ve 81. saniyede kapanış yerinde.
  Bilinen kusur: aile klibinde (62. sn) iki satırlı altyazı panelin son satırına biner. Ekran kliplerinin sağ kenarı alt yarıda düğme sütununun altına birkaç piksel girer; klipler yeniden çekilmedi.
  Ses dinlenmedi. Gerçek Shorts ekranında denenmedi.
- İngilizce sürüm aynı düzenle üretildi: HeyGen kaydı `e08f34c9f0c1400085c895411129d185`, "FFCore intro - Kurt (EN, v7)", 79,3 sn; v6 kaydı (`3aeecb93…`) "Edit as New" ile kopyalandı, v6 yerinde durur.
  Aynı adımlar: beş konuşmacı sahnesinde ayakta görünüm (görünüm kimliği `94118e19…`), on kartta W 950 / X 482 / Y 601, altyazı Y 1310 bütün sahnelerde.
  Bakılan kareler: 2, 14, 38, 65, 66, 68, 69,5, 71,5 ve 77,5. saniyeler; 1 / 2 kartı 66–68. saniyelerde, 2 / 2 kartı 69,5. saniyede görünür, kapanış 77,5. saniyede yerinde.
  Aynı bilinen kusur: aile klibinde (55. sn) iki satırlı altyazı panelin alt satırına biner. Ses dinlenmedi.
  Kurulum sırasında tarayıcı bölmesi görünmezdi; adımlar sayfa durumundan (seçili sahne, görünüm kimliği, konum alanları) doğrulanarak yapıldı, ekran görüntüsü yalnız üretilen videoda alındı.

v6 (7 Aralık 2026, kullanıcı kararları): video HeyGen'de üretildi ve düzen değişti. Aşağıdaki sahne planı ve HeyGen ayarları üretilen sürümü anlatır.
- Konuşmacı Kurt'tur (HeyGen stok avatarı) ve konuştuğu sahnelerde bütün kareyi kaplar; arka plan avatarın kendi sahnesidir. Ağ görseli ve ürün ailesi arka planı kullanılmaz.
- Yazılar konuşmacının üstüne binen saydam kartlardır (`bind-*.png`). Ekran gösteren sahnelerde konuşmacı görünmez, klip bütün kareyi kaplar (`tam-*.mp4`), ses sürer.
- Beş soru tek sahnedir: konuşmacı kesintisiz konuşur, beş kart sırayla görünür. Ayrı sahnelerde görüntü her soruda baştan başlıyordu. Sahne sayısı 16'dan 12'ye indi.
- Pilot sahnesine pilottan önceki süreç analizi adımı girdi; çıktısı öncelik sırasına dizilmiş senaryo listesidir ve pilotun iki senaryosu bu listenin ilk ikisidir. Kart iki parçadır.
- Kapanış çağrısı "Konuşalım" yerine "Senaryo listenizi birlikte çıkaralım.": ilk adımı söyler ve pilot cümlesine bağlanır.
- Seslendirmede "YZ" yazılmaz, "yapay zeka" yazılır (ses "ye ze" okuyor); kartlarda kısaltma kalır.
- Aşağıdaki v5.x notlarında anlatılan konuşmacı yerleşimi (üstte konuşmacı, altta kart) ve arka plan klipleri bu sürümde kullanılmaz; klipler `dikey/` altında durur.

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

v5.4 (7 Aralık 2026, kullanıcı kararı): çözüm sırası değişti. "Biz başka bir şey öneriyoruz" cümlesinden sonra tek merkez, kurulum ve harcama gelir;
"Buna FFCore diyoruz: sistemlerinize entegre YZ asistanları" cümlesinden sonra kaynaklı cevap ve maskeleme, ardından "Kontrol sizde." Ürün ailesi cümlesi:
"FFEngine ise verinizi toplar ve standartlaştırır, FF Governance verinin kökenini izler". Klipler değişmedi; yalnız sıraları değişti. Sahne sayısı 16.

v5.3 (6 Aralık 2026, kullanıcı kararı): video veri sorusuyla açılır, "Beş soru sorayım" duyurusu kalktı, sorular somut zamana bağlandı;
soru klipleri yeni sırayla yeniden üretildi (kart 1 Kontrolsüz veri paylaşımı, kart 2 Dağınık bilgi, geç cevap). HeyGen'de altyazı açılır (telefonda sessiz izleme).

v5.2 (6 Aralık 2026, kullanıcı kararı): üç ürünün gücünü anlatan sahne eklendi (veri toplama vurgusuyla): FFEngine toplar ve standartlaştırır,
FF Governance kökenini izler, FFCore asistanlara açar. Onay ekranı sahnesi çıktı. Klipler Türkçe ve İngilizce.

Önceki sürümler: v4 (26 Kasım 2026) dört sorun, sunumun sorun slaytına hizalı; v4.1 (27 Kasım 2026) dördüncü sorun
"yavaş kalan süreç". Ayrıntı git geçmişinde.

## Seslendirme metni (TR)

> Çalışanlarınız bugün hangi belgeyi hangi yapay zeka aracına yükledi?
> Basit bir sorunun cevabı şirketinizde kaç günde geliyor?
> Ekiplerinizin kurduğu asistanlar ne yapıyor, kim izliyor?
> Her yeni asistan yeni bir yazılım projesi mi demek?
> Geçen ay hangi model size kaça mal oldu?
>
> Çoğu şirkette cevap aynı: kimse tam bilmiyor.
>
> Biz başka bir şey öneriyoruz. Bütün asistanlar tek merkezde çalışsın; her adım aynı biçimde kayıtlı olsun, kritik adımda kararı yetkili versin.
>
> Yeni asistanı süreci bilen kişi ekrandan kursun; yeniden kod yazılmasın.
>
> Her modelin harcaması tek ekranda görünsün; bütçeyi siz koyun, aşılmadan uyarı gelsin.
>
> Buna FFCore diyoruz: sistemlerinize entegre yapay zeka asistanları.
>
> Sorunuzu bir asistana sorun; cevap sistemlerinizden ve belgelerinizden, kaynağıyla ve yalnız yetkinizin gördüğü veriden gelsin.
>
> Kişisel veri, bulut modeline giderken bile maskelensin.
>
> Kontrol sizde.
>
> İyi bir asistan iyi veriyle başlar. FFEngine ise verinizi toplar ve standartlaştırır, FF Governance verinin kökenini izler, FFCore asistanlarınıza açar.
>
> Nereden başlamalı? Önce süreçlerinize bakıyoruz ve size öncelik sırasıyla bir senaryo listesi çıkarıyoruz. İlk ikisini altı haftada, sayılarla gösteriyoruz.
>
> Senaryo listenizi birlikte çıkaralım.

## Sahne planı (dikey, 1080×1920)

Her satır HeyGen'de bir sahnedir (12 sahne). Sahnenin süresini ses belirler. İki tür sahne vardır: konuşmacı sahnesi (Kurt bütün karede, üstünde kart)
ve ekran sahnesi (klip bütün karede, konuşmacı görünmez, ses sürer).

| # | Söylenen | Görüntü | Ekrandaki yazı |
|---|---|---|---|
| 1 | Beş soru (seslendirme metninin ilk beş satırı), tek sahnede | Konuşmacı + `bind-soru-1..5.png`, her soruda bir kart | Kontrolsüz veri paylaşımı · Dağınık bilgi, geç cevap · Denetimsiz YZ asistanları · Her asistana yeni yazılım işi · Görünmeyen model maliyeti |
| 2 | Çoğu şirkette cevap aynı: kimse tam bilmiyor. | Konuşmacı + `bind-teshis.png` | Kimse tam bilmiyor. |
| 3 | Biz başka bir şey öneriyoruz. Bütün asistanlar tek merkezde çalışsın; her adım aynı biçimde kayıtlı olsun, kritik adımda kararı yetkili versin. | `tam-05-tek-merkez.mp4` (konsol genel bakış, gerçek ekran) | Klibin içinde |
| 4 | Yeni asistanı süreci bilen kişi ekrandan kursun; yeniden kod yazılmasın. | `tam-06-kurulum.mp4` (konsol asistan kurulumu, gerçek ekran) | Klibin içinde |
| 5 | Her modelin harcaması tek ekranda görünsün; bütçeyi siz koyun, aşılmadan uyarı gelsin. | `tam-07-harcama.mp4` (konsol kullanım ekranı, gerçek ekran) | Klibin içinde |
| 6 | Buna FFCore diyoruz: sistemlerinize entegre yapay zeka asistanları. | Konuşmacı + `bind-ffcore.png` | FFCore logosu · Sistemlerinize entegre YZ asistanları |
| 7 | Sorunuzu bir asistana sorun; cevap sistemlerinizden ve belgelerinizden, kaynağıyla ve yalnız yetkinizin gördüğü veriden gelsin. | `tam-03-cevap.mp4` (temsili sohbet) | Klibin içinde |
| 8 | Kişisel veri, bulut modeline giderken bile maskelensin. | `tam-04-veri.mp4` (veri sınırı çizimi) | Klibin içinde |
| 9 | Kontrol sizde. | Konuşmacı + `bind-kontrol.png` | Sistemlerinize entegre YZ asistanları, kontrol sizde |
| 10 | İyi bir asistan iyi veriyle başlar. FFEngine ise verinizi toplar ve standartlaştırır, FF Governance verinin kökenini izler, FFCore asistanlarınıza açar. | `tam-09-aile.mp4` (üç ürünün logosu ve işi) | Klibin içinde |
| 11 | Nereden başlamalı? Önce süreçlerinize bakıyoruz ve size öncelik sırasıyla bir senaryo listesi çıkarıyoruz. İlk ikisini altı haftada, sayılarla gösteriyoruz. | Konuşmacı + `bind-pilot-1.png`, sonra `bind-pilot-2.png` | 1 / 2 Önce süreç analizi · öncelikli senaryo listesi; 2 / 2 6 hafta · 2 senaryo · sayılarla gösteriyoruz |
| 12 | Senaryo listenizi birlikte çıkaralım. (ardından 4 sn duraklama) | `11-kapanis.mp4` | Üç ürün logosu, Kurumsal Yapay Zeka Platformu · kontrol sizde, fastflowsuite.com, contact@fastflowsuite.com, Axentra logosu |

Kartların zamanlaması (1. ve 11. sahne): kart, seslendirme metninde ilgili cümlenin ilk kelimesinde görünür ve son kelimesinde kaybolur. 11. sahnede
"Nereden başlamalı?" kartsız söylenir; 1 / 2 kartı "Önce" ile başlar ve "çıkarıyoruz." ile biter, 2 / 2 kartı "İlk" ile başlar.
Üretilen sürümden ölçülenler: toplam 83,5 sn; 1. sahnede kartlar 2., 6., 10., 13,5. ve 17. saniyelerde sırasıyla görünür; 11. sahne yaklaşık 68–76. saniyeler
arasındadır; kapanış klibi yaklaşık 77. saniyede başlar. Diğer sahnelerin başlangıçları ölçülmedi.
Onay ekranı sahnesi yoktur (kullanıcı kararı 6 Aralık 2026); "kritik adımda kararı yetkili versin" cümlesi genel bakış klibinin üstünde söylenir.

## Neden bu kurgu

- Beş soru sunumun sorun slaytındaki beş sorunla aynıdır; yalnız ilk ikisinin sırası farklıdır. Video veri sorusuyla açılır: telefonda ilk iki saniye
  izleyiciyi tutmalıdır ve yönetici için risk sorusu verimsizlik sorusundan daha çok yakalar (kullanıcı kararı 6 Aralık 2026). Sunumda sunan kişi olduğu için sıra değişmez.
- Giriş duyurusu ("Beş soru sorayım") yoktur; video doğrudan ilk soruyla başlar. Sorular somut zamana bağlanır (bugün, geçen ay): cevaplanamaz olmaları "kimse tam bilmiyor" cümlesini taşır.
- Çözüm sırası (kullanıcı kararı 7 Aralık 2026): önce yönetimin üç çözümü (tek merkez, ekrandan kurulum, harcama), sonra ürün adı, ardından asistanın
  kendisi (kaynaklı cevap, maskeleme) ve "Kontrol sizde." Açılıştaki veri sorusunun cevabı (maskeleme) böylece vaat cümlesinin hemen önüne gelir.
- İlk 20 saniye yalnız soru: CEO kendi şirketini düşünür, ürün adı duymaz.
- Sıra: önce herkesin hissettiği iki sorun (dışarı giden veri, geç cevap), sonra asistanları yönetmenin üç sorunu (takip, kurulum, maliyet).
- Beş sorunun beşi de çözülür, soru sırasıyla değil: dağınık asistanlar → tek merkez, aynı biçimde kayıt, kritik adımda yetkili kararı; her asistan yeni yazılım işi →
  ekrandan kurulum; model maliyeti → tek ekranda harcama, bütçe ve uyarı; geç cevap → kaynaklı ve yetkiye göre cevap; dışarı giden veri → maskeleme.
- Çözümler dilek kipinde ("gelsin", "çalışsın"): sunum dili, özellik listesi değil. Beşi de bugün üründe var; videoda hazır olmayan özellik yok.
- Rakam yalnızca kapanışta ve yalnız pilot vaadi için: altı hafta, iki senaryo.
- Pilot sahnesi açılıştaki soru diliyle başlar ("Nereden başlamalı?") ve pilottan önceki süreç analizini anlatır: "iki senaryo"nun nereden geldiğini açıklar
  (öncelik sırasına dizilmiş senaryo listesinin ilk ikisi). Analizin süresi ve ücreti videoda söylenmez (kullanıcı kararı 7 Aralık 2026).
- Kapanış çağrısı aynı çıktıya bağlanır ("Senaryo listenizi birlikte çıkaralım."); "Konuşalım" neyin konuşulacağını söylemediği için çıkarıldı.
- Beş soru tek çekimdir: konuşmacının hareketi sorular arasında kesilmez (kullanıcı geri bildirimi 7 Aralık 2026).
- "FFCore" adı ~47. saniyede ilk kez geçer; önce sorun ve yönetim çözümleri, sonra marka, sonra asistanın kendisi.

Sınırlar (mesaj çerçevesiyle aynı): "verimlilik takibi" denmez; "kod yazmadan" yalnız asistanın kurgusu için söylenir; asistan başına
harcama söylenmez (ekran güne ve modele göre gösterir).

## HeyGen ayarları

Üretilen sürümde kullanılan ayarlar (AI Studio düzenleyicisi, Creator paketi):

- Biçim: dikey 9:16, 1080×1920, MP4, filigransız. Yatay sürüm üretilmez (kullanıcı kararı 6 Aralık 2026).
- Avatar ve ses: Kurt (stok avatar ve kendi sesi), standart mod. Avatarın arka planı kaldırılmaz. Özel hareket talimatı eklenmedi.
- Konuşmacı sahnesi: avatar bütün karede; kart, My Media'dan eklenen görüntü öğesidir. Öğe eklenince küçük gelir; Position & Size'da genişlik 1080 yapılır
  (yükseklik 1920 olur, merkez 540/960). Kart PNG'si tam kare boyutunda ve saydamdır, ayrıca konum ayarı gerekmez.
- Ekran sahnesi: avatarsız sahne; `tam-*.mp4` klibi bütün kareyi kaplar, ses Kurt'un sesidir.
- Bir sahnede birden çok kart (1. ve 11. sahne): kartlar üst üste eklenir; her kartın görünme aralığı, kart seçiliyken senaryo metninde beliren giriş ve çıkış
  işaretleri ilgili kelimeye sürüklenerek verilir. Alttaki karta ulaşmak için üstteki kart sağ tık menüsünden en alta gönderilir; bütün kartlar bitince avatar
  da en alta gönderilir, böylece kartlar yeniden öne geçer. Avatar seçiliyken aynı işaretler avatarın aralığını değiştirir; avatarın işaretleri sahnenin başında
  ve sonunda kalmalıdır. İşaretler yalnız fareyle sürüklenir.
- Dil: iki kelimelik sahnede ("Kontrol sizde.") ses dili "karışık dil" algılanıp İngilizce okundu; o sahnede Edit Voice altında dil Türkçe'ye sabitlendi.
  Bu yüzden üretim penceresi "bazı sahneler farklı ses ayarı kullanıyor" uyarısı verir; beklenen bir uyarıdır.
- Altyazı: açık (telefonda sessiz izleme). Brand stili, Inter SemiBold 64, vurgu rengi #FF8A3D, dikey konum 1800; bütün sahnelere uygulanır.
- Kapanış: son sahnede metinden sonra 4 saniyelik duraklama; kapanış kartı ekranda kalır.
- Müzik: yok.
- Düzenleyici notları: üretilmiş bir video yeniden açıldığında HeyGen ayrı bir taslak kopyası açabilir; değişikliğin hangi kayıtta olduğu üretmeden önce
  kontrol edilir. Aynı taslak iki yerde açık tutulmaz. Yeniden üretim aynı kaydın üstüne yazar. 83 saniyelik video 11 kredi tutar.

## Klipler (video/dikey/tr ve video/dikey/en)

`01-soru-1..5.mp4` soru kartları · `02-teshis.mp4` · `03-cevap.mp4` temsili sohbet · `04-veri.mp4` veri sınırı çizimi · `05-tek-merkez.mp4` konsol genel bakış ·
`06-kurulum.mp4` konsol asistan kurulumu · `07-harcama.mp4` konsol kullanım ekranı · `08-vaat.mp4` · `09-aile.mp4` üç ürün · `10-pilot.mp4` · `11-kapanis.mp4` kapanış kartı.
`dikey/arka-aile.png` ürün ailesi arka planı (klipsiz konuşmacı sahnesi gerekirse; dilden bağımsız).

v6'da kullanılanlar: `bind-soru-1..5.png`, `bind-teshis.png`, `bind-ffcore.png`, `bind-kontrol.png`, `bind-pilot-1.png`, `bind-pilot-2.png` (konuşmacının üstüne binen
saydam kartlar, 1080×1920; `tools/bindirme_dikey.py`), `tam-03-cevap.mp4`, `tam-04-veri.mp4`, `tam-05-tek-merkez.mp4`, `tam-06-kurulum.mp4`, `tam-07-harcama.mp4`,
`tam-09-aile.mp4` (konuşmacı boşluğu olmayan tam ekran klipler; `tools/sahneler_dikey.py --tam`) ve `11-kapanis.mp4`. İki dilde de üretilidir.
01, 02, 08 ve 10 numaralı klipler ile konuşmacı boşluklu 03–09 klipleri v6'da kullanılmaz.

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

v6 kartları ve tam ekran klipleri:
```
py -3.12 -X utf8 -I video/tools/bindirme_dikey.py <mutlak klasör> --dil tr|en [--onizleme]
py -3.12 -X utf8 -I video/tools/sahneler_dikey.py <kareler> --dil tr|en --tam
```

Eski yatay kareler `broll/` altında durur (broll-01..13.png, `tools/build_broll.py`, `tools/render_broll.py`); videoda kullanılmaz.

## EN sürümü (v6-EN, 219 kelime)

Metin v6'dır (8 Aralık 2026, kullanıcı onayı): pilot sahnesine analiz adımı girdi, kapanış "Let's talk." yerine senaryo listesi çağrısı oldu. İngilizce sürüm 8 Aralık 2026'da
HeyGen'de üretildi: kayıt `3aeecb93f69e46eca38f416d4e1bda79`, başlık "FFCore intro - Kurt (EN, v6)", 79,3 sn, 12 kredi. Türkçe v3 kaydından "Edit as New"
ile kopyalandı; metin sahne sahne değiştirildi, klipler ve kartlar "Replace" ile İngilizceleriyle değişti (Replace kart işaretini bütün sahneye yayar,
işaretler yeniden sürüklendi), "Under your control." sahnesinde ses dili English yapıldı.
Üretilen videodan ölçülenler: soru kartları 1., 4., 10., 13. ve 16. saniyelerde sırasıyla görünür; "Nobody quite knows." 18,5. saniyede; aile klibi
58–63. saniyelerde; "Where do you start?" 65. saniyede kartsız; 1 / 2 kartı 68., 2 / 2 kartı 71. saniyede; kapanış klibi 74. saniyede başlar.
Ses dinlenmedi; telaffuz doğrulanmadı.
Açık kusur: İngilizce kapanış klibinde alt başlık "Enterprise AI Agent Platform" yazıyor (`sahneler_dikey.py` `sub` dizgisi; Türkçesi "Kurumsal Yapay Zeka
Platformu"). "Agent" kelimesi dil kuralına aykırıdır. Kaynakta düzeltildi (8 Aralık 2026, kullanıcı kararı): dizgi "Enterprise AI Platform" oldu, `dikey/en/11-kapanis.mp4`
yeniden üretildi; klip HeyGen'e yüklendi, 12. sahnede değiştirildi ve video aynı kayıtta yeniden çekildi (79,3 sn). Yeniden çekilen videoda kapanış karesi
"Enterprise AI Platform · under your control" yazar; kart saniyeleri değişmedi (13., 68. ve 71. saniyeler yeniden bakıldı).
Not: İngilizce kurulum klibindeki konsol ekranında ürünün kendi arayüz metni "agent" kelimesini içerir (küçük yardım satırları); bu gerçek ürün ekranıdır,
pazarlama metni değildir.

> Which documents did your people upload to which AI tools today?
> How many days does a simple question take to get answered in your company?
> What are the assistants your teams built doing, and who is watching?
> Does every new assistant mean a new software project?
> What did each model cost you last month?
>
> Usually, nobody quite knows.
>
> Our proposal: all assistants run in one place, every step logged the same way; at critical steps, a person decides.
>
> A new assistant is set up on screen by the person who knows the process. No new code.
>
> Model spending on one screen; you set the budget and get warned before it runs out.
>
> This is FFCore: AI assistants integrated with your systems.
>
> Ask an assistant. The answer comes from your systems and documents, with its source, limited to what you may see.
>
> Personal data is masked, even on its way to a cloud model.
>
> Under your control.
>
> A good assistant starts with good data. FFEngine collects and standardises your data, FF Governance tracks where the data came from, and FFCore opens it to your assistants.
>
> Where do you start? First we review your processes and give you a prioritised list of scenarios. We deliver the first two in six weeks, with measured results.
>
> Let's draw up your scenario list together.

Sahne planı Türkçe sürümle aynıdır (12 sahne, aynı sıra); kartlar `dikey/en/bind-*.png`, klipler `dikey/en/tam-*.mp4`, kapanış `dikey/en/11-kapanis.mp4`.
Kartlardaki yazılar (EN): "Uncontrolled data sharing" · "Scattered knowledge, slow answers" · "Unsupervised AI assistants" ·
"A software project for every assistant" · "Invisible model costs" · "Nobody quite knows." · "AI assistants integrated with your systems" ·
"AI assistants integrated with your systems, under your control" · "1 / 2 First, a process review · a prioritised scenario list" ·
"2 / 2 6 weeks · 2 scenarios · measured results".

Kart zamanlaması (11. sahne): "Where do you start?" kartsız söylenir; 1 / 2 kartı "First" ile başlar ve "scenarios." ile biter, 2 / 2 kartı "We" ile başlar.
1. sahnede her kart kendi sorusunun ilk kelimesinde girer, son kelimesinde çıkar.

Telaffuz: "FFCore" (ef-ef-core). EN ses sanatçısı ya da HeyGen İngilizce ses; TR avatarla aynı avatar kullanılabilir.
