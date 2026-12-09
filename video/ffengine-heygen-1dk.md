# FFEngine tanıtım videosu · HeyGen · dikey · hedef 75–85 saniye · v5 taslak

Durum (9 Aralık 2026): metin v5 ve kesitler hazır; HeyGen kaydı yok. Sıra (kullanıcı kararı 8 Aralık 2026): önce metin, sonra kesitler, en son HeyGen.

v5 (9 Aralık 2026): CDO rolünde bir alt değerlendirme yapıldı (veri ekibinin başında, Informatica ve ODI kullanan alıcı). Sonuç: izler ve ekibine yollar, görüşme istemez.
Engeller: Airflow'un yerine mi yanına mı geldiği belli değildi; dönüşüm aracının veriye nerede dokunduğu söylenmiyordu; "Çekirdeği açıktır. Seçim sizde." slogan kaldı;
rakip adı ancak 60. saniyede geçiyordu; "emin olmadığı her noktayı onayınıza sunar" yükün ekibe kalacağı izlenimi veriyordu. Kullanıcı kararıyla uygulananlar:
- Rakip adları yalnız ilk soruda geçer; migration cümlesinden çıktı (rakip ayrıntısına girilmez).
- Airflow cümlesi: "Airflow kullanıyorsanız onu güçlendiriyoruz; FFEngine onun yapmadığı veri taşıma işini standartlaştırarak üstlenir."
  (kullanıcı kararı 9 Aralık 2026: "güçlendiriyoruz"; "değiştiriyoruz" denmez. Kaynak: FFEngine standart Apache Airflow imajına paket ve eklenti olarak kurulur,
  `pyproject.toml` `apache-airflow>=3.2.2,<3.3` ister; ayrı bir Airflow dağıtımı yoktur. Sürüm şartı videoda, sunumda ve sitede yazılmaz: kullanıcı kararı, gereksiz şart koşmamak için.)
- "Seçim sizde" kartı ve ayrı Git cümlesi çıktı; ikisi "Çekirdeği açıktır; akışlarınız … kendi Git'inizde durur." cümlesinde birleşti.
- Migration: onay cümlesi yerine salt okunur tarama, müşterinin ağında çalışma ve otomatik / yarı otomatik / elle sınıflaması.
- FF Governance tek kısa cümleye indi (CDO: ikinci ürün odağı dağıtıyor).
- Kapanış demo çağrısı oldu.
Videonun cevaplamadığı, kaynaklarda da karşılığı bulunmayan alıcı soruları: finans sektöründe üretim referansı, lisans modelinin ayrıntısı, destek düzeyi.

v4 (9 Aralık 2026, kullanıcı kararı):
- Videoda "göç" denmez, Türkçe sürümde de İngilizce "migration" kelimesi kullanılır (seslendirme, kart ve klip başlığı). Deste ve site "göç" demeyi sürdürür.
- Göç klibinin ilk kutusu "Mevcut deponuz" yerine "Mevcut ETL geliştirmeleriniz"; seslendirme ve kart aynı ifadeyi kullanır.
- Açık nokta: HeyGen Türkçe sesinin "migration" kelimesini nasıl okuduğu üretimde dinlenmeden bilinmez.

v3 (9 Aralık 2026, kullanıcı geri bildirimi):
- Çalışma ortamı cümlesi "tek tanım, üç çalışma ortamı" yerine "istediğiniz ortamı kullanın, tek aktarım motoru çalışır" oldu.
- Göç klibinden "Kontrol kapısı" kutusu çıktı; onay, dönüşüm aracı kutusunun alt satırında ve seslendirmede kalır ("emin olmadığını size sorar").
- FF Governance tanıtımı girdi (9. sahne, gerçek ekranlarla). Yer açmak için üç ürünü birlikte sayan aile cümlesi ve klibi çıktı; FFCore seslendirmede geçmez, logosu kapanışta durur.

v2 (9 Aralık 2026, kullanıcı geri bildirimi):
- İlk adım FFCore'daki pilot ya da demo değil, göçtür: destedeki 15. slayt (mevcut akışlar elle yeniden yazılmaz). Göç iki animasyonlu kliple anlatılır.
- "Bir formda tanımlayın" cümlesi kalktı; yerine kolaylık geldi: akış ekrandan birkaç seçimle kurulur ve motorun standardı kendiliğinden sağlanır.
- Ekran görüntüleri Türkçe ve İngilizce videoda aynıdır (telefonda ayrıntı okunmaz); klip başlıkları ve çizimler dile göre değişir.
- Konuşmacı daha genç ve kendine güvenen görünümlü biri olacak; HeyGen aşamasında seçilir (Kurt değil).

