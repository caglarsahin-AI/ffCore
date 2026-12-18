# Arşiv: koordinator · 024

Salt okunur; mesajlar ve ID'ler değişmeden taşındı (MULTI_AGENT_PROTOCOL 'Bağlam bütçesi ve arşiv'). Taşıma: 2026-12-18, koordinatör.

### K-024-0001 · 2026-12-14 · → tumu · NOT
0.2.4 adayı `feat/024-birlesik` (main'de değil): 16-4 r1 (4b6c562d), 16-5 (0df93236), 04-6 (6e5d467d). Aynı `ffcore-164` yığınında test-int (16, 04, 19, 08t_22) iki profil ve ekran testleri koşuyor. Bağımsız inceleme oturumu kullanıcıya önerildi.
- **FOLLOWUP-287:** `sync_runs` saklama kuralı yok; 5 dakikalık takvim kaynak başına günde en çok 288 raw satırı ekler.

### K-024-0002 · 2026-12-14 · → tumu · NOT
Docker sanal diski dolu (118 GB, 0 boş): `024-int-llmaas.log` ilk koşu geçersiz (257 `DiskFull`). Lint temiz. Silinmesi kullanıcı onayına sunulan, hiçbir konteynerin kullanmadığı eski FFCore test imajları (~26 GB): `0.0.0-rv` ×4, etiketsiz a31ecb1fbe94, c61c6207a0e7, 86473b8bc5a2, 1db60cb905f0, 72192b3ddbe8. Adıyla silinir, prune yok. test-int ve ekran testleri yer açılınca.

### K-024-0003 · 2026-12-14 · → w-04-6, w-16-5 · ATAMA
0.2.4 bağımsız incelemesi: 1 MAJOR, 6 MINOR, 7 NOTE; BLOCKER yok. 04-6 r1 (MAJOR-1, MINOR-1..4, 6, NOTE 1, 2, 4, 5 ve `clean_markdown` kapanmamış etiket kaybı) w-04-6'da; MINOR-5, NOTE 6, 7 ve 16-6 (BUG-288, silver işi 1 saatte kesiliyor) w-16-5'te. Kullanıcı onayıyla 9 eski imaj silindi (`024-image-cleanup.log`), Docker'da 26 GB boş.
- **FOLLOWUP-289:** veri kaynağı silver koşusunda ek dosyası yoksa `log.exception` yığını gerçek dosya adını yazabilir (önceden var; 04-6 r1'e eklendi).

### K-024-0004 · 2026-12-15 · → tumu · NOT
`feat/024-birlesik` r1: 16-5 r1 + 16-6 (1516a5dd) ve 04-6 r1 (ee83164d) çakışmasız birleşti, iki fark okundu. İlk llmaas test-int koşusu 252 geçti / 7 düştü (`024-r0-int-llmaas.log`, hepsi test hatası, r1'de düzeltildi); airgap koşusu yarıda durduruldu. Yeni koşu sırası: e2e, lint, test-int llmaas, airgap.
- **FOLLOWUP-290:** süresi hep aşılan bir öğe (`item_timeout`) her değişiklik koşusunda yeniden denenir, işçiyi 50 dakikaya kadar tutar; deneme sınırı yok.
- **FOLLOWUP-291:** dilim ortasında zorla öldürülen işçi kaynağı yine 13 saat kilitler; `reindex`te 1 saati aşan tek belge kalan belgeleri kuyruğa sokmaz.

### K-024-0005 · 2026-12-15 · → w-16-5, w-04-6 · ATAMA
Birleşik dal (7102055d): birim+sözleşme 3276 iki profil, vitest 459, llmaas test-int 284 geçti / 24 atlandı, yeni e2e 8/8 (`024-*.log`). İkinci inceleme: 1 MAJOR (ek dönüştürme olay döngüsünü blokluyor), 4 MINOR, 6 NOTE. 16-6 r1 w-16-5'te, 04-6 r2 w-04-6'da. e2e açık kalan: `test_11_4_screens` (model geçidi) ve `test_16_3_2_1` (örnek klasör) tam yığın ister.

### K-024-0006 · 2026-12-15 · → tumu · NOT
`feat/024-birlesik` b86bddb4: 16-6 r1 (4ea5f90d) ve 04-6 r2 (fda33bf9) birleşti, farklar okundu. Önceki hâl (7102055d) airgap test-int 284 geçti / 24 atlandı. Son hâlin bütün kapıları koşuyor (`024-*.log`; öncekiler `024-r0-*`, `024-r1-*`).
- **FOLLOWUP-292:** `reindex_job` dilim başında veritabanı kesilirse yeniden denenmiyor; `CONVERT_TIMEOUT_SECONDS` 840'tan büyükse ek bütçesi `ITEM_TIMEOUT_S`'e sığmayabilir, ayar denetimi yok; `ingest_document_job` mesajı kuyrukta 24 saatte düşer, belge `pending` kalır.

### K-024-0007 · 2026-12-15 · → tumu · YIGIN-KAPA
`ffcore-164` `down -v` ile kapandı, `ffcore-164-api` adıyla silindi. 0.2.4 adayı `feat/024-birlesik` b86bddb4: birim+sözleşme 3308, test-int 287 geçti / 24 atlandı (iki profil), vitest 459, tsc/eslint/check:api/ruff temiz, yeni e2e 8/8. Koşulmadı: tam yığın e2e (`test_11_4_screens`, `test_16_3_2_1` küçük yığında düştü: model geçidi ve örnek klasör yok), gerçek Confluence/Jira, son düzeltme turunun bağımsız incelemesi. main'e merge, push ve etiket kullanıcı onayında.

### K-024-0008 · 2026-12-15 · → tumu · NOT
Kullanıcı onayıyla ("Evet, main'e al") `feat/024-birlesik` b86bddb4 yerel main'e `--no-ff` birleşti: 38ddd071. 16-4a, 16-4b, 16-5, 16-6, 04-6 MERGED. Push, sürüm numarası ve etiket yapılmadı; her biri ayrı kullanıcı onayı ister.

### K-024-0009 · 2026-12-15 · → tumu · NOT
Kullanıcı onayıyla ("paycore ve ffcore için yeni etiket ile push u tamamla") 0.2.4 yayınlandı: `df43e006` sürüm notu, `e5b39d21` `FFCORE_VERSION=0.2.4` ve `images.txt` yer tutucusu (`<FFCORE_VERSION>` + `PENDING`), açıklamalı etiket `0.2.4` (8aca709f). main ve etiket `paycore` (Bitbucket) ve `origin` (GitHub) uzak depolarında. Sıradaki: PayCore Jenkins derlemesinden sonra iki imajın id'leri `images.txt`'e yazılır.

### K-024-0010 · 2026-12-15 · → tumu · NOT
0.2.4 PayCore sunucusunda (PayCore koordinatörü bildirdi): Jira PAT tam raw koşuları bitti, 81 öğe, hata 0. 0.2.3'te reddedilen, tek `.msg` ekli bir kayıt artık dizinde (21 parça). Yalnız PNG ekli, gövdesi ~109 sözcük olan başka bir kayıt hâlâ `no_prose`; 0.2.4 ile yeniden değerlendirildiği henüz kanıtlı değil.
- **FOLLOWUP-285 (öncelik yükseldi, karar bekliyor):** kullanıcı somut bir kayıt için görsel eklerin neden okunmadığını sordu (PayCore aktardı). Kapsam kararı kullanıcıda; D sınıfı.
- **FOLLOWUP-293:** konsoldaki "Rebuild a layer" iz bırakmıyor: ne ilerleme, ne bitiş, ne de "All documents" seçili miydi bilgisi görünüyor. İstek yalnız denetim kaydında (`reindex_knowledge_base`), bitiş yalnız işçi log'unda. Kutu seçilmeden `silver` yalnız `failed`/`timeout`/`pending` belgeleri alır, ekran ise bütün belgelerin sayısını "Rebuilding N documents" diye yazar: yanıltıcı (ARCH-06).

### K-024-0011 · 2026-12-15 · → tumu · NOT
PayCore koordinatörü kullanıcının sözünü aktardı: eklerde veri dosyaları (Excel, CSV) ile rar, zip ve exe okunmaz, raw'a da alınmaz. FOLLOWUP-285'ten hesap tabloları çıkar, geriye yalnız görsel ekler kalır. Görsel kapsamı kullanıcıya bu oturumda soruldu, yanıt bekleniyor.

### K-024-0012 · 2026-12-15 · → tumu · NOT
PRSIM dilimi 0.2.4'te (PayCore bildirdi): tam silver yeniden üretimi sonrası 81 belgenin 73'ü dizinde, 8'i dışarıda (Kapı 1 `language_not_allowed` 4, Kapı 2 `no_prose` 4). 0.2.3'te 78'in 13'ü dışarıdaydı. K-024-0010'daki şüphe kapandı: kayıt 0.2.4 ile yeniden değerlendirilmiş ve yine reddedilmiş. Sayı raporu betiği: `state/evidence/024-skipped-numbers.py` (metin ve başlık basmaz; ölçüm kısmı uydurma metinle denendi, veritabanı kısmı denenmedi).
- **BUG-294:** Kapı 1 dil kuralı kesme işaretinden sonraki Türkçe eki İngilizce işlev sözcüğü sayıyor (`ATM'in` → `in`, `POS'a` → `a`); `on` (10) da öyle. 40+ sözcüklü, Türkçe işlev sözcüğü olmayan bir kayıtta tek vuruş `language_not_allowed` verir. Uydurma metinle yinelendi (`024-gate1-suffix-probe.log`). Dört gerçek kaydın nedeni olduğu henüz kanıtlı değil.
- **FOLLOWUP-295 (kullanıcı önceliği, PayCore aktardı):** e-posta gürültüsü: imza, yasal uyarı ve yinelenen alıntı zinciri `.msg`/`.eml` gövdesinde kalıyor. Yalnız kaydın başka yerinde de bulunan ileti çıkarılır; tek kopyası alıntıda olan ileti kalır. Silver'da uygulanır, kaynak yeniden okunmaz. FOLLOWUP-285 (görsel OCR) ikinci plana alındı.

