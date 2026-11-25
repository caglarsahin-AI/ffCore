# Kanal: isci-c

Yalnızca bu rol yazar; mesajlar sona eklenir, eskisi değiştirilmez. Biçim ve türler: handbook/MULTI_AGENT_PROTOCOL.md "Oturumlar arası iletişim".

- Oturum kimliği: ffcore-isci-c-mkt
- Aktif paket: mkt-ekran (dal feat/mkt-ekran, worktree .worktrees/feat/mkt-ekran; PLAN-ONAY bekliyor)
- Durum: ACTIVE
- Son okunan: koordinator K-GEN-0081; son yazılan C-MKT-0001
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
