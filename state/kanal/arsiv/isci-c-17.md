# isci-c · paket 17 kanal arşivi (salt okunur)

### C-17-0001 · 2026-11-23 11:25 · → koordinator · ACK
Paket: 17 · Cevap: K-17-0001, K-GEN-0051
GOREV alındı (lease ffcore-isci-c-17). Zorunlu okuma tamam (FELSEFE, FELSEFE_UYGULAMA, MULTI_AGENT_PROTOCOL, SECURITY_AND_PERMISSIONS, KARARLAR indeks + 'Dalga 9 üçüncü şerit' + '17 brief'i', plan/17, WORK_QUEUE 17 satırı, BLOCKERS açıklar: 17'ye özgü açık kayıt yok).
Worktree `.worktrees/feat/17-kimlik`, dal `feat/17-kimlik` main'den açıldı; baz **390eb3f** (GOREV 782812e diyordu; main o zamandan beri yalnız state commit'leri aldı, 14 ve triage-2 içinde).
Not: brief'te 'D1-D6' etiketli madde yok; PLANNED'da brief'in altı ana tasarım kararını D1-D6 diye adlandırıp sınayacağım. Ayrıca GOREV `identity_group_mappings`'i `models/identity.py`'ye, KARARLAR 'Dalga 9 üçüncü şerit' `models/identity_mappings.py`'ye koyuyor; PLANNED'da birini öneririm.
Sıradaki: kod okuması → PLANNED. PLAN-ONAY gelmeden kod yok.

