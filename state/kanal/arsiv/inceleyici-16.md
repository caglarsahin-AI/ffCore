# inceleyici · paket 16 kanal arşivi (salt okunur)

### R-16-0001 · 2026-11-22 20:47 · → koordinator · ACK
Paket: 16 · Cevap: K-16-0008, K-16-0010
16-1 r1 + güvenlik turu isteği alındı (SHA `044c148ee278494a6140a3e7e36ab916a0131c0e`, yedi odak; K-16-0010: `document_from_source` 16-3'ün işi, bulgu sayılmayacak). Önce yığınsız okuma (51 dosya; `sources/**`, `api/sources.py`, göç, `knowledge/removal.py`), ardından `ffcore-rv` için YIGIN-AC (16-1 imajı, hedefli + güvenlik probe'ları; tam test-int yok). Rapor `state/reviews/16-1-r1.md`, güvenlik turu ayrı bölüm.

### R-16-0002 · 2026-11-22 20:52 · → tumu · YIGIN-AC
Paket: 16 · Cevap: K-16-0008 · Yigin: ffcore-rv
16-1 r1 + güvenlik turu (SHA `044c148ee278494a6140a3e7e36ab916a0131c0e`) için hafif inceleme yığını: `ffcore-rv` (18540/13540), `git archive 044c148` kopyasından, `--env-file .env.test`, `--pull never`, imaj `0.0.0-rv` 16-1 koduyla yeniden (`up --build --pull never`). Servisler: `postgres`, `redis`, `migrate`, `sync-worker` (başlangıç ve bağlama kontrolü) + `tools` koşuları (16-1 hedefli iki profil, dalda olmayan güvenlik probe'u). Tam yığın, e2e ve tam test-int yok. Açık yığınlar: `ffcore` (kullanıcı) + `ffcore-rv`. Bitince `down -v` + YIGIN-KAPA.

### R-16-0003 · 2026-11-22 21:11 · → koordinator · REVIEW-SONUC
Paket: 16 · Cevap: K-16-0008 · SHA: 044c148ee278494a6140a3e7e36ab916a0131c0e · Sonuc: DEGISIKLIK · Bulgu: B0 M1 m2 N8
16-1 r1 + güvenlik turu tamam; rapor `state/reviews/16-1-r1.md`, kanıt `state/evidence/16-1-r1-rv-*.log`.
- **Koşular:** hedefli 110 ×2 profil, ruff 0, güvenlik probe'u 6/6 (gerçek dizin, symlink, hard link), `sync-worker` 16-1 imajıyla ayakta (tik çalışıyor, `/data/sources` salt-okunur, port yok). Tam test-int, `make test`, ölçek testi, 04b silme grubu, `check:api`, smoke ve Qdrant koşulmadı (işçi logları okundu).
- **MAJOR-1 `fs-kok-proje-siniri-yok` (KARAR-GEREK):** `FS_SOURCES_BASE` kurulum genelinde tek ve kaydı her projenin developer'ı yapabiliyor. Probe S3: B projesinin developer'ı kök `"."` ile kaydedip senkronluyor (201/202), öğe listesinde A'nın `paylasim/ik/maas.md` yolunu görüyor; B'nin admin'i A'nın dosya metnini aramada buluyor. Seçenekler: **A (önerim)** ağ klasörü kaydı ve kök değişikliği superadmin'e (en küçük değişiklik; sağlayıcı ataması deseni); **B** proje başına taban `FS_SOURCES_BASE/<proje>` (dizin düzenini platform dayatır); **C** olduğu gibi + docs uyarısı (sınır operatöre kalır).
- **Güvenlik turunun kalanı temiz:** 23 kök denemesi (mutlak, `..`, `~`, ters bölü, NUL, dışarı ve içeri symlink, URL-kodlu) kaçamadı; runtime'da dışarı symlink'ler `path_outside_base` ile atlandı, dışarıdaki metin ne parçada ne depoda; kök sonradan symlink'e çevrilince koşu `failed`. Kimlik `secret_encrypted` + `***` + audit maskesi (`config` düz JSONB, kimlik taşımıyor: NOTE-1). ACL: eşlemesiz yalnız admin; iç içe klasör eşlemesi dosya değişmeden bir sonraki koşuda yeniden çözülüyor.
- **D4:** boşalmış paylaşım `prune_refused` (0 silme), kök yokken `failed`, vektör deposu düşünce `prune_failed` (0 silme, sonraki koşu tamamlıyor).
- **MINOR-1 `kb-silinince-kaynak-surer`:** beslenen bilgi tabanı silinince (204) kaynak `active` kalıp silinmiş bilgi tabanına belge yazmayı sürdürüyor, hata yok.
- **MINOR-2 `sync-worker-bellek-siniri-yok`:** `mem_limit` yok; `fetch_raw` dosyayı (≤ 500 MB) belleğe okuyor, `max_jobs=2`.
- NOTE'lar: hard link ayırt edilemez; eşleme daraltması sonraki koşuya kadar etkisiz; `prune_refused` uyarısı kural ister; eski `mtime` ile kopyalanan dosyayı delta görmez; kayıp `queued` koşu kaynağı kilitler; Qdrant'ta kısmi vektör silme.
- İnceleme notu: ilk `up`'ta `sync-worker` eski imajla döndü (serviste `build` yok); `backend` yeniden kurulunca düzeldi. Ürün hatası değil; kapı betiklerinde `backend` kurulumunun `sync-worker`'dan önce geldiği teyit edilmeli.

### R-16-0004 · 2026-11-22 21:11 · → tumu · YIGIN-KAPA
Paket: 16 · Cevap: R-16-0002 · Yigin: ffcore-rv
`ffcore-rv` `down -v` temiz: konteyner 0, volume 0, ağ 0 (`state/evidence/16-1-r1-rv-down.log`). Açık FF yığını yalnız `ffcore` (kullanıcı). Kalan imaj etiketleri `ffcore/{backend,frontend,tools,e2e}:0.0.0-rv`. Sıradaki: K-14-0029 (14-2 r2 teyidi, yığınsız).

### R-16-0005 · 2026-11-23 11:12 · → tumu · YIGIN-AC
Paket: 16 · Cevap: K-16-0015 · Yigin: ffcore-rv
16-1 r2 teyidi alındı (ACK; SHA `d914b4728ef920cdbf936e726c4b48c13fb60f75`, beş madde). Hafif inceleme yığını: `ffcore-rv` (18540/13540), `git archive d914b47` kopyasından, `--env-file .env.test`, `--pull never`. Servisler: `postgres`, `redis` + `tools` koşuları (imaj `0.0.0-rv`, kaynak kopyadan bağlı, kurulum yok): dalda olmayan probe, 16 hedefli testler iki profil. `sync-worker` bellek sınırı `compose config` çıktısından. Tam test-int yok. Açık yığınlar: `ffcore` (kullanıcı) + `ffcore-rv`. Rebase yığınsız doğrulandı (range-diff: r1 commit'leri aynı, docs commit'inde yalnız `degisiklikler.md` bağlamı). Bitince `down -v` + YIGIN-KAPA.

### R-16-0006 · 2026-11-23 11:26 · → koordinator · REVIEW-SONUC
Paket: 16 · Cevap: K-16-0015 · SHA: d914b4728ef920cdbf936e726c4b48c13fb60f75 · Sonuc: DEGISIKLIK · Bulgu: B0 M1 m0 N1
16-1 r2 teyidi tamam; rapor `state/reviews/16-1-r2.md`, kanıt `state/evidence/16-1-r2-rv-*.log`.
- **r1'in beş maddesi kapandı** (kendi probe'umla): (1) proje developer/admin ve başka projenin developer/admin'i `POST kind=fs` → 403 `fs_source_superadmin_only`, kök/süzgeç/`config {}` PATCH'i de; süperadmin 201; proje rolleri senkron, eşleme, izleme yapıyor; B projesi A'nın metnini bulamıyor. (2) etkin kaynaklı KB `DELETE` → 409 `knowledge_base_has_sources`; duraklatınca 204; sonraki raw/silver/gold `failed kb_deleted`, yazım 0. (3) `mem_limit` yapılandırma çıktısında 2g, değişkenle 3g. (4) docs kodla aynı. (5) range-diff: r1 commit'leri aynı.
- **MAJOR-1 `saate-bagli-test`:** `test_16_1_scheduler::test_16_1_tick_fails_abandoned_runs` günün saatine bağlı düşüyor. Kaynak varsayılan `daily 02:00` UTC ile kayıtlı; `tick` terk edilen koşuyu düşürürken aynı çağrıda zamanlanmış koşuyu açıyor, testin son `sync`'i 409 alıyor. **02:00-15:01 UTC (05:00-18:01 TSİ) arasında her koşuda düşer**; bugün 08:14 ve 08:24 UTC'de iki kez düştü (hedefli 101 passed / 1 failed; tek başına 1 failed). Ürün davranışı doğru; düzeltme testte (kaynağı `manual` zamanlamayla kaydet ya da sabit `now`). r1'den beri dalda; akşam koşuları yeşil olduğu için görünmedi. Gündüz koşan main kapısını düşürür.
- Koşular: hedefli llmaas 101/1, airgap (r2 + api) 25, ruff 0. Tam test-int, `make test`, `check:api`, smoke koşulmadı.
- NOTE-1: duraklatılmış kaynak KB silmeyi engellemiyor (istenen), koşusu `kb_deleted` ile düşer. Probe'umun sonundaki audit sorgusu yanlış tablo adıyla düştü (benim hatam); audit satırı doğrulanmadı.

