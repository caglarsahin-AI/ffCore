# FFCore mesaj çerçevesi

Sunum, video ve web sitesi bu dosyadaki cümlelerden beslenir. Bir mesaj değişirse önce burası değişir,
sonra varlıklar. İddialar ürünün gerçek durumuyla doğrulanır (`state/WORK_QUEUE.md`, `docs/`).

Sürüm 1.9 · 3 Aralık 2026 (FF'de kalındı, Mov- adayları alınmadı; "Fast Flow" açılımı sitede ve destede belirli dört yerde yazılır). Önceki: Sürüm 1.8 · 1 Aralık 2026 akşamı (FF ürün ailesi kesinleşti, Ax- öneki ve "Axentra Core" seçenekleri alınmadı; "Fast Flow" ayrı yazımı yalnız gerektiğinde ve başlıkta asla; Axentra marka başvurusu ve unvan kararı; MERSİS ve TÜRKPATENT kontrolleri yapıldı). Önceki: Sürüm 1.7 · 1 Aralık 2026 (alan adı fastflowsuite.com kalıcı; ayrı yazım "Fast Flow" serbest, bitişik "FastFlow" yasak). Önceki: Sürüm 1.6 · 30 Kasım 2026 (çatı marka Axentra, ürün ailesi rozeti FF; FastFlow görünen marka olarak kaldırıldı). Önceki: Sürüm 1.5 · 29 Kasım 2026 (alan adı fastflowsuite.com; yönetişim ürünü "FF Governance (FFGov)"; marka sözleri bölümü eklendi; web sitesi site). Önceki: Sürüm 1.4 · 27 Kasım 2026 (kullanıcı kararı: tanım platform, vaat kontrol; kapakta tek cümle alt metin ve dört rozet; ürün ailesi Veri temeli slaytında).

## Konumlandırma

| | Cümle | Nerede |
|---|---|---|
| Tanım | Kurumsal Yapay Zekâ Platformu (EN: Enterprise AI Agent Platform) | Alt başlık, altbilgi (KARARLAR "Ürün alt başlığı") |
| Vaat | Sistemlerinize entegre YZ asistanları, kontrol sizde | Kapak, video kapanışı, site ana başlığı |
| Vizyon | Herkese kendi yetkisiyle bir YZ asistanı | 2. slayt |

Neden bu sıra: "Herkese bir YZ asistanı" ana vaat olursa ürün Copilot / ChatGPT Enterprise rafına konur ve
bugün tam karşılanmayan bir beklenti doğar (kanallar yol haritasında, asistanlar tek tek tanımlanır).
"Oluştur, yönet, izle" doğru ama jenerik; CEO'ya hitap etmez. Kontrol vaadi videonun üç sorusuna
(dağınık bilgi, ölçülmeyen harcama, onaysız işlem) cevap verir. Başlık, Fable 5.2 ve Opus 5.5'in birbirini
görmeden ayrı ayrı vardığı aynı cümleden türedi; "bağlı" yerine "entegre" kullanıcı tercihi.

## Asansör konuşması (TR, ~30 saniye, 78 kelime)

> FFCore, şirketlerin yapay zekâyı kontrolü kaybetmeden kullanmasını sağlayan kurumsal yapay zekâ platformu.
> İş sistemlerinize ve belgelerinize entegre YZ asistanları kurarsınız; her biri yalnız kullanıcının yetkisinin gördüğü veriyle çalışır.
> Her asistan kurumun bilgisiyle cevap verir ve kaynağını gösterir; bilmediğinde "bilmiyorum" der.
> Para ve veri hareketini kendisi yapmaz: hazırlar, yetkili onaylar.
> Kişisel veri maskelenir, her adım kayıtlı kalır.
> Verileriniz, kurallarınız ve kayıtlarınız şirketinizde kalır; model bulutta ya da kendi sunucunuzda çalışır.
> Bunu altı haftalık bir pilotla, iki senaryoda, sayılarla gösteriyoruz.

## Elevator pitch (EN, ~30 seconds)

> FFCore is an enterprise AI platform that lets companies use AI without losing control.
> You build AI assistants integrated with your business systems and documents; each one sees only what the user is permitted to see.
> Every assistant answers from your organisation's knowledge and cites its source; when it doesn't know, it says so.
> It never moves money or data on its own: it prepares, an authorised person approves.
> Personal data is masked, and every step is logged.
> Your data, rules and records stay in your company; the model runs in the cloud or on your own servers.
> We show it in a six-week pilot, two scenarios, measured results.

## Öne çıkan özellikler (asansör konuşmasından, bu sırayla)

Kontrol:

1. **Veri sizde kalır:** veri, kurallar, kayıtlar kurumda; model bulutta ya da kendi sunucunuzda.
2. **Yetkiye göre erişim:** kurumsal giriş (AD/LDAP, OIDC); asistan kullanıcının yetkisinin gördüğü veriyle çalışır.
3. **Kişisel veri koruması:** belge içeri alınırken maskelenir (kapatılamaz); sağlayıcıya giden istekte yer tutucuya çevrilir (`docs/veri-isleme.md`, `docs/guardrail.md`).
4. **Her adım kayıtlı:** her istek, araç çağrısı ve onay izlenir; maliyet cevap başına görünür.

Güven:

5. **Kaynaklı cevap:** belge, bölüm ve tarih; bilgi yoksa "bilmiyorum".
6. **Onaylı işlem:** para ve veri hareketi yetkili onayıyla.

Kapak rozetleri, bu sırayla ve her biri ayrı renkte: **Kişisel veri koruması** (mavi) · **Her adım kayıtlı**
(mor) · **Kaynaklı cevap** (turuncu) · **Onaylı işlem** (yeşil). Mavi ve turuncu başlık gradyanının iki ucu, mor
ortası; yeşil onay rengi. Kapak alt metni tek cümle: "Kurumun bilgisiyle cevap veren, herkesin yetkisine göre
çalışan YZ asistanlarını her işe veya birime özel oluşturun ve yönetin." Yetki bu cümlede söylenir; "kişiye
özel" denmez (kişiye ayrı asistan vizyondur, bugün asistan işe ya da birime tanımlanır); "veri sizde" ve model yeri 4. slaytta
(platform) ve KVKK slaytında anlatılır, kapakta tekrar edilmez. "Kod yazmadan kurulum" kapakta yok (kurulumu
yapana hitap eder, CEO'ya kontrol söylemez); Katalog slaytında kalır. Kapakta görsel yok: kapak yönetici
sunumunun açılışıdır, ürün ekranı örnek slaytlarında.

Ölçüm ve sınav ürünün güçlü yanıdır ama asansör konuşmasında öne çıkarılmaz; ürün bölümünde (Sınav slaytı)
kanıt olarak anlatılır.

## Beş sorun (sunum 3. slayt, video v5)

Kurumun genel sorunları değil, FFCore'un çözdüğü sorunlar. 6 Aralık 2026 kullanıcı kararıyla dört sorun beşe çıktı: "İşler unutulabiliyor"
(günlük özet bugün üründe hazır değil) ve "Rakipler hızlanırken süreçler yavaş kalabiliyor" çıktı; asistanların tek merkezden takibi,
ekrandan kurulum ve model maliyeti girdi. Kart etiketi ve slayt başlığı "FFCore'un çözümü" ("cevabı" değil). Sıra sunum ve videoda aynı.
Kelime "sorun"dur (kullanıcı kararı, 6 Aralık 2026): "sorun" ve "çözüm" çifti; "dert" ve "sıkıntı" başlıkta ve belgelerde kullanılmaz.
Başlıklar ad öbeğidir ("Dağınık bilgi, geç cevap"), "-abiliyor" eki ve düz hüküm cümlesi yok (kullanıcı kararı, 6 Aralık 2026): ad öbeği sorunu adlandırır, izleyicinin kurumu hakkında kesin iddia kurmaz. 27 Kasım'daki "başlıkta kesinlik yok" ihtiyatı böyle korunur. Sunum ve video aynı beş başlığı kullanır. Beşi de bugün üründe var (6 Aralık 2026'da konsol
ekran metinleriyle doğrulandı).

| # | Sorun (bugün) | FFCore'un çözümü | Üründeki karşılığı |
|---|---|---|---|
| 1 | Dağınık bilgi, geç cevap: ilgili dosyalara ve kayıtlara tek tek bakılır | Asistana sorulur; entegre sistemlerden ve belgelerden, kaynaklı ve yetkiye göre cevap | Sohbet, bilgi tabanı, belge düzeyinde erişim |
| 2 | Kontrolsüz veri paylaşımı (dışarıdaki YZ araçlarına) | Bulut modeline bile maskeli gider; belge içeri alınırken maskelenir | Kişi verisi maskesi |
| 3 | Denetimsiz YZ asistanları: her asistanın kaydı ve yetkisi ayrı ya da yok | Bütün asistanlar tek merkezde; her çalıştırma, araç çağrısı ve onay aynı biçimde kayıtlı; kritik adımda karar yetkilinin | Konsol: Koşular, Onaylar |
| 4 | Her asistana yeni yazılım işi | Süreci bilen kişi asistanı ekrandan kurgular (model, bilgi tabanı, araçlar), sınavdan geçirip yayına alır; yeniden kod yazılmaz | Konsol: asistan kurulumu, Sınavlar |
| 5 | Görünmeyen model maliyeti: bütçe aşılınca haber veren yok | Bütün model çağrıları tek geçitten; harcama güne ve modele göre tek ekranda; harcama sınırı ve bütçe uyarısı | Konsol: Kullanım, kotalar, Uyarılar |

Sınırlar: "verimlilik takibi" denmez; ürün kullanım, süre, token, geri bildirim ve harcama gösterir, kazanılan saat ölçmez. Harcama güne ve modele
göre görünür; asistan başına harcama doğrulanmadı, söylenmez. Fiyatı tanımlanmamış modelin çağrıları harcamaya sayılmaz. "Kod yazmadan" yalnız
asistanın kurgusu için geçerlidir: yeni bir sistem OpenAPI tanımı ya da salt okunur SQL ile ekrandan araç olur, API'si olmayan sistem entegrasyon işi ister.
Bu karar, yukarıdaki "ölçüm asansör konuşmasında öne çıkarılmaz" ve "kod yazmadan kurulum kapakta yok" notlarını yalnız sorun slaytı ve video için
değiştirir; kapak aynı kalır.

FFCore şirketin onay programının yerine geçmez, onu tetikler; "onay mekanizmasını biz kuruyoruz" denmez.
"Elle sözleşme taranır" denmez (kurumlar dosyalara tek tek bakar). "Geçmiş yazışmalar" denmez: e-posta bugün veri kaynağı değil (ağ klasörü, Confluence, Jira, SharePoint, kurum API'si var).

## Ürün ailesi (sunum Veri temeli slaytı)

FFCore, FF ürün ailesinin (çatı marka Axentra) YZ asistanı platformudur. Yapısal veri ayrı bir ürün olan **FFEngine** ile
(Apache Airflow üzerinde veri entegrasyonu) bronz → silver → gold katmanlarına taşınır; **FF Governance** (kısa ad FFGov), FFEngine'in
yönetişim katmanıdır (soyağacı, şema sapması, entegrasyon durumu). Belgeler FFCore bilgi tabanında ham → silver →
gold katmanlarından ve üç kalite kapısından (Kapı 0 kapsam ve boyut, Kapı 1 boş/kopya/dil, Kapı 2 metin kalitesi)
geçer. Katman adları karıştırılmaz: "bronz" yapısal verinin, "ham" belgenin ilk katmanıdır (handbook/TERMINOLOGY.md).
Ürünler birbirine entegredir; FFCore FFEngine olmadan da çalışır, raporlama veritabanını başka yolla da okuyabilir.

## Marka sözleri (ürün ailesi, web sitesi; kullanıcı kararı 29 Kasım 2026)

| | İngilizce | Türkçe | Nerede |
|---|---|---|---|
| Marka kategorisi | Enterprise Data & AI Solutions | Kurumsal Veri ve Yapay Zekâ Çözümleri | Site başlık çubuğu altı, altbilgi |
| Slogan | Integrate. Govern. Empower. | Entegre Edin. Yönetin. Güçlendirin. | Ürün satırlarında fiil olarak; ana sayfa bölüm başlığından 4 Aralık 2026'da kalktı (doğal dil) |
| Farklılaştırıcı | Independent by design. Connected by architecture. | Tasarımda bağımsız, mimaride bütünleşik. | Sitede görünmüyor; ana sayfa bölüm başlığından 4 Aralık 2026'da kalktı, yerinde düz cümle var |

Alınmayan öneri: "Turn enterprise data into business intelligence" (BI ürünü izlenimi verir). FFCore'un kendi cümleleri yukarıdaki
Konumlandırma tablosunda; EN alt başlık "Enterprise AI Agent Platform" korunur. Ürün adları: FFEngine, FF Governance (kısa ad FFGov), FFCore.
Her ürün bağımsız satılır; FF Governance FFEngine ile de onsuz da çalışır (kullanıcı teyidi 30 Kasım 2026), OpenLineage/OpenMetadata/dbt
ile birlikte çalışır. Sitede ürün sırası FFCore, FFEngine, FF Governance.

Çatı marka: **Axentra** (kullanıcı kararı 30 Kasım 2026, A seçeneği). Ürün ailesi rozeti **FF**: logo olarak tescil edilir; açılımı yalnız aşağıda sayılan yerlerde yazılır.
"FastFlow" bitişik yazımı hiçbir görünen metinde, görselde ve sloganda kullanılmaz (TÜRKPATENT 2025/113814, sınıf 9/42, başka sahibin). Ayrı yazım "Fast Flow" FF'nin açılımı olarak **belirli yerlerde** yazılır (kullanıcı kararı 3 Aralık 2026; 1 Aralık akşamındaki "yalnız zorunluysa" sıkılaştırması geri alındı): sitede ana sayfa üst satırı (kicker) ve altbilgi tanıtım cümlesi; destede Veri temeli slaytının alt bandı ve kapanış iletişim kutusu. Biçim her yerde "FF (Fast Flow) ürün ailesi / product family". Bunların dışında, h1 başlıkta, sloganda, logoda, görselde ve ürün adının parçası olarak ("Fast Flow Core" gibi) kullanılmaz. Risk notu değişmedi: tescil sahibi Ankara'da bir katlanır pencere firması, kayıt 9/42; sektörü değil sınıfı belirleyici, benzer işaret için bizim başvurumuz reddedilir, ihtar gelirse bu dört yer aynı gün kaldırılır; hukuki görüş alınmadı. FF ürün ailesi kesin (kullanıcı kararı 1 Aralık 2026 akşamı); Ax- öneki (AxCore/AxEngine/AxGov) ve "Axentra Core" biçimi değerlendirildi, alınmadı. Unvan: **Axentra Teknoloji A.Ş.** ya da Ltd. Şti. (kullanıcı kararı 1 Aralık 2026). Kullanıcı Axentra için TÜRKPATENT kelime markası başvurusu yapacak (öneri: sınıf 9/35/42). MERSİS (1 Aralık 2026): Axentra Denizcilik ve Axentra Dış Ticaret Ltd. (Şişli, kuruluş 21 Mayıs 2026, web sitesi yok, Trendyol'da oto içi aksesuar) var; ikisi de bilişimde değil, sektör ekiyle unvan ayırt edilebilir. axentra.com.tr Kocaeli'de başka sahipte (kim olduğu doğrulanmadı); axentrateknoloji.com.tr alınacak. Avrupa: Axentrasystem AB (İsveç, filo yazılımı) EUIPO başvurusunda risk, ihracat planı netleşince bakılır. Logo altyazısı İngilizce **"TECHNOLOGY"**, resmî unvan Türkçe kalır; sitede unvan metni değişmez (kullanıcı kararı 1 Aralık 2026).
Logo: katlanmış şerit A işareti + "Axentra" wordmark (kullanıcı seçimi 30 Kasım 2026; palet P2 "FF uyumlu", kaynak `brand/axentra/`). Alan adı: fastflowsuite.com kalıcı (kullanıcı kararı 1 Aralık 2026); site GitHub Pages'te bu adla yayınlanır.
TÜRKPATENT "axentra" tam sorgu (kullanıcı 1 Aralık 2026): yalnız sınıf 5 (ilaç), 9/35/42 temiz; EUIPO ve benzer marka araması açık iş. Ayrıntı: `pazarlama/cati-adi-turu-2.md`.

Model yeri cümlesi (3 Aralık 2026): **"Model nerede çalışırsa çalışsın, kontrol katmanı FFCore'dur."** / "Wherever the model runs, FFCore is the control layer." Sitede FFCore sayfasında hero'nun hemen altında büyük konumlandırma bandı olarak ve ana sayfadaki FFCore satırında tek satır not olarak (3 Aralık 2026 akşamı yukarı taşındı; önce dağıtım bölümünün altındaydı), destede Hizmet modeli slaytının çizim bandında. Belirli bir sağlayıcının kurum içi kurulumu (ör. AWS AI Factories üzerinde Claude) adıyla yazılmaz; FFCore ile uyumu doğrulanmadı, yalnız sözlü örnek olarak anılır.

FFCore sayfası satış revizyonu (3 Aralık 2026, dış yorum değerlendirmesi). Alınan: kısa hero girişi, ikinci düğme "Pilot nasıl işler", rozetlerde "Model seçimi sizin", role göre örnek sorular tablosu (durum etiketli), "Her yeteneğin işe karşılığı" tablosu, pilotun dört adımı. Alınmayan: başlığın "Kurumsal bilginizi karar gücüne dönüştürün" olması (vaat cümlesi kullanıcı kararı; BI ürünü izlenimi ve genel pazarlama dili), "Executive/Financial/Strategic Intelligence" başlıkları, strateji senaryosu ve KPI kataloğu (üründe yok), "Demo talep edin" (FFCore çağrısı pilot görüşmesidir). Sayısal sorular "Pilotta kurulur", sistem entegrasyonu isteyen soru "Hedeflenen kullanım" etiketiyle gösterilir.

FFEngine sayfası (4 Aralık 2026): ffengine-sunum destesinden taşınanlarla yeniden düzenlendi. Başlık kategori yerine kazanç: "Veri akışlarını formla kurun, Airflow'da çalıştırın"; rozetler "Airflow üzerinde · Git'te sürümlü · Sabit bellek · Tedarikçi kilidi yok". Göç bölümü yukarı alındı, başlığı "Göç: mevcut akışlarınız elle yeniden yazılmaz"; **dönüşüm aracı pilotla birlikte gelir** (kullanıcı kararı), sitede ve destede bu etiketle anılır, hazır ürün gibi anlatılmaz. Eski kurumsal araçlarla genel karşılaştırma tablosu eklendi (sürüme özel doğrulama keşifte; rakip ekran görüntüsü sitede yok). "Kime ne kazandırır" ve üç başlangıç seçeneği (demo, test ortamında deneme, yük devri) eklendi. Görüşme ve demo için süre iddiası yok: "demo bir saat sürer", "keşif görüşmesi bir saat sürer", "bir saatlik görüşme" ve "altmış dakika" ifadeleri sitenin tamamından kaldırıldı (kullanıcı: gereksiz); yerine "tek bir görüşme". Çizimler sunum dalında üretilir, siteye `site/tools/engine_cizimleri.py` ile iki dilde alınır.

FFEngine konumu (4 Aralık 2026, kullanıcı kararı): FFEngine **bağımsız bir veri entegrasyon motorudur**; Apache Airflow içinde, AWS Lambda'da ya da tek başına çalışır. "Apache Airflow tabanlı", "Airflow üzerinde", "Airflow native", "Airflow içinde çalışır" bağımlılık okunduğu için ürün tanımında kullanılmaz. Form arayüzü Flow Studio yalnız Airflow'dadır; "formla kurun" vaadi Airflow'a özgü söylenir. Ürün cümlesi: "Veri akışını bir kez tanımlayın, istediğiniz yerde çalıştırın." Üst satır ve alt bilgi: "Kurumsal veri entegrasyon motoru". Airflow kullanan müşteriye ayrıca: Airflow'un yerine geçmez, yapmadığı veri taşıma işini üstlenir. (Önceki başlık "Veri akışlarını formla kurun, Airflow'da çalıştırın" aynı gün değiştirildi.)

FF Governance kapsamı (4 Aralık 2026, kullanıcı teyidi): **Airflow şarttır.** FFEngine ile de onsuz da çalışır, ama Airflow olmadan çalışmaz; "bağımsız" sözcüğü FF Governance için yalnız "FFEngine'den bağımsız" anlamında ve Airflow gereği yanında söylenerek kullanılır. AWS Lambda'da ya da tek başına çalışan FFEngine akışlarını kapsamaz; "her FFEngine akışı izlenir" denmez, "Airflow'da çalışan FFEngine akışları" denir.

## İletişim

Web: fastflowsuite.com · E-posta: contact@fastflowsuite.com (kalıcı, kullanıcı kararı 1 Aralık 2026). Video kapanış kartı
(broll-09 TR, broll-10 EN) ve sunumun keşif görüşmesi slaytı.

Ana sayfa açılışı (4 Aralık 2026, kullanıcı kararı): açılışta tek ürünün ekran görüntüsü durmaz; ilk kez gelen kişi aileyi tek ürün sanıyordu. Yerinde **FF ürün ailesi çizimi** var: sistemlerinizden ekiplerinize tek hat, üç durak. Her durak kazancı söyler, ürün adı altında kalır: "Veriniz taşınır" (FFEngine), "Nereden geldiği görünür" (FF Governance), "Yapay zekâ kurallarınızla çalışır" (FFCore). Açılış metni ürün sayısıyla değil kazançla başlar. Onay ekranı FFCore satırında kanıt olarak durur. Aynı gün ikinci bir görünüm eklendi ve ikisi de kaldı (kullanıcı kararı): birincisi vizyonu ve katma değeri anlatır (akış), ikincisi ürün ailesini tanıtır (ortada FF rozeti, üç ürün karosu; yazı yalnız ürün adları). İkisi 5 saniyede bir yumuşak geçişle döner.

## Doğal dil kuralları (4 Aralık 2026, kullanıcı: "daha doğal metinler")

Site ve deste metinleri konuşur gibi okunmalı; makine çevirisi ya da yapay zekâ metni izlenimi vermemeli. İddia değişmez, söyleyiş değişir.

- Bir cümlede tek fikir. Noktalı virgül kullanılmaz; yerine nokta ya da bağlaç ("ve", "ama", "and", "but").
- Tek kelimelik slogan dizisi ("Integrate. Govern. Empower.") ve "X by A, Y by B" simetrisi bölüm başlığı olmaz. Başlık düz bir cümledir.
- Okura "siz" diye hitap edilir, cümle fiille biter ("kaydedilir", "izleyin"). "Her adım kayıtlı" gibi fiilsiz kalıplar gövde metninde kullanılmaz; çizim etiketi ve rozet bunun dışındadır.
- "Ürün adı: a, b, c" biçiminde iki nokta üstlü liste cümlesi yerine iki kısa cümle yazılır.
- İngilizce metin Türkçenin çevirisi değildir, ayrı yazılır. "tool" denmez, "product" denir.
- Klişe ve dolgu yok: "çözüm sunuyoruz", "geleceğe hazır", "akıllı", "tamamen", "güvenle", "kesintisiz", "seamless", "empower" (gövde metninde), "robust", "leverage", "better together". "Kesintisiz" ve "güvenle" ayrıca kanıtlanamayan iddiadır.
- "yapay zekâ" şapkalı yazılır (TDK yazımı, sitenin tamamında tutarlı).

Uygulama sırası: ana sayfa ve ürün özetleri (4 Aralık 2026, yapıldı), FFCore (4 Aralık 2026, yapıldı), FFEngine, FF Governance ve iletişim (4 Aralık 2026, yapıldı). FFCore ve FFEngine desteleri de aynı gün eşitlendi (izleyicinin gördüğü metin; konuşmacı notları, katalog etiketleri ve örnek sohbetler dışında). Gizlilik bildirimi hukuki metin olduğu için dokunulmadı. Terim: sitede "soyağacı" ve "çalışma durumu" ("veri soyu", "koşu durumu" değil). Derleme (`site/build.py`, `lint_text`) görünen metinde noktalı virgül ve klişe söz bulursa uyarı basar, durdurmaz; liste `CLICHE` sözlüğünde. Gizlilik bildirimindeki üç noktalı virgül de düzeltildi (anlam aynı).

## Bekleyen site ve sunum eklemeleri (kurs karşılaştırması, 5 Aralık 2026)

Kaynak: `pazarlama/kurs-karsilastirmasi.md` (microsoft/ai-agents-for-beginners altı dersi ile FFCore kodu). Kullanıcı kararı: geliştirme tamamlanınca site ve sunum güncellenir. K1 ve K3 0.2.2 ile geldi (FOLLOWUP-265, 267; `0.2.2` etiketinde kodla doğrulandı) ve 5 Aralık 2026'da siteye ve desteye işlendi: sitede izleme kartı ("her cevabın maliyeti kaydedilir"; eski "görürsünüz" ifadesi konsolun koşu ekranında maliyet gösterilmediği için düzeltildi) ve araçlar maddesi (her çağrıda onay, onaylanan değerler); destede Örnek 3 kural kutusu ve konuşmacı notu. Koşu ekran görüntüsü yenilenmedi, çünkü ekran değişmedi. K4, K5, K6 bekliyor. Sürüm kararı (5 Aralık 2026): K1, K2, K3 0.2.2'de; K4, K5, K6 0.3.0'da.

**Geliştirme bitince eklenecek (aday numarası rapordaki gibi; yayından önce kodda yeniden doğrula):**

| Aday | Geliştirme | Site (FFCore sayfası, EN ve TR) | Sunum (FFCore destesi) |
|---|---|---|---|
| K1 | Koşu başına maliyet yazılır | İzleme bölümüne "her koşunun maliyetini görürsünüz" cümlesi; koşu ayrıntı ekran görüntüsü yenilenir | İzleme slaytına maliyet satırı |
| K3 | Eylem başına "her çağrıda onay" | Onay bölümüne "onay tek işlem için geçerlidir" cümlesi | Güvenlik slaytındaki onay maddesi |
| K4 | Denetim kaydında hash zinciri | Güvenlik bölümüne "denetim kaydı sonradan değiştirilirse fark edilir" cümlesi | Güvenlik slaytı; bankacılık dinleyicisi için konuşmacı notu |
| K5 | Prompt injection kuralı | Koruma bölümüne girdi süzgeci cümlesi | Koruma slaytı |
| K6 | Başarısız koşu sınava eklenir | Sınav bölümünde "hatalı koşuyu sınav sorusuna çevirin" cümlesi | Sınav slaytı |
| K2 | Bağlam bütçesi düzeltmesi | Eklenmez (iç düzeltme) | Eklenmez |

**Bugün söylenebilir, kodla doğrulandı, sitede geçip geçmediğine bakılacak:**

- Bir kullanıcının hafızasını yalnız kendisi okur. Yönetici yalnız sayıları görür.
- Onayı yalnız konsolda oturum açmış, yetkisi yeten kişi verir. API anahtarı ya da servis hesabı onay veremez.
- Denetim kaydı veritabanı düzeyinde değiştirilemez ve silinemez.
- Yeni keşfedilen araç eylemi kapalı ve onaylı başlar.
- Agent'ın yeni sürümü sınavı geçmeden yayına çıkmaz. Geri alma tek adımdır.
- MCP sunucularındaki araçlar FFCore'a entegre olur. OpenAPI belgesi MCP aracı olarak yayımlanır.

**Maskeleme iddiası (5 Aralık 2026, 0.2.2 koduyla doğrulandı):** "belgeler içeri alınırken maskelenir" ve "maskeleme kapatılamaz" denmez. Veri kaynağında metin süzgeci varsayılan olarak yoktur, yalnız personel verisi kaynağında isim maskelemesi zorunludur ve süzgeç ilk okumadan sonra değişmez. Konsoldan yüklenen belgede alım süzgeci yoktur. Model sağlayıcısına giden istekteki maske kurulum ayarıdır (`GUARDRAIL_EGRESS_ENABLED`, sağlayıcılı kurulumda açık) ve konsol politikasıyla kapatılamaz. Varsayılan kategoriler: kimlik no, kart, IBAN, telefon, e-posta. İsim, kurum ve yer isim tanıma modeliyle gelir. Adres varsayılan değildir. Paylaşılan klasörde dosya adı maskelenmez (0.3.0).

**Söylenmeyecek (kodda yok ya da kapsam dışı):** çoklu agent, A2A, kod çalıştırma, bilgi grafiği, canlı trafikte A/B, OpenTelemetry dışa aktarımı, imzalı makbuz.

**Kursun kendisi:** müşteri eğitimi için bağlantı olarak verilebilir (MIT lisanslı, Türkçe çevirisi var). Microsoft görseli ve markası kullanılmaz.

## Kullanılmayan sözler

"ajan", "sohbet botu", "çağrı merkezi", "yapay zekâ ajanı", "dijital çalışan", "kiralayın", "bağlı" (yerine "entegre"), modeli her zaman dışarıda gösteren
"model dışında her şey" kalıbı (asgari garanti olarak teknik belgede kalır), uydurma rakam, "devrim/sorunsuz".
Kapakta rakam yok; pilot ve süre kapanışta.
