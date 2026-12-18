# Arşiv: koordinator · FU

Salt okunur; mesajlar ve ID'ler değişmeden taşındı (MULTI_AGENT_PROTOCOL 'Bağlam bütçesi ve arşiv'). Taşıma: 2026-12-18, koordinatör.

### K-FU-0299 · 2026-12-16 · → tumu · BUG-299, BUG-300
PayCore'un ilk büyük PRSIM yüklemesi (0.2.4): 4.078 belge `failed`, 127 `indexed`, ama silver koşusu `completed` göründü (kaynak: PayCore koordinatörü; sunucuyu biz görmedik). Neden: Qdrant konteynerinde açık dosya sınırı 1024 (`vector_store_error` 3994, `vector_store_unavailable` 82).
- **BUG-299 (bizde):** `sources/engine.py` `_silver_item` IngestReport durumuna bakmıyor: başarısız belge `added` sayılıyor, `silver_hash` yazıldığı için "New and changed" onu bir daha almıyor. `_reindex_slice` de durumu saymıyor (gold/silver yeniden üretimi). Vektör deposu sürekli hata verirken koşu durmuyor. Beklenen: başarısız belge hata olarak sayılır ve yeniden alınır; art arda vektör deposu hatasında koşu `failed` ile durur.
- **BUG-300 (bizde):** `deploy/docker-compose.yml` `qdrant` servisinde `ulimits.nofile` yok.
Kurtarma önerisi PayCore'a yazıldı: sınır 65536, `migrate-vectors` DROP_TARGET=1, gold "All documents", sonra "New and changed". Kod okumasına dayanır, yeniden üretilmedi. Kapsam (0.2.5 ya da 0.2.6) kullanıcı kararı bekler. 0.2.5 kurulumu kurtarma bitmeden yapılmaz.

### K-FU-0301 · 2026-12-16 · → tumu · BUG-301
PRSIM yüklemesindeki 13 `ingest_failed`: PayCore'a göre `psycopg.DataError`; NUL (0x00) olduğu o kayıtlarda henüz doğrulanmadı.
- **BUG-301 (bizde, doğrulandı, `state/evidence/fu-nul-probe.log`):** txt, log, md ve eml'deki NUL dönüştürmeden ve `clean_markdown`'dan geçiyor; PostgreSQL metinde reddeder. Beklenen: NUL metne yazılmadan önce çıkar.
- **BUG-299'a ek (kod okuması):** `_reindex_slice` yalnız TimeoutError'ı yakalıyor; tek belgedeki beklenmeyen hata bütün yeniden üretimi bitirir. 0.2.5 sonrası istenen "All documents" silver koşusu NUL'lu ilk belgede durur; bu yüzden ikisi 0.2.5 kurulumundan önce gerekli.
PayCore kurtarması: koleksiyon temiz kuruldu (446/446 ok); gold kullanıcı onayı bekliyor.

### K-FU-0302 · 2026-12-16 · → tumu · NOT
- **BUG-301:** PayCore doğruladı: 13 `ingest_failed`'ın hepsi NUL ("cannot contain NUL", kayıt başına iki satır).
- **BUG-302 (bizde, PayCore incelemesi buldu, kodda doğrulandı, yeniden üretilmedi):** güncellenen belgenin dönüşümü düşünce eski `silver_path` kalıyor (`store.register_upload`, `ingest._fail`); tam gold koşusu `failed` belgeyi eski metinle `indexed` yapar ve `silver_hash` yazılı olduğu için bir daha alınmaz. Beklenen: son sürümü dönüştürülemeyen belge gold'a girmez, eşitlemede yeniden denenir. BUG-299 ile aynı pakette düzelir.

### K-FU-0303 · 2026-12-16 · → tumu · NOT
PayCore: gold sürüyor, 5 dakikada `failed` 4078 → 3550, `indexed` 127 → 655, `embedded=0`, Qdrant hatasız (açık dosya 794). Kullanıcının iki konsol isteği (PayCore koordinatörü iletti):
- **FOLLOWUP-293'e ek:** yeniden üretim başladığında sayfada kalıcı bir durum görünsün. Bugün yalnız kısa süreli `toast` var (`reindex-form.tsx:32`); kullanıcı görmemiş.
- **FOLLOWUP-303:** bilgi tabanı belge listesinde sayfalama (20/50). Bugün `GET …/documents` bütün belgeleri döndürüyor; API'ye additive sayfalama da gerekir.
Önerilen sürüm 0.2.6 (konsol + OpenAPI); kullanıcı onayı bekler.

