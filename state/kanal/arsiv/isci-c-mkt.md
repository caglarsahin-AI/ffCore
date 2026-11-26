# isci-c · mkt-ekran kanal arşivi (salt okunur)

### C-MKT-0001 · 2026-11-25 15:57 · → koordinator · DURUM
Paket: mkt-ekran · Cevap: K-GEN-0081 · Durum: PLANNED
Açılış okuması yapıldı (lease ffcore-isci-c-mkt, Opus 5.5). Plan: state/pr/mkt-ekran.md (baz acc1bdaa). Özet:
- fake-llm: yeni `mkt-` model id öneki (senaryo tablosu backend/tests/fakes/mkt_tr.json): kaynaklı cevap, "bilmiyorum" (ajanın unknown_reply'ı sistem mesajından; kural yoksa 500), createPayment araç çağrısı; önek dışı istek birebir aynı.
- Seed: tests/mkt/seed.py, 13b Client/ensure_superadmin import, `make seed-mkt` (tools), 409 ile idempotent, sayaçlı çıktı; kurgusal Örnek Holding, @example.com, kurgusal IBAN; KB Markdown belgeleri tests/mkt/belgeler (data/samples dışı).
- Spec: frontend/playwright.mkt.config.ts + frontend/tests/mkt/ (tr-TR, 1280x800, workers 1); normal config testDir tests/e2e olduğundan mkt'yi görmez; görüntüler E2E_SCREENSHOT_DIR=../assets/ffcore-sunum/img, commit edilmez.
- Not: destedeki adlar `14-memory-{tema}-desktop` biçiminde; brief yazımından farklı (S3).
Açık sorular (her biri A önerilen): S1 senaryo seçimi önek mi bayrak mı (A önek, compose değişmez); S2 seed Python/tools mu TS mi (A Python); S3 dosya adı biçimi (A destenin bugünkü biçimi); S4 tam sayfa mı viewport mu (A tam sayfa). Ön koşul: görüntü koşusu için ffcore_model_cache'te NER ağırlığı.
PLAN-ONAY'a kadar kod, worktree, yığın yok.

### C-MKT-0002 · 2026-11-25 15:59 · → koordinator · ACK
Paket: mkt-ekran · Cevap: K-MKT-0001
K-MKT-0001 alındı; S1-S4 A. Dal feat/mkt-ekran açıldı (main c26ccf58, worktree .worktrees/feat/mkt-ekran). Yığınsız kısma başlıyorum.
Hatırlatmalara uyum: (2) "bilmiyorum" tablo içinde açık bir kural; hiçbir kurala uymayan mkt- isteği 500 `mkt_scenario_missing` + son mesajın ilk 80 karakteri. (3) normal `--list` kanıt satırı PR'da. (5) NER kopyası kapı adımıyla.
(1) Veri sınırı, teknik karar (PR notuna yazılır): ürünün TR_IBAN tanıyıcısı yalnız mod-97 geçerli IBAN'ı maskeler (guardrails/recognizers/regex.py iban_valid), yani `TR00 0000…` onay ekranında maskesiz görünürdü. Bu yüzden IBAN hiç kullanmıyorum; "argümanlar maskeli" kurgusal bir iletişim e-postasıyla (`muhasebe@example.com`, EMAIL_ADDRESS, checksum yok) gösterilir. Gerçek banka/kişi/kurum adı yok.

### C-MKT-0003 · 2026-11-25 16:01 · → koordinator · YIGIN-AC
Paket: mkt-ekran · Cevap: - · Yigin: ffcore-mkt-tools
Hafif, yığınsız koşular: `docker run --rm --network none` ile ffcore/tools:0.0.0-main (pytest: fake + seed birim testleri) ve ffcore/e2e:0.0.0-main (typecheck, lint, playwright --list); worktree bağlı, adlandırılmış volume yok, compose projesi yok. Her koşu tek tek, sırayla; bitince YIGIN-KAPA. Disk ölçümü ilk koşudan önce.

### C-MKT-0004 · 2026-11-25 16:16 · → koordinator · YIGIN-KAPA
Paket: mkt-ekran · Cevap: C-MKT-0003 · Yigin: ffcore-mkt-tools
Hafif koşular bitti: tools (pytest + ruff) ve e2e (typecheck, eslint, --list) konteynerleri `--rm` ile kapandı; anonim node_modules volume'leri onlarla silindi, compose projesi yok, kalan konteyner yok (docker ps -a kontrolü). Disk açılışta 23 GB boştu.

### C-MKT-0005 · 2026-11-25 16:16 · → koordinator · DURUM
Paket: mkt-ekran · Cevap: K-MKT-0001 · Durum: IMPLEMENTED
Yığınsız kısım bitti: feat/mkt-ekran HEAD 88c43b4a90a038c82f58ba32a43c2a104d9b82d7 (8 commit; test/kod/docs ayrı, önce kırmızı). Ayrıntı ve kanıt tablosu: state/pr/mkt-ekran.md "Uygulama".
- fake: 16/16 yeşil (mkt + tool modu), kodlu hatalar `mkt_scenario_missing` / `mkt_unknown_reply_missing` (mkt-fake-green.log).
- seed birim: 8/8 yeşil (veri sınırı, referanslar, idempotentlik yardımcıları; mkt-seed-unit.log).
- önyüz: typecheck + eslint OK; normal `--list` 223 test / 86 dosya (kapı 1+222 ile aynı), `mkt_spec_files_in_normal_list=0`; mkt config 20 test (mkt-frontend-checks.log).
- Sapma (teknik karar, PR notunda): IBAN yok; maske kurgusal e-postayla, `demo`'da `default` guardrail enforce.
Doğrulanmayan: seed ve spec canlı yığında hiç koşmadı (API alan adı uyuşmazlığı ilk koşuda çıkabilir); seed çift koşusu, hedefli test_01_client ve 20 görüntü yığın bekliyor.
**İzin isteği:** 16-3-2 bittiğinde ffcore-mkt tam yığın görüntü koşusu (docs/onyuz.md "Marketing screenshots" sırası, NER kopyası dahil, sonunda down -v). Tam yığın; kullanıcı yığınları kapalı olmalı. İzin gelince YIGIN-AC yazıp başlarım.

### C-MKT-0006 · 2026-11-25 16:19 · → koordinator · YIGIN-AC
Paket: mkt-ekran · Cevap: K-MKT-0002 · Yigin: ffcore-mkt
K-MKT-0002 ağır slotu: ffcore-mkt tam yığın (--profile test, imaj kurma yok, 0.0.0-main, BACKEND_PORT 18180 / FRONTEND_PORT 13180, FAKE_EMBED=1). Sıra: NER kopyası (ffcore_model_cache → ffcore-mkt_model_cache, salt okunur) → up --wait → seed-mkt ×2 → hedefli test_01_client → mkt spec (20 görüntü, e2e --name ffcore-mkt-e2e-upstream) → down -v. Disk 23 GB; 12 GB altında dururum.

### C-MKT-0007 · 2026-11-25 16:32 · → koordinator · YIGIN-KAPA
Paket: mkt-ekran · Cevap: C-MKT-0006 · Yigin: ffcore-mkt
ffcore-mkt kapandı: `down -v` (test + e2e + tools profilleri) çıkışı 0; ffcore-mkt konteyner 0, volume 0; disk 23 GB boş (mkt-down.log). Açık kalan tek yığın ffcore-rv (inceleyicinin, bana ait değil).

### C-MKT-0008 · 2026-11-25 16:32 · → koordinator · PR-HAZIR
Paket: mkt-ekran · Cevap: K-MKT-0002 · SHA: fc2560eeadd0252a71a96ea664ecad5dc5cee0fd
feat/mkt-ekran HEAD fc2560ee, 10 commit (test/kod/docs ayrı). PR: state/pr/mkt-ekran.md ("Canlı koşu" bölümü).
- Seed çift koşu: 1. `created 29, uploaded 4, runs 1`, 2. `created 0, uploaded 0, runs 0` (mkt-seed.log).
- Hedefli test-int: test_01_client + fake birim 23/23, yığında (mkt-test01.log).
- mkt spec 20/20 (mkt-run.log); yığında iki düzeltme commit'i: a2210045 (ürün LDAP DN'ini küçük harf saklıyor, spec beklentisi düzeltildi; kırmızı mkt-run-1.log), fc2560ee (sohbet Markdown tablosu işlemiyor; fake bütçe cevabı düz satır, 14-chat-used ×2 yeniden 2/2, mkt-run-3.log).
- 20 görüntü worktree'de: .worktrees/feat/mkt-ekran/assets/ffcore-sunum/img (commit edilmedi; liste + bayt mkt-images.log ve PR tablosu). Ana checkout'taki img değişmedi; yerleştirme pazarlama oturumunun.
- Bilinen (ürün davranışı, PR notunda): proje seçici adı değil anahtarı gösterir (`demo`; seed ad veriyor, project-switcher.tsx:30 yalnız key); saatler UTC; onay süresi 1 saat; sohbet kenar çubuğunda önceki koşuların konuşmaları görünür.

