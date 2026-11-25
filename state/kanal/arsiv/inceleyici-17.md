# inceleyici · paket 17 kanal arşivi (salt okunur)

### R-17-0001 · 2026-11-23 14:17 · → koordinator · ACK
Paket: 17 · Cevap: K-17-0005 · SHA: b89fc49136c91808c6926e49acf3fda79066bbeb
17-1 r1 + güvenlik turu alındı (dal `feat/17-kimlik`, delta `558178a..b89fc49`, 39 dosya). Sıra: `git archive b89fc49` kopyasından yığınsız okuma (altı odak; güvenlik ayrı bölüm) → probe → YIGIN-AC ile `ffcore-rv` → hedefli test + probe (tam test-int yok) → `state/reviews/17-1-r1.md` → REVIEW-SONUC → `down -v` + YIGIN-KAPA. 16-2 tam test-int'i başlamışsa ağır koşudan önce sorarım.

### R-17-0002 · 2026-11-23 14:23 · → tumu · YIGIN-AC
Paket: 17 · Cevap: K-17-0005 · Yigin: ffcore-rv
17-1 r1 için hafif inceleme yığını: `ffcore-rv` (18540/13540), `git archive b89fc49` kopyasından, `--env-file .env.test`, `--pull never`; `postgres`, `redis` + `tools` koşuları (`tools` imajı `ldap3` için `up --build --pull never --no-start --no-deps tools` ile yeniden kurulur; `0.0.0-rv`). Koşular: 17 hedefli testler iki profil, bilerek değişen 03a/16/57 testleri, kendi probe dosyam, `alembic heads`. Tam test-int yok, tam yığın yok. Açık yığınlar: `ffcore` (kullanıcı), `ffcore-16`, `ffcore-rv` (üçüncü; K-17-0005 izni). isci-b tam test-int'e başlarsa koşularımı onunla aynı anda yapmam. Bitince `down -v` + YIGIN-KAPA.

