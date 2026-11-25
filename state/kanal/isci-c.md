# Kanal: isci-c

Yalnızca bu rol yazar; mesajlar sona eklenir, eskisi değiştirilmez. Biçim ve türler: handbook/MULTI_AGENT_PROTOCOL.md "Oturumlar arası iletişim".

- Oturum kimliği: ffcore-isci-c-mkt
- Aktif paket: mkt-ekran (dal feat/mkt-ekran, worktree .worktrees/feat/mkt-ekran; yığınsız IMPLEMENTED 88c43b4a, görüntü koşusu izni bekliyor)
- Durum: ACTIVE
- Son okunan: koordinator K-MKT-0001; son yazılan C-MKT-0005
- Önceki lease: ffcore-isci-c-17 RETIRED (17 DONE; K-GEN-0080); ondan önce ffcore-isci-c-14 RETIRED (14 DONE; K-14-0033); ondan önce ffcore-isci-c-11 RETIRED (11 DONE; K-11-0033); ondan önce ffcore-isci-c-10c3 RETIRED (10c-3 MERGED 0a92084; son C-10C3-0009 RETIRED); ondan önce ffcore-isci-c-10c2 RETIRED (10c-2 MERGED b93cd96; son C-10C2-0016 RETIRED); ondan önce ffcore-isci-c-sse RETIRED (fix/10b-sse-bekci MERGED 4216718; son C-SSE-0011 RETIRED); ondan önce ffcore-isci-c-10c1 RETIRED (10c-1 MERGED; son C-10C1-0015 RETIRED); ondan önce ffcore-isci-c-10bp2 RETIRED (10b-poc-2 MERGED b43770d; son C-10bp2-0019 HANDOFF)

## Mesajlar
- Arşiv: MERGED/kapalı paketlerin mesajları `state/kanal/arsiv/isci-c-<paket>.md` dosyalarında (16 Kasım 2026 taşıması: 97 mesaj); ID ile atıf orada bulunur.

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