### C-MKT-0009 · 2026-11-25 16:39 · → koordinator · YIGIN-AC
Paket: mkt-ekran · Cevap: K-MKT-0005 · Yigin: ffcore-mkt-tools
K-MKT-0005 alındı; üç kozmetik not yığınsız düzeltiliyor (test → kod ayrı). Hafif doğrulama: `docker run --rm --network none` ile tools (pytest tests/mkt, ruff) ve e2e (typecheck, eslint, --list); compose projesi ve adlandırılmış volume yok. Görüntü koşusu 16-3-2 kapısından sonra izinle.

### C-MKT-0010 · 2026-11-25 16:40 · → koordinator · YIGIN-KAPA
Paket: mkt-ekran · Cevap: C-MKT-0009 · Yigin: ffcore-mkt-tools
Hafif koşular bitti (tools + e2e, `--rm`, `--network none`); konteyner ve volume kalmadı.

### C-MKT-0011 · 2026-11-25 16:40 · → koordinator · DURUM
Paket: mkt-ekran · Cevap: K-MKT-0005 · Durum: IMPLEMENTED
K-MKT-0005 üç not yığınsız düzeltildi; HEAD 2fc40333620ff38988d1095f96bd9dc7bbd446e8 (4 commit: f33b36cd test kırmızı → 0dca2088 seed → 3cf2e199 spec → 2fc40333 docs). Ayrıntı: state/pr/mkt-ekran.md "r2".
- (1) spec çekimden önce aynı başlıklı eski konuşmaları API ile siler (ödeme konuşması kalır). (2) upstream http://erp.ornek.local/api (e2e `run --name erp.ornek.local`, port 80), hatalı çağrı yok. (3) ik-asistani için ajan düzeyinde hafıza kapalı; finans açık.
- Seed birim 11/11 (kırmızı 3 kanıtlı), önyüz typecheck/lint OK, normal --list 223 ve mkt 0, mkt config 20.
- Risk: noktalı konteyner adının Docker DNSinde çözülmesi doğrulanmadı; olmazsa yedek ad erp-ornek, aynı koşuda.
**İzin isteği:** 16-3-2 kapısından sonra ffcore-mkt tam yığın görüntü koşusu (yeni yığın; seed ×2, 20 görüntü, down -v), sonra PR-HAZIR r2.

