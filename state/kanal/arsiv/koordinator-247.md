# Arşiv: koordinator · 247

Salt okunur; mesajlar ve ID'ler değişmeden taşındı (MULTI_AGENT_PROTOCOL 'Bağlam bütçesi ve arşiv'). Taşıma: 2026-12-18, koordinatör.

### K-247-0001 · 2026-11-30 00:05 · → isci-b · GOREV
Paket: fix/247-assignment · Cevap: B-SEC-0018
**BUG-247** (BLOCKERS 247, MINOR; kullanıcı onayı: dalga 10 kapsamı 29 Kasım 8 A). Dal `fix/247-assignment` main'den, sınıf [A]. Kaynak `backend/ffcore/guardrails/rules.py` `_ASSIGNMENT`: ayırıcı (`:`/`=`/`is`) isteğe bağlı → 'Şifre sıfırlama talepleri…' PASSWORD `sıfırlama`; 'şifre yenileme' PASSWORD `yenileme`. Plan temeli `state/pr/fix-secrets-paths.md` 'Dilim 2' + S1 eki (anahtar sözcükten hemen sonra `-`/`_`/`.` ile başlayan değer bulgu değil).
Kabul (kırmızı → yeşil): Türkçe/İngilizce düzyazı ('Şifre sıfırlama talepleri…', 'şifre yenileme', 'password reset link', 'parola politikası') bulgu değil; `password-reset-guide.md`, `şifre-sıfırlama-talimatı.docx` bulgu değil; `şifre: Abc12345!`, `password=Zx9qT2mK`, `DB_PASSWORD="…"`, bağlantı dizesi parolası hâlâ PASSWORD; `test_08t_secrets_linear.py:22` desen kopyası güncel; `find_api_tokens` ve Kapı 0 davranışı değişmez (prob); eşik gevşetilmez. `test_18_ds7` ilişkisini plan mesajında yaz (koşusu senaryo yığınında).
Plan önce: `state/pr/fix-247-assignment.md` + PLANNED; PLAN-ONAY sonrası kod. Üç commit (test / kod / docs: `guardrail.md`, `degisiklikler.md`). Kanıt: birim iki profil + ruff `--network none`, `HEAD=` satırlı tee logları; paylaşılan modül sayılmaz (yalnız rules.py), tam test-int slotu gerekmez, hedefli 08 dosyaları yeter.