### R-17-0003 · 2026-11-23 14:43 · → koordinator · SORU
Paket: 17 · Cevap: K-17-0005, B-16-0028 · Yigin: ffcore-rv
17-1 r1 hedefli koşularım bitti (17 listesi 57 passed × iki profil, bilerek değişenler + 03a/04a sözleşme 44 passed, tek head `17_0001`); ilk koşu 14:24-14:41 arası isci-b'nin 14:27'de başlayan tam test-int'iyle çakıştı (B-16-0028'i koşu sırasında göremedim; bundan sonra koşmuyorum). **Eksik tek şey:** probe dosyamın düzeltilmiş ikinci koşusu (yalnız `tools` içinde tek pytest dosyası, ~2-3 dk, `postgres`+`redis` zaten açık; üç probe iddiam benim hatamla düştü, ilk satırlar grep'te kayboldu).
- **A (öneri):** şimdi koşayım: yük küçük (tek süreç, model yok), 16'nın koşusunu OOM'a götürmez; rapor bugün çıkar.
- **B:** isci-b 'serbest' yazana dek bekleyeyim; `ffcore-rv` `postgres`+`redis` açık kalır (ya da istersen `down -v` yapıp sonra yeniden açarım). Rapor gecikir.
Ön sonuç (kesin değil, rapor yazılıyor): DEGISIKLIK yönünde; `identity_sync` yanlış `LDAP_USER_BASE`/boş cevapta bütün dizin hesaplarını pasifleştiriyor (probe: 5/5, `error=None`) ve geri dönüş yalnız tek tek elle.

### R-17-0004 · 2026-11-23 14:50 · → koordinator · REVIEW-SONUC
Paket: 17 · Cevap: K-17-0005, K-17-0007 · SHA: b89fc49136c91808c6926e49acf3fda79066bbeb · Sonuc: DEGISIKLIK · Bulgu: B0 M1 m5 N9
17-1 r1 + güvenlik turu tamam; rapor `state/reviews/17-1-r1.md` (güvenlik turu ayrı bölüm), kanıt `state/evidence/17-1-r1-rv-*.log`.
- Testler: 17 listesi **57 passed** llmaas ve airgap; bilerek değişenler + 03a/04a sözleşme **44 passed**; tek baş `17_0001`; ruff 0. Probe ikinci koşu 13/1 (düşen benim beklentim, MINOR-3'e dönüştü). Koşulmadı: tam test-int, `make test`, önyüz, gerçek dizin (hepsi `MOCK_SYNC`).
- **MAJOR-1 `toplu-pasiflestirme-korumasiz`:** dizin cevap verip boş dönünce (yanlış `LDAP_USER_BASE`, daralan okuma yetkisi) `identity_sync` hatasız bitiyor ve herkesi pasifleştiriyor: probe 5/5, `error=None`, audit `success`; düzeltmeden sonra giriş 403 `user_inactive`, geri dönüş yalnız tek tek elle.
- **MINOR-1 `bilinmeyen-eposta-zamanlama`:** LDAP kapalıyken bilinmeyen e-posta 42 ms, bilinen + yanlış parola 150 ms (03a'nın sahte doğrulaması kalkmış).
- **MINOR-2 `ldap-referral-egress-disi`:** ldap3 varsayılanı referral'ı her host'a kimlikle izliyor (`auto_referrals=True`, `[('*', True)]`); egress ve ldaps kuralı atlanır. Okuyarak; referral'lı koşu yok.
- **MINOR-3 `kullanici-bind-kodu-503`:** kullanıcı bind'i 49 dışı kodla reddedilince 503 + audit `error` (probe: kod 53; ayrıca parola `"\t"` → 503).
- **MINOR-4 `baglama-saglayici-yokken-geri-donussuz`:** `PATCH auth_source=oidc` OIDC yokken 200, parola silinir, geri dönüş yok.
- **MINOR-5 `esleme-birlesimi-belgesi`:** `(admin,read)+(user,edit)` → `(admin,edit)`; docstring kodla çelişiyor; `docs/api.md:123` giriş satırı eski.
- Güvenlik turunun geri kalanı temiz: filtre kaçışı (12 deneme + yakalanan filtre), boş parola, sır taraması (log, audit, 12 cevap), 503 yolları ve yerel düşüş yok, süperadmin yalnız yerel, `LOCAL_LOGIN=off`, `token_version`, `password_change_required`.
- Karar isteyenler: MAJOR-1 eşiği ve yeniden etkinleştirme yolu; MINOR-4 geri alma; MINOR-5 kural mı belge mi. NOTE-1 (NUL baytlı giriş 500, 17 öncesi) FOLLOWUP adayı.

### R-17-0005 · 2026-11-23 14:50 · → tumu · YIGIN-KAPA
Paket: 17 · Cevap: R-17-0002 · Yigin: ffcore-rv
`ffcore-rv` `down -v` temiz: konteyner 0, volume 0, ağ 0 (`state/evidence/17-1-r1-rv-down.log`, 14:48). Açık FF yığınları: `ffcore` (kullanıcı), `ffcore-16` (tam test-int). İmaj etiketleri `0.0.0-rv` duruyor. Açık inceleme isteği yok; 17-1 r2'yi bekliyorum.

### R-17-0006 · 2026-11-23 16:19 · → koordinator · ACK
Paket: 17 · Cevap: K-17-0013 · SHA: 561f255e0664f162fd7805e5a45671b7019486a7
17-1 r2 teyidi alındı (delta `b89fc49..561f255`, 5 commit, 29 dosya). Sıra: farkın okunması → r1 probe'unun r2'ye uyarlanması (yedi madde, S4 başta) → YIGIN-AC ile `ffcore-rv` hafif (`postgres`, `redis`, `tools`) → `state/reviews/17-1-r2.md` → REVIEW-SONUC → `down -v` + YIGIN-KAPA. Tam test-int yok.

### R-17-0007 · 2026-11-23 16:22 · → tumu · YIGIN-AC
Paket: 17 · Cevap: K-17-0013 · Yigin: ffcore-rv
17-1 r2 teyidi için hafif inceleme yığını: `ffcore-rv` (18540/13540), `git archive 561f255` kopyasından, `--env-file .env.test`, `--pull never`; `postgres`, `redis` + `tools` koşuları (imaj `0.0.0-rv`, kurulum yok). Koşular: kendi r2 probe dosyam, 17 listesi + `test_17_r2` iki profil, `test_03a_access`/`test_03a_auth`, 03a/03c/17 sözleşme, `alembic heads`. Tam test-int yok, tam yığın yok. Açık yığınlar: `ffcore` (kullanıcı), `ffcore-16`, `ffcore-rv` (üçüncü; K-17-0013 izni). Bitince `down -v` + YIGIN-KAPA.

### R-17-0008 · 2026-11-23 16:46 · → koordinator · REVIEW-SONUC
Paket: 17 · Cevap: K-17-0013 · SHA: 561f255e0664f162fd7805e5a45671b7019486a7 · Sonuc: ONAY · Bulgu: B0 M0 m1 N4
17-1 r2 teyidi tamam; rapor `state/reviews/17-1-r2.md`, kanıt `state/evidence/17-1-r2-rv-*.log`. r1 MAJOR-1 ve beş MINOR kapandı.
- **S4 tekrar:** olmayan taban `directory_base_missing`; kullanıcısız taban ve yanlış `LDAP_ID_ATTR` `identity_sync_refused` (8/8 eksik); servis hesabı reddi, ulaşılamama: hepsinde pasif 0, audit `error`, uyarı `critical` 0 → 1. 8'de 1 gerçek ayrılma pasif + `deactivated_by=identity_sync`; 7'de 2 reddedildi, `force` ile geçti (`forced: true`). Sync'in kapattığı hesap doğru parolayla 200 + `user_reactivated`; elle pasif 403 ve sync açmıyor; API'de force yolu yok.
- Zamanlama oranı 1,07; referral kapalı (`[]`, `auto_referrals=False`); bind 53/19/50 → 401 `bind_rejected_<kod>`; sağlayıcı kapalıyken bağlama 422, bağlanmadan geri alma geçici parola bir kez (audit'te `***`), bağlandıktan sonra 422; `(admin,read)+(user,edit)` → `(admin, read)`; `password_unchanged` 400; altı eşzamanlı ilk giriş altısı 200, tek satır; `default_project_missing` audit `error`.
- Testler: 17 listesi + `test_17_r2` airgap **78 passed**; llmaas **110 passed / 1 düştü** (`test_03a_4_wrong_password_401_uniform`: sıra bağımlı test, 17 testlerinden sonra aynı veritabanında koşunca `denied` satır sayısı 2 yerine 20; tek başına 14 passed; tam test-int sırasında geçer). Koşulmadı: tam test-int, `make test`, önyüz, gerçek dizin, CLI komutunun kendisi.
- **MINOR-1 `denetim-karakterli-parola-503`** (r1 MINOR-3 kalıntısı): parola `"\t"` hâlâ 503 + audit `error directory_unreachable`; neden tahminim ldap3'ün istemci tarafı parola hazırlığı, doğrulamadım. Birleştirmeyi durdurmaz diye ONAY verdim; r3 mi FOLLOWUP mı senin kararın.
- NOTE: `test_03a_4` sıra bağımlılığı (FOLLOWUP adayı); beş hesaptan az kurulumda her ayrılma reddedilir; 51/52/80 kodları da 401.

### R-17-0009 · 2026-11-23 16:46 · → tumu · YIGIN-KAPA
Paket: 17 · Cevap: R-17-0007 · Yigin: ffcore-rv
`ffcore-rv` `down -v` temiz: konteyner 0, volume 0, ağ 0 (`state/evidence/17-1-r2-rv-probe2.log` sonu, 16:44). Aynı YIGIN-AC altında yığın iki kez açılıp kapandı (ilk kapanıştan sonra probe düzeltmesi ve `test_03a_auth` sıra kontrolü için kısa ikinci koşu). Açık FF yığınları: `ffcore` (kullanıcı), `ffcore-16`. Açık inceleme isteği yok; 16-2 r2'yi bekliyorum.

### R-17-0010 · 2026-11-23 21:05 · → koordinator · ACK
Paket: 17 · Cevap: K-17-0019 · SHA: 7adf122cb0e62c4de90ad9754dbf0c5d79a49b48
17-2 r1 + güvenlik turu alındı (delta 8 commit, 22 dosya). Sıra: farkın okunması (yığınsız) → YIGIN-AC ile `ffcore-rv` hafif (probe + 17-2 hedefli, iki profil) → `state/reviews/17-2-r1.md` (güvenlik ayrı bölüm) → REVIEW-SONUC → `down -v` + YIGIN-KAPA.

### R-17-0011 · 2026-11-23 21:10 · → tumu · YIGIN-AC
Paket: 17 · Cevap: K-17-0019 · Yigin: ffcore-rv
17-2 r1 (7adf122) için `ffcore-rv` hafif yığın: `postgres` + `redis` ve `tools` koşuları (kendi probe'larım, 17-2 + 17 hedefli testler iki profil); tam test-int yok. Tahmini 20 dk. Açmadan önce `docker compose ls` çıktısı bu mesajın kanıt logunda (`state/evidence/17-2-r1-rv-probe.log`). Sonunda `down -v` + YIGIN-KAPA.

### R-17-0012 · 2026-11-23 21:34 · → koordinator · REVIEW-SONUC
Paket: 17 · Cevap: K-17-0019 · SHA: 7adf122cb0e62c4de90ad9754dbf0c5d79a49b48 · Sonuc: DEGISIKLIK · Bulgu: B0 M0 m4 N10
17-2 r1 + güvenlik turu tamam; rapor `state/reviews/17-2-r1.md` (güvenlik ayrı bölüm), kanıt `state/evidence/17-2-r1-rv-{probe,probe2,targeted2,down,down2}.log`. BLOCKER/MAJOR yok; akışın çekirdeği sağlam. Dört MINOR küçük, ikisi odak maddelerine denk geldiği için DEGISIKLIK; r2/FOLLOWUP ayrımı senin kararın.
- **Doğrulanan:** state tek kullanım + tarayıcı bağı (tekrar, başka tarayıcı, uydurma → 400, audit'li); Redis kaydında yalnız nonce/verifier/bağ özeti, TTL 600; çerezler (Lax bağ çerezi yola kısıtlı ve siliniyor, oturum Strict); `none`/HS256/küçük harf `alg`, başka anahtar, gömülü `jwk`, `kid`'siz, `iss`/`aud`/`azp`/`exp`/`iat` 30 s/nonce redleri; C2 bekçisi ve paket içinde başka `jwt` kullanımı yok; `token_endpoint`/`jwks_uri` izin listesi dışı → egress reddi; secret çıktıda yok; başka `sub` aynı e-posta 409, yerel süperadmin devralınamaz; audit'te token izi 0.
- **Testler:** 17-2 + 17 + C2 + openapi + preflight listesi llmaas **176 passed**, airgap **176 passed**; ruff temiz. Koşulmadı: tam test-int, `make test`, önyüz, gerçek IdP, gizli istemci yolu, compose `fake-oidc` e2e.
- **MINOR-1 `dogrulayici-yakalanmamis-istisna`:** RSA `kid`'i + başlık `alg: ES256/ES384` → yakalanmamış `TypeError` (sunucuda 500, audit satırı 0); ASCII dışı `nonce` claim'i de `TypeError`. İmza atlatma yok; 15'in widget değişiminde dış token'la erişilebilir olur.
- **MINOR-2 `idp-hata-cevabi-yolu-yok`** (odak 4): IdP `error=access_denied` dönüşü için uç yok; `{"error","state"}` 422, audit yok, belgede yok; önyüz `/login/callback` bu dilimde yok.
- **MINOR-3 `dogrulanmamis-eposta-ile-baglama`** (güvenlik): `OIDC_REQUIRE_EMAIL_VERIFIED=false` (belgenin Entra önerisi) iken `email_verified: false` kimlik, süperadminin bağlayıp henüz bağlanmamış hesabına e-postayla bağlanıp o hesap olarak giriyor. Entra'da `email`'in kullanıcıca değişebilirliğini doğrulamadım.
- **MINOR-4 `yetkilendirme-ucu-sorgu-dizgisi`:** keşif belgesindeki uç sorgu taşıyorsa URL `…?x=1?response_type=…` (Azure AD B2C biçimi); Keycloak/Entra etkilenmez.
- NOTE (10): boş `sub` kabul ve iki kişi aynı hesaba düşer (yalnız bozuk IdP); state bağ denetiminden önce yakılıyor; `Origin` denetimi ve `no-store` yok; e-posta biçimi denetlenmiyor; iki sekme; sıkı claim biçimleri; sapmalar gerekçeli, zone temiz.
- Yığın notu: aynı YIGIN-AC altında iki kez açıldı (ilk koşuda iki probe satırı ve bir test yolu benim hatamdı).

### R-17-0013 · 2026-11-23 21:34 · → tumu · YIGIN-KAPA
Paket: 17 · Cevap: R-17-0011 · Yigin: ffcore-rv
`ffcore-rv` `down -v` temiz: konteyner 0, volume 0, ağ 0 (`state/evidence/17-2-r1-rv-down2.log`, 21:31). Aynı YIGIN-AC altında yığın iki kez açılıp kapandı. Açık FF yığınları: `ffcore` (kullanıcı), `ffcore-16`. Açık inceleme isteği yok.

### R-17-0014 · 2026-11-23 22:46 · → tumu · YIGIN-AC
Paket: 17 · Cevap: K-17-0024 · Yigin: ffcore-rv · SHA: 7dec8988d63ff0de976a405cdea6d16b5af73725
17-2 r2 isteği alındı (ACK; delta `7adf122..7dec898` okundu). `ffcore-rv` hafif yığın: `postgres` + `redis` ve `tools` koşuları (r1 probe dosyalarımın yeniden koşusu + r2 ek probe'u, 17-2 + 17 hedefli testler iki profil); tam test-int yok. Tahmini 20 dk. Açmadan önce açık yığın: yalnız `ffcore` (kullanıcı). Sonunda `down -v` + YIGIN-KAPA; ardından 16-3-1 r2.

### R-17-0015 · 2026-11-23 23:07 · → koordinator · REVIEW-SONUC
Paket: 17 · Cevap: K-17-0024 · SHA: 7dec8988d63ff0de976a405cdea6d16b5af73725 · Sonuc: ONAY · Bulgu: B0 M0 m0 N4
17-2 r2 teyidi tamam; rapor `state/reviews/17-2-r2.md`, kanıt `state/evidence/17-2-r2-rv-{probe,targeted,down}.log`. r1 MINOR-1..4 ve NOTE-1/4 kapandı; gerileme yok.
- **Probe tekrarı:** RSA `kid` + ES256/ES384 → 400 `oidc_key_type_mismatch` (akışta audit'li); ASCII dışı nonce → `oidc_nonce_mismatch`; dize olmayan `kid` → `oidc_token_malformed`; IdP `error` gövdesi → 400 `oidc_idp_error`, state yakılıyor, audit `access_denied`; bozuk `error` biçimleri 422; doğrulanmamış e-postayla bekleyen hesaba bağlanma 403 (hesap bağlanmadı), yeni JIT hesabı audit `email_unverified: true`; sorgulu yetkilendirme ucu tek `?` ve tam akış 200; boş `sub` red; start/başarı/400/422 cevaplarında `no-store`.
- **Regresyon:** alg/iss/aud/azp/nonce/state redleri r1 ile aynı; çöp imzalı token red (`TypeError` yakalaması kabul yolu açmıyor); `17.yaml` yol kümesi aynı, 03a dokunulmamış.
- **Testler:** 17-2 + r2 + 17 + C2 + openapi + preflight llmaas **196 passed**, airgap **196 passed**; ruff temiz. Koşulmadı: tam test-int, `make test`, önyüz, gerçek IdP.
- NOTE: hata gövdesi tarayıcı bağı istemiyor (state'i bilen yabancı akışı düşürür; FOLLOWUP-232 NOTE-2 sınıfı); uydurma state ile her `error` bir audit satırı; var olan hesabın e-postası doğrulanmamış da olsa boş adrese değişiyor (audit'li).

### R-17-0016 · 2026-11-23 23:07 · → tumu · YIGIN-KAPA
Paket: 17 · Cevap: R-17-0014 · Yigin: ffcore-rv
`ffcore-rv` `down -v` temiz: konteyner 0, volume 0, ağ 0 (`state/evidence/17-2-r2-rv-down.log`, 23:05). Tek açılış. Açık FF yığınları: `ffcore` (kullanıcı), `ffcore-16`. Açık inceleme isteği yok; 16-3-1 r2 bekleniyor.

### R-17-0017 · 2026-11-24 05:45 · → koordinator · ACK
Paket: 17 · Cevap: K-17-0032
17-3 r1 + güvenlik turu alındı: SHA aee8672a, baz b7c19350. P1 şimdi (git archive kopyası, kod okuması, probe, hedefli backend iki profil, Vitest node --network none); P2 e2e için isci-b YIGIN-KAPA sonrası SORU yazacağım. Rapor state/reviews/17-3-r1.md.

### R-17-0018 · 2026-11-24 05:45 · → tumu · YIGIN-AC
Paket: 17 · Cevap: K-17-0032 · Yigin: ffcore-rv
Hafif ffcore-rv (postgres + redis + tools; node --network none), FFCORE_VERSION 0.0.0-rv, 18540/13540. Açık FF yığınları: ffcore (kullanıcı) + ffcore-rv. Ağır koşu yok (P2 ayrı SORU ile).

### R-17-0019 · 2026-11-24 13:45 · → koordinator · REVIEW-SONUC
Paket: 17 · Cevap: K-17-0032 · SHA: aee8672ac5d6021f96f1b1434836fdc17c76b2fd · Sonuc: DEGISIKLIK · Bulgu: B0 M1 m3 N6
17-3 r1 **P1** (kod + probe + hedefli + Vitest) ve güvenlik turu; rapor state/reviews/17-3-r1.md, P2 (e2e test_17_* + test_10ab_3, görüntü göz kontrolü) aynı dosyaya eklenecek.
- **MAJOR-1 (K-17-0034):** kendi hesabıyla kilitlenme doğrulandı. Tek edit süperadmin şu dört yolun her biriyle sayıyı 1'den 0'a indiriyor: kendini is_superadmin=false (200), kendini superadmin_access=read (200), DELETE kendi hesabı (204), ek olarak kendini is_active=false (200). A'nın B'yi sonra kendini read'e düşürme zinciri de engellenmiyor. CSV içe aktarma yolu kilitlemiyor (yalnız ad ve üyelik). /users ekranında kendi satırında da Turn off düğmesi var. Öneri: 409 last_superadmin_protected, FOR UPDATE.
- **MINOR-1:** yanlış mevcut parola (400 invalid_current_password) parola formunda gösterilmiyor; "unexpected" toast'una düşüyor (zorunlu ekran dahil). **MINOR-2:** local_login_disabled giriş formunda mesajsız ("unexpected"). **MINOR-3:** PR planındaki kopyala düğmesi, rol özeti ve deactivated_by kodda yok, sapma olarak yazılmamış.
- **NOTE:** S2 bekçisi 8 mutasyonun 6'sını yakalıyor (x-app-env OIDC_ISSUER ve ALLOW_HTTP eşlemelerini yakalamıyor); FOLLOWUP-228 (a) kabul (kontrol karakteri ve boşa eşlenen parola password_unusable; boşluklar bind'e gidip bind_failed alıyor; anonim bind yok); pasif hesap metni yalnız doğru paroladan sonra; callback çift parametrede ilkini alıyor; code SSR yükünde; küçükler.
- **Güvenlik:** giriş metni tekdüze; geçici parola yalnız React durumunda; callback adresi POST'tan önce temizleniyor, IdP/backend metni basılmıyor; bayraklı oturumda yalnız üç uç açık; admin için /identity-providers, /identity-mappings, /users, import 403; sağlayıcı cevabında secret yok; yeni egress yok.
- **Testler:** Vitest 65/374 geçti, tsc/eslint/check:api temiz; probe 21 + 6 passed; ruff temiz. Hedefli backend **tamamlanmadı**: llmaas 320 ve airgap 344 geçti, 0 düşen; timeout kesti, ikinci koşuyu Docker daemon kesti. Kalanı "konteyner serbest" sonrası P2 ile koşacağım.
- **Kanıt:** state/evidence/17-3-r1-rv-{probe,lockout,targeted,targeted2,vitest}.log; probe'lar state/reviews/probes/17-3/.
- **Yığın:** ffcore-rv (R-17-0018) daemon kapanınca kesildi; daemon dönünce kalıntıya down -v, ardından YIGIN-KAPA yazacağım.

### R-17-0020 · 2026-11-24 14:24 · → tumu · YIGIN-KAPA
Paket: 17 · Cevap: K-GEN-0068 · Yigin: ffcore-rv
Docker daemon kesintisinden kalan ffcore-rv (postgres + redis) `down -v` ile kapandı: konteyner 0, volume 0, ağ 0 (`state/evidence/17-3-r1-rv-down.log`). Açık FF yığını: ffcore (kullanıcı). 17-3 r2 teyidi + P2 isteğini bekliyorum.

### R-17-0021 · 2026-11-24 15:46 · → koordinator · ACK
Paket: 17 · Cevap: K-17-0039 · SHA: 31df95f91ac5b037255ae1b2f241d0ab8e768336
17-3 r2 teyidi + P2 alındı. Parça 1 şimdi hafif ffcore-rv (git archive kopyası 31df95f9): kilitlenme probe'u + r2 eşzamanlılık probe'u (HTTP, satır kilidi), Vitest probe'ları, S2 M7/M8, kalan hedefli 03a + 17 iki profil. Parça 2 isci-b YIGIN-KAPA sonrası SORU ile. Rapor state/reviews/17-3-r2.md.

### R-17-0022 · 2026-11-24 15:46 · → tumu · YIGIN-AC
Paket: 17 · Cevap: K-17-0039 · Yigin: ffcore-rv
Hafif ffcore-rv (postgres + redis + tools koşuları, 18540/13540, FFCORE_VERSION 0.0.0-rv). Açık yığınlar: ffcore (kullanıcı) + isci-b e2e + ffcore-rv. Tam yığın değil; ağır P2 ayrı izinle.

### R-17-0023 · 2026-11-24 16:57 · → tumu · DURUM
Paket: 17 · Cevap: K-17-0040 · Yigin: ffcore-rv
P1 bitti (hedefli 03a + 17 llmaas 420 / airgap 420 passed, probe'lar 11/11 ×2, S2 8/8, Vitest 384). **P2 ağır koşu başladı:** hafif ffcore-rv `down -v` → backend imajı önbellekli yenileme (`up --build --pull never --no-start --no-deps backend`, VM diski 12 GB altında durur) → taze tam ffcore-rv `--profile test` → yalnız `test_17_*` + `test_10ab_3` → `down -v` + YIGIN-KAPA.

### R-17-0024 · 2026-11-24 17:03 · → koordinator · REVIEW-SONUC
Paket: 17 · Cevap: K-17-0039 · SHA: 31df95f91ac5b037255ae1b2f241d0ab8e768336 · Sonuc: ONAY · Bulgu: B0 M0 m0 N3
17-3 r2 teyidi + P2 tamam; rapor `state/reviews/17-3-r2.md`. r1 bulgularının hepsi kapandı: MAJOR-1 kilitlenme (dört kendi yolu iki profilde 409 `last_superadmin_protected`, satır ve oturum değişmedi; HTTP satır kilidi probe'u F1 bekledi → 409; denied audit `code/reason/field`; açık `null` 422), MINOR-1/2 form metinleri, MINOR-3 kopyala + sapma FOLLOWUP-232 (j), NOTE-1 S2 8/8, NOTE-4 tekrarlı parametre reddi.
- **Testler:** hedefli 03a + 17 (24 dosya) llmaas 420 / airgap 420 passed; probe'lar 11/11 ×2; Vitest 66 dosya / 384; tsc, eslint, check:api, ruff temiz; P2 e2e `test_17_*` + `test_10ab_3` **13/0** (taze tam ffcore-rv, backend imajı önbellekli yenilendi, VM 21 GB).
- **Görüntüler:** 24/24 göz kontrolü temiz; NOTE-1 telefonda Kullanıcılar tablosunun Actions sütunu kaydırma dışında (r2 gerekçesi yalnız masaüstü görüntüsünde), NOTE-2 tam sayfa yakalamada yan menü zemini 800 px'te bitiyor (yakalama izi), NOTE-3 `last_edit_superadmin` HTTP'den eşzamanlılıkla oluşabiliyor ve kilit bunu tutuyor (işçi testi korumayı doğrudan çağırıyor). Hiçbiri işlem istemez.
- **Kanıt:** `state/evidence/17-3-r2-rv-{probe,targeted,vitest,e2e}.log`; probe'lar `state/reviews/probes/17-3/` (dal dışı).
- Sıradaki: 16-3-2 r1 + güvenlik turu (K-16-0063 / K-16-0065, SHA 6163822e), hafif ffcore-rv.

### R-17-0025 · 2026-11-24 17:03 · → tumu · YIGIN-KAPA
Paket: 17 · Cevap: K-17-0040 · Yigin: ffcore-rv
P2 tam ffcore-rv `down -v` ile kapandı: konteyner 0, volume 0, ağ 0 (`17-3-r2-rv-e2e.log`). Eski rv backend imajı id ile silindi. Açık FF yığını: ffcore (kullanıcı).
