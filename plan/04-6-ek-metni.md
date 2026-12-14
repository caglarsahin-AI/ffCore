# 04-6 · Metni yetersiz kayıtta ek metni ve yeniden üretimde ekler

**Kaynak:** kullanıcı isteği, 14 Aralık 2026 (PayCore koordinatörü iletti): "gelen kayıttaki metin yeterli değil ise attachment üzerinden değerlendirme yapması gerekir; bu tüm ingest yöntemlerinde geçerli olabilir." Madde 2-4 koordinatör eki. **Sınıf:** [B] (additive; göç yok). **Taban:** main. **Kayıtlar:** FOLLOWUP-280 (madde 1, 3, 4), FOLLOWUP-281 (madde 2).

## Durum (kodda doğrulandı)

- `knowledge/ingest.py ingest_document`: Kapı 1 ekin metnini bilir (`has_attachment_text`), Kapı 2 yalnız gövdeye bakar. Gövdesi `no_prose` olan ama eki kullanılabilir kayıt bütünüyle dışarıda kalır.
- `reindex_silver` (konsol "Yeniden üret", `make reindex`, `make reconvert`) `ingest_document`'ı `attachments` vermeden çağırır: ek metinleri silver'dan, parçalardan ve aramadan düşer. Veri kaynağı silver koşusu (`_silver_item`) doğru.
- `Attachment` satırları yeniden işlemede silinmeden yenisi eklenir.

## Davranış

1. **Kapı 2, gövde yetmezse ekle karar verir.** Gövde Kapı 2'de reddedilir (hangi gerekçeyle olursa olsun) ve en az bir ek kendi Kapı 2'sinden geçmişse (metni silver'a giriyorsa) kayıt reddedilmez: Kapı 2 `flagged`, gerekçe gövdeninki (ör. `no_prose`). Yani dizine girer ama raporda görünür. Kullanılabilir eki yoksa bugünkü karar. Parça düzeyindeki Kapı 2 değişmez: zayıf gövde parçası yine dışarıda kalır, ekin parçaları girer. Ekin kendi kuralları (veri dökümü, Kapı 0, kalite) değişmez. Tek ortak yol olduğundan veri kaynağı, `ingest-raw` ve yükleme hepsinde geçerli.
2. **Yeniden üretim ekleri korur.** KB düzeyinde silver yeniden üretimi ve ön ayarlar belgenin eklerini ilk işlemedeki sırayla yeniden verir (`Ek <n>` numarası kaymaz); veri kaynağı, ingest-raw belgeleri ve önceki yeniden üretimde ekini yitirmiş belgeler dahil. Ek dosyası diskte yoksa sessizce atlanmaz: kayıtlı, kodlu sonuç. Yeniden işlemede `attachments` satırları çoğalmaz.
3. **Yinelenme kararı eki de görür.** Gövdeleri aynı, kullanılabilir ekleri farklı iki kayıt birbirinin kopyası sayılmaz. Eki olmayan belgelerin `text_hash`'i değişmez.
4. **Konsolda görünür.** Belge ayrıntısında eklerin listesi: gösterilen ad (personel verisinde `Ek <n>`), dönüştürücü, Kapı 0 ve Kapı 2 sonucu ile gerekçesi. Ham yol ve gerçek ad dönmez. API alanı additive. Gövdesi yetersiz ama ekiyle giren kayıtta gerekçe, ne olduğunu anlatır.

5. **Kısa kayıtta `no_prose` (ek, 14 Aralık 2026; FOLLOWUP-286).** PayCore'un ilk PRSIM diliminde 78 kaydın 13'ü dışarıda, 11'i `no_prose`. Sentetik ölçüm (`state/evidence/noprose-jira-probe-20261214.log`): (a) başlık ve `- Alan: değer` satırları işlev sözcüğü oranını yarıya indiriyor (0,095 → 0,048, eşik 0,05); (b) düzgün ama kısa Türkçe destek metninde listedeki işlev sözcükleri hiç geçmeyebiliyor (oran 0), yalnız (a) bunu düzeltmez. Kural: oran, düz yazı satırları üzerinden hesaplanır (başlık, alan listesi, maske belirteci dışarıda); kısa metinde oran eşiğin altındaysa ve metin cümlelerden oluşuyorsa reddedilmez. Hem belge hem parça düzeyinde, kaynak türünden bağımsız. Küçük tablo, bağlantı listesi, menü/etiket yığını, kod, günlük ve izin verilmeyen dil bugünkü gibi reddedilir. Yeni eşik ayarı yok.

## Dokunma alanı

`backend/ffcore/knowledge/{ingest,gates,store}.py`, `backend/ffcore/api/{knowledge,knowledge_schemas}.py`, `backend/openapi/04.yaml` ve üretilen tip, `frontend` bilgi tabanı belge ayrıntısı ve `messages/{en,tr}.json`, `docs/{bilgi-tabani,degisiklikler}.md`, testler (`test_04_6_*`). `sources/**` ve veri kaynağı formu başka dallarda: dokunma.

## Kabul

| # | Kriter | Kanıt |
|---|---|---|
| 1 | Zayıf gövde + iyi ek: dizinde, `flagged`, aramada ekin parçası; zayıf gövde + zayıf ek ve eksiz zayıf gövde: bugünkü ret. Veri kaynağı, ingest-raw ve yeniden üretim yollarında | birim + integration |
| 2 | Silver yeniden üretimi (full, full değil, ön ayar) sonrası ek parçaları ve sıra aynı; satır çoğalmaz; eksik dosya kodlu | integration |
| 3 | Aynı gövde, farklı ek: ikisi de dizinde; aynı gövde, aynı ek: kopya | integration |
| 4 | Belge ayrıntısı ekleri gösterir, personel verisinde gerçek ad ve yol hiçbir yanıtta yok | integration + vitest |
| 6 | Kısa destek kayıtları (oran 0 ve sulanmış oran) girer; olumsuz örneklerin hepsi ve mevcut kapı testleri aynı sonucu verir; önce/sonra karar tablosu raporda | birim |
| 5 | Birim + sözleşme iki profilde, lint, vitest, tsc yeşil; OpenAPI güncel | `state/evidence/04-6-*` |

## Geriye dönük etki

Daha önce atlanmış kayıtlar kendiliğinden düzelmez: silver yeniden üretimi gerekir (kaynaktan yeniden okuma gerekmez, ham katman yerinde). Belgeye yaz: hangi komut ve konsolda hangi düğme.

## Felsefe

ARCH-07: her kaynağa ve hafızaya değer katar. ARCH-09: mevcut kapı ve tablo. ARCH-06/10: sessiz kayıp kalkar, gerekçe görünür kalır.