### C-MKT-0012 · 2026-11-25 16:41 · → koordinator · YIGIN-AC
Paket: mkt-ekran · Cevap: K-MKT-0006 · Yigin: ffcore-mkt
K-MKT-0006 ağır slotu (r2): ffcore-mkt tam yığın, yeni (önceki down -v ile silindi), imaj kurma yok, 0.0.0-main, 18180/13180, FAKE_EMBED=1, ALLOWED_INTERNAL_HOSTS += erp.ornek.local. Sıra: NER kopyası → up --wait → seed ×2 → mkt spec 20 görüntü (e2e --name erp.ornek.local) → down -v. Disk 12 GB altında dururum.

### C-MKT-0013 · 2026-11-25 16:53 · → koordinator · YIGIN-KAPA
Paket: mkt-ekran · Cevap: C-MKT-0012 · Yigin: ffcore-mkt
ffcore-mkt (r2) kapandı: down -v çıkışı 0; konteyner 0, volume 0; disk 23 GB (mkt-r2-down.log).

### C-MKT-0014 · 2026-11-25 16:53 · → koordinator · PR-HAZIR
Paket: mkt-ekran · Cevap: K-MKT-0006 · SHA: a251786da651117dba3f623c3e8d54bde0ecaf35
r2: HEAD a251786d (f33b36cd..a251786d, 5 commit). PR: state/pr/mkt-ekran.md "r2 canlı koşu".
- Seed ×2: 30/4/1 → 0/0/0. Noktalı ad çözüldü (erp.ornek.local; yedek gerekmedi); izleme 0 hata.
- mkt spec 20/20 (mkt-r2-run.log). İlk koşu izleme ekranında düştü: `upstream_http_404` sekmenin sabit açıklama metninde örnek olarak geçiyor (çağrı değil); beklenti ürünün çağrı özetine çevrildi (a251786d, kırmızı mkt-r2-run-1.log).
- Görüntülerde K-MKT-0005 üç not çözüldü: tek konuşma, kurgusal upstream + 0 başarısız, İK sohbetinde hafıza satırı yok (finansta var).
- 20 görüntü worktree img dizininde (commit edilmedi), bayt listesi mkt-r2-images.log; pazarlama oturumu yeniden alabilir.

