# 04-7 · E-posta gürültüsü ve dil kuralında Türkçe ekler (0.2.5)

**Kaynak:** kullanıcı önceliği, 15 Aralık 2026 (PayCore koordinatörü iletti): e-postalardaki gürültünün temizliği görsel OCR'dan önce gelir. Kullanıcı 0.2.5 olarak başlatılmasını bu oturumda onayladı ("Evet, başlat"). **Sınıf:** [B] (göç, yeni ayar ve yeni API alanı yok). **Taban:** yerel main. **Dal:** `feat/04-7-eposta-gurultusu`. **Kayıtlar:** BUG-294 (A bölümü), FOLLOWUP-295 (B bölümü).

## Durum (kodda doğrulandı)

- `knowledge/gates.py`: `words` kesme işaretinden böler. `ATM'in` → `in`, `POS'a` → `a`; `on` (10) da İngilizce listede. 40+ sözcüklü, Türkçe işlev sözcüğü olmayan bir metinde tek vuruş `language_not_allowed` verir (`state/evidence/024-gate1-suffix-probe.log`, uydurma metin).
- `knowledge/convert/text_formats.py`: `.msg`/`.eml` için konu, gönderen, tarih ve gövdenin tamamı yazılır. Alıcı alanları yazılmaz. İmza, yasal uyarı ve alıntı zinciri gövdede kalır.
- Ham dosyalar saklanır; `silver` yeniden üretimi ekleri de yeniden çevirir (04-6). `clean_markdown` sorgulara da uygulanır: posta temizliği oraya konmaz.

## A. Dil kuralı (BUG-294)

1. Kesme işaretinden (`'` ve `’`) sonraki Türkçe ek İngilizce işlev sözcüğü sayılmaz. Türkçe sayımda `'da`/`'de` bugünkü gibi kalır.
2. Tek bir rastlantı vuruşu (`on` gibi) metnin dilini "izin verilmeyen" yapmaz. Kapı 2'nin `_has_prose` kuralıyla aynı ölçü: en az iki farklı işlev sözcüğü.
3. **Karışık kayıt (ek, 15 Aralık 2026; sunucu ölçümü).** Dil kuralının elediği dört gerçek kaydın hiçbirinde ek vuruşu yok (`suffix_as_en=0`). Hepsinde iki oran da 0,05'in altında, İngilizcesi Türkçesinden yüksek; yabancı harf yok, Türkçe harf var; 3, 5, 14 ve 17 farklı Türkçe işlev sözcüğü geçiyor (246-1013 sözcük). Teknik İngilizceyle karışık Türkçe gibi görünüyorlar. Kural: iki oran da eşiğin altındayken yabancı harf yoksa, Türkçeye özgü harf (`ğ ı ş İ`) varsa ve en az üç farklı Türkçe işlev sözcüğü geçiyorsa metin Türkçe sayılır. Kapı 2 değişmez: 2000 karakterden uzun olan `flagged` ile girer, 2000 karakterin altındaki günlük parçaları dışarıda kalır, daha uzunu `flagged` ile aranır; günlükle aynı parçaya düşen kısa Türkçe metin elenebilir (bu pakette değişmez, sunucuda ölçülür). Deneme: `state/evidence/04-7-mixed-language-probe.log`.
4. Başka dildeki metinler (Almanca, Fransızca, Özbekçe, Azerice; mevcut testlerdekiler dahil) bugünkü gibi reddedilir. Yeni eşik ayarı yok.

## B. E-posta temizliği (FOLLOWUP-295)