Hedef izleyici: CIO, CTO ya da veri ekibinin yöneticisi (FFCore videosunda CEO idi). "Airflow", "Git" ve rakip araç adları metinde geçer; daha derin terim
(YAML, DAG, XCom, DLQ) geçmez.
Kurgu FFCore videosuyla aynıdır: önce sorular, tek cümlelik teşhis, dilek kipinde çözümler, ürün adı, ürün ailesi ve ilk adım.
Düzen FFCore v7 ile aynıdır (YouTube Shorts güvenli bandı; kart %45–60 bandında, altyazı Y 1310); ayrıntı `ffcore-heygen-1dk.md`.

## Seslendirme metni (TR)

> Informatica, ODI ya da DataStage lisansınız bu yıl kaça yenilendi?
> Yeni bir tabloyu eklemek ekibinizde kaç gün sürüyor?
> On mühendis aynı akışı kaç farklı biçimde yazıyor?
> Gece düşen büyük bir yükleme sabah baştan mı başlıyor?
>
> Çoğu kurumda cevaplar aynı: pahalı, yavaş, dağınık.
>
> Biz başka bir yol öneriyoruz. Akışı ekrandan, birkaç seçimle kurun; motorun standardı kendiliğinden sağlansın, her tablo için yeniden kod yazılmasın.
>
> Büyük tablolar belleği doldurmadan, akışla taşınsın; bir bölüm düşerse yalnız o bölüm yeniden denensin.
>
> Buna FFEngine diyoruz: kurumsal veri entegrasyon motoru.
>
> Airflow kullanıyorsanız onu güçlendiriyoruz; FFEngine onun yapmadığı veri taşıma işini standartlaştırarak üstlenir. Kullanmıyorsanız aynı motor AWS Lambda'da ya da tek başına çalışır.
>
> Çekirdeği açıktır; akışlarınız tedarikçiye özgü dosyalar değil, kendi Git'inizde durur.
>
> Airflow'daki akışlarınızı FF Governance izler.
>
> Nereden başlamalı? Migration ile. Mevcut ETL geliştirmeleriniz elle yeniden yazılmaz.
>
> Dönüşüm aracı onları salt okunur tarar ve sizin ağınızda çalışır; her iş otomatik, yarı otomatik ya da elle diye sınıflanır, eforu baştan görürsünüz.
>
> Pilotta seçtiğiniz bir iş zinciri eskisiyle yan yana koşar; kararı sonuca bakarak verirsiniz.
>
> Sizi en çok zorlayan akışı getirin, demoyu onun üzerinden kuralım.

## Seslendirme metni (EN)

> What did your Informatica, ODI or DataStage licence cost at this year's renewal?
> How many days does it take your team to add one new table?
> How many different ways do ten engineers write the same pipeline?
> When a large load fails overnight, does it start again from the beginning?
>
> In most companies the answers are the same: expensive, slow, inconsistent.
>
> We propose another way. Set up a pipeline on screen with a few choices; the engine's standard is met by itself, with no new code for each table.
>
> Large tables move as a stream, without filling memory; if one partition fails, only that partition retries.
>
> This is FFEngine: an enterprise data integration engine.
>
> If you run Airflow, we make it stronger; FFEngine takes on the data transfer work Airflow does not do, and standardises it. If you don't, the same engine runs on AWS Lambda or standalone.
>
> The core is open; your pipelines are not vendor files, they sit in your own Git.
>
> FF Governance tracks your pipelines on Airflow.
>
> Where do you start? With migration. Your existing ETL jobs are not rewritten by hand.
>
> The conversion tool scans them read-only and runs inside your network; each job is classified as automatic, semi-automatic or manual, so you see the effort up front.
>
> In the pilot, a job chain you choose runs side by side with the old one, and you decide on the result.
>
> Bring the pipeline that troubles you most, and we build the demo around it.

## Sahne planı (dikey, 1080×1920; 12 sahne)

İki tür sahne: konuşmacı sahnesi (konuşmacı bütün karede, üstünde kart) ve ekran sahnesi (klip bütün karede, ses sürer).