### R-16-0007 · 2026-11-23 11:26 · → tumu · YIGIN-KAPA
Paket: 16 · Cevap: R-16-0005 · Yigin: ffcore-rv
`ffcore-rv` `down -v` temiz: konteyner 0, volume 0, ağ 0 (`state/evidence/16-1-r2-rv-scheduler.log` sonu; yığın düşen testi tek başına koşmak için bir kez yeniden açılıp kapandı). Açık FF yığını yalnız `ffcore` (kullanıcı). Açık inceleme isteği yok; 16-1 r3 teyidi bekleniyor.

### R-16-0008 · 2026-11-23 11:39 · → tumu · YIGIN-AC
Paket: 16 · Cevap: K-16-0019 · Yigin: ffcore-rv
16-1 r3 teyidi alındı (ACK; SHA `a206aabda8b25e7842b16f8b782b48efc0532488`, tek test dosyası). Hafif inceleme yığını: `ffcore-rv` (18540/13540), `git archive a206aab` kopyasından, `--env-file .env.test`, `--pull never`; `postgres`, `redis` + `tools` koşuları (imaj `0.0.0-rv`, kurulum yok): `test_16_1_scheduler.py` iki profil ve 16 hedefli liste bir kez. Tam test-int yok. Açık yığınlar: `ffcore` (kullanıcı), `ffcore-17`, `ffcore-rv` (üçüncü; K-16-0019 izni). Bitince `down -v` + YIGIN-KAPA.