1. **Nerede:** `.msg` ve `.eml` metninde; kayıt gövdesinde (açıklama, yorum) yalnız açık bir ileti başlığı bloğuyla yapıştırılmış posta bölümünde. Sıradan sayfa, belge ve yorum metnine dokunulmaz.
2. **Yinelenen alıntı:** aynı ileti kaydın tamamında (gövde ve ekler, işleme sırasıyla) bir kez kalır. Karşılaştırma boşluk ve alıntı işaretinden (`>`) bağımsızdır. **Tek kopyası alıntıda olan ileti silinmez.** Kısmen örtüşen iletide yalnız aynısı bulunan bölüm çıkar.
3. **İleti sınırı:** Türkçe ve İngilizce Outlook/Gmail başlıkları (`From/Sent/To/Subject`, `Kimden/Gönderen/Gönderildi/Tarih/Kime/Konu`, `-----Original Message-----`, `… tarihinde … yazdı:`, `On … wrote:`). Korunan alıntının gönderen, tarih ve konusu kalır; Kime/Bilgi satırları çıkar (bugünkü üst başlık kuralıyla aynı).
4. **İmza ve yasal uyarı:** yalnız bir iletinin sonunda, tanınan bir kapanış ya da uyarı kalıbıyla başlıyorsa. Emin olunmayan satır kalır: hata numarası, adım listesi ya da açıklama taşıyan satır silinmez.
5. **Görünürlük:** silver'ın yanındaki `.raw.md` temizlikten önceki metni tutar. Belge başına çıkarılan alıntı, imza ve uyarı **sayısı** mevcut `metadata` içine yazılır (metin ve ad yok). Sessiz silme yok.
6. **Kişisel veri:** maskeleme sınırı değişmez; temizlik maskeyi atlatmaz, `text_filter` olan kaynakta maskesiz metin hiçbir dosyaya ya da loga yazılmaz.
7. `normalizer_config_id` değişmez (değişirse her bilgi tabanının araması tam yeniden üretime kadar durur).

## Dokunma alanı

`backend/ffcore/knowledge/{gates,ingest}.py`, `backend/ffcore/knowledge/convert/text_formats.py`, gerekirse yeni bir `backend/ffcore/knowledge/mail_clean.py`, `docs/{bilgi-tabani,degisiklikler}.md`, testler (`test_04_7_*`). `sources/**`, `frontend/**`, OpenAPI ve `clean_markdown` dokunulmaz.

## Kabul

| # | Kriter | Kanıt |
|---|---|---|
| 1 | `ATM'in`, `POS'a`, `on` içeren Türkçe kısa kayıt Kapı 1'den geçer; yabancı dil örnekleri ve mevcut kapı testleri aynı sonucu verir | birim, önce kırmızı |
| 1b | A.3: ölçülen dört kayda benzeyen uydurma karışık metinler Kapı 1'den geçer; saf İngilizce günlük ve öteki diller aynı sonucu verir | birim, önce kırmızı |
| 2 | Aynı ileti gövdede, iki ekte ve alıntıda: metinde bir kez; yalnız alıntıda olan ileti duruyor | birim + integration |
| 3 | Türkçe ve İngilizce başlık biçimleri, iç içe üç düzey zincir, HTML gövde | birim |
| 4 | İmza ve uyarı gider; olumsuz örnekler (imza sonrası içerik, "Saygılarımla" geçen sıradan metin, numaralı adımlar, kod, tablo) aynen kalır | birim |
| 5 | "All documents" seçili `silver` yeniden üretimi temizliği kaynak okumadan uygular; maskeli kaynakta maske ve sayılar doğru; ikinci koşu aynı sonucu verir | integration |
| 6 | Uydurma bir posta zincirinde parça sayısı önce/sonra tablosu | `state/evidence/04-7-*` |
| 7 | Birim + sözleşme iki profilde, lint yeşil; integration toplama hatasız | `state/evidence/04-7-*` |

## Geriye dönük etki

Göç yok. Eski kayıtlar için bir kez "All documents" seçili `silver` yeniden üretimi gerekir; kaynak yeniden okunmaz. Belge metni değişen kayıtların parçaları yeniden gömülür. Sürüm notuna yazılır.

## Felsefe

ARCH-07: her kaynağın arama kalitesine değer katar. ARCH-09: mevcut çevirici, kapı ve `metadata` alanı. ARCH-06/10: silinen sayılır, özgün metin yerinde durur.

