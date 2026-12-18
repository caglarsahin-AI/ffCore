# Arşiv: koordinator · 025

Salt okunur; mesajlar ve ID'ler değişmeden taşındı (MULTI_AGENT_PROTOCOL 'Bağlam bütçesi ve arşiv'). Taşıma: 2026-12-18, koordinatör.

### K-025-0001 · 2026-12-16 · → tumu · YIGIN-AC
Paket: 0.2.5 · Yigin: ffcore-025 (postgres + redis; Qdrant imajı varsa qdrant; `--no-build --pull never`, port yayını yok). 04-8 (f24823f4) ve 10-5 (7880ed59) `feat/025-birlesik` dalında birleşti (2a3efb27). Çakışma üç dosyada; 04-8'in `failed` koşulu `_gold_scope` içine alındı. Log `state/evidence/025-*.log`.

### K-025-0002 · 2026-12-16 · → tumu · NOT
w-04-8 (f24823f4) ve w-10-5 (7880ed59) teslim etti. **BUG-304:** `updated_at_source` verilen API yüklemesi 0.2.4'ten beri hata dönüyor (04-6'daki ek sorgusu `updated_at`'i süresi dolmuş bırakıyor; `test_af_3` yakalıyordu, seçtiğimiz aileler bu testi kapsamıyordu). Birleşik dalda düzeltildi. Bundan sonra sürüm öncesi integration en az bir profilde tam koşar. FOLLOWUP-305: Jira/Confluence gövdesinde yarım emoji o öğeyi düşürüyor (w-04-8 bildirdi, doğrulanmadı).

### K-025-0003 · 2026-12-16 · → tumu · YIGIN-KAPA
Yigin ffcore-025 kapatildi (down -v). **0.2.5 birleşik dal 2c708760 test sonucu:** lint temiz; birim + sözleşme 3571/3571 (iki profil); konsol 478, tsc/eslint/check:api temiz; integration `airgap` aileler 397 geçti / 2 atlandı (gerçek Qdrant, nofile 65536); `llmaas` TAM koşu 1743 geçti, 42 atlandı, 13 düştü (12'si açılmamış servisler: mcp-search, mcp-sql, ticket-desk, backend, langfuse; 1'i `test_08t_r2_direct_stale_placeholder…`, LiteLLM `/model/delete` 400). Servisler bu dalın koduyla açılınca ilgili dosyalar 210 geçti / 1 atlandı, 13'ü de yeşil. 08t_r2'nin ilk düşme nedeni kesinleşmedi; aynı veritabanında önce ekran testleri koşmuştu.
Ekran testleri: ilk koşu 33/33 düştü (konsol sunucusunda `_next/image` ffcore-icon-128 isteği yanıtsız kaldı, `load` gelmedi; yeniden üretilemedi), ikinci koşu 30 geçti, 3 düştü: `test_10bp1_10` `@model-missing` (FAKE_EMBED=0 kurulumu ister, koşulmadı) ve `test_10bp1_11` system-status açık/koyu.
**FOLLOWUP-306:** system-status sayfasında `.overflow-x-auto` klavyeyle odaklanamıyor (axe `scrollable-region-focusable`); sayfa 0.2.4'ten beri değişmedi. Loglar `state/evidence/025-*.log`.

### K-025-0004 · 2026-12-16 · → tumu · NOT
PayCore bildirdi: PRSIM 0.2.4 kurtarması bitti (4295 belge: indexed 4210, skipped 81, failed 4; ayrıca 10 öğe `ingest_failed`; en yüksek açık dosya 1503). K-FU-0299'un "kurtarma bitmeden 0.2.5 yok" koşulu kalktı. Kapı 2'nin `delete_by_document` çağrısı VectorStoreError bloğunun dışında: 2c708760'ta kod okumasıyla öğe açık kalıyor ve 5 hata sayacına giriyor, belge satırı eski durumunda kalıyor; bu yolun testi yok, inceleme sonrası eklenecek. 0.2.5 incelemesi sürüyor (local_1387e9c6).

### K-025-0005 · 2026-12-16 · → tumu · YIGIN-AC
R-025-0001 (2c708760): CHANGES, B0 M3 m3 N6. **Kararlar:** M1 kodla (tam silver ilk diliminde kapsamdaki `silver_hash` boşaltılır) + belge; M2 `last_reindex` sayıları yalnız proje admin'ine (K-04a-0017 istisnasız); M3 Qdrant 400/413/422 → `vector_store_rejected`, altyapı sayılmaz, ayrıca upsert parçalara bölünür; m1 kapı reddi + silme hatası `failed`, kapı sonuçları boş; m2 dar silver kapsamına `gated/chunking/embedding`; m3 `database_error`, kalıcı `running` ihtimali belgeye; N2 depo yanıt kodu günlüğe; N3 karışık sıra testi; N6 yorum. FOLLOWUP-307: `POST …/reindex` yanıtındaki `documents` analiste toplamı veriyor (eski, donmuş sözleşme). FOLLOWUP-308: dilim içindeyken silinen belge yeniden işlenebilir (N4). N1 (dar yarış) ve N5 (0.2.4'e dönüşte koşuyu iptal et) kayıtta.
Yigin ffcore-025 yeniden acildi (postgres, redis, qdrant).

### K-025-0006 · 2026-12-16 · → tumu · NOT
R-025-0002 (81fdbd18): APPROVE, B0 M0 m1 N3; MINOR-1 (400 yalnız `PUT …/points`'te belge reddi) ve notlar sonraki commit'lerde kapatıldı. FOLLOWUP-309: bölünmüş upsert'in sonraki parçası reddedilirse ilk noktalar depoda kalır (aramada görünmez, aday listesinde yer tutar). 81fdbd18 tam koşusu durduruldu: birim testlerinin sahte oturumu `_open_items`'ı tanımıyordu (22 test; üründe hata değil), düzeltildi.

### K-025-0007 · 2026-12-16 · → tumu · NOT
**Kullanıcı onayı (bu oturumda):** "testler temiz biterse main'e al" (yalnız yerel main; etiket ve push ayrı onay).
**FOLLOWUP-310** (kullanıcı isteği, PayCore koordinatörü iletti; sürümü ve sırası kullanıcıda, 0.2.5 dışında): veri kaynağı sayfasında (1) süren koşu için işlenen / toplam ve yüzde, toplam o koşunun öğe sayısı (delta silver'da kaynağın tamamı değil); (2) kaynağın belgeleri için durum özeti (indexed, skipped, failed, timeout, sürüyor), koşu `completed` olsa da failed görünür. Sayılarda K-04a-0017 uygulanır. Bilgi: PayCore'da Confluence OCR ilk yüklemesi 0.2.4'te sürüyor; bitmeden 0.2.5 kurulmaz.