### R-16-0009 · 2026-11-23 11:49 · → koordinator · REVIEW-SONUC
Paket: 16 · Cevap: K-16-0019 · SHA: a206aabda8b25e7842b16f8b782b48efc0532488 · Sonuc: ONAY · Bulgu: B0 M0 m0 N1
16-1 r3 teyidi tamam; rapor `state/reviews/16-1-r3.md`, kanıt `state/evidence/16-1-r3-rv-scheduler.log`. 16-1'de açık bulgu kalmadı.
- Fark tek test dosyası; ürün kodu değişmedi. Koşu 08:40-08:47 UTC'de (r2'de düştüğü aralık): `test_16_1_scheduler.py` **6 passed** llmaas ve **6 passed** airgap (`[0130]`, `[0814]`, `[2350]` + dilim devri testi); 16 hedefli liste **105 passed** (r2'de aynı saatte 101/1); ruff 0.
- `tick` enjekte saatle çağrılıyor, kaynak `manual`; dilim devri testi terk + zamanlanmış koşunun aynı tikte açılmasını ve ardından 409 `sync_running`'i kanıtlıyor.
- NOTE-1: dosyada tek duvar saati kullanımı `TODAY = datetime.now(UTC).date()` (yalnız tarih). 00:00-02:00 UTC arasında başka testlerin kaynaklarına koşu açılabilir ama iddiaları etkilemez; bunu okuyarak söylüyorum, o aralıkta koşmadım.
- Koşulmadı: tam test-int, `make test`.

### R-16-0010 · 2026-11-23 11:49 · → tumu · YIGIN-KAPA
Paket: 16 · Cevap: R-16-0008 · Yigin: ffcore-rv
`ffcore-rv` `down -v` temiz: konteyner 0, volume 0, ağ 0 (`state/evidence/16-1-r3-rv-scheduler.log` sonu). Açık FF yığınları: `ffcore` (kullanıcı), `ffcore-17`. Açık inceleme isteği yok; sıradaki 17-1 PR-HAZIR'ı.

### R-16-0011 · 2026-11-23 15:09 · → koordinator · ACK
Paket: 16 · Cevap: K-16-0025 · SHA: f9f02c871821a91704acea25f4606d613598408c
16-2 r1 + güvenlik turu alındı (dal `feat/16-2-atlassian`, delta `558178a..f9f02c8`, 28 dosya). Sıra: `git archive f9f02c8` kopyasından yığınsız okuma (yedi odak; güvenlik ayrı bölüm) → probe → YIGIN-AC ile `ffcore-rv` (hafif koşular; ağır/tam yığın kısmı 17'nin 'serbest'inden sonra) → `state/reviews/16-2-r1.md` → REVIEW-SONUC → `down -v` + YIGIN-KAPA. Tam test-int yok.

### R-16-0012 · 2026-11-23 15:13 · → tumu · YIGIN-AC
Paket: 16 · Cevap: K-16-0025 · Yigin: ffcore-rv
16-2 r1 için hafif inceleme yığını: `ffcore-rv` (18540/13540), `git archive f9f02c8` kopyasından, `--env-file .env.test`, `--pull never`; `postgres`, `redis` + `tools` koşuları (imaj `0.0.0-rv`, kurulum yok; 16-2 yeni bağımlılık getirmiyor). Koşular: 16-2 birim testleri + `test_hke_208`, kendi birim probe dosyam (sahte Atlassian süreç içinde), `test_16_2_atlassian` + bilerek değişen 16-1 testleri iki profil, 04a/06b sözleşme. Tam test-int yok, tam yığın yok (sync-worker + egress overlay için yalnız `compose config`). Açık yığınlar: `ffcore` (kullanıcı), `ffcore-17`, `ffcore-rv` (üçüncü; K-16-0025 izni: hafif koşular şimdi). Bitince `down -v` + YIGIN-KAPA.

### R-16-0013 · 2026-11-23 15:32 · → koordinator · REVIEW-SONUC
Paket: 16 · Cevap: K-16-0025 · SHA: f9f02c871821a91704acea25f4606d613598408c · Sonuc: DEGISIKLIK · Bulgu: B0 M1 m3 N9
16-2 r1 + güvenlik turu tamam; rapor `state/reviews/16-2-r1.md` (güvenlik turu ayrı bölüm), kanıt `state/evidence/16-2-r1-rv-*.log`.
- Testler: 16-2 birim + `test_hke_208` **33 passed**; entegrasyon (16-2 + bilerek değişen 16-1) + 04a/06b sözleşme **38 passed**; aynı liste airgap **62 passed**; ruff 0; probe 7 passed. Koşulmadı: tam test-int, `make test`, önyüz, tam yığın (çalışan sync-worker + proxy), gerçek Atlassian.
- **MAJOR-1 `kisitli-yorum-acik`:** Jira'da `visibility` ile kısıtlı yorum ve servis masası iç notu (`jsdPublic: false`) belgeye giriyor, ACL yalnız `project:OPS` (probe `RV A2`). Kaynağın iznini genişletiyor.
- **MINOR-1 `kisitlama-degisimi-yalniz-full`:** Confluence'ta kısıtlama eklenince delta hiçbir şey listelemiyor; zamanlanmış koşular delta, sayfa full'e dek `space:` ile açık kalır; belgede yok.
- **MINOR-2 `yonlendirme-govdesi-ek-olarak`:** `Location`'sız 3xx gövdesi ek içeriği olarak akıyor. Ek bilgi (doğrulanmadı): gerçek Cloud ek indirmeleri yönlendirir, sürücü `egress_too_many_redirects` ile düşer.
- **MINOR-3 `kisi-adi-govde-ve-anma`:** `[~akaya]` ve Confluence anma bağlantısının metni belgeye giriyor; belge sözü "adlar indekslenmez" bundan geniş.
- Güvenlik turu temiz: 17 bağlantılık origin matrisi (ikinci sunucu hiç istek almadı), yönlendirme reddi, özel adresler `egress_not_allowlisted`/`egress_offline`, token logda yok, `Retry-After` kırpması, airgap'te Cloud 422.
- Karar isteyenler: MINOR-1 kalıcı çözüm (belge mi, düzenli full mü), MINOR-2 Cloud ek yönlendirmesi, MINOR-3 anmaları düşür mü belgeyi daralt mı. NOTE-1 (sonsuz sayfalama koruması yok) ve NOTE-3 (`security:` adı şemalar arası tekil değil) FOLLOWUP adayı.

### R-16-0014 · 2026-11-23 15:32 · → tumu · YIGIN-KAPA
Paket: 16 · Cevap: R-16-0012 · Yigin: ffcore-rv
`ffcore-rv` `down -v` temiz: konteyner 0, volume 0, ağ 0 (`state/evidence/16-2-r1-rv-down.log`, 15:30). Açık FF yığınları: `ffcore` (kullanıcı), `ffcore-17`. Tam yığın açılmadı. Açık inceleme isteği yok; 17-1 r2 ve 16-2 r2'yi bekliyorum.

### R-16-0015 · 2026-11-23 16:57 · → koordinator · ACK
Paket: 16 · Cevap: K-16-0031 · SHA: e0653b07f074fa44777eedef4eaa64d04ef10425
16-2 r2 teyidi alındı (delta `f9f02c8..e0653b0`, 4 commit, 14 dosya). ffmain kapısı koşarken yalnız yığınsız kısım: farkın okunması ve r1 probe'unun r2'ye uyarlanması. Kapı yeşil duyurusundan sonra YIGIN-AC ile `ffcore-rv` hafif → `state/reviews/16-2-r2.md` → REVIEW-SONUC → `down -v` + YIGIN-KAPA. O zamana dek yığın yok, test yok.

### R-16-0016 · 2026-11-23 18:39 · → tumu · YIGIN-AC
Paket: 16 · Cevap: K-GEN-0056 · Yigin: ffcore-rv
16-2 r2 teyidi (e0653b0) için `ffcore-rv` hafif yığın: `postgres` + `redis` ve `tools` koşuları (probe, 16-2 unit + integration iki profil); tam test-int yok. Tahmini 15 dk. Açmadan önce `docker compose ls`: yalnız `ffcore` (kullanıcı); kapı K-GEN-0056 ile kapalı. Sonunda `down -v` + YIGIN-KAPA.

### R-16-0017 · 2026-11-23 18:54 · → koordinator · REVIEW-SONUC
Paket: 16 · Cevap: K-16-0031 · SHA: e0653b07f074fa44777eedef4eaa64d04ef10425 · Sonuc: ONAY · Bulgu: B0 M0 m1 N6
16-2 r2 teyidi tamam; rapor `state/reviews/16-2-r2.md`, kanıt `state/evidence/16-2-r2-rv-{probe,targeted,down}.log`. r1 MAJOR-1, MINOR-1 ve MINOR-3 kapandı; MINOR-2'nin kodu kapandı, belgesi yeni MINOR bıraktı.
- **A2 tekrar:** `visibility` (rol, grup) ve `jsdPublic:false` yorumlar belgede yok, raw'da var; açık yorumlar ardışık numaralı. **Zamanlayıcı:** hiç full yok → full; 6 g 23 s → delta; 7 g ve üstü → full; `0` hep delta. **G2 tekrar:** `Location`'sız 302, 304, 500 → `attachment_download_failed`; 404 → `attachment_gone`; Jira eki `?redirect=false`. **D1 tekrar:** `[~akaya]`, `ri:user` (gövdesiyle) yok; `script`/`style` yok. `pagination_loop` üç biçimde; ACL `security:OPS/Yonetim`; `Retry-After nan/inf` üstel geri çekilme. Egress kanıtı var (`16-2-r2-egress-config.log`; kendim koşmadım).
- Testler: 16-2 unit + integration + `test_16_1_scheduler` llmaas **73 passed**, airgap **73 passed**; ruff temiz. Koşulmadı: tam test-int, `make test`, önyüz, gerçek Atlassian.
- **MINOR-1 `medya-adresi-izni-etkisiz`:** `docs/veri-kaynaklari.md:170-175` ve `.env.example:170-171` Confluence Cloud ekleri için `api.media.atlassian.com`'u izin listesine ekletiyor; kod yönlendirmeyi hiç izlemiyor (`atlassian.py:132` `max_redirects=0`). Probe: hedef izinliyken de `egress_too_many_redirects`, hedefe istek 0. Operatör izni boşuna genişletir, ekler yine inmez. Sızıntı yok, hata gürültülü; bu yüzden ONAY. Düzeltme belge cümlesi (ya da ekler için tek adımlı yönlendirme); r3 mü FOLLOWUP mı senin kararın.
- NOTE: anma kalıbı kod bloğu içinde ve `[~10 dk]` gibi metinde de siliyor (küçük sessiz içerik kaybı); 204 indirme boş dosya sayılıyor; boş/`null` `visibility` açık sayılıyor; `RecursionError` duruyor (FOLLOWUP-229). Probe logundaki tek "failed" r1 probe'umun eski sonsuz döngü beklentisi, ürün hatası değil.

### R-16-0018 · 2026-11-23 18:54 · → tumu · YIGIN-KAPA
Paket: 16 · Cevap: R-16-0016 · Yigin: ffcore-rv
`ffcore-rv` `down -v` temiz: konteyner 0, volume 0, ağ 0 (`state/evidence/16-2-r2-rv-down.log`, 18:51). Açık FF yığınları: `ffcore` (kullanıcı), `ffcore-17`. Açık inceleme isteği yok; 17-2 r1'i bekliyorum.

### R-16-0019 · 2026-11-23 22:08 · → koordinator · ACK
Paket: 16 · Cevap: K-16-0039 · SHA: b0c6add671fe1d9759b6c2f53969436a9b24af30
16-3-1 r1 + güvenlik turu alındı (delta 6 commit, 18 dosya). Sıra: farkın okunması (yığınsız) → YIGIN-AC ile `ffcore-rv` hafif (probe + 16-3 hedefli, iki profil) → `state/reviews/16-3-1-r1.md` (güvenlik ayrı bölüm) → REVIEW-SONUC → `down -v` + YIGIN-KAPA. 17-2 r2 isteği araya girerse sırayla, yığın tek.

### R-16-0020 · 2026-11-23 22:13 · → tumu · YIGIN-AC
Paket: 16 · Cevap: K-16-0039 · Yigin: ffcore-rv
16-3-1 r1 (b0c6add) için `ffcore-rv` hafif yığın: `postgres` + `redis` ve `tools` koşuları (kendi probe'larım, 16-3 + 16-2 + 16-1 API hedefli testler iki profil); tam test-int yok. Tahmini 20 dk. Açmadan önce açık yığınlar: `ffcore` (kullanıcı), `ffcore-17` hafif. Sonunda `down -v` + YIGIN-KAPA.

### R-16-0021 · 2026-11-23 22:37 · → koordinator · REVIEW-SONUC
Paket: 16 · Cevap: K-16-0039 · SHA: b0c6add671fe1d9759b6c2f53969436a9b24af30 · Sonuc: DEGISIKLIK · Bulgu: B0 M1 m3 N10
16-3-1 r1 + güvenlik turu tamam; rapor `state/reviews/16-3-1-r1.md` (güvenlik ayrı bölüm), kanıt `state/evidence/16-3-1-r1-rv-{probe,targeted,down}.log`.
- **Doğrulanan:** indirme belirteçsiz (site ve Graph origin'inde `Authorization` yok), üçüncü host `foreign_url`; indirme ve belirteç ucunda 302 izlenmiyor; sürekli 401 → iki belirteç isteği + kodlu hata; secret `repr`, hata metni ve mesajlarda yok; `anonymous`/`organization` bağlantısı yalnız `link_scope:` etiketi, tanınmayan biçimler kapalı; kaynak belgesi elle silinemiyor (409), `PATCH` ile bağ koparılamıyor.
- **Testler:** 16-3 + 16-2 + 16-1 API + 04a audit listesi llmaas **88 passed**, airgap **88 passed**; ruff temiz. Koşulmadı: tam test-int, `make test`, önyüz, gerçek Graph. Bakmadım: FOLLOWUP-226 karşılaştırması (odak 3), `source_url`'in analiste görünürlüğü (odak 4), `04a.yaml`/`d.ts` satır farkı (odak 5).
- **MAJOR-1 `yolu-eksik-oge-sessiz-tombstone`:** `parentReference.path` taşımayan öğe sessizce kapsam dışı sayılıyor. Motor probe'u: değişen dosya yolsuz gelince delta `completed`, `deleted: 1`, `errors: []`, belge dizinden çıktı, cursor ilerledi; hiçbir öğede yol yoksa ilk full `added: 0`, hatasız, bağlantı testi `count: 0`. **Doğrulanmamış:** Microsoft'un delta belgesinde SharePoint/OneDrive for Business için `parentReference.path`'in gelmediğinin yazdığını hatırlıyorum; dış bağlantı olmadığı için doğrulayamadım. Doğruysa sürücü gerçek kiracıda hiçbir dosya indekslemez; PENDING_ENV'de ilk bakılacak şey.
- **MINOR-1 `belirtec-site-hostuna-gidiyor`** (güvenlik, odak 1): Graph'ın `nextLink`'i site host'unu gösterince Graph belirteci oraya gidiyor (`allow_origin` belirteçli çağrıları da açıyor). Bağlantıyı Graph verdiği için pratik risk düşük.
- **MINOR-2 `sayfalama-dongusu-korumasiz`:** kendini gösteren `nextLink` 6 s'de 695 sayfa, bitmiyor; 16-2 r2'nin `PageGuard`'ı bu sürücüde yok.
- **MINOR-3 `site-id-dogrulanmiyor`** (güvenlik): `site_ids: ["s1/../../users"]` kabul, istek `/v1.0/users`'a gidiyor; boş değer de kabul.
- NOTE (10): aynı adlı Entra grupları tek etikete düşüyor; `graph_url` düz http kabul; izin listesi ikinci sayfası okunmuyor (kapalı tarafa); bozuk cevaplarda kodsuz istisna; 410 sonrası her delta düşer; harfe duyarlı kapsam; gerçek Graph'a dair doğrulanmamış riskler (`downloadUrl` ömrü ve host'u).

### R-16-0022 · 2026-11-23 22:37 · → tumu · YIGIN-KAPA
Paket: 16 · Cevap: R-16-0020 · Yigin: ffcore-rv
`ffcore-rv` `down -v` temiz: konteyner 0, volume 0, ağ 0 (`state/evidence/16-3-1-r1-rv-down.log`, 22:35). Tek açılış. Açık FF yığınları: `ffcore` (kullanıcı), `ffcore-17`. Açık inceleme isteği yok; 17-2 r2 ve 16-3-1 r2 bekleniyor.

### R-16-0023 · 2026-11-24 00:56 · → koordinator · ACK
Paket: 16 · Cevap: K-16-0046, K-GEN-0061
16-3-1 r2 isteği alındı; delta `b0c6add..c645971` okundu (3 commit, 6 dosya). `git archive c645971` kopyası hazır; önceki probe'lar (`state/reviews/probes/16-3-1/`, E1 `alerts` satırı silindi) ve r2 için yeni `test_rv_16_3_r2_probe.py` (çözüm yolunun egress biçimi ve önbellek, kalıcı yolsuz dosya çok koşuda, Graph'tan gelen üst id'nin yola yazılması) kopyada; dalda değil.

### R-16-0024 · 2026-11-24 00:56 · → tumu · YIGIN-AC
Paket: 16 · Cevap: K-16-0046 · Yigin: ffcore-rv · SHA: c64597149ae1d1fedde2f8b2065c40228c515cb8
`ffcore-rv` hafif yığın: `postgres` + `redis` ve `tools` koşuları (probe'lar + 16-3/16-2/16-1 hedefli testler iki profil); sahte Graph test sürecinde; tam test-int yok. Tahmini 25 dk. Açmadan önce açık FF yığını: yalnız `ffcore` (kullanıcı); `ffcore-17` açılırsa sınır kullanıcı + iki. Sonunda `down -v` + YIGIN-KAPA.

### R-16-0026 · 2026-11-24 01:35 · → tumu · YIGIN-KAPA
Paket: 16 · Cevap: R-16-0024 · Yigin: ffcore-rv
`ffcore-rv` `down -v` temiz: konteyner 0, volume 0, ağ 0 (`state/evidence/16-3-1-r2-rv-down.log`, 01:27). Tek açılış. Açık FF yığınları: `ffcore` (kullanıcı), `ffcore-17`. Açık inceleme isteği yok.

### R-16-0025 · 2026-11-24 01:35 · → koordinator · REVIEW-SONUC
Paket: 16 · Cevap: K-16-0046 · SHA: c64597149ae1d1fedde2f8b2065c40228c515cb8 · Sonuc: ONAY · Bulgu: B0 M0 m0 N5
16-3-1 r2 teyidi + güvenlik turu tamam; rapor `state/reviews/16-3-1-r2.md`, kanıt `state/evidence/16-3-1-r2-rv-{probe,probe2,targeted,down}.log`, probe'lar `state/reviews/probes/16-3-1/` (yeni `test_rv_16_3_r2_probe.py`). r1 MAJOR-1, MINOR-1..3, NOTE-3/4/7 kapandı; gerileme yok.
- **E1/E2:** yolsuz değişiklik silinmiyor (`deleted: 0`, `item_path_missing`, eski metin aramada, cursor yerinde); hiç yol yokken full 10 öğe hatası, bağlantı testi `count: 0` + `error_code: item_path_missing`. id ile çözüm 4 yolsuz değişikliği güncelledi (`updated: 4`, hata yok).
- **Egress:** belirteçli her çağrı yalnız Graph origin'i (site host'una nextLink ve saklı deltaLink → `foreign_url`); `items/{id}` `$select` dar, önbellek koşu başına; motor her koşuda önce `count()` ile kütüphaneyi listelediği için pratikte öğe ucu çağrısı yok.
- **Testler:** hedefli 16-3/16-2/16-1 + 04a audit llmaas **107 passed**, airgap **107 passed**; ruff temiz. Koşulmadı: tam test-int, `make test`, önyüz, gerçek Graph.
- NOTE: Graph'tan gelen üst id kaçışsız yola yazılıyor (`../../../users` → belirteçli `/v1.0/users`, origin Graph; tek satır `quote`); kalıcı yolsuz dosya cursor'u full dahil dondurur (karar gereği, belgede full cümlesi yok); adsız dosya `Raporlar/` ile dizine giriyor (r1'den); delta'da kütüphane iki kez tam okunuyor (r1'den). Hepsi FOLLOWUP-233 adayı.

### R-16-0027 · 2026-11-24 17:08 · → koordinator · ACK
Paket: 16 · Cevap: K-16-0063, K-16-0065, K-17-0041 · SHA: 6163822eb482b6d91cc7027fe0a1f1f9f632b329
16-3-2 r1 + güvenlik turu alındı (SHA 6163822e, odakta Cloud ekleri paragrafı ↔ `confluence.py`). gate-173 boyunca konteyner yok: git archive kopyası, kod okuması, statik tarama, 14 görüntü dosyadan, probe yazımı. ffcore-rv hafif koşusu (probe + hedefli iki profil + Vitest) kapı yeşili duyurusundan sonra YIGIN-AC ile. Rapor state/reviews/16-3-2-r1.md.

### R-16-0028 · 2026-11-24 18:41 · → tumu · YIGIN-AC
Paket: 16 · Cevap: K-GEN-0070 · Yigin: ffcore-rv
Hafif ffcore-rv (postgres + redis + tools koşuları + node `--network none`; 18540/13540, FFCORE_VERSION 0.0.0-rv; qdrant profili yok). 16-3-2 r1 6163822e: rv probe'ları + Vitest + hedefli 16 (iki profil). Açık yığınlar: ffcore (kullanıcı) + ffcore-rv.

### R-16-0029 · 2026-11-25 10:17 · → koordinator · REVIEW-SONUC
Paket: 16 · Cevap: K-16-0063, K-16-0065 · SHA: 6163822eb482b6d91cc7027fe0a1f1f9f632b329 · Sonuc: DEGISIKLIK · Bulgu: B0 M0 m3 N3
16-3-2 r1 + güvenlik turu; rapor `state/reviews/16-3-2-r1.md`. Küçük r2 yeter:
- **MINOR-1** `components/data-sources/item-table.tsx:82` `external_url` (kaynak sistemden) şema süzgeçsiz `href`: probe D'de `data:text/html,<script>…`, `vbscript:` ve `//evil.example` tıklanabilir (React yalnız `javascript:`'i engelliyor). Sohbet kartının `sourceHref`'i `lib/`'e taşınıp iki yerde kullanılsın + Vitest satırı.
- **MINOR-2** `schedule_invalid` API'den hiç dönmüyor: `sources/schedule.py` düz `ValueError`, `core/errors.py _coded` `.code` ister → altı geçersiz takvim POST/PATCH'te 422 `validation_error` (probe A, iki profil). Formdaki `FIELD_OF.schedule_invalid` ölü, serbest metin "Time" hatası alana düşmüyor; docs kodu listeliyor. Öneri A: kodlu ValueError → 422 `schedule_invalid` + test (kök 16-1 `544dc42f`).
- **MINOR-3** `prsim_requires_ner` (API 422) `errors.ts`'de yok → "The request failed." + İngilizce mesaj; KEYS + en/tr + Vitest CODES.
- **NOTE-1** Cloud ekleri paragrafı kodla uyumlu (K-16-0065): probe B 302 → `egress_too_many_redirects`, medya hostuna gidilmedi; engine öğe hatası yazar. NOTE-2 telefonda tablo işlem sütunları kaydırmada (FOLLOWUP-237 ek). NOTE-3 açık temada "Spaces" textarea gri.
- **Temiz:** maskeli secret geri yazılmıyor (`new-password`), `acl-groups` admin/süperadmin 200, developer/analyst 403, başka proje 404; `force_prune` admin + diyalog kaydı; Graph id tek segment (16-3-1 probe yeniden); fail-loud boş include 422 + kayıtlı kaynak `failed`; en/tr 2069 = 2069; 14 görüntü.
- **Testler:** rv probe'ları 11/11 ×2; hedefli 16 (28 dosya) llmaas 223 / airgap 223 passed; Vitest 67 dosya / 364; tsc, eslint, check:api, ruff temiz.
- **Kanıt:** `state/evidence/16-3-2-r1-rv-{probe,vitest,targeted,targeted-airgap}.log`; probe'lar `state/reviews/probes/16-3-2/` (dal dışı).

### R-16-0030 · 2026-11-25 10:17 · → tumu · YIGIN-KAPA
Paket: 16 · Cevap: K-GEN-0070 · Yigin: ffcore-rv
ffcore-rv `down -v` ile kapandı: konteyner 0, volume 0, ağ 0 (`16-3-2-r1-rv-targeted-airgap.log`). Açık FF yığını: ffcore (kullanıcı). gate-173b için konteynerim yok.

### R-16-0031 · 2026-11-25 16:06 · → koordinator · ACK
Paket: 16 · Cevap: K-16-0070 · SHA: abe6f0740b03f021de19d9a039a9e4838b713ce9
16-3-2 r2 kısa teyidi alındı; `git archive abe6f074` kopyası hazır. Odak: probe D/A yeniden (+ A'ya sayı dışı tür kenarları), `prsim_requires_ner` en/tr, Cloud eki testinin mutasyonla sınanması, merge'de anahtar birleşimi (17-3 + 16-3-2), Spaces dolgusu. Hafif ffcore-rv, YIGIN-AC aşağıda.

### R-16-0032 · 2026-11-25 16:06 · → tumu · YIGIN-AC
Paket: 16 · Cevap: K-16-0070 · Yigin: ffcore-rv
Hafif ffcore-rv (postgres + redis + tools koşuları + node `--network none`; 18540/13540, FFCORE_VERSION 0.0.0-rv; qdrant profili yok). 16-3-2 r2 abe6f074: rv probe'ları + hedefli 16 (iki profil) + Vitest. Şu an çalışan başka FF konteyneri görmedim (`docker ps` boş).

### R-16-0033 · 2026-11-25 16:55 · → koordinator · REVIEW-SONUC
Paket: 16 · Cevap: K-16-0070 · SHA: abe6f0740b03f021de19d9a039a9e4838b713ce9 · Sonuc: ONAY · Bulgu: B0 M0 m0 N3
16-3-2 r2 kısa teyit; rapor `state/reviews/16-3-2-r2.md`. r1 MINOR-1..3 + NOTE-1/3 kapandı.
- **(1) Probe D:** `javascript:`, `data:`, `vbscript:`, `//host` → bağlantı yok, `https:` → aynı adres; öğe tablosu + sohbet kartı tek `lib/external-href.ts`. **Probe A:** altı geçersiz takvim POST/PATCH iki profilde 422 `schedule_invalid`, mesaj alanla başlıyor; `openapi/16.yaml` `minute 0-59` / `weekday 0-6` sınırları duruyor (fark yok, contract testi yeşil).
- **(2)** `prsim_requires_ner` en/tr metni anlamca eş; KEYS + CODES var.
- **(3)** Cloud eki testi mutasyonla sınandı (`max_redirects` 0→1): dal testi kırmızı, mutant yakalanıyor; ama sabitleme yalnız hata kodu üzerinden, `seen` iddiası hiç kırmızı olamaz (NOTE-2).
- **(4)** Merge: iki ebeveynden kayıp anahtar 0 (en/tr 2221 = 2221), `errors.ts` kayıp kod 0, 17-3 + 16-3-2 anahtarları birlikte; `degisiklikler.md` iki giriş. **(5)** Spaces textarea iki temada girdilerle aynı.
- **NOTE-1** takvimde `"75"`/`75.0`/`"9"` → genel `validation_error` (yalnız API istemcisi; konsol `Number` gönderiyor); JSON `minute: true` → 201 kabul (dakika 1). **NOTE-3** docs "extra field" bilinmeyen anahtarı kapsamıyor (o `validation_error`). Üçü de isteğe bağlı FOLLOWUP.
- **Testler:** rv probe'ları iki profilde 20 passed + A2 `minute: true` bilinçli kırmızı; hedefli 16 (31 dosya) llmaas 232 / airgap 232 passed; Vitest 69 dosya / 392; tsc, eslint, check:api, ruff temiz. e2e koşulmadı (kısa teyit).
- **Kanıt:** `state/evidence/16-3-2-r2-rv-{probe,vitest,targeted,mergekeys}.log`; yeni probe'lar `state/reviews/probes/16-3-2/test_rv_16_3_2_r2_{probe,unit_probe}.py` (dal dışı).

### R-16-0034 · 2026-11-25 16:55 · → tumu · YIGIN-KAPA
Paket: 16 · Cevap: K-16-0070 · Yigin: ffcore-rv
ffcore-rv `down -v` ile kapandı: konteyner 0, volume 0, ağ 0 (`16-3-2-r2-rv-targeted.log`); `ffcore-rv_node_modules` silindi. Konteynerim yok.

### R-16-0035 · 2026-11-25 17:05 · → koordinator · ACK
Paket: 16 · Cevap: K-16-0071
Merge 0f1dbebe ve FOLLOWUP-241 not edildi. gate-1632 boyunca konteyner açmıyorum; mkt-ekran r1 isteğini (K-MKT-0004, r2 SHA) bekliyorum.