## r1 kararları (15 Aralık 2026; R-047-0001, `state/evidence/04-7-review-R-047-0001.md`)

İlke: bir imzanın kalması, bir bulgunun kaybolmasından ucuzdur. Kanıt yoksa satır kalır.

1. **İmza (BLOCKER-1):** kapanıştan önce selam dışında gerçek içerik yoksa kesilmez. İletişim satırı sözcükle değil biçimle tanınır (etiket + değer, yalın adres ya da telefon). Yalnız ad biçimli satırlar ikinci bir kanıt olmadan (gerçek iletişim satırı, gönderenin adı, `[PERSON]`, şirket eki) kesilmez; kanıt yoksa blok kalır.
2. **Kopya (MAJOR-1):** yalnız Kapı 2'nin `ok` dediği metin başka kopyayı sildirebilir. Sonuç parça düzeyinde sınanır: aranan bir ileti temizlikten sonra aranmaz hâle gelmez.
3. **Form (MAJOR-2):** kayıt gövdesinde başlık bloğu ancak adres kanıtıyla (`@`, `[EMAIL_ADDRESS]`) ya da ileti ayracıyla posta sayılır. Kanıtsız blokta hiçbir satır çıkmaz, imza kuralı uygulanmaz.
4. **Dil (MAJOR-3):** bugün (main) geçen hiçbir metin reddedilmez: önceki karar geçiyorsa geçer, yeni kurallar yalnız ek kabul getirir.
5. **Hız (MAJOR-4):** tarama doğrusal ya da sınırlı; temizlik olay döngüsü dışında koşar. Raporun düşman girdileri teste girer (20.000 satır birkaç saniyenin altında).
6. **Uyarı (MINOR-1):** yasal uyarıya özgü bir kalıp şart; bulgu bildiren cümle kalır.
7. **Tarih (MINOR-2):** yorum başlığındaki tarih kullanılır.
8. **Kopya belge (MINOR-3):** `text_hash` temizlikten önceki (maskeli) metinle hesaplanır; kopya belge kararı bu paketten önceki gibi kalır.
9. **Yanıt (MINOR-4):** iletiyi yazanın kendi sözüne (alıntı derinliği 0) aynı ileti içindeki yineleme kuralı uygulanmaz.
10. **Testler (MINOR-5):** sağ çıkan ilk beş mutasyonu yakalayan testler; olumsuz örnekler raporun tablosundan.

## r2 kararları (16 Aralık 2026; R-047-0002, `state/evidence/04-7-review-R-047-0002.md`)

Bu turda yalnız üç dar düzeltme:

1. **İmza kanıtı (MAJOR-1):** yalın IP, tarih ve `+`, `(`, `0` ya da `[TR_PHONE]` ile başlamayan yalın numara imza parçası değildir. Yalın site adresi imzanın parçası olabilir, kanıt olamaz. Etiketli satırlar (`Tel: …`) değişmez. Raporun tablosu olumsuz örnek olarak teste girer; belgedeki `bare address or number` ifadesi düzelir.
2. **Uyarı (MINOR-1):** cümle içinde `-yor` yüklemi ya da istek/gereklilik (`kapatın`, `kaldırılmalı`) varsa blok kalır; raporun örnekleri teste girer.
3. **Uzun satır (MINOR-3):** ayraç deseni yalnız kısa satırda (en çok 200 karakter) aranır.

Bu pakete girmeyenler: FOLLOWUP-296 (olağan imzaların yaklaşık yarısı kalıyor; önce sunucudaki `mail_clean_counts` ölçülür), FOLLOWUP-297 (imzası yüzünden `no_prose` alan kısa posta; main'de de var), FOLLOWUP-298 (tek parça MB'lık postada tokenizer yükü 3-4 kat; önce sunucuda en uzun belge ölçülür). Dil ve öteki NOTE'lar kabul.