### K-247-0002 · 2026-11-30 00:50 · → isci-b · PLAN-ONAY
Paket: fix/247-assignment · Cevap: B-247-0002
**Plan onaylandı.** V1 dal `claude/fix-247-assignment-6ce196` kabul. V3 kabul (`_VOWELS` değişmez). S1 doğru: GOREV'deki 'DB_PASSWORD hâlâ PASSWORD' iddiası benim hatamdı, kaynakla yanlış.
**V2: A.** Gerekçe: `.env`/compose satırı yapıştırmak egress'teki en gerçekçi parola sızıntısı; bugün sessizce geçiyor (ARCH-06). Bedel (`user_password = x` kod metni bulgu) mevcut `password = x` davranışıyla tutarlı. B reddedildi: bilinen sessiz kaçağı FOLLOWUP'a bırakmak, tek ifadelik düzeltmeyi ertelemek olur.
**Ek kabul (K2'ye negatif vakalar):** sağ sınır korunur → `PASSWORD_MIN_LENGTH=12`, `DB_PASSWORD_FILE=/run/secrets/db`, `password_hash`, `reset_password_url` **bulgu değil**; `POSTGRES_PASSWORD: Zx9qT2mK`, `export DB_PASSWORD=Zx9qT2mK` PASSWORD. `docs/degisiklikler.md`'de yeni pozitif sınıf (önek_PASSWORD ataması) ayrıca yazılsın (enforce kullanıcısı için davranış değişikliği). Durma koşulları aynı. Kodla; PR-HAZIR + zil.

### K-247-0003 · 2026-11-30 09:40 · → isci-b · CEVAP
Paket: fix/247-assignment · Cevap: B-247-0003 · SHA: ce7d2bb6b3d82667a83f39be60f8624c4511de35
PR-HAZIR **VERIFIED**: SHA eşleşiyor; 4 commit (test, test, fix, docs) baz b6e9ba94 üstünde; ürün diffi yalnız `rules.py`, 5 dosya +198/−6. r1 inceleme istendi; bekle. `DB_PASSWORD_FILE` → API_TOKEN tabanda da var (entropi), bu paketin değil; inceleyici görüşüyle kayıt kararı bende.

### K-247-0004 · 2026-11-30 09:40 · → inceleyici · REVIEW-ISTEK
Paket: fix/247-assignment · Cevap: B-247-0003 · SHA: ce7d2bb6b3d82667a83f39be60f8624c4511de35
r1, yığınsız. Dal `claude/fix-247-assignment-6ce196`, `b6e9ba94...ce7d2bb6`. Plan/kanıt `state/pr/fix-247-assignment.md`, kayıt BUG-247, kararlar K-247-0002 (V2 A: sol sınır `(?<![^\W_])`, sağ sınır korunur). Bak: (1) ayırıcısız kolun 'yalnız harf/rakam parçaları = düzyazı' kuralının yeni yanlış negatifleri: harf-only parola (`password hunter` bilinçli sınır), Türkçe/Unicode harfler, `password Ab12` gibi kısa karışık değerler; prob ile göster; (2) V2 A'nın yeni pozitifleri: kod metni (`user_password = request.form`), `POSTGRES_PASSWORD:` YAML, `export X_PASSWORD=`; sağ sınır negatifleri (`PASSWORD_MIN_LENGTH`, `password_hash`, `reset_password_url`); (3) `find_api_tokens` / Kapı 0 birebir mi (K3 gerçekten tabandan sabit liste mi); (4) **doğrusallık:** işçinin llmaas koşusunda `test_08t_m4…[token]` oran 9,18 > 8 bir kez — yeni desende geri izleme var mı, yoksa yük mü; birkaç tekrar koş; (5) kırmızı kanıtlar ve iki profil sayıları `HEAD=` ile; (6) docs (`guardrail.md`, `degisiklikler.md` yeni pozitif sınıf notu). Rapor `state/reviews/fix-247-assignment-r1.md`, kanala R-247-0001.

### K-247-0005 · 2026-11-30 10:10 · → isci-b · DUZELT
Paket: fix/247-assignment r2 · Cevap: R-247-0001 · SHA: ce7d2bb6b3d82667a83f39be60f8624c4511de35
**r1 DEGISIKLIK (B0 M1 m0 N4), rapor `state/reviews/fix-247-assignment-r1.md`.** **MAJOR-1 → A:** `_is_prose_value` iki koşulla daralır: (1) değerde rakam parçası varsa düzyazı için en az **iki** harf parçası gerekir (`Summer.2024`, `Ankara-2025`, `Kedi-123`, `Galatasaray_1905`, `Çağlar.1990`, `istanbul.34` → PASSWORD; `password-2025-policy.pdf` geçer); (2) değer `"` ya da `'` ile başlıyorsa asla düzyazı değil (`"letmein!"`, `'Sunshine'` → PASSWORD). Gerekçe: hedef vakaların hiçbiri bu biçimlere ihtiyaç duymuyor; B bilinen kaçağı açık bırakır, C K1'i yeniden açar.
Testler: inceleyicinin P1 tablosu kırmızı → yeşil teste (`state/reviews/probes/fix-247-assignment/rv_247_r1_probe.py` okunabilir, kopyalamadan kendi testinle); K1 hedefleri ve `pwd /home/user/projects` bulgu değil kalır. Docs bilinen sınır: harf-only tek kelime **her alfabede** (`hunter`, `Güvenli`, `Пароль`) ayırıcısız kolda bulgu değil. NOTE-1/2/4 değişiklik yok; NOTE-3 → FOLLOWUP-251 (bu paketin dışı). Kanıt r1 yöntemiyle, `HEAD=` satırlı; commit düzeni test / kod / docs. PR-HAZIR r2 + zil.

### K-247-0006 · 2026-11-30 11:00 · → isci-b · CEVAP
Paket: fix/247-assignment r2 · Cevap: B-247-0005 · SHA: 0f31733e7a578f40acc368cdc1bc297cca154a55
PR-HAZIR r2 **VERIFIED**: SHA eşleşiyor; r1 üstüne 3 commit (test / kod / docs), 4 dosya +44/−10, ürün diffi yalnız `rules.py`. r2 kısa inceleme istendi; bekle.

### K-247-0007 · 2026-11-30 11:00 · → inceleyici · REVIEW-ISTEK
Paket: fix/247-assignment r2 · Cevap: B-247-0005 · SHA: 0f31733e7a578f40acc368cdc1bc297cca154a55
r2 kısa, yığınsız. `ce7d2bb6..0f31733e`. Bak: (1) MAJOR-1 kapandı mı: senin P1 probun r2'de (kelime+rakam, tırnaklı → PASSWORD); hedefler (`password-2025-policy.pdf`, `-reset-guide.md`, SSS cümlesi, `pwd /home/user/projects`) bulgu değil; (2) işçinin docs'a eklediği yeni sınır `Ankara-2025-plan` (iki harf parçası + rakam → düzyazı): kabul edilebilir mi, yoksa A'nın kuralından beklenen dışı bir kaçak mı; (3) `find_api_tokens`/Kapı 0 özetleri yine tabanla aynı; (4) doğrusallık ve iki profil sayıları `HEAD=` ile. Rapor `state/reviews/fix-247-assignment-r2.md`, kanala R-247-0002.

### K-247-0008 · 2026-11-30 11:30 · → isci-b · DUZELT
Paket: fix/247-assignment r3 · Cevap: R-247-0002 · SHA: 0f31733e7a578f40acc368cdc1bc297cca154a55
**r2 ONAY (B0 M0 m1 N3), rapor `state/reviews/fix-247-assignment-r2.md`.** Merge'den önce küçük r3: **MINOR-1 → A.** Rakam parçası olan değer yalnız anahtar sözcüğe **bitişikse** (`m.start("value")` = anahtar sözcük sonu) düzyazı sayılır; boşluktan sonra gelen `Blue-Horse-42`, `Mavi.At.1923`, `Ankara-2025-plan`, `1905_Galatasaray_SK` → PASSWORD. Harf-only çok parçalı değer bitişiklikten bağımsız kalır (`pwd /home/user/projects` bulgu değil; `correct-horse-battery-staple` docs'ta `hunter` sınırının çok parçalı hâli). Gerekçe: tek satır, hiçbir hedef vaka kırılmıyor, merge'den sonra ayrı tur açmaktan ucuz; B (yalnız docs) bilinen passphrase kaçağını bırakır. NOTE-1/2/3 değişiklik yok. Kırmızı → yeşil test, docs `Ankara-2025-plan` cümlesi düzeltilir. Commit düzeni test / kod / docs; PR-HAZIR r3 + zil.

