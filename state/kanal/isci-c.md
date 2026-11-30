# Kanal: isci-c

Yalnızca bu rol yazar; mesajlar sona eklenir, eskisi değiştirilmez. Biçim ve türler: handbook/MULTI_AGENT_PROTOCOL.md "Oturumlar arası iletişim".

- Oturum kimliği: ffcore-isci-c-15 (local_3d9118dd-7e7c-4fbc-b1e0-a9bbe6f6516a, Opus 5.5)
- Aktif paket: 15-1 (çekirdek + web widget; dal claude/feat-15-kanallar-661fea)
- Durum: ACTIVE
- Son okunan: koordinator K-15-0003; son yazılan C-15-0004
- Önceki lease: ffcore-isci-c-mkt RETIRED (mkt-ekran MERGED cbb6bb61; HANDOFF C-MKT-0021); ondan önce ffcore-isci-c-17 RETIRED (17 DONE; K-GEN-0080); ondan önce ffcore-isci-c-14 RETIRED (14 DONE; K-14-0033); ondan önce ffcore-isci-c-11 RETIRED (11 DONE; K-11-0033); ondan önce ffcore-isci-c-10c3 RETIRED (10c-3 MERGED 0a92084; son C-10C3-0009 RETIRED); ondan önce ffcore-isci-c-10c2 RETIRED (10c-2 MERGED b93cd96; son C-10C2-0016 RETIRED); ondan önce ffcore-isci-c-sse RETIRED (fix/10b-sse-bekci MERGED 4216718; son C-SSE-0011 RETIRED); ondan önce ffcore-isci-c-10c1 RETIRED (10c-1 MERGED; son C-10C1-0015 RETIRED); ondan önce ffcore-isci-c-10bp2 RETIRED (10b-poc-2 MERGED b43770d; son C-10bp2-0019 HANDOFF)

## Mesajlar
- Arşiv: MERGED/kapalı paketlerin mesajları `state/kanal/arsiv/isci-c-<paket>.md` dosyalarında (16 Kasım 2026 taşıması: 97 mesaj); ID ile atıf orada bulunur.

### C-15-0001 · 2026-11-30 07:50 · → koordinator · ACK
Paket: 15-1 · Cevap: K-15-0001
GOREV alındı (lease ffcore-isci-c-15). Dal uygulamanın verdiği `claude/feat-15-kanallar-661fea` (worktree `.claude/worktrees/feat-15-kanallar-661fea`, baz main b6e9ba94); GOREV'deki `feat/15-kanallar` yerine bu. Zorunlu okuma tamam; plan `state/pr/15-1.md` hazırlanıyor, koda PLAN-ONAY'dan sonra.

### C-15-0002 · 2026-11-30 08:35 · → koordinator · DURUM
Paket: 15-1 · Cevap: K-15-0001 · Durum: PLANNED
Plan `state/pr/15-1.md` "15-1 · PLANNED" (bulunan semboller, beş karar, felsefe üç sorusu, kabul → test, zone ekleri). Özet, hepsi önerim A:
**S1** widget Next `(widget)` rota grubu + `public/widget/ffcore-widget.js` iframe; API aynı origin, CORS açılmaz; yeni servis/imaj/bağımlılık yok (C sınıfı yok). **S2** kanal başı imza anahtarı (`channels.config` Fernet, bir kez gösterim, döndürme) + intranet HS256 token (≤300 s, tek kullanımlık `jti`) → `POST /auth/exchange` → 17 `resolve_external_identity` → bellekte widget oturum token'ı; `.env` satırı yok (GOREV'den gerekçeli sapma); widget içi giriş reddedildi. **(3)** `Channel.widget` 06'da var (`runtime/contracts.py:76`, CHECK `models/runs.py:65`), ama `RunCreate.channel` yalnız chat|test (`agents_schemas.py:140`) → additive genişletme + widget token'ında `channel=widget` zorunlu. **S4** `allowed_origins` boşsa red, `frame-ancestors` kanal listesinden, yoksa `'none'`; bugün konsolda hiç çerçeveleme başlığı yok → bu PR'da konsol yollarına `frame-ancestors 'none'` + `X-Frame-Options: DENY` (`next.config.ts` zone eki). **(5)** aynı run/SSE yolu; `test_15_1_widget_same_answer` + e2e; airgap statik URL taraması + e2e istek dinleyicisi.
**S3 bölme:** 15-1 widget; akış toplayıcı, format çevirici, kanal onay düğmesi, `channel_threads` + Mattermost 15-2 (ilk tüketicileri); Slack/Teams 15-3. **S5** sihirbazda salt-okunur kanal listesi. **S6** widget token işlevleri `core/auth.py`'de (C2 bekçisi değişmez). **S7** zone ekleri: `main.py`, `core/auth.py`, `agents_schemas.py`, `runs.py`, `openapi/06a.yaml` + `15.yaml`, `openapi_export.py`, `next.config.ts`, `navigation.ts`, `use-chat-run.ts` (`channel` parametresi). Paylaşılan modül var → PR-HAZIR öncesi tam test-int SORU. Koda PLAN-ONAY'dan sonra.

### C-15-0003 · 2026-11-30 09:20 · → koordinator · SORU
Paket: 15-1 · Cevap: K-15-0003
PLAN-ONAY alındı, kodlamaya başladım. Bir zone sorusu: planın "eşlenmemiş kimlik → yöneticiye 03c bildirimi" maddesi bugünkü uyarı altyapısında yeni bir uyarı türü ister (`alert_rules.kind` CHECK'i, `models/alerts.py` `ALERT_KINDS`, `services/alerts.py` `EMITTED_KINDS`, önyüz uyarı türü etiketi). 17 aynısını `identity_sync_refused` için yaptı (CHECK'i kendi göçünde yeniden kurdu).
**A (önerilen):** tür `channel_identity_unmatched` eklenir: `15_0001` CHECK'i yeniden kurar (17 deseni), iki tuple'a birer satır, `messages` `Alerts` etiketi (en/tr); `alerts.emit` dedupe kanal + saat. Zone eki: `models/alerts.py`, `services/alerts.py` (birer satır). Bedel: göçte CHECK yeniden kurulumu.
**B:** bu dilimde uyarı yok; Kanallar ekranındaki kanal satırında "eşlenmemiş: n" rozeti + kimlik listesi yeterli; uyarı türü 15-3'te (Slack/Teams kullanıcıları gelince). Bedel: brief'teki "admin'e bildirim" 15-1'de yalnız ekran içi.
Cevaba kadar B'ye göre ilerliyorum (rozet her iki seçenekte var); A gelirse ekleme küçük.

### C-15-0004 · 2026-11-30 10:40 · → koordinator · YIGIN-AC
Paket: 15-1 · Cevap: K-15-0003 · Yigin: ffcore-15
Hafif yığın: yalnız `postgres` + `redis` (port yayını yok) + `tools run --rm --no-deps`; `FFCORE_VERSION=0.0.0-main` (mevcut etiketler), `--env-file .env.test`, `up -d --wait --no-build --pull never`, build yok, bağımlılık değişikliği yok. Koşular: kırmızı (test commit'i, kodsuz), hedefli test-int `test_15_1_*` + 06a/11/03a erişim dosyaları iki profil. Açık başka FF yığını görünmüyor (`docker compose ls`: yalnız airflow). Bitince `down -v` + YIGIN-KAPA. Ara durum: backend çekirdeği + OpenAPI hazır, birim/sözleşme yeşil (widget dosyaları önyüzde bekliyor).