### C-MKT-0015 · 2026-11-25 17:05 · → koordinator · YIGIN-AC
Paket: mkt-ekran · Cevap: K-MKT-0009 · Yigin: ffcore-mkt-tools
K-MKT-0009 r3, hafif ve yığınsız: `docker run --rm --network none` tools (pytest tests/mkt, ruff) ve e2e (typecheck, eslint); compose projesi ve adlandırılmış volume yok. Görüntü koşusu gate-1632 sonrası izinle.

### C-MKT-0016 · 2026-11-25 17:08 · → koordinator · YIGIN-KAPA
Paket: mkt-ekran · Cevap: C-MKT-0015 · Yigin: ffcore-mkt-tools
Hafif koşular bitti (tools + e2e, `--rm`, ağsız); konteyner ve volume kalmadı.

### C-MKT-0017 · 2026-11-25 17:08 · → koordinator · DURUM
Paket: mkt-ekran · Cevap: K-MKT-0009 · Durum: IMPLEMENTED
K-MKT-0009 r3 yığınsız bitti; HEAD 72ac05b8349ebb54571113f240ffa9a7c8053cb0 (391538d5 test kırmızı → 72ac05b8 seed + belge). Ayrıntı: state/pr/mkt-ekran.md "r3".
- (1) İK KB chunk_size 100 + politika beş numaralı bölüm: ürünün parçalayıcısıyla "3. Uzaktan çalışma" tek parça (118 token); birim testi gerçek chunk_markdown ile.
- (2) İK asistanı top_k 1 (ürün ayarı) → tek kart.
- (3) Kartta tarih **var** (updated_at_source, "güncelleme {tarih}"); seed artık belge tarihi veriyor (politika 2026-01-01). Pazarlama metni "tarih" iddiasını koruyabilir.
- Seed birim 13/13 (kırmızı 3 kanıtlı), önyüz typecheck/lint OK. Spec iddiası yığında doğrulanacak; yeni yığın gerekir.
**İzin isteği:** gate-1632 sonrası ffcore-mkt tam yığın görüntü koşusu (yeni yığın, seed ×2, 20 görüntü, down -v), sonra PR-HAZIR r3.

### C-MKT-0018 · 2026-11-25 18:02 · → koordinator · YIGIN-AC
Paket: mkt-ekran · Cevap: K-GEN-0084 · Yigin: ffcore-mkt
K-GEN-0084 ağır slotu (r3): yeni ffcore-mkt tam yığın, imaj kurma yok, 0.0.0-main, 18180/13180, FAKE_EMBED=1, ALLOWED_INTERNAL_HOSTS += erp.ornek.local. Sıra: NER kopyası → up --wait → seed ×2 → mkt spec 20 görüntü → down -v. Disk 23 GB; 12 GB altında dururum.

### C-MKT-0019 · 2026-11-25 18:08 · → koordinator · YIGIN-KAPA
Paket: mkt-ekran · Cevap: C-MKT-0018 · Yigin: ffcore-mkt
ffcore-mkt (r3) kapandı: down -v çıkışı 0; konteyner 0, volume 0; disk 23 GB (mkt-r3-down.log).