| # | Söylenen | Görüntü | Ekrandaki yazı |
|---|---|---|---|
| 1 | Dört soru, tek sahnede | Konuşmacı + `e-bind-soru-1..4.png` | Yüksek lisans bedeli · Yavaş geliştirme · Standartsız akışlar · Baştan başlayan yükleme |
| 2 | Çoğu kurumda cevaplar aynı: pahalı, yavaş, dağınık. | Konuşmacı + `e-bind-teshis.png` | Pahalı, yavaş, dağınık. |
| 3 | Biz başka bir yol öneriyoruz. Akışı ekrandan, birkaç seçimle kurun… | `e-tam-03-ekran.mp4`: Flow Studio (gerçek ekran), Kaynak, Hedef ve Yükleme yöntemi alanları sırayla işaretlenir | Akış ekrandan, birkaç seçimle |
| 4 | Büyük tablolar belleği doldurmadan… | `e-tam-05-akis.mp4`: Plan · Prepare · Run, dört bölüm, biri yeniden denenir | Sabit bellek, bölüm bölüm taşıma |
| 5 | Buna FFEngine diyoruz: kurumsal veri entegrasyon motoru. | Konuşmacı + `e-bind-ffengine.png` | FFEngine logosu · Kurumsal veri entegrasyon motoru |
| 6 | Airflow kullanıyorsanız onu güçlendiriyoruz… Kullanmıyorsanız aynı motor AWS Lambda'da ya da tek başına çalışır. | `e-tam-07-ortam.mp4`: üç çalışma ortamı, tek motor, kaynak → hedef | İstediğiniz ortam, tek aktarım motoru |
| 7 | Çekirdeği açıktır; akışlarınız tedarikçiye özgü dosyalar değil, kendi Git'inizde durur. | `e-tam-04-git.mp4`: seçim → tek biçim → kendi Git'iniz, altında sürüm geçmişi (gerçek ekran) | Açık çekirdek, akışlar kendi Git'inizde |
| 8 | Airflow'daki akışlarınızı FF Governance izler. | `e-tam-09-gov.mp4`: FF Governance logosu ve iki gerçek ekran | Köken ve şema değişikliği tek ekranda · Airflow'da çalışan akışlar için |
| 9 | Nereden başlamalı? Migration ile. Mevcut ETL geliştirmeleriniz elle yeniden yazılmaz. | Konuşmacı + `e-bind-goc.png` ("Nereden başlamalı? Migration ile." kartsız söylenir) | MIGRATION · Mevcut ETL geliştirmeleriniz elle yeniden yazılmaz |
| 10 | Dönüşüm aracı onları salt okunur tarar ve sizin ağınızda çalışır… | `e-tam-11-goc.mp4`: mevcut ETL geliştirmeleriniz → dönüşüm aracı → FFEngine'de çalışır | Migration: elle yeniden yazmak yok · Pilotla birlikte gelir |
| 11 | Pilotta seçtiğiniz bir iş zinciri eskisiyle yan yana koşar… | `e-tam-12-paralel.mp4`: eski sistem ve FFEngine yan yana, çıktılar karşılaştırılır | Pilotta eski ve yeni yan yana |
| 12 | Sizi en çok zorlayan akışı getirin, demoyu onun üzerinden kuralım. (ardından 4 sn duraklama) | `e-13-kapanis.mp4` | Üç ürün logosu (FFEngine önde), Kurumsal veri entegrasyon motoru · seçim sizde, fastflowsuite.com, contact@fastflowsuite.com, Axentra logosu |

İngilizce kart ve başlıklar `tools/ffengine_dikey.py` içindedir (`--dil en`). Klip dosya adlarındaki numaralar ilk sıradan kalmadır; sıra bu tablodaki gibidir.

## Neden bu kurgu

- Dört soru, destedeki "dört darboğaz" ve sitedeki "veri ekiplerini ne yavaşlatıyor" bölümünden gelir: lisans (maliyet ve tedarikçi bağımlılığı),
  yeni tablo süresi (yavaş geliştirme), on mühendis on tarz (standart yok), düşen yükleme (bellek ve yeniden başlama).
  Destedeki "yetkinlik ve kuşak değişimi" darboğazı soruya çevrilmedi; videoda karşılığı olan bir çözüm cümlesi yok.
- Dördü de çözülür: yavaş geliştirme ve standart → ekrandan birkaç seçim, standart kendiliğinden; izlenebilirlik → Git; düşen yükleme → akışla taşıma ve
  bölüm bazında yeniden deneme; lisans ve bağımlılık → açık çekirdek ve çalışma ortamı seçimi.