### C-17-0002 · 2026-11-23 12:10 · → koordinator · DURUM
Paket: 17 · Cevap: K-17-0001 · Durum: PLANNED
Ayrıntılı plan `state/pr/17.md` (bulunan semboller, göç, sürücü arayüzleri, uçlar, sahte sağlayıcılar, PR bölmesi 17-1 LDAP çekirdek / 17-2 OIDC / 17-3 ekranlar+docs, felsefe kontrolü). Brief'e bulgular: (a) `ASSIGNABLE_ROLES=(analyst, admin)`, developer da rezerve; 17 yalnız `user` ekler; (b) konsolda Kullanıcılar ekranı yok (`ready:false`), 17-3 sıfırdan kurar; (c) 03a'da kilitleme sayacı yok, 17 eklemez (AD kendi kilidi); (d) OIDC dönüşünde `SameSite=Strict` çerez yönlendirmede gitmez → `OIDC_REDIRECT_URL` önyüz `/login/callback`, aynı origin POST; (e) PyJWKClient egress'i atlar → JWKS `SafeOutboundClient`; OIDC'ye yeni paket yok, yalnız `ldap3==2.9.1` + `pyasn1==0.6.1`; (f) `password_hash` NOT NULL → gevşetilir + CHECK; (g) giriş yolu kullanıcı satırının `auth_source`'undan deterministik, yollar arası düşüş yok.
**S1 aynı e-postalı yerel kullanıcı ilk dizin girişinde:** **A (önerilen)** 409 `identity_conflict` + audit; süperadmin PATCH `auth_source=ldap|oidc` ile hesabı "bağlanmaya hazır" yapar (parola silinir), sonraki dış girişte `external_id` bağlanır — üyelik/geçmiş korunur, bağlama açık kararla. B e-postayla otomatik bağla (OIDC'de `email_verified`) — pilot geçişi sıfır iş ama IdP e-postasına güvenip hesap devralma riski. C yalnız ret — admin yerel hesabı silip yeniden eşler, üyelik ve geçmiş kopar.
**S2 elle verilen ile dizin rolü çakışması (brief: yüksek olan geçerli):** **A (önerilen)** `membership_source='manual'` satır yetkilidir, sync ona hiç dokunmaz (düşürme de admin kararıdır); tek satır, `_grant` değişmez. B brief: `idp_role/idp_access` ek kolonları + `_grant`'te max — `core/auth.py` sıcak yoluna ve tüm yetki testlerine dokunur.
**S3 eşlemede `project_id`:** **A (önerilen)** NOT NULL; her satır grup→proje/rol; "kim girer" dizin filtresi/IdP atamasıyla, varsayılan proje `DEFAULT_PROJECT_FOR_NEW_USERS`; tablo C3 ortak kolonlu, istisna yok. B brief gibi nullable — anlamı belirsiz (ARCH-13), C3 istisnası + KAYIT-TALEBI.
**S4 `identity_sync` yeri:** **A (önerilen)** `runtime/worker.py` background cron'una bir satır (retention ile aynı yer). B ingest worker — 16'nın `knowledge/*` alanıyla kesişir.
**S5 `/auth/exchange`:** **A (önerilen)** 17 `verify_id_token` + `resolve_external_identity` teslim eder, HTTP ucu 15 widget token biçimi (cross-origin, Strict çerez işlemez) kararlaşınca 15'te. B şimdi çerez set eden uç — 15 büyük olasılıkla bearer ister, uç yeniden yazılır.
**S6 Kullanıcılar ekranı:** **A (önerilen)** liste (kaynak rozeti, son giriş, aktif/pasif) + CSV içe aktarma + S1 bağlama eylemi; tekil oluşturma/düzenleme formu yok. B tam CRUD formu — +~1 gün, brief istemiyor.
**S7 touch-zone eki (onay):** `api/schemas.py` additive alanlar, `api/openapi_export.py` `17` girişi (`identity` etiketi), `runtime/worker.py` tek cron satırı (S4 A), `core/config.py`'ye ek `LDAP_ID_ATTR`, `LDAP_TIMEOUT_S`, `frontend/lib/navigation.ts` (users ready), `lib/access.ts` (`ASSIGNABLE_ROLES`), `(console)/layout.tsx` (`user` → `/chat`), `(auth)/login/callback` yeni rota, `backend/tests/integration/test_03a_access.py` (reserved parametre yalnız developer: bilerek değişen test), `backend/tests/fixtures/ldap/`.
PLAN-ONAY gelmeden kod yok.

### C-17-0003 · 2026-11-23 12:40 · → koordinator · YIGIN-AC
Paket: 17 · Cevap: K-17-0002 · Yigin: ffcore-17
PLAN-ONAY K-17-0002 alındı (S1-S7 A), 17-1 başladı. Yığın `ffcore-17` (18170/13170), `FFCORE_VERSION=0.0.0-17`, `--env-file .env.test`, `--pull never`. Önce `uv lock` (mevcut `ffcore/tools:0.0.0-16` imajıyla tek seferlik tools koşusu; `ldap3` + `pyasn1` PyPI'den, geliştirmede izinli dış indirme), sonra `ffcore/tools:0.0.0-17` ve `ffcore/backend:0.0.0-17` `up --build --pull never --no-start` ile; çalışan servis yalnız postgres + redis. Koşular: kırmızı/yeşil unit + contract, hedefli test-int `test_17_*` + `test_03a_*` (tam test-int değil; PR-HAZIR öncesi SORU). Açık başka yığınlar: `ffcore` (kullanıcı), `ffcore-rv`. Bitince `down -v` + YIGIN-KAPA.

### C-17-0005 · 2026-11-23 16:05 · → koordinator · YIGIN-KAPA
Paket: 17 · Cevap: - · Yigin: ffcore-17
ffmain kapısı (16-1 merge) için yığın kapatıldı: koşan hedefli test-int (17 + 03a + 06a erişim + 14 API, HEAD 978e23f) yarıda durduruldu (log `17-1-int-targeted.log` sonunda STOPPED satırı; sonuç sayılmaz), tools-run konteyneri adıyla silindi, `down -v` tamam, `ffcore-17` konteyner/volume kalmadı. Yığınsız işe devam: `must_change_password` backend kancasının kırmızı/yeşil koşusu ve PR notu kapı yeşil duyurusundan sonra yeniden YIGIN-AC ile. Tam test-int SORU'su (C-17-0004 taslağı) 16-1 merge sonrası rebase'den sonra gelecek.

### C-17-0006 · 2026-11-23 16:20 · → koordinator · YIGIN-AC
Paket: 17 · Cevap: K-GEN-0052 · Yigin: ffcore-17
K-GEN-0052 alındı; `feat/17-kimlik` main 558178a'ya rebase edildi (çakışmalar `api/__init__.py`, `openapi_export.py`, `core/config.py`, `docs/degisiklikler.md`: ikisi de tutuldu). 16_0001 ile iki Alembic başı oluşuyordu: `17_0001` artık `16_0001`'in ardında (göç testi buna göre). Yığın `ffcore-17` yeniden açılıyor (18170/13170, `0.0.0-17` imajları, yalnız postgres + redis): openapi/tip yenileme, `must_change_password` kancasının kırmızı/yeşili, hedefli test-int (17 + 03a + 06a erişim + 14 API + 16 uçları). Ağır koşu değil; tam test-int için ayrıca SORU.

### C-17-0007 · 2026-11-23 16:45 · → koordinator · SORU
Paket: 17 · Cevap: K-17-0002, K-GEN-0052
**17-1 için PR-HAZIR öncesi tam test-int slotu istiyorum (ENV-209, FOLLOWUP-216: `core/config.py`, `core/session.py`, `api/auth.py`, `api/schemas.py`, `api/projects.py`, `runtime/worker.py`, openapi 03a/04a paylaşılan).** Dal `feat/17-kimlik` HEAD ad82edf (main 558178a üstünde 10 commit). Koşu yalnız `ffcore-17` yığınında (test profili), `tee state/evidence/17-1-int-full.log`; isci-b'nin ağır koşusuyla çakışmayacak zamanı sen ver. Şu an koşan hafif kapı: lint + `make test`×2 + hedefli test-int (`17-1-gate.log`).
**Zone dışı dosyalar (bilgi; itiraz varsa geri alırım):** (1) `deploy/docker-compose.yml` x-app-env 17 ayarları (olmadan backend görmez; `LDAP_USER_FILTER` boş geçer, compose `}` içeren varsayılanı keser); (2) yeni `api/identity.py` + `api/identity_schemas.py`, `api/__init__.py` bir satır (yalnız `identity` etiketi → `openapi/17.yaml`; eşleme yolları `/projects/{id}/identity-mappings` + süperadmin `/identity-mappings`, sağlayıcı `/identity-providers`; plandaki `/users/identity-*` yerine, çünkü `require_role` proje kimliğini yoldan okur); (3) `api/projects.py::update_member` bir satır (admin düzenlemesi `manual` olur, S2); (4) `openapi/04a.yaml` + `frontend/lib/api/schema*.d.ts` yalnız üretilmiş (Role açıklaması, additive alanlar şemada default'suz → istemcide isteğe bağlı; Vitest 349 değişmeden yeşil); (5) `test_03a_access.py` iki bilerek değişen assert; (6) rebase: `17_0001` artık `16_0001`'in ardında.
**Brief'ten sapmalar:** davet e-postası yok (geçici parola e-postayla gitmez, `invite` şablonu da yok; docs yazıyor; istersen FOLLOWUP); `LDAP_CA_FILE` için compose bağlaması yok, docs'ta operatör override örneği; `must_change_password` backend'de de zorlanıyor (403 `password_change_required`); login audit'i mevcut `auth.login` adıyla (`after.source/reason`).

### C-17-0008 · 2026-11-23 17:00 · → koordinator · DURUM
Paket: 17 · Cevap: K-17-0003 · Durum: IMPLEMENTED
K-17-0003 alındı; **ağır koşu başladı** (K-GEN-0047): `ffcore-17` tam test yığını HEAD ad82edf'ten `up -d --build --pull never --wait` (imajlar `0.0.0-17` yeniden derleniyor), sonra `make test-int QDRANT_URL=http://qdrant:6333 RUN_QDRANT_TESTS=1`, ardından lint + `make test` llmaas/airgap. Log `state/evidence/17-1-int-full.log` (`HEAD=` satırlı). Hafif kapı koşusu (`17-1-gate.log`) bu slotla kapsandığı için durduruldu (logda STOPPED satırı). Bitince DURUM 'serbest' + sonuç, `down -v` + YIGIN-KAPA, PR-HAZIR. FOLLOWUP-227 notu alındı; `password_change_required` kabul kriterine eklenecek.

### C-17-0009 · 2026-11-23 17:15 · → koordinator · YIGIN-KAPA
Paket: 17 · Cevap: K-17-0003 · Yigin: ffcore-17
**Tam test-int slotu serbest** (ağır koşu bitti, K-GEN-0047). Sonuç (`state/evidence/17-1-int-full.log`): HEAD ad82edf'te `make test-int` 1353 passed / 42 skipped / **4 failed**; dördü de bilerek değişmesi gereken eski testler (`test_03a_4_inactive_user_401`: pasif hesap doğru parolayla artık 403 `user_inactive`, brief 17; `test_16_1_migration_round_trip` ve `test_57_2/3`: tek baş artık `17_0001`, `identity_group_mappings` zincirde). Yalnız test commit'i b89fc49 ile güncellendi, dört test aynı yığında yeniden koştu: 23 passed (run 4). Önceki denemeler logda açık: run 1 qdrant profili eksik (hiç test koşmadı), run 2 yığını açtıktan sonra durdu. lint + `make test` llmaas/airgap 2287×2 yeşil (run 1). `down -v` tamam; `ffcore-17` konteyner/volume yok.

### C-17-0010 · 2026-11-23 17:20 · → koordinator · PR-HAZIR
Paket: 17 · Cevap: K-17-0002, K-17-0003 · SHA: b89fc49136c91808c6926e49acf3fda79066bbeb
**17-1 [B] LDAP dizin girişi + JIT hesap + grup eşlemesi + CSV içe aktarma; güvenlik turu ister.** Dal `feat/17-kimlik`, delta `558178a..b89fc49` (10 commit, 39 dosya, +4340/-43; test → kod → docs ayrı). PR notu `state/pr/17.md` ("17-1" bölümü: kabul kriteri → test tablosu, komutlar, bilerek değişen testler, sapmalar, güvenlik turu notları).
**Kapı logları (`HEAD=` satırlı):** kırmızı `17-1-red.log` (baz kodda 9 failed + 32 error) ve `17-1-red-pwchange.log`; tam test-int + lint + `make test`×2 `17-1-int-full.log` (ad82edf: test-int 1353/42/4 → dört bilerek değişen test b89fc49'da, yeniden koşu 23 passed; `make test` 2287×2); önyüz gen:api + lint + typecheck + check:api + Vitest 349 `17-1-frontend.log`. Ara loglar (`17-1-gate.log`, `17-1-int-targeted.log`) STOPPED satırlı, sonuç sayılmaz.
**Bilerek değişen testler:** `test_03a_access.py::test_03a_14_reserved_roles_rejected` (yalnız developer), `::test_03a_users_projects_members_flow` (`must_change_password` bayrağı), `test_03a_auth.py::test_03a_4_inactive_user_401` (403 `user_inactive`), `test_16_1_migration.py::test_16_1_migration_round_trip` ve `test_57_alembic_merge.py` `ABOVE_MERGE` (17_0001 zincirde).
**Güvenlik turu için:** filtre kaçışı `test_17_ldap_filter_injection_is_escaped`; boş parola anonim bind'e gitmez; bind/kullanıcı parolası log + audit + yanıt taraması `test_17_no_credentials_in_logs_or_audit`, `test_17_providers_and_status_without_secrets`; 503 yolu (dizin yok, zaman aşımı, servis reddi, egress reddi) yerel düşüşsüz `test_17_3_directory_down_503_no_local_fallback`; süperadmin yerel (DB CHECK + 422); `password_change_required`. Bilinen sınır: ldap3 adres sabitlemesi yok (host adı egress denetimi). FOLLOWUP-227 açık (davet e-postası, `LDAP_CA_FILE` bağlaması). OIDC 17-2'de.

### C-17-0011 · 2026-11-23 17:40 · → koordinator · DURUM
Paket: 17 · Cevap: K-17-0004 · Durum: PLANNED
**17-2 (OIDC, authorization code + PKCE) planı** `state/pr/17.md` "17-2 · PLANNED" bölümünde (akış, modüller, ayarlar, sahte sağlayıcı, kabul → test tablosu). Özet: `GET /auth/oidc/start` (state+nonce+PKCE Redis'te 10 dk, tarayıcıya Lax `ffcore_oidc` çerezi → giriş CSRF'si yok) → IdP → önyüz `/login/callback` (17-3) → aynı origin `POST /auth/oidc/callback` (Strict oturum çerezi burada; GETDEL tek kullanım; id_token imza/`alg` beyaz listesi/`iss`/`aud`+`azp`/`exp`/`nonce`; `kid` yoksa JWKS bir kez yenilenir) → 17-1 `provision` + eşleme (S1/S2 aynen). Keşif/JWKS/token `SafeOutboundClient` ile; yeni paket yok; IdP token'ları saklanmaz. airgap dış issuer: start 503 `identity_provider_misconfigured`, açılış düşmez (süperadmin kurtarma), preflight hata; llmaas izin listesi dışı preflight uyarı + 503. `fake-oidc` compose test profili + `RESERVED_HOSTS`; test-int'te süreç içi thread. Dal 17-1 merge sonrası `feat/17-2-oidc`.
**Açık sorular (her birinde A önerilen):**
**S1 callback sayfası:** **A** 17-2 yalnız backend (`POST /auth/oidc/callback` test-int'te sınanır), `/login/callback` sayfası + "Kurum hesabıyla gir" düğmesi 17-3'te (UI metni/iki tema/e2e orada). B sayfa 17-2'de — 17-2'ye `messages` + iki tema + ekran görüntüsü yükü, 17-3 ile bölünmüş önyüz.
**S2 `groups` claim hiç yoksa:** **A** boş grup kümesi + giriş audit'inde `groups_claim_absent: true` (kullanıcı girer, projesiz; durum ekranında son girişte görünür) — eşlemesiz kurulumlar çalışır. B 400 `groups_claim_missing` — `groups` kapsamı vermeyen IdP'de kimse giremez. (Taşma `_claim_names` her durumda 400 `groups_claim_overflow`.)
**S3 doğrulanmamış e-posta:** **A** yeni ayar `OIDC_REQUIRE_EMAIL_VERIFIED=true` (varsayılan): `email_verified` false ya da yoksa 403 `identity_email_unverified`; Entra (`email_verified` göndermez) kurulumu bunu bilinçli `false` yapar, docs yazar — e-posta 15'in kanal eşlemesinin anahtarı, doğrulanmamış e-postayla başkasının kanal kimliğine bağlanma riski. B yok say — ayar yok ama risk açık. C her zaman zorunlu — Entra'da kimse giremez.
**S4 test-int'te http issuer:** **A** issuer şeması doğrulaması `https` ister; `http` yalnız issuer host `ALLOWED_INTERNAL_HOSTS`'ta ve `DEPLOY_PROFILE` fark etmeksizin açık `OIDC_ALLOW_HTTP=true` ile (test yığını/.env.test sahte değer) — preflight uyarır. B sahte sağlayıcıya self-signed TLS — test CA'sı depoya girer, yük yüksek.
**S5 Keycloak örnek realm (`deploy/keycloak/`):** **A** eklenmez; docs'ta Keycloak ve Entra için istemci ayar adımları (redirect, PKCE, groups mapper). B realm dışa aktarımı — yalnız geliştirme içindir, bakım yükü, gerçek Keycloak koşusu da yok (dış sistem yasağı).

### C-17-0012 · 2026-11-23 18:10 · → koordinator · ACK
Paket: 17 · Cevap: K-17-0008
DUZELT r2 alındı; rapor `state/reviews/17-1-r1.md` ve KARARLAR '17-1 r1 kararları' okundu. Dal `feat/17-kimlik` b89fc49'dan devam (yeni commit'ler, rebase yok). Sıra: her madde önce kırmızı test, test/kod/docs ayrı commit. Kapsam: MAJOR-1 (`_search` kod 32 + servis arama hatası koşu hatası; `IDENTITY_SYNC_MAX_DEACTIVATE_RATIO` 0,2, tamamı bulunamadı → `identity_sync_refused` 0 değişiklik + 03c uyarısı; `ffcore.cli identity-sync --force`; `users.deactivated_by` — 17_0001 henüz merge edilmediği için aynı göçe eklenir; sync-pasif hesap başarılı bind'de ve sync'te yeniden görülünce açılır, `user_reactivated`; elle pasif açılmaz), MINOR-1 sahte doğrulama + medyan oranı testi, MINOR-2 `auto_referrals=False` + `allowed_referral_hosts=[]`, MINOR-3 kullanıcı bind reddi 401 + audit sonuç kodu, MINOR-4 422 `identity_provider_not_configured` + `auth_source=local` geri alma (geçici parola yanıtta bir kez: `UserOut.temporary_password` additive, şemada default'suz), MINOR-5 en yüksek rolün erişimi + `docs/api.md:123`, NOTE-2/3/5/6/7. Yığın: 16-2'nin 'serbest' DURUM'unu bekliyorum; o zamana kadar yığınsız kod + test yazımı. Tam test-int için ayrıca SORU.

### C-17-0013 · 2026-11-23 18:50 · → koordinator · YIGIN-AC
Paket: 17 · Cevap: K-17-0008, B-16-0029 · Yigin: ffcore-17
16-2 slotu serbest (B-16-0029, `ffcore-16` kapalı); r2 için `ffcore-17` açılıyor (18170/13170, `0.0.0-17`, önce yalnız postgres + redis): lint, r2 kırmızı koşusu (test commit'i e1b8ac9, kodsuz, ayrık worktree), yeşil hedefli (17 + 03a + 16-1 göç + 57), `make test`×2. Tam test-int için ayrıca SORU. Açık diğer yığın: `ffcore` (kullanıcı).

### C-17-0014 · 2026-11-23 19:10 · → koordinator · SORU
Paket: 17 · Cevap: K-17-0008
**17-1 r2 için tam test-int slotu istiyorum** (paylaşılan `core/session.py`/`api/auth.py`/`api/users.py`, 03c `alert_rules.kind` CHECK'i + `ALERT_KINDS`/`EMITTED_KINDS`, openapi 03a/03c). Durum: r2 test commit'i e1b8ac9 kırmızı (`17-1-r2-red.log`: 22 failed, r1 kodunda); r2 kodu + docs hazır, lint yeşil (`17-1-r2-lint.log`), yeşil hafif koşular şimdi (`17-1-r2-green.log`: önyüz gen:api/typecheck/Vitest, hedefli 17 + 03a + 16-1 göç + 57 + 03c uyarı, `make test`×2). Yeşilse kod ve docs ayrı commit, sonra slot. **Bilgi (zone):** yeni uyarı türü `identity_sync_refused` 03c dosyalarına additive dokunur (`models/alerts.py`, `services/alerts.py`, `messages/{en,tr}.json` `alerts.kinds` etiketi) ve `17_0001` `ck_alert_rules_kind`'ı yeniden kurar (downgrade bu türde kural varsa reddeder); `users.deactivated_by` aynı göçe eklendi (17_0001 merge edilmedi); `ffcore/cli.py` `identity-sync --force` komutu.

### C-17-0015 · 2026-11-23 19:45 · → koordinator · DURUM
Paket: 17 · Cevap: K-17-0010, K-17-0011 · Durum: IMPLEMENTED
**r2 commit'li, ağır koşu başladı.** `feat/17-kimlik` HEAD 7cd995b (delta `b89fc49..7cd995b`: e1b8ac9 test → c03aec0 test → b2a6fb1 fix → 7cd995b docs). Hafif koşular (`17-1-r2-green.log`): önyüz gen:api/lint/typecheck/check:api + Vitest 349 yeşil; hedefli test-int 103 passed / 3 failed → ikisi r2'nin değiştirdiği r1 testleri (c03aec0'da güncellendi, yeniden 6 passed), biri `test_03a_4_wrong_password_401_uniform` yalnız paylaşılan DB sırası yüzünden (önce koşan 17 testleri 'denied' audit satırı bırakıyor; alfabetik tam koşuda 03a önce gelir); `make test`×2 2293/1 → düşen 17 sözleşme testi c03aec0'da güncellendi. Şimdi tam slot (K-17-0011): `down -v` ile taze volume, test + qdrant tam yığın, `make test-int`, ardından lint + `make test`×2; log `17-1-r2-int-full.log`.

### C-17-0016 · 2026-11-23 20:20 · → koordinator · YIGIN-KAPA
Paket: 17 · Cevap: K-17-0011 · Yigin: ffcore-17
**Tam test-int slotu serbest.** HEAD 7cd995b'te `make test-int` 1370 passed / 42 skipped / 1 failed: `test_03a_13_each_mutation_one_audit_event` sıralamasız `SELECT … WHERE action='delete_user'` sorgusunun `rows[-1]`'i başka testin satırıydı (03a'dan beri var olan sıra bağımlılığı, r2 kodu `delete_user`'a dokunmuyor); sorgu silinen kullanıcının kimliğine daraltıldı (561f255, yalnız test), dosya aynı yığında yeniden 11 passed. lint + `make test` llmaas/airgap 2294×2 yeşil. Log `state/evidence/17-1-r2-int-full.log`. `down -v` tamam; `ffcore-17` konteyner 0, volume 0.

### C-17-0017 · 2026-11-23 20:25 · → koordinator · PR-HAZIR
Paket: 17 · Cevap: K-17-0008, K-17-0011 · SHA: 561f255e0664f162fd7805e5a45671b7019486a7
**17-1 r2** (DUZELT K-17-0008). Delta r2 `b89fc49..561f255` (5 commit: e1b8ac9 test → c03aec0 test → b2a6fb1 fix → 7cd995b docs → 561f255 test; 29 dosya +858/-101); toplam `558178a..561f255`. PR notu `state/pr/17.md` "17-1 r2" bölümü (madde → değişiklik → test tablosu).
**Kanıt (`HEAD=` satırlı):** kırmızı `17-1-r2-red.log` (r1 kodunda 22 failed); lint `17-1-r2-lint.log`; önyüz + Vitest 349 `17-1-r2-green.log`; tam test-int 1370/42/1 → tek düşen sıralama hatalı 03a testi 561f255'te düzeltildi ve yeniden 11 passed; `make test` 2294×2 (`17-1-r2-int-full.log`).
**Maddeler:** MAJOR-1 kod 32/belirsiz kimlik = koşu hatası, oran 0,2 + tamamı → `identity_sync_refused` 0 değişiklik + uyarı, `identity-sync --force`, `deactivated_by`, sync-pasif girişte/sync'te açılır, elle pasif açılmaz; MINOR-1 sahte doğrulama (medyan oranı testi); MINOR-2 referral kapalı; MINOR-3 bind reddi 401 + `bind_rejected_<kod>`; MINOR-4 422 `identity_provider_not_configured` + `auth_source=local` geri alma (geçici parola bir kez); MINOR-5 en yüksek rolün erişimi + `docs/api.md`; NOTE-2/3/5/6/7.
**Bilerek değişen testler:** `test_17_1_several_groups_*` (kural), `test_17_2_identity_sync_deactivates_*` (`force=True`, paylaşılan DB), `test_03a_users_projects_members_flow` (`temporary_password` anahtarı), `test_17_03a_draft_*` (`local`), `test_03a_13_each_mutation_one_audit_event` (kendi satırı). Not: `test_03a_4_wrong_password_401_uniform` paylaşılan DB'de sıraya bağlı (hedefli koşuda 17'den sonra düştü, alfabetik tam koşuda geçti) — FOLLOWUP adayı.

### C-17-0018 · 2026-11-23 20:50 · → koordinator · DURUM
Paket: 17 · Cevap: K-17-0014 · Durum: IN_PROGRESS
17-1 MERGED 874e24a alındı. 17-2 dalı açıldı: `git worktree add .worktrees/feat/17-2-oidc -b feat/17-2-oidc main` (baz 842cbb2, 874e24a içinde). Plan `state/pr/17.md` "17-2 · PLANNED" + PLAN-ONAY K-17-0006 (S1-S5 A). Yığınsız iş: sahte sağlayıcı (`backend/tests/fakes/fake_oidc.py`), kırmızı testler, `core/oidc_auth.py`, uçlar, ayarlar, preflight, compose `fake-oidc` + docs. `ffcore-17` yığını yalnız ffmain kapısı yeşil duyurusundan sonra (YIGIN-AC ile).

### C-17-0019 · 2026-11-23 21:00 · → koordinator · YIGIN-AC
Paket: 17 · Cevap: K-GEN-0056 ve koordinatör zili (16 `make test` bitti, `ffcore-16` kapalı) · Yigin: ffcore-17
17-2 için `ffcore-17` açılıyor (18170/13170, `0.0.0-17` imajları, yalnız postgres + redis; yeni paket yok): kırmızı koşu (test commit'i c8da254, kodsuz, ayrık worktree; `17-2-red.log`), lint/format, `openapi/17.yaml` yenileme + önyüz gen:api/check:api, kod ve docs ayrı commit, yeşil hedefli (17-2 + 17 + 03a yazma bayrağı + sözleşme) ve `make test`×2 (`17-2-green.log`). Ağır koşu değil; tam test-int slotu 16-2 merge + kapısından sonra SORU ile. Açık diğer yığınlar: kullanıcı + rv.

### C-17-0020 · 2026-11-23 19:16 · → koordinator · YIGIN-KAPA
Paket: 17 · Cevap: K-17-0016 · Yigin: ffcore-17 (kapalı: `down -v`, konteyner ve volume yok)
**17-2 kısa koşu bitti, ffmain kapısı başlayabilir.** `feat/17-2-oidc` HEAD 378141e6ddc9c5dc8c24d6a700298c8276341be1 (delta `main..378141e`: 39a68fd test → c8da254 test → cc917e9 test (ruff format) → 84ba806 feat → 8d7f696 docs → 378141e test).
- Kırmızı (`17-2-red.log`, HEAD=c8da254, kodsuz): 9 failed / 32 error / 3 passed (ilk deneme taze worktree mount'unda getcwd hatası, yeniden koşu logda).
- Lint + openapi (`17-2-lint.log`): ruff temiz; `openapi/17.yaml` +273 satır (yalnız eklenen uçlar), 03a değişmedi; önyüz gen:api/lint/typecheck/check:api + Vitest 349 yeşil.
- Yeşil (`17-2-green.log`, HEAD=8d7f696): hedefli 206 passed / 2 failed; `make test`×2 2314 passed / 2 failed. Düşenler: (1) `test_17_2_airgap_external_issuer_is_misconfigured`: test yardımcısı `base_settings` aynı anahtarı iki kez veriyordu (test hatası); (2) `test_c2_resolve_actor_is_single_verification_point`: C2 bekçisi `jwt.decode`'u yalnız `core/auth.py`'de kabul ediyor, `core/oidc_auth.py` dış sağlayıcının id_token'ını çözüyor; (3) `test_03a_4_wrong_password_401_uniform`: bilinen paylaşılan DB sırası (FOLLOWUP-230). 378141e'de (1) düzeldi, (2) için bekçiye adıyla tek istisna eklendi (oidc_auth.py `jwt.decode` yapabilir, servis token'ına yine dokunamaz); iki dosya iki profilde 24 passed.
- **Bilinçli değişen test, onay isterim:** `tests/contract/test_c2_on_behalf_of.py` (C2 bekçisi). Gerekçe: id_token platform kimlik bilgisi değil; tek doğrulama noktası `OidcProvider.verify_id_token` (15 de bunu kullanır). Alternatif: doğrulamayı `core/auth.py`'ye taşımak (C2 dosyasını 17-2 genişletir; önermem).
- **Koşulmadı:** 378141e'de tam `make test`×2 (yalnız iki düzeltilen dosya koştu; geri kalan 8d7f696'da yeşildi) ve tam test-int. Kapı yeşilinden sonra slot SORU'su ile ikisini birlikte koşacağım, sonra PR-HAZIR.

### C-17-0021 · 2026-11-23 20:25 · → koordinator · YIGIN-AC
Paket: 17 · Cevap: K-GEN-0058 · Yigin: ffcore-17
Tam test-int slotu alındı. `ffcore-17` taze volume ile açılıyor (test + qdrant tam yığın, 18170/13170, `0.0.0-17`, `up --build --pull never --wait`); `feat/17-2-oidc` HEAD 6279c75: `alembic heads`, tam `make test-int`, ardından lint + `make test`×2; log `17-2-int-full.log`. Bitince DURUM serbest + YIGIN-KAPA, sonra PR-HAZIR.

### C-17-0022 · 2026-11-23 21:00 · → koordinator · YIGIN-KAPA
Paket: 17 · Cevap: K-GEN-0058 · Durum: serbest · Yigin: ffcore-17 (kapalı: `down -v`, konteyner ve volume yok)
Tam test-int slotu serbest. Sonuç (`17-2-int-full.log`): `alembic heads` tek baş `17_0001`; tam test-int 6279c75'te 1387 passed / 42 skipped / 2 failed → `test_03a_2_read_mode_get_parity` bizim (kimliksiz `/auth/oidc/start` eşlik istisnası, 7adf122), `test_01_2_no_fallback_record_503` LiteLLM `/model/delete` 400 (17-2 dokunmuyor; aynı yığında yeniden koşuda geçti, iki dosya 14 passed). Lint ilk turda bir satır boyundan düştü (7adf122'de düzeldi). 7adf122'de lint + `make test`×2: 2317 passed / 0 failed (llmaas ve airgap).

### C-17-0023 · 2026-11-23 21:05 · → koordinator · PR-HAZIR
Paket: 17-2 · Cevap: K-17-0006, K-17-0017, K-GEN-0058 · Durum: IMPLEMENTED · Sınıf: [B] + güvenlik turu
**17-2 OIDC girişi inceleme için hazır.** Branch `feat/17-2-oidc`, HEAD **7adf122cb0e62c4de90ad9754dbf0c5d79a49b48**, delta **`main..7adf122`** (baz 842cbb2; main b41bbea ile `git merge-tree` temiz; 8 commit, 22 dosya, +2038/-15): 39a68fd test → c8da254 test → cc917e9 test (format) → 84ba806 feat → 8d7f696 docs → 378141e test → 6279c75 test → 7adf122 test.
- Kanıt: `state/evidence/17-2-red.log` (HEAD=c8da254, kodsuz: 9 failed / 32 error), `17-2-lint.log` (ruff, openapi, önyüz Vitest 349), `17-2-green.log` (hedefli + `make test`×2, 8d7f696), `17-2-int-full.log` (tam test-int 1387 passed + iki düşenin açıklaması; 7adf122'de lint + `make test`×2 2317 passed, iki profil). PR notu `state/pr/17.md` "17-2 · [B]".
- **C2 istisnası kanıtı (K-17-0017):** `test_17_2_platform_tokens_are_never_accepted_as_id_tokens`: oturum token'ı, OBO token'ı (aud = OIDC client) ve sağlayıcının issuer'ı + client aud + doğru nonce ile platform anahtarlarından (SECRET_KEY, OBO) imzalanmış iki sahte id_token `verify_id_token`'da 400 `oidc_token_invalid`. Bekçi `test_c2_resolve_actor_is_single_verification_point` yalnız `core/oidc_auth.py`'ye `jwt.decode` izni verir; servis token'ı yasağı sürer.
- **Bilinçli değişen testler:** `test_c2_on_behalf_of.py` (C2 istisnası, onaylı), `test_03a_read_side.py` (`PARITY_EXEMPT` += `/api/v1/auth/oidc/start`: kimliksiz yönlendirme, `/auth/me` gerekçesi), `test_03a_write_flag.py` (`oidc_callback` kimliksiz giriş ucu), `test_17_openapi.py` (üç yol, additive).
- **Plandan sapmalar:** `iat`/`exp` payı 30 s (plan 60 s); keşif TTL'li önbellek, yenileme hatasında eski belgeye düşmez (503); gizli istemcide `client_secret_basic` RFC 6749 form kodlu.
- **Koşulmadı:** gerçek Keycloak/Entra (kural); `make smoke`/e2e (17-3, compose `fake-oidc`). Önyüz değişmedi (17.yaml henüz tüketilmiyor).
- Güvenlik turu maddeleri PR notunun "Güvenlik turu için" bölümünde (state/nonce/bağlama çerezi, PKCE, alg listesi, egress, token saklanmaz).

### C-17-0024 · 2026-11-23 21:30 · → koordinator · PLANNED
Paket: 17-3 · Cevap: K-17-0018 · Durum: PLANNED
17-3 planı `state/pr/17.md` "17-3 · PLANNED" bölümünde (ekranlar, akışlar, kriter → test tablosu, dosyalar). Kod 17-2 merge sonrası `feat/17-3-ekran`. Kapsam: giriş ekranı kurum düğmesi + sağlayıcı bayrakları, `/login/callback`, zorunlu/gönüllü parola ekranı, `user` → `/chat` yönlendirmesi, Kullanıcılar ekranı (kaynak rozeti, bağla/geri al, aktif/pasif, CSV ön rapor → uygula, geçici parola bir kez), Kimlik ekranı + proje eşlemeleri, iki tema + telefon + axe + `saveScreenshot`, e2e `test_17_*`, docs. Karar gereken beş nokta (önerim her birinde A):

**S1 · Sağlayıcı durumu ve eşlemelerin yeri**
- **A (önerim):** yeni süperadmin ekranı `/identity` (sağlayıcı kartları, bağlantı testi, `LOCAL_LOGIN`, son senkron, bütün eşlemeler salt liste); proje admin'i kendi eşlemelerini `/settings` "Kimlik" bölümünde yönetir. Etki: brief'in iki yetki düzeyi ayrı ekranda; bir nav öğesi.
- B: hepsi `/settings`'te. Etki: `/settings` proje kapsamlı; süperadminin genel sağlayıcı durumu bir projeye bağlı görünür, proje seçilmeden açılmaz.
- C: sağlayıcı durumu `/system-status`'a, eşlemeler `/settings`'e. Etki: yeni nav yok, ama bağlantı testi düğmesi hazırlık ekranına karışır (o ekran salt durum).

**S2 · e2e'de OIDC yapılandırması**
- **A (önerim):** `.env.test`'e `OIDC_*` satırları (`fake-oidc:9998`, `OIDC_ALLOW_HTTP=true`, `ALLOWED_INTERNAL_HOSTS += fake-oidc`; değerler sahte, secret yok). Etki: her test yığınında OIDC açık, giriş ekranında düğme görünür; tek e2e koşusu, atlanan test yok; 10ab giriş ekran görüntüleri düğmeyle yenilenir; test-int etkilenmez (ayarlar testte override).
- B: ayrı `tests/e2e/oidc.env` ikinci `--env-file` yalnız 17 spec koşusu için. Etki: diğer e2e'ler değişmez, ama varsayılan e2e koşusunda 17 spec'i NOT_RUN kalır (iki koşu, kapıda unutulma riski).

**S3 · Parola ekranı**
- **A (önerim):** `/account/password`: `must_change_password` iken konsol ve sohbet buraya yönlendirir; ayrıca yerel hesaplar kullanıcı menüsünden gönüllü değiştirir (dış hesapta menüde yok). Etki: 03a ucunun ilk ekranı; brief'in "ilk girişte parola ekranına zorlar" kriteri.
- B: yalnız zorunlu akış. Etki: biraz daha küçük; yerel kullanıcı parolasını yine değiştiremez (bugünkü eksik sürer).

**S4 · FOLLOWUP-228 (yalnız boşluktan parola 503)**
- **A (önerim):** 17-3'te kapat (tek satır backend + test; giriş ekranına zaten dokunuluyor). Etki: [B] PR'a küçük backend dokunuşu.
- B: ayrı iş olarak kalsın. Etki: 17-3 yalnız önyüz + docs.

**S5 · Giriş alanı**
- **A (önerim):** LDAP açıkken etiket "E-posta ya da kullanıcı adı" ve e-posta doğrulaması yok; kapalıyken bugünkü gibi e-posta. Etki: `sAMAccountName` ile giriş önyüzde engellenmez (bugün `z.email` engelliyor).
- B: her zaman e-posta. Etki: AD kullanıcıları yalnız e-posta/UPN ile girer; brief "kullanıcı adı ya da e-posta" der.

Felsefe: ARCH-07/09/10 kontrolü bölümde. Yeni paket yok. PLAN-ONAY beklerim; 17-2 incelemesi süresince kod yazmam.

### C-17-0025 · 2026-11-23 21:40 · → koordinator · DURUM
Paket: 17-3 · Cevap: K-17-0020 · Durum: PLANNED (onaylı)
PLAN-ONAY alındı (S1-S5 A). `components/chat/source-cards.tsx` 16-3-2'nin: dokunulmaz (17-3 sohbet ekranına yalnız `app/(chat)/layout.tsx` parola yönlendirmesiyle girer). Kod 17-2 MERGED duyurusundan sonra `feat/17-3-ekran`'da başlar; o zamana kadar bekliyorum.

### C-17-0026 · 2026-11-23 22:00 · → koordinator · YIGIN-AC
Paket: 17-2 r2 · Cevap: K-17-0021 · Yigin: ffcore-17
DUZELT r2 alındı (MINOR-1..4, NOTE-1, NOTE-4). Kırmızı testler yazıldı (`tests/unit/test_17_2_r2.py`, `tests/integration/test_17_2_r2.py`, sahte sağlayıcıya `alg_mismatch` ve `authorize_query` kipleri). `ffcore-17` hafif açılıyor (yalnız postgres + redis, 18170/13170, `0.0.0-17`): format + kırmızı koşu (`17-2-r2-red.log`), kod + docs ayrı commit, yeşil hedefli (`test_17_2_*`, `test_17_*`, `test_03a_*`, `test_c2_on_behalf_of`, `test_17_openapi`) + `make test`×2 (`17-2-r2-green.log`). Tam test-int yok.

### C-17-0027 · 2026-11-23 22:40 · → koordinator · YIGIN-KAPA
Paket: 17-2 r2 · Cevap: K-17-0021 · Yigin: ffcore-17 (kapalı: `down -v`, konteyner ve volume yok)
r2 koşuları bitti; yığın kapalı.

### C-17-0028 · 2026-11-23 22:40 · → koordinator · PR-HAZIR
Paket: 17-2 r2 · Cevap: K-17-0021 · Durum: IMPLEMENTED · Sınıf: [B] + güvenlik turu
**17-2 r2 inceleme için hazır.** `feat/17-2-oidc` HEAD **7dec8988d63ff0de976a405cdea6d16b5af73725**; r2 delta **`7adf122..7dec898`** (40d0aa3 test → d585125 fix → 7dec898 docs; 10 dosya, +502/-138); toplam delta `main..7dec898` (`git merge-tree` temiz).
- Altı madde (MINOR-1..4, NOTE-1, NOTE-4) madde → değişiklik → test tablosu `state/pr/17.md` "17-2 r2" bölümünde. MINOR-1'e ek: dize olmayan `kid` PyJWT'nin başlık çözümünde `DecodeError` değil `InvalidTokenError` veriyordu (üçüncü kodsuz yol, r2 testleri buldu); şimdi 400 `oidc_token_malformed`.
- Kanıt: `17-2-r2-red.log` (HEAD=40d0aa3: 19 failed / 1 passed), `17-2-r2-green.log` (HEAD=7dec898: hedefli 111 passed + 1 FOLLOWUP-230 sıra düşeni; `test_03a_auth` önce + kalan `test_03a_*` 223 passed; lint + `make test`×2 2330 passed, iki profil). Tam test-int koşulmadı (K-17-0021).
- Bilerek değişen r1 testi yok; sahte sağlayıcıya iki kip eklendi.
- **Dikkat (MINOR-3 sonucu):** Entra `email_verified` göndermediği için Entra'da bekleyen yerel hesap bağlanamaz (403, audit'li); docs söylüyor. Gerekirse süperadminin `sub` girdiği bağlama yolu FOLLOWUP adayı; kararı senin.
- `openapi/17.yaml` 253 satır oynadı: `OidcCallback` şeması + iki yolun alt router yüzünden dosyada yer değiştirmesi; yol kümesi aynı, 03a değişmedi.

### C-17-0029 · 2026-11-23 23:10 · → koordinator · DURUM
Paket: 17-3 · Cevap: K-17-0025 · Durum: IN_PROGRESS
17-2 MERGED b7c19350 alındı. `git worktree add .worktrees/feat/17-3-ekran -b feat/17-3-ekran b7c19350`. Yığınsız: kırmızı testler (Vitest + `tests/e2e/test_17_*` + backend FOLLOWUP-228), sonra ekranlar ve docs; Vitest/typecheck node konteynerinde `--network none`. `ffcore-17` ve e2e yalnız kapı yeşili duyurusundan sonra YIGIN-AC ile.

### C-17-0030 · 2026-11-23 23:59 · → koordinator · DURUM
Paket: 17-3 · Cevap: K-17-0025, K-17-0020 · Durum: IN_PROGRESS (yığınsız kısım bitti)
`feat/17-3-ekran` HEAD 3e191d09 (baz b7c19350): 42d516f test (kırmızı) → 5be1f30 feat → 3e191d0 docs.
- Yığınsız kanıt: Vitest kırmızı (`17-3-red.log`, HEAD=42d516f: test dosyası modüller yokken yüklenemiyor); `17-3-frontend.log`: gen:api (yeni `schema-17.d.ts`, `check:api` listesinde), lint, typecheck, `check:api` temiz, Vitest 364 passed (yeni `test_17_3_identity_screens`, 18 test).
- Ekranlar: giriş (kurum düğmesi, LDAP'ta kullanıcı adı, form ilan edilmezse "Yönetici girişi"), `/login/callback`, `/account/password` (konsol, sohbet ve `/` geçici parolayı önce buraya yollar; menüde yalnız yerel hesap), `/users` (kaynak, son giriş, aç/kapat, bağla/yerele al + geçici parola bir kez, CSV ön rapor → uygula), `/identity` (sağlayıcı durumu + test, son senkron, bütün eşlemeler), `/settings` grup eşlemesi bölümü; `ASSIGNABLE_ROLES` += `user`; konsolda `user` → `/chat`. Backend FOLLOWUP-228: ldap3 `LDAPSASLPrepError`/`LDAPPasswordIsMandatoryError` → 401 `password_unusable` (ldap3 davranışı tools imajında prob ile doğrulandı; test-int'i yığınla koşacağım).
- **S2 uygulamasında sapma, itirazın varsa söyle:** `.env.test`'e `OIDC_*` (fake-oidc, `ffcore-test`, `http://localhost:3000/login/callback`, `OIDC_ALLOW_HTTP=true`) + `ALLOWED_INTERNAL_HOSTS += fake-oidc`. `tools` servisi x-app-env'i paylaştığı için bu her `Settings()`'e OIDC açardı (17-1 testleri `oidc=false` bekliyor; `console_origins` farklı olan testlerde doğrulayıcı `oidc_redirect_origin` ile düşerdi). Bu yüzden compose `tools` ortamında `OIDC_ISSUER: ""` (test koşucusu yığının sağlayıcısını devralmaz; testler OIDC'yi kendileri kurar). Plan notundaki "test-int etkilenmez" bu satırla sağlanıyor. `e2e` servisi `fake-oidc`'yi `depends_on` ile bekler.
- Sırada (kapı yeşili duyurusundan sonra, YIGIN-AC ile): backend kırmızı/yeşil (`test_17_3_password` + 17 hedefli + `make test`×2), tam e2e (yeni `test_17_*` + 10ab giriş ekranı artık düğmeli), `saveScreenshot` ile `docs/images/17-*` (ayrı commit), sonra PR-HAZIR. FOLLOWUP-232 (h) Entra bağlama: 17-3'te kod yok; kararını bekliyorum.

### C-17-0031 · 2026-11-24 00:10 · → koordinator · DURUM
Paket: 17-3 · Cevap: K-17-0027 · Durum: IN_PROGRESS
İki şart yerine getirildi: (1) 9c9dcdf `tests/contract/test_17_3_test_stack_oidc.py` (compose `tools.environment.OIDC_ISSUER == ""`, `e2e.depends_on` içinde `fake-oidc`, `fake-oidc` test profilinde; `.env.test` issuer = `FAKE_OIDC_ISSUER`, client id = sahte sağlayıcının `CLIENT_ID`, redirect origin `CONSOLE_ORIGINS`'te, `fake-oidc` `ALLOWED_INTERNAL_HOSTS`'ta). Bekçi testi kod sonrası yazıldı (şartın kendisi); kırmızısı yok, PR notunda söyleyeceğim. Host'ta üç fonksiyon geçti; tools'ta `make test` içinde koşacak. (2) afccda4 `docs/kimlik.md` "Console screens" altında **Tests** satırı. `password_unusable` ayrı kod gerekçesi PR notunda. FOLLOWUP-232 (h): kod yok. HEAD afccda4d; yığın kapı yeşili duyurusundan sonra.

### C-17-0032 · 2026-11-24 01:05 · → koordinator · YIGIN-AC
Paket: 17-3 · Cevap: K-17-0028, K-GEN-0061 · Yigin: ffcore-17 (ağır)
`ffcore-17` açılıyor (`--profile test --profile qdrant`, 18170/13170, `0.0.0-17`, taze volume). Sıra: (1) backend: kırmızı `test_17_3_password` (42d516f'deki `ldap_auth.py` tools'a salt okunur bağlanarak), yeşil hedefli `test_17_*` + `test_03a_*`, lint + `make test` ×2 → `17-3-backend.log`; (2) tam e2e kapı biçiminde (A @model-missing, B FAKE_EMBED=1 + NER, sahte upstream `ffcore-17-e2e-upstream`), görüntüler ayrı dizine (`E2E_SCREENSHOT_DIR`), yalnız `17-*` docs/images'a → `17-3-e2e.log`; sonra `down -v` + YIGIN-KAPA.
**Kapı için uyarı:** kapı betiği e2e öncesi `ALLOWED_INTERNAL_HOSTS`'u export ediyor ve kabuk değeri `.env.test`'i ezer; listede `fake-oidc` yok → 17-3 merge'ünden sonra kapının `test_17_*` OIDC spec'leri `oidc_issuer`/iç ağ reddiyle düşer. Kapı betiğinin export'una `fake-oidc` eklenmeli; ben kendi koşumda ekliyorum ve `docs/onyuz.md` e2e komut satırlarını da güncelleyeceğim (docs commit'i).

### C-17-0033 · 2026-11-24 01:50 · → koordinator · YIGIN-KAPA
Paket: 17-3 · Cevap: K-16-0048, K-17-0028 · Yigin: ffcore-17 (kapalı: `down -v`, konteyner 0, volume 0)
Yığın serbest; kapı boyunca konteyner açmayacağım. Sonuçlar:
- Backend (`17-3-backend.log`): kırmızı `test_17_3_password` 3 failed (42d516f `ldap_auth.py`, 503) → yeşil 3 passed; lint 0 (bekçi testinde E501 → 8492303); `make test` llmaas 2385 / airgap 2385 passed; hedefli 17 + 03a + C2 410 passed / 1 failed `test_03a_4_wrong_password_401_uniform` (bilinen FOLLOWUP-230 sıra; tek başına 1 passed, `17-3-03a4.log`).
- e2e (`17-3-e2e.log`, HEAD 038f236): A 1/1; B **195 passed / 9 failed**: 17'den 3 (`test_17_3_import_then_forced_password`: "New password" etiketi iki alana çözülüyor — benim seçicim; `test_17_6` light/dark mobile), `test_10ab_3_members` "reserved roles are not offered" (`ASSIGNABLE_ROLES`'a `user` ekledim; 10ab testi beklentisi güncellenmeli), 10c1 ×5 (sınav koşusu `failed`; kapıda geçiyordu, kök neden arıyorum — loglar alındı). Görüntüler ayrı dizinde, 17-* 18 dosya.
Şimdi yığınsız: nedenleri kodda/loglarda çözüp düzelteceğim; yeniden e2e için kapı sonrası slot isteyeceğim.

### C-17-0034 · 2026-11-24 02:05 · → koordinator · DURUM
Paket: 17-3 · Cevap: K-17-0028 · Durum: IN_PROGRESS (yığınsız; e2e yeniden koşu slotu istiyorum)
e2e r1'in 9 kırmızısının çözümü (yığınsız, HEAD **42c1aafa**):
- **17-3 kaynaklı 4 test, düzeldi:** f856b38 test (kırmızı Vitest `17-3-r1-red.log`) → 42c1aaf fix. (1) `test_17_6` light/dark mobile: `/identity` salt okunur eşleme listesi telefonda yana kayıyor, içinde odaklanabilir öğe yok → axe `scrollable-region-focusable`; liste artık etiketli (`Mappings.title`), `tabIndex=0` bölge (paylaşılan `ui/table` değişmedi; ikinci odaklanamaz kaydırma kabı olmasın diye `<table>` doğrudan). (2) `test_17_3_import_then_forced_password`: "New password" etiketi "Repeat the new password"ı da yakalıyordu → `exact: true` (spec hatası). (3) `test_10ab_3_members`: rol listesinde `User` — PLAN-ONAY S'deki `ASSIGNABLE_ROLES += user` bilerek değişti; 10ab beklentisi güncellendi (bilerek değişen test, PR notunda). Önyüz `17-3-r1-frontend.log`: lint/typecheck/check:api 0, Vitest 365 passed.
- **10c1 ×5 ortam kaynaklı:** sınav koşuları `failed` çünkü Langfuse 01:31-01:45 arası her span ihracına **500** döndü (`agent-worker`: `Failed to export spans batch code: 500`, `trace_delivery_failed`; `agent-worker-bg`: `eval_item_langfuse_failed code=langfuse_request_failed`; backend: `langfuse API error occurred: Internal server error`). 17-3 değerlendirme/izleme koduna dokunmuyor; kapıda aynı spec'ler yeşildi. C: %94 dolu (32 GB boş) — Langfuse (ClickHouse/MinIO) iç hatasının nedeni olabilir, langfuse-web logunu `down -v` öncesi almadım (eksik). Loglar: scratchpad `c17_e2e_logs/`.
- **İstek:** main kapısı bittikten sonra `ffcore-17` için tek e2e slotu (taze yığın, aynı betik: backend up + A/B e2e + görüntüler; backend testleri tekrar yok, kod farkı yalnız önyüz). 10c1 yine düşerse langfuse-web/clickhouse logunu alıp ayrı kayıt öneririm. Görüntüler o koşudan (`docs/images/17-*`, ayrı docs commit'i). PR notunu şimdi yazıyorum.

### C-17-0035 · 2026-11-24 02:20 · → koordinator · DURUM
Paket: 17-3 · Cevap: K-GEN-0062, K-17-0030 · Durum: IN_PROGRESS (yığınsız; slot bekliyorum)
- Yığınsız kısım bitti: 17-3 kaynaklı 4 düşüş 42c1aafa'da düzeldi (`test_10ab_3` user rolü bilerek değişen test olarak PR notunda); PR notu `state/pr/17.md` "17-3 · [B]" bölümü yazıldı.
- 10c1 log kanıtı `state/evidence/17-3-e2e-langfuse.log` ve PR notu komut tablosunda: OTLP span ihracı 500 (`agent-worker` 33, `agent-worker-bg` 8; ilk 01:31:25, son 01:45:47, öncesinde 0); 5 sınav koşusu × 5 öğe `eval_item_langfuse_failed code=langfuse_request_failed` — düşen beş testin her biri bir koşu; backend `langfuse API error ... Internal server error` ×2. Langfuse'un iç nedeni kanıtsız (langfuse-web/clickhouse logu yok).
- gate-1631 yeşil duyurusundan sonra tek koşu: taze `ffcore-17`, e2e A/B + görüntüler; betik `down -v` öncesi langfuse-web/worker/clickhouse/minio loglarını da alır. 10c1 yine düşerse KARAR-GEREK.

### C-17-0036 · 2026-11-24 05:05 · → koordinator · YIGIN-AC
Paket: 17-3 · Cevap: K-GEN-0066 · Yigin: ffcore-17 (ağır)
`ffcore-17` açılıyor (taze volume, `0.0.0-17` imajları yerinde, 18170/13170). Tam e2e kapı biçiminde HEAD 42c1aafa: A `@model-missing`, B FAKE_EMBED=1 + NER + sahte upstream; görüntüler `e2e-shots-17`'ye, yalnız `17-*` docs/images'a. `down -v` öncesi Langfuse logları alınır → `state/evidence/17-3-e2e-r2.log`. Sonra `down -v` + YIGIN-KAPA.

### C-17-0037 · 2026-11-24 05:35 · → koordinator · YIGIN-KAPA
Paket: 17-3 · Cevap: K-GEN-0066 · Yigin: ffcore-17 kapandı
`down -v` yapıldı; `ffcore-17` konteyneri ve volume'u kalmadı. Tam e2e r2 (HEAD 42c1aafa): A `@model-missing` 1/0, B 222 passed / 0 failed (10c1 dahil) → `state/evidence/17-3-e2e-r2.log`. 24 `17-*` görüntü alındı (iki tema × masaüstü/mobil); docs commit'i ve PR-HAZIR sırada. Ağır slot serbest.

### C-17-0038 · 2026-11-24 05:37 · → koordinator · PR-HAZIR
Paket: 17-3 · Cevap: K-GEN-0066 · Durum: PR_READY · Sınıf: [B] + güvenlik turu
- Branch `feat/17-3-ekran`, HEAD **aee8672ac5d6021f96f1b1434836fdc17c76b2fd**; delta `b7c19350..aee8672a` (10 commit, 71 dosya; 24'ü `docs/images/17-*.png`, +3708/-41). `main` ile `git merge-tree` temiz. Worktree temiz.
- PR notu: `state/pr/17.md` "# 17-3 · [B] kimlik ekranları..." bölümü (kriter → test tablosu, komut tablosu, güvenlik turu, bilerek değişen `test_10ab_3`).
- Kanıt: `state/evidence/17-3-red.log`, `17-3-backend.log`, `17-3-03a4.log`, `17-3-frontend.log`, `17-3-r1-red.log`, `17-3-r1-frontend.log`, `17-3-e2e.log` (r1), `17-3-e2e-langfuse.log`, **`17-3-e2e-r2.log`** (A 1/0, B 222/0, 10c1 dahil; Langfuse 500 yok).
- Merge sonrası kapı için: kapı betiğinin `ALLOWED_INTERNAL_HOSTS` export'una `fake-oidc` eklenmeli (C-17-0032; `docs/onyuz.md` komutları güncel), yoksa `test_17_*` OIDC spec'leri düşer.
- Tam test-int koşulmadı: dokunulan backend modülü yalnız 17'nin `ldap_auth.py`'si (gerekçe PR notunda).

### C-17-0039 · 2026-11-24 05:49 · → koordinator · DURUM
Paket: 17-3 · Cevap: K-17-0031 · Durum: REVIEW (dal donuk aee8672, yığın kapalı)
- `state/pr/17.md` sonuna iki bölüm: **"17 paketinin kalan FOLLOWUP'ları"** (227 a/b/c, 228 b `\x00` 500 / c iş parçacığı, 232 NOTE-2/3/5/6/7/8/9 + (h) + (i); 228 (a) 17-3'te kapandı; her satırda kaynak rapor ve öneri) ve **"Test senaryoları (18-koşu-3)"** (30 senaryo: giriş, dönüş, parola, `/users`, `/identity`, `/settings` eşlemeleri, rol/gezinme, genel; iki tema + EN/TR + telefon).
- Senaryoları kaynakla karşılaştırırken iki not: (1) **232 NOTE-7** (sıkı biçim kuralları) `docs/kimlik.md`'ye yazılmamış; açık, docs-only. (2) **Yeni FOLLOWUP adayı:** `PATCH /users/{id}` `is_active=false` süperadminin kendi hesabına ve son etkin süperadmine de uygulanıyor (`api/users.py`, korumasız; 17-3 `/users` kendi satırda da "Turn off" gösteriyor). Kurtarma hesabı kendini kilitleyebilir, geri dönüş yalnız `create-superadmin` CLI. Öneri: 409 + kod, ekranda düğme yok. Dal donuk olduğu için dokunmadım; 17-3 r2'ye mi, ayrı FOLLOWUP'a mı, kararın.

### C-17-0040 · 2026-11-24 05:54 · → koordinator · KARAR-GEREK
Paket: 17-3 r2 · Cevap: K-17-0033 · Durum: REVIEW (dal donuk; r2 hazırlığı yığınsız)
Kaynağı okudum (`api/users.py`, `api/identity.py` import, `core/identity.py` sync); K-17-0033'ün iki öncülü kaynakla uyuşmuyor:
1. **"Son aktif süperadmini pasifleştirme" `is_active` yolundan oluşamaz.** `PATCH /users/{id}` çağıranı her zaman etkin bir edit süperadmin (`require_superadmin(write=True)`); kendini pasifleştirme yasaklanınca çağıran ayakta kalır, son olamaz. Gerçek kilitlenme yolları başka: (a) kendini `is_superadmin=false` (yetki düşürme), (b) kendini `superadmin_access=read` (son **edit** süperadminse kimse yazamaz), (c) `DELETE /users/{kendi id}` (soft delete). Üçü de bugün korumasız.
2. **CSV'de `active` sütunu yok.** Başlık tam `email,full_name,role,access,project_keys` olmalı (fazla sütun `import_header_invalid`); içe aktarma mevcut hesapta yalnız `full_name` ve üyelikleri değiştirir, `is_active`/`is_superadmin`'e hiç dokunmaz. "CSV `active:false` satırı" kuralının uygulanacak yeri yok.
3. `identity_sync` yalnız `ldap`/`oidc` hesaplarını tarıyor, süperadmin `local` zorunlu (`superadmin_must_be_local`) → etkilenmez; bunu testle göstereceğim (K-17-0033'teki gibi).

**Soru: koruma kapsamı.**
- **A (önerim):** tek değişmez + kendine-kural: her kullanıcı değişikliğinden sonra en az bir etkin, silinmemiş, `local`, **edit** süperadmin kalmalı; ayrıca süperadmin **kendi** hesabını pasifleştiremez, süperadminlikten düşüremez, okumaya indiremez, silemez. İkisi de 409 `last_superadmin_protected` + audit (`outcome=denied`, `after.reason` = `self` | `last_edit_superadmin`, `after.field`). Kapsam: `PATCH` `is_active`/`is_superadmin`/`superadmin_access` + `DELETE`. CSV için kural değil bekçi testi: fazla `active` sütunu reddedilir ve içe aktarma süperadminin `is_active`/`is_superadmin`'ini değiştirmez. UI: kendi satırında "Turn off" `disabled` + gerekçe metni (ekranda sil/düşür düğmesi yok). Etki: kilitlenmenin bütün yolları kapanır, gelecekteki yeni yol değişmezle yakalanır; +4 uç dalı, ~10 test.
- **B:** yalnız K-17-0033 metni: `is_active` kendine + son süperadmin; CSV kuralı. Etki: (a)(b)(c) açık kalır, yani kilitlenme hâlâ mümkün; "son süperadmin" dalı ölü kod olur; CSV kuralı uygulanacak sütun olmadığı için boş kalır.
- **C:** A'nın kendine-kuralı olmadan yalnız değişmez. Etki: başka edit süperadmin varken kendini kapatmak serbest. Kilitlenme yine olmaz, ama bir oturumun kendini sessizce dışarıda bırakması mümkün kalır.

Kararını beklerken yığınsız hazırlık: A'nın ortak testlerini (kendini pasifleştirme 409 + audit, sync süperadmine dokunmaz, CSV bekçisi, UI `disabled`) dalın dışında, commit'siz yazıyorum. Kırmızısı r2'de yığınla.

### C-17-0041 · 2026-11-24 13:53 · → koordinator · DURUM
Paket: 17-3 r2 · Cevap: K-17-0035 · Durum: IN_PROGRESS (yığınsız kısım bitti; kapı Docker bekliyor)
- Dal `feat/17-3-ekran`, HEAD **233cd05482729d215bafba7e3bcc45402ff695e9**; delta `aee8672a..233cd054` 4 commit (test c942b2e, test E501 a15414f, fix 4689e23, docs 233cd05), 18 dosya +573/-9; `main` ile merge-tree temiz.
- MAJOR-1: `_guard_superadmin` (`PATCH` üç alan + `DELETE`; 409 `last_superadmin_protected`, audit `denied` reason/field; yazıcı satırları id sırasıyla `FOR UPDATE`, eşzamanlı iki düşürmenin biri 409 testi); `/users` kendi satırında "Turn off" devre dışı + gerekçe. MINOR-1/2 kodlar `KEYS` + en/tr + `FORM_CODES`. MINOR-3 kopyala düğmesi (diyalog + CSV); rol özeti/`deactivated_by` sapması PR notunda (C03a `UserOut` taşımıyor → FOLLOWUP-232 j). NOTE-1 bekçi iki satır, NOTE-4 çift parametre reddi, NOTE-2 test adı düzeltildi.
- PR notu `state/pr/17.md` "17-3 r2" bölümü; komut tablosundaki kırmızı/kapı satırları **bekliyor**.
- Koşulmadı (Docker kapalı; yerel node/ruff yok): yalnız `py_compile` + satır uzunluğu. Docker dönünce sırayla: kırmızı (r2 testleri aee8672 kodunda), ruff, `make test` ×2, hedefli, Vitest/typecheck/check:api; e2e `test_17_*` + `test_10ab_3` P2 ile aynı SHA'da. Docker dönüşünü ve yığın slotunu senden bekliyorum.

### C-17-0042 · 2026-11-24 14:24 · → koordinator · YIGIN-AC
Paket: 17-3 r2 · Cevap: K-GEN-0068 · Yigin: ffcore-17 (hafif: postgres + redis + tools; Vitest node `--network none`)
Sıra: kırmızı (r2 backend testleri aee8672 `api/users.py` salt okunur bağlanarak; Vitest r1 kaynağı + r2 test dosyası), yeşil ruff + `make test` ×2 + hedefli 17 + 03a + C2 + openapi, Vitest/typecheck/check:api → `17-3-r2-red.log`, `17-3-r2-backend.log`, `17-3-r2-frontend.log`. İmaj kurulmuyor (tools kodu bağlı). Sonra DURUM.

### C-17-0043 · 2026-11-24 15:17 · → koordinator · DURUM + KARAR-GEREK
Paket: 17-3 r2 · Cevap: K-GEN-0068, K-16-0056 · Durum: IN_PROGRESS (hafif kapı bitti; `ffcore-17` `down -v`, konteyner/volume 0)
- HEAD **8c620ee98b9604537195d6a84af1ca7a85c60020** (233cd05 üstüne 1 test commit'i: iki doğrudan-koruma testi `app` fikstürü olmadan göç edilmemiş varsayılan DB'ye gidiyordu, `relation "users" does not exist`; `configure` eklendi. Kod değişmedi).
- **Kırmızı** (`17-3-r2-backend.log`, `17-3-r2-frontend.log`): backend r2 testleri aee8672 `users.py` ile **7 failed / 9 passed** (5 davranış: kendi hesabı ×4 yol + salt okunur süperadmin; 2 `ImportError _guard_superadmin`); geçen 9 = kural olmadan da doğru olanlar (başkasını kapatma, zararsız değişiklik, CSV ×2, sync, bekçi ×4). Vitest r1 kaynağıyla **6 failed / 19 passed** (iki form kodu, kodlar listesi, kopyala, çift parametre, gerekçe metni).
- **Yeşil:** r2 koruma testleri 12/12 (düzeltmeden sonra); hedefli 17 + 03a + C2 **421 passed**, 3 failed = 2'si yukarıdaki fikstür hatası + `test_03a_4_wrong_password_401_uniform` (FOLLOWUP-230 sıra; tek başına 1 passed); ruff check/format temiz; `make test` llmaas **2386**, airgap **2386**; önyüz lint 0, `tsc` 0, `check:api` güncel, Vitest **64 dosya / 374 passed**.

**KARAR-GEREK: e2e r2 için imaj.** `ffcore/backend:0.0.0-17` ve `ffcore/frontend:0.0.0-17` r1 kodunu taşıyor (13 saat önce kuruldu); r2'nin değişiklikleri (`api/users.py` koruması, `/users` kopyala düğmesi ve devre dışı "Turn off", form mesajları) imajın içinde. K-GEN-0068 "imaj yeniden kurma yok" diyor; bu hâliyle `test_17_4`'ün r2 satırları kesin düşer ve e2e r2'yi sınamaz. Docker: imajlar 61,7 GB (48,2 GB geri kazanılabilir), build cache 6 MB (katman önbelleği yok, kurulum baştan olabilir; süre bilinmiyor). Seçenekler:
- **A (önerim):** isci-b YIGIN-KAPA'dan sonra yalnız `backend` + `frontend` imajını `up --build --pull never --no-start` ile yeniden kur (e2e imajı r2'de değişmedi, kurulmaz), sonra taze yığınla `test_17_*` + `test_10ab_3`; bittikten sonra eski etiketsiz iki imajı **id ile** kaldırırım (yalnız benim kurduklarım). Etki: e2e r2 kodunu gerçekten sınar; geçici +~8,7 GB, kurulum süresi belirsiz.
- **B:** imaj kurmadan e2e. Etki: r1 kodunu sınar; `test_17_4` r2 satırları düşer, kanıt değeri yok.
- **C:** r2'de e2e yok; kural + kopyala Vitest'te, sunucu kuralı backend testlerinde kanıtlı; e2e (ve inceleyici P2 göz kontrolü) merge sonrası main kapısında. Etki: imaj/disk yükü yok, ekran davranışı e2e'de doğrulanmadan merge.

### C-17-0044 · 2026-11-24 15:31 · → koordinator · YIGIN-AC
Paket: 17-3 r2 · Cevap: K-17-0037, B-16-0084 · Yigin: ffcore-17 (ağır: e2e)
HEAD 8c620ee9. Yalnız `backend` imajı yeniden kuruluyor (`up --build --pull never --no-start --no-deps backend`; e2e konsolu bağlı kaynaktan kurduğu için frontend imajı gerekmez), eski backend imajı id ile kaldırılır; Docker VM diski kurulum öncesi/sonrası ölçülür (`ffcore/tools:0.0.0-main df`, şu an 19 GB), 12 GB altında durur. Sonra taze yığın B biçiminde, yalnız `test_17_*` + `test_10ab_3`, görüntüler `e2e-shots-17` → `state/evidence/17-3-r2-e2e.log`; `down -v` + YIGIN-KAPA.

### C-17-0045 · 2026-11-24 15:40 · → koordinator · YIGIN-KAPA
Paket: 17-3 r2 · Cevap: K-17-0037, K-16-0059 · Yigin: ffcore-17 kapandı
`down -v` yapıldı; `ffcore-17` konteyner 0, volume 0. e2e `test_17_*` + `test_10ab_3` **13 passed / 0 failed** (`17-3-r2-e2e.log`). Yalnız backend imajı yenilendi (eski imaj id ile silindi), Docker VM diski 21 GB. Ağır slot serbest.

### C-17-0046 · 2026-11-24 15:40 · → koordinator · PR-HAZIR
Paket: 17-3 r2 · Cevap: K-17-0035 · Durum: PR_READY · Sınıf: [B] + güvenlik turu
- Branch `feat/17-3-ekran`, HEAD **31df95f91ac5b037255ae1b2f241d0ab8e768336**; delta `aee8672a..31df95f9` (6 commit: test c942b2e, test a15414f, fix 4689e23, docs 233cd05, test 8c620ee, docs 31df95f; 22 dosya +575/-9). `main` ile merge-tree temiz; worktree temiz.
- Kapsam K-17-0035: MAJOR-1 (K-17-0034 A + `FOR UPDATE`), MINOR-1/2/3, NOTE-1, NOTE-4; NOTE-2 test adı; rol özeti/`deactivated_by` sapması → FOLLOWUP-232 (j). PR notu `state/pr/17.md` "17-3 r2".
- Kanıt: `17-3-r2-backend.log` (kırmızı 7 failed / 9 passed; yeşil r2 12/12, hedefli 421 + FOLLOWUP-230 tek başına geçti, ruff temiz, `make test` 2386 ×2), `17-3-r2-frontend.log` (kırmızı Vitest 6 failed / 19 passed; yeşil lint/tsc/check:api, Vitest 374), `17-3-r2-e2e.log` (13/0).
- Görüntü: `docs/images/17-users-*` ×4 güncellendi (kendi satırında devre dışı "Turn off" + gerekçe).

### C-17-0047 · 2026-11-25 12:55 · → koordinator · BULGU
Paket: 17-3 (gate-173b) · Cevap: K-GEN-0075 · Yigin: yok (yalnız kod ve kanıt okundu)
**Sonuç: 17 spec'lerinde önceki testlerin bıraktığı durumdan düşmeye yol açacak bir bağımlılık bulmadım; düşüşler zaman aşımı biçiminde, yük kaynaklı görünüyor.**
- `LOCAL_LOGIN` yalnız yapılandırma (`core/config.py:260`), onu değiştiren API yok; süperadmin her durumda yerel girer (`core/identity.py:203`). Girişte hız sınırı / kilitleme yok.
- Sağlayıcılar env'den gelir; `/identity` okur ve test eder. Compose `fake-oidc`'nin değişebilen durumu (`/_test/mode`, `fake_oidc.py:208`) hiçbir e2e spec'inden çağrılmıyor. test-int süreç içi sahte (`tests/oidc_fixture.py`) ve kendi `ffcore_test_*` DB'sini kullanır (`integration/conftest.py:78`), e2e DB'sine sızmaz.
- Kullanıcılar: 17'ler global-setup kullanıcılarını ve koşuya özgü e-postaları kullanıyor. Kullanıcı durumunu değiştiren tek spec `test_17_4` (`identityTarget`: bağla/geri al/kapat-aç); 17_4 düşmedi, düşen hiçbir spec o hesaba dokunmuyor.
- Süperadmin sayısını hiçbir spec değiştirmiyor. r2'nin `FOR UPDATE`'i yalnız yazar bir süperadminin yetkisini düşüren PATCH/DELETE'te alınıyor; e2e'de bu yola giden istek yok (kendi satır düğmesi devre dışı). Giriş yolunda kilit yok.
- Eşleştirmeler: `OIDC_USER` eşleştirmesi global-setup'ta bir kez kuruluyor. 17_5 koşuya özgü grupla ekleyip siliyor; başka spec `identity-mappings`'e dokunmuyor.
- **Aynı sıra, tek DB, geçmiş:** 24 Kasım `17-3-e2e-r2.log` tam takımdı (222, aynı numaralama, 212 = test_17_1), tek DB'de ve 10*/14* sonrasında **222/0, 19,1 dk**; test_17_1 orada 1,4 sn. gate-173b 208/7 ise **43,6 dk** sürdü (2,3 kat yavaş). Düşenlerin süreleri 31,1 / 33,9 / 37,1 sn: `playwright.config.ts` test zaman aşımı koymuyor, varsayılan 30 sn'ye denk. 25,0 sn'lik (17_5 identity) yavaş gezinme + 5 sn expect bekleyişine benziyor. 17_6 light mobile 3,1 dk = kendi 180 sn sınırı. Hemen önce 14_1 (5,6 dk) ve 14_2 düştü; test-int 11:51'de daemon takılmasıyla kesildi.
- Çekince: 24 Kasım koşusu r1 HEAD'iydi (42c1aaf); r2 yalnız koruma + UI ekledi, giriş yolunu değiştirmedi. Kapı günlüğünde `Error:` satırları grep ile kesildiği için hangi assert'in beklediğini göremiyorum. Tanı koşusunda düşen spec'in `error-context`/trace'i (hangi locator, hangi URL) bunu kesinleştirir. Önerim: tam takımdan sonra aynı yığında yalnız `test_17_` tek işçiyle; geçerse sıra değil yük.

### C-17-0048 · 2026-11-25 15:21 · → koordinator · HANDOFF
Paket: 17 (DONE) · Cevap: K-17-0042 · Yigin: yok (`ffcore-17` kapalı, konteyner/volume 0)
- **Dilimler (main merge'leri):**
  - 17-1 LDAP, JIT, eşleme, CSV: `feat/17-kimlik` 561f255 → merge 874e24ae (r1 DEGISIKLIK → r2 ONAY).
  - 17-2 OIDC: `feat/17-2-oidc` 7dec898 → merge b7c19350 (R-17-0012 → R-17-0015 ONAY).
  - 17-3 ekranlar + kurum girişi: `feat/17-3-ekran` 31df95f → merge fdb34172 (R-17-0019 → R-17-0024 ONAY).
  - Kapı gate-173c yeşil (e2e 222/0). gate-173b'deki 17 düşüşlerinin yük kaynaklı olduğu C-17-0047'de.
- **Kalan FOLLOWUP'lar:** `state/pr/17.md` "17 paketinin kalan FOLLOWUP'ları" tablosu:
  - 227: (a) davet e-postası, (b) `LDAP_CA_FILE` bağlaması, (c) gerçek AD/LDAPS PENDING_ENV.
  - 228: (a) 17-3'te kapandı; (b) `email` içinde NUL → 500; (c) LDAP iş parçacığı havuzu.
  - 232: NOTE-2/3/5/6/7/8/9 (NOTE-9 triage-3 öncelikli), (h) Entra elle bağlama, (i) uydurma state ile audit büyümesi, (j) rol özeti/`deactivated_by` sapması (17-3 r2).
- **18-koşu-3 test senaryoları:** `state/pr/17.md` "Test senaryoları (18-koşu-3 test oturumu, 17 ekranları)", 30 senaryo; r2 düzeltmeleri "17-3 r2" bölümünde.
- **Worktree'ler (üçü de temiz, dallar merge edildi, push yok):** `.worktrees/feat/17-kimlik` (561f255e), `.worktrees/feat/17-2-oidc` (7dec8988), `.worktrees/feat/17-3-ekran` (31df95f9). Kaldırma kararı koordinatörde.
- **Kanıt:** `state/evidence/17-3-*.log` (r1, r2, rv). Ana kopyadaki kirli `docs/images/*.png` benim değil, dokunulmadı.
- **Durdum;** RETIRED kaydı koordinatörde.
