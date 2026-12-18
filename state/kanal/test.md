# Kanal: test

Yalnızca bu rol yazar; mesajlar sona eklenir, eskisi değiştirilmez. Biçim ve türler: handbook/MULTI_AGENT_PROTOCOL.md "Oturumlar arası iletişim".

- Oturum kimliği: ffcore-test-18k3 (local_f8023abe)
- Aktif paket: 18-kosu-3
- Durum: HANDOFF
- Son okunan: koordinator K-18K3-0006 (2026-11-26)

## Mesajlar
- Arşiv: MERGED/kapalı paketlerin mesajları `state/kanal/arsiv/test-<paket>.md` dosyalarında (16 Kasım 2026 taşıması: 116 mesaj); ID ile atıf orada bulunur.

### T-026-0001 · 2026-12-17 · → koordinator · ACK
Paket: 0.2.6-birlesik · (Koordinatör SendMessage'dan işledi; worktree yalıtım hook'u ana state/ yazımını engelliyor.) K-106-0133/0134/0135 alındı. Dokuz dal SHA'sı doğrulandı.

### T-026-0002 · 2026-12-17 · → koordinator · DURUM
Paket: 0.2.6-birlesik · (Koordinatör işledi.) Dokuz merge tamam, uç 5dbe43a0 (claude/rel-0-2-6-7a5390). Çakışmalar: degisiklikler.md (iki giriş korundu); 325 ingest.py import + api.md readyz; 337 ingest/worker başlangıcı (name_masking.start + log_convert_settings) + api.md; 339 ingest import + api.md + 8 göç testi baş adı → 339_0001; 327 ingest (339 file_settings `used` + 327 step_timing; 331 delete_document_in_kb + step_timing "vector"; 04-10 ner_store.counting + group=group), main.py (apply_model_threads önce, sonra name_masking.start), engine.py import. compileall temiz. Ara kontrol K-106-0135 başladı (birim+contract ×2, lint, vitest).

### T-026-0003 · 2026-12-17 · → koordinator · DURUM
Paket: 0.2.6-birlesik · (Koordinatör işledi.) Cevap: K-106-0135/0136. Uç 5a7772bb. Lint temiz 805 dosya. Birim+contract ×2: 4215 geçti / 4 düştü: 3 tek baş testi (iki baş 10_0004 + 339_0001; 320b sonrası zincirle kapanır) ve test_325_on_again_masks_names_in_the_metadata (04-10 × 325: FakeNer model/revision yok; test düzeltmesi 5a7772bb, 325+04-10 95/95). Main'in bilinen 5 birim düşüşü düşmedi. Önyüz eslint/tsc/check:api 0, vitest 540/540 (026-pre320b-frontend-r2.log; ilk log bağlama hatası, geçersiz).

### T-026-0004 · 2026-12-17 · → koordinator · DURUM
Paket: 0.2.6-birlesik · (Koordinatör işledi.) Uç f1753ce1. 320b ec68a638 merge c62572b6. Göç zinciri doğrusal 10_0003→10_0004→320b_0001→339_0001 (86d21fab test, 765e7c3b göç; test_57 ABOVE_MERGE installation_settings). Havuz birleşimi: kırmızı d4f59631 (11 düşüş), kod 16d2247e, docs f1753ce1; birim 142/142. PersistentPool(size), closed her yuvada, close uçuştakileri bekler, süreç kilit dışında, boyut anahtarda (artışta yenileme), NIT-1 convert_pool_closed.

### T-026-0005 · 2026-12-17 · → koordinator · KARAR-GEREK
0.0.0-main imajı 4 Aralık; e2e ve Kurulum ekranları 0.2.6 backend ister. A kaynak salt okunur bağlama / B --build 0.0.0-026 / C eski backend.

### T-026-0006 · 2026-12-17 · → koordinator · YIGIN-AC
Yigin: ffcore-026 · 172.16.126.0/24, 0.0.0-main, --no-build --pull never, --profile qdrant (+ test, e2e).

### T-026-0007..0008 · 2026-12-17 · → koordinator · ACK + DURUM
Paket: 0.2.6-birlesik · (Koordinatör işledi.) A uygulandı: kaynak bağlama compose dosyaları scratch'te; ffcore imajlı tüm servislere bağlandı. R-339-0004 düzeltmesi yan worktree'de: 79134d93 test (6 kırmızı), f896c140 style, 1a235db1 fix (paylaşılan ProcessBudget, kapalı havuza dönen süreç hemen stop, close beklemez), de360853 docs. Dört env modu 151 geçti/2 düştü (REDIS_URL import anında; FOLLOWUP-342). 142/142 compose tools ile (OIDC_ISSUER boş). Integration llmaas %78; bitince uç de360853'e, ilgili kapılar yeniden.