- Kolaylık (kullanıcı kararı 9 Aralık 2026): ilk çözüm cümlesi ön yüzün işini söyler; kullanıcı seçer, motorun standardını ön yüz sağlar.
- İlk adım göçtür (kullanıcı kararı 9 Aralık 2026): izleyicinin elinde zaten eski araçta yazılmış akışlar vardır; "nereden başlamalı" sorusunun cevabı onlardır.
- Sorular somut zamana bağlıdır (bu yıl, gece, sabah); rakam verilmez. "On mühendis" site metnindeki söz kalıbıdır, ölçüm değildir.

Sınırlar:
- Göç: dönüşüm aracı pilotla birlikte gelir (kullanıcı 4 Aralık 2026), hazır ürün gibi anlatılmaz; iki göç klibinde "Pilotla birlikte gelir" etiketi durur.
  Otomatik ve eksiksiz dönüşüm, yüzde ya da süre söylenmez; "hızlı" denmez (deste notu: efor tahmini müşterinin kendi envanterinden çıkar).
- Dönüşüm aracının yapay zeka ile çalıştığı metinde söylenmez: deste, site ve mesaj çerçevesi aracı yalnız "dönüşüm aracı" diye anar; nasıl çalıştığı bu
  kaynaklarda yazmıyor (doğrulanmadı). Kullanıcı teyit ederse cümle "yapay zeka destekli dönüşüm aracı" olur ("ajan" kelimesi dil kuralı gereği kullanılmaz).
- Ön yüz Flow Studio yalnız Airflow'da çalışır (kullanıcı teyidi 4 Aralık 2026). 3. sahnedeki klip etiketi "Airflow için form arayüzü" yazar; 7. sahnede
  Airflow kutusunun altında "Flow Studio ile" yazar. Seslendirmede "her ortamda ekrandan" denmez.
- FF Governance için Airflow şarttır: cümle "Airflow'da çalışan akışlarınızı" diye başlar ve klipte aynı etiket durur; AWS Lambda'da ya da tek başına çalışan akışlar için söylenmez.
  Köken (soyağacı) kolon düzeyinde ancak kaynak sağlıyorsa vardır; videoda düzey söylenmez.
- Rakip adları yalnız ilk soruda geçer; rakipler hakkında hüküm cümlesi yoktur.

## Kesitler (video/dikey/tr ve video/dikey/en)

Üretim (sunum worktree kökünden; MP4 için PyAV, bu makinede Manim sanal ortamında):
```
py -3.12 -X utf8 -I video/tools/ffengine_dikey.py <mutlak klasör> --dil tr|en [--onizleme]
<manim ortamı>/python.exe video/tools/kodla_mp4.py <klasör>/<klip> video/dikey/<dil>/<klip>.mp4 <toplam_sn>
```
Kartlar: `e-bind-soru-1..4.png`, `e-bind-teshis.png`, `e-bind-ffengine.png`, `e-bind-goc.png` (saydam, 1080×1920, kart Shorts güvenli bandında).
Klipler: `e-tam-03-ekran.mp4`, `e-tam-04-git.mp4`, `e-tam-05-akis.mp4`, `e-tam-07-ortam.mp4`, `e-tam-09-gov.mp4`, `e-tam-11-goc.mp4`, `e-tam-12-paralel.mp4`, `e-13-kapanis.mp4`.
Tam ekran kliplerde içerik karenin 140–1200 px bandındadır (altyazı ve Shorts arayüzü altta kalır, sağda 130 px boşluk); kısa giriş hareketi, sonra son kare durur.

- Gerçek ekran: Flow Studio formu (`ffengine-sunum/img/flow_studio_ui_v3.png`) ve sürüm geçmişi (site `ff_cap_4_revisions.jpg`). Arayüz İngilizcedir, iki dilde aynı görüntü kullanılır.
  Sürüm geçmişi görüntüsünde tek sürüm satırı vardır. FF Governance: `ff_cap_5_governance_overview.png` ve `ff_cap_7_comparisons.png` (destenin 13. slaydındaki ekranlar).
- Çizim: üç faz, çalışma ortamları ve göç klipleri destedeki 5., 6. ve 15. slayt görsellerinin dikey karşılığıdır; yan yana koşu klibi 15. slayttaki "Kanıt: paralel koşu" bölümüdür.
  Bölüm sayısı (dört) ve yeniden denenen bölüm temsilidir.