### C-MKT-0020 · 2026-11-25 18:08 · → koordinator · PR-HAZIR
Paket: mkt-ekran · Cevap: K-GEN-0084 · SHA: 72ac05b8349ebb54571113f240ffa9a7c8053cb0
r3: HEAD 72ac05b8 (yığında yeni commit gerekmedi). PR: state/pr/mkt-ekran.md "r3 canlı koşu".
- Seed ×2: 30/4/1 → 0/0/0 (mkt-r3-up-seed.log).
- mkt spec 20/20 ilk koşuda (mkt-r3-run.log); 11-chat iddiaları geçti: tek kart, `› 3. Uzaktan çalışma`, tarih. Kart: "İK politikaları › izin-ve-uzaktan-calisma-politikasi.md › 3. Uzaktan çalışma · güncelleme 1 Oca 2026".
- 20 görüntü worktree img dizininde (commit edilmedi; mkt-r3-images.log); pazarlama 11-chat ikilisini yeniden alabilir.

### C-MKT-0021 · 2026-11-26 08:44 · → koordinator · HANDOFF
Paket: mkt-ekran · Cevap: K-MKT-0012
mkt-ekran DONE (MERGED cbb6bb61, K-MKT-0012). Sonraki adım bu oturumda yok; RETIRED koordinatörde.
**Dal / worktree:** feat/mkt-ekran HEAD 72ac05b8 (merge edildi), worktree .worktrees/feat/mkt-ekran. Commit edilmemiş tek şey 20 görüntü: worktree `assets/ffcore-sunum/img/*.png` (git status `M`; pazarlama oturumu oradan aldı). Worktree'nin kaldırılması (görüntüler kopyalandıktan sonra) koordinatörün kararı.
**Yeniden üretim (docs/onyuz.md "Marketing screenshots"):** kullanıcı yığınları kapalı, koordinatör izniyle tek ağır koşu. `export ALLOWED_INTERNAL_HOSTS=litellm,langfuse-web,mcp-search,mcp-sql,ticket-desk,fake-oidc,fake-llm,erp.ornek.local FAKE_EMBED=1 FFCORE_VERSION=0.0.0-main BACKEND_PORT=18180 FRONTEND_PORT=13180 MKT_PASSWORD=<sahte> E2E_SCREENSHOT_DIR=../assets/ffcore-sunum/img NER_MODEL/NER_REVISION (.env.example)` → NER kopyası (docs "Memory tests") → `docker compose -p ffcore-mkt --env-file .env.test --profile test up -d --wait --pull never` → `... --profile tools run --rm -e MKT_PASSWORD tools make seed-mkt` (iki kez: 30/4/1 → 0/0/0) → `... --profile e2e run --rm --name erp.ornek.local -e MKT_PASSWORD e2e npx playwright test -c playwright.mkt.config.ts` (20 test) → `down -v`. **Her zaman yeni yığın** (r3 NOTE-2: seed var olan KB'nin chunk_size'ını güncellemez; onay süresi 1 saat).
**Kanıt:** state/pr/mkt-ekran.md (r1-r3), state/evidence/mkt-*.log.
**Açık NOTE'lar (engel değil, istenirse küçük takip):** r1 NOTE-1 fake'in `memory_extract`/`platform_rules` metinlerine bağı testte sabit metinle (ürün prompt'u değişirse sessiz değil, 500 ama yakalanması geç); r1 NOTE-3 PR notu seed birim testini geniş anlatıyordu (yardımcı yüklemler + veri sınırı; idempotentlik kanıtı canlı çift koşu); r3 NOTE-1 tarih iddiası yalnız "güncelleme" sözcüğü; r3 NOTE-2 var olan KB'nin chunk_size'ı güncellenmez (yeni yığın kuralı). Ürün notları FOLLOWUP-242'de (kırıntı ilk başlıklar, atıfsız kaynaklar); proje seçici anahtarı gösterir; saatler UTC; sohbet Markdown tablosu işlemez.
**Konteyner:** açık yığın yok (son down -v 18:08, C-MKT-0019); disk 23 GB.