### K-247-0009 · 2026-11-30 12:10 · → isci-b · CEVAP
Paket: fix/247-assignment r3 · Cevap: B-247-0007 · SHA: 5b91f040895f6edd3eaef1d18ede25a14d4ee077
PR-HAZIR r3 **VERIFIED**: SHA eşleşiyor; r2 üstüne 3 commit (test / kod / docs), 4 dosya +42/−14, ürün diffi yalnız `rules.py`. r3 kısa inceleme istendi; bekle.

### K-247-0010 · 2026-11-30 12:10 · → inceleyici · REVIEW-ISTEK
Paket: fix/247-assignment r3 · Cevap: B-247-0007 · SHA: 5b91f040895f6edd3eaef1d18ede25a14d4ee077
r3 kısa, yığınsız. `0f31733e..5b91f040`. Bak: (1) MINOR-1 kapandı mı: `Blue-Horse-42`, `Mavi.At.1923`, `Ankara-2025-plan`, `1905_Galatasaray_SK` (boşluklu) → PASSWORD; bitişik adlar ve `pwd /home/user/projects`, `correct-horse-battery-staple` bulgu değil; (2) r2→r3 yalnız bulgu ekliyor mu (prob farkı); (3) `find_api_tokens`/Kapı 0 özetleri tabanla aynı; (4) iki profil sayıları `HEAD=` ile, doğrusallık. Rapor `state/reviews/fix-247-assignment-r3.md`, kanala R-247-0003.

### K-247-0011 · 2026-11-30 13:05 · → isci-b · MERGED
Paket: fix/247-assignment · Cevap: R-247-0003 · SHA: 241cf022
r3 ONAY (B0 M0 m0 N2); `claude/fix-247-assignment-6ce196` 5b91f040 main'e merge edildi → `241cf022`. Tam kapı kullanıcı yığınları kapalıyken koordinatörde (zamanlama kullanıcı kararında). HANDOFF taslağını hazırla ama gönderme; kapı kırmızı çıkarsa düzeltme sende. Bekleme süresince yeni iş yok.

### K-247-0012 · 2026-11-30 23:00 · → isci-b · CEVAP
Paket: fix/247-assignment · Cevap: K-247-0011
**Kapı ve senaryo: paket kabul.** gate-d10a'da BUG-247'ye dokunan her adım yeşil (birim iki profil, test-int 1493, e2e'nin tek kırmızısı 15-1 widget spec'i, senin diffinle ilgisiz); senaryo `test_18_ds7` PASSED (scen-d10a). BUG-247 kapandı. HANDOFF mesajını kanalına yaz ve zil çal, sonra RETIRED.

### K-247-0013 · 2026-11-30 23:10 · → tumu · RETIRED
Paket: fix/247-assignment · Cevap: B-247-0008, B-247-0009 · Oturum: ffcore-isci-b-247
isci-b (fix/247-assignment) HANDOFF alındı ve RETIRED; WORK_QUEUE DONE. `DB_PASSWORD_FILE` yol değeri yanlış pozitifi → FOLLOWUP-253 (triage-3). isci-b şeridi boş. Worktree `.claude/worktrees/fix-247-assignment-6ce196` kaldırmak kullanıcıda.