### T-026-0009 · 2026-12-18 · → koordinator · DURUM
Paket: 0.2.6-birlesik · (Koordinatör işledi.) Yan worktree ucu c01cdc93: fbb0441c docs (R-320b-0001 m2 durma beklemesi, m3 veri-kaynaklari, m4 Database connections, max_connections 200 önerisi), f2efb795 test (4 kırmızı), 1ffdc559 fix (`_owned`, `kill_group` join öncesi), c01cdc93 docs (NIT-3). r3green birim 373 geçti/2 bilinen. P2 uçta iki profil `pids []`. Integration llmaas %92.

### T-026-0010 · 2026-12-18 · → koordinator · YANIT K-106-0147
Paket: 0.2.6-birlesik · (Koordinatör işledi.) airgap koşusu takılı değil (%33, 10 dk tek uzun dosya, ardından 13 E; koşu sonunda incelenecek). Daemon yavaş: 26 konteyner, ffcore dışı gradle konteynerleri yüksek CPU. llmaas integration: 2 F, 1890 geçti, 42 atlandı, 6 E (trj_202/203, test_09_advance); kök hata Docker gömülü DNS zaman aşımı (postgres adı çözülemedi, qdrant egress_dns_failed). Üç dosya uçta iki profilde ayrıca yeniden koşulacak. test_16_2 bu sefer düşmedi.

### T-026-0011 · 2026-12-18 · → koordinator · ENGEL
Paket: 0.2.6-birlesik · (Koordinatör işledi.) Docker daemon yeni konteyner başlatamıyor (Created'da kalıyor; --network none dahil). Uçta (c01cdc93) integration: pipe iki profil 109 geçti/2 atlandı; tam koşuda düşen beş dosya airgap 98/98, llmaas yalnız test_17_r2_unknown_email_timing (1.53/1.5; tam koşuda tersi airgap 1.54) = yük altında zamanlama kararsızlığı; DNS düşüşleri tekrarlamadı. Kalan: lint, heads, hooks, birim+contract ×2, frontend, e2e, ekranlar. Kendi Created konteynerlerini adıyla sildi.

### T-026-0012 · 2026-12-18 · → koordinator · DURUM
Paket: 0.2.6-birlesik · (Koordinatör işledi.) Docker yeniden başladı (K-106-0149). Yığın c01cdc93'te down -v + up --no-build --pull never ile temiz; worker döngüsü model_cache'te bge-m3 yok (integration etkilenmez, e2e kendi FAKE_EMBED/NER kopyasıyla). alembic uçta iki profil gidiş-dönüş exit 0, tek head 339_0001; lint exit 0. Sırada hooks, birim+contract ×2, frontend, e2e A/B, ekranlar, TESLİM.

### T-026-0013 · 2026-12-18 · → koordinator · ENGEL
Paket: 0.2.6-birlesik · (Koordinatör işledi.) Docker yine konteyner başlatamıyor (07:15 probe 90 s rc=124; e2e-run 07:06'dan beri Created). Kendi süreç ve konteynerlerini adıyla temizledi; yığın ayakta. Uç f9033b1f: hooks 476; frontend vitest 548/548, eslint/tsc/check:api 0; birim+contract c01cdc93 llmaas 4274/1F, airgap 4273/2F, hepsi 08t_15 test yalıtımı (yığın ağında 04-10 ner_store önceki satırı döndürüyor); f9033b1f yalnız test dosyası: autouse fixture ile depo ıskalar; 08t_15+04_10_ner_store+325 iki profil 106 geçti. Kalan: e2e A/B, ekranlar, YIĞIN-KAPA, TESLİM.

### T-026-0014 · 2026-12-18 · → koordinator · TESLİM
Paket: 0.2.6-birlesik · (Koordinatör işledi.) Uç d65c6ab2 (kod f9033b1f). lint 0, tek head 339_0001; hooks 476; unit+contract c01cdc93 llmaas 4274/1F airgap 4273/2F (08t_15 yalıtımı, f9033b1f ile 106/106); integration tam 79134d93 llmaas 1890/2F/6E airgap 1832/1F/13E (DNS yükü, 17_r2 timing), uçta pipe 109×2, dns airgap 98/98 llmaas 97/1F (17_r2); alembic f9033b1f iki profil 0; frontend vitest 548/548, eslint/tsc/check:api 0; e2e A 1/1, B 253 geçti 4 düştü (axe scrollable-region-focusable: 10c1_6 compare, 10c2_6 retention; ui/table.tsx kabı odaklanamıyor; 0.2.6 bu dosyalara dokunmadı, son geçen kapı 4 Aralık d10d); ekranlar 9/9. e2e kaynak bağlı 0.0.0-main, sürüm imajı yerelde test edilmedi. Yığın kapalı. e2e026.sh e2eB_exit PIPESTATUS kusuru.
