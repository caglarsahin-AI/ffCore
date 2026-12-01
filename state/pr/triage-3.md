# triage-3 · Dalga 10 FOLLOWUP triage'ı (243, 248, 249, 250, 251, 252, 253)

**Paket:** triage-3 · **Sınıf:** madde başına (aşağıda; en yüksek [B]) · **Branch:** `claude/fix-followup-triage-3-fc32d7` (masaüstü worktree `.claude/worktrees/fix-followup-triage-3-fc32d7`) · **Baz commit:** `e28c00ed66ab53298f41d7ae9d22198992c646a6`

Yazan: isci-b (lease `ffcore-isci-b-tr3`, local_f1708abd, Opus 5.5). GOREV K-TR3-0001. Kaynak: BLOCKERS 243, 248-253; `state/pr/fix-247-assignment.md`, `state/reviews/fix-247-assignment-r1.md` NOTE-3, `state/reviews/15-1-r1.md` MINOR-1, `state/evidence/15-1-test-int.log`. Kod e28c00ed'de okundu; secrets maddeleri yerel prob ile (`py -3.12`, yalnız `guardrails/`, ağsız; betik isci-b scratchpad'inde `probe_tr3_20261201.py`).

Commit düzeni: madde başına test / kod / docs (docs tek commit'te toplanabilir; K-SSE-0004).

## Plan

### 249 · `tool.post` arama sonucu belge adlarıyla · [A]

**Semboller:**
- `backend/ffcore/runtime/graph.py:607-633` `_search_tool`: sonuç metni `"[{n}] {document_name} ({breadcrumb})\n{text}"`; parçalar `_egress_sources` (`:240-270`) ile tek tek egress'ten geçer ve geçen adlar `ctx.document_names`'e eklenir.
- `graph.py:654` `tools`: `ctx.guard.check("tool.post", text, tool=name)` — `document_names` yok.
- `backend/ffcore/runtime/adapters.py:370` `check(..., document_names=())` zaten parametre alıyor; `guardrails/engine.py:228` `_name_spans` başlık deseni `^\[\d+\] <ad>(?=[ ,(]|$)` arama aracı biçimine uyar (docstring bunu zaten söylüyor).

**Seçim: A (önerilen) adları geçir.** `name == SEARCH_TOOL` iken `document_names=tuple(sorted(ctx.document_names))`; diğer araçların sonucu ad muafiyeti almaz (metin hiç muaf değil, fail-closed kalır). Gerekçe: tek satır, egress'in kurduğu muafiyetle aynı kaynak (ad Kapı 0'da taban adla denetlendi, KARAR 28 Kasım A); docs'a "bilinen sınır" yazmak (B) enforce'ta DS ana akışını arama aracıyla kullanan agent'ı bloklamaya devam ettirir. Muafiyet yalnız başlık konumundaki ad aralığı; parça metni tam denetlenir.

**Kırmızı test:** `backend/tests/unit/test_tr3_249_tool_post_names.py`: arama aracı sonucu `[1] ik-paylasim/qAikkhyecgYx9/izin (…)` + `secrets` `tool.post` `block` kuralı → bugün `BLOCKED_TOOL_TEXT`; sonra metin geçer. Negatif: aynı ad parça metninde geçerse bulgu; başka bir aracın sonucunda aynı ad bulgu.

### 251 · `resolve_overlaps` kaybeden API_TOKEN'ın dış aralığı · [A]

**Semboller:**
- `backend/ffcore/guardrails/recognizers/regex.py:132-150` `resolve_overlaps`: skor sonra uzunluk; çakışan aday bütünüyle atılır (PII dahil her yerde kullanılır).
- `backend/ffcore/guardrails/rules.py:167` `find_secrets` = `resolve_overlaps(_secret_hits(..., passwords=True))`; PASSWORD 0,9 (değer aralığı), API_TOKEN 0,8 (`_TOKEN`, `=` ve `/` içerir) → token anahtar sözcüğün solundan başlıyorsa sol parçası hiçbir bulguda değil.
- Prob: `AbCdEfGhIjKl_pwd=Zx9qW3eR7tY8uI` türü girdide PASSWORD değer aralığı kalır, `AbCdEfGhIjKl_pwd=` açıkta.

**Değişiklik:** `resolve_overlaps`'a dokunmadan (PII davranışı değişmez) `find_secrets` içinde: çözülmüş listeye girmeyen her secret adayının kazananların dışında kalan aralık(lar)ı aynı kategori, skor ve kanıtla (`… (outside an overlapping finding)`) ek bulgu olur. `block` sonucu değişmez (zaten bloklanıyor); `redact`/`mask` artık parçayı da maskeler. `find_api_tokens` (Kapı 0) aynı yardımcıyı kullanır (yalnız API_TOKEN'lar arasında; davranış farkı yok ama tek yol).

**Kırmızı test:** `backend/tests/unit/test_tr3_251_overlap_residue.py`: (1) `redact` eyleminde çıktı metninde sol parça kalmaz; (2) `block` kararı ve bulgu kategorisi aynı; (3) tam kapsanan kaybeden ek bulgu üretmez (`DB_PASSWORD=<token>` bugünkü tek bulgu); (4) 3000 rastgele örnekte her ham adayın her karakteri bir bulguda (özellik testi).

### 253 · `*_FILE=` / mutlak yol değeri · [A]

**Semboller:**
- `rules.py:53` `_TOKEN = [A-Za-z0-9_\-+/=]{24,}`: `DB_PASSWORD_FILE=/run/secrets/db` tek token (`=` içerir), `is_plain_identifier` `FILE=` parçasında düşer → API_TOKEN (prob doğruladı; `API_KEY_FILE=/etc/ffcore/keys/api` de).
- `POSTGRES_PASSWORD_FILE: /run/secrets/postgres_password`: ayrı token `/run/secrets/postgres_password` yine API_TOKEN (`postgres` içinde `stg` üç ünsüz → kelime değil).
- `/run/secrets/db` tek başına bulgu değil (zaten muaf).

**Değişiklik (eşik gevşemez):** `_TOKEN` döngüsünde ve Kapı 0 `find_api_tokens` yolunda, `(?P<key>[A-Z][A-Z0-9_]*_(?:FILE|PATH|DIR))\s*[:=]\s*(?P<path>/[\w.\-/]+)` biçimindeki atamada yol değeri muaf; koşullar: değer `/` ile başlar, her segment `[\w.-]+` ve **ENTROPY_MIN_CHARS'tan kısa** (tek segmentte uzun rastgele dizi yine denetlenir), anahtar adı `is_plain_identifier`'dan geçer. `KEY=` ile birleşik tek token, anahtar ve yol olarak ayrı değerlendirilir. Anahtarsız mutlak yol (`/home/user/projects/ffcore/backend`) bugünkü segment denetiminde kalır: bilinen sınır, docs'a yazılır (anahtarsız her yolu muaf saymak `/` ile başlayan base64'ü de muaf sayar = eşik gevşer).

**Kırmızı test:** `backend/tests/unit/test_tr3_253_file_paths.py`: `DB_PASSWORD_FILE=/run/secrets/db`, `POSTGRES_PASSWORD_FILE: /run/secrets/postgres_password`, `API_KEY_FILE=/etc/ffcore/keys/api`, `TLS_CERT_PATH=/etc/ssl/ffcore/server.crt` → bulgu yok (`find_secrets` ve `find_api_tokens`); negatif: `KEY_FILE=/` + 32 karakter rastgele tek segment, `API_KEY=/aZ9…` (`_FILE` yok), `PASSWORD=/run/secrets/db` (PASSWORD ataması bugünkü gibi bulgu), yol içinde `password=` ataması → bulgu kalır. Kapı 0 ad probu: `DB_PASSWORD_FILE=_run_secrets.txt` gibi adlar etkilenmez.

### 252 · `TRUSTED_PROXIES` ile istemci IP'si · [B] (yeni yapılandırma değeri; paylaşılan `core/config.py`, `main.py`)

**Semboller:**
- IP okuyan yerler: `backend/ffcore/core/audit.py:192-194` `request_context` (`request.client.host`; widget `/auth/exchange` IP kovası `api/widget.py:134` ve audit `ip` bunu kullanır), `backend/ffcore/services/keys.py:139` `api_key_resolver` (hata kovası `_failure_key(ip)` ve `:159` `address_allowed(ip, row.allowed_cidrs)`).
- `backend/Dockerfile:46` `uvicorn ffcore.main:app` — uvicorn 0.54 `proxy_headers` varsayılan açık, `forwarded_allow_ips` varsayılan `127.0.0.1` (konteynerde Next/nginx 127.0.0.1 değil → bugün başlık hiç kullanılmıyor; doğrulanacak).
- `deploy/tls/nginx.conf:20` `X-Forwarded-For $proxy_add_x_forwarded_for` (tls profili backend önünde).
- `backend/ffcore/main.py:85-87` middleware listesi.

**Seçim: A (önerilen) uvicorn'un `ProxyHeadersMiddleware`'i, açık ayarla (ARCH-09).** `Settings.trusted_proxies: list[str] = []` (`TRUSTED_PROXIES`, virgüllü IP/CIDR; her giriş `ipaddress` ile doğrulanır, geçersizse açılışta hata — fail-loud). `main.py`'de `ProxyHeadersMiddleware(trusted_hosts=settings.trusted_proxies)` en dışa; Dockerfile CMD'ye `--no-proxy-headers` (uvicorn'un örtük `127.0.0.1` güveni kapanır, tek kaynak ayar olur). Böylece `request.client.host` her yerde (audit, widget IP kovası, 03c `allowed_cidrs`, API anahtarı hata kovası) aynı tek yoldan gelir — ayrı yardımcı yazılmaz. Boş liste = bugünkü davranış (başlık yok sayılır). Zincirde güvenilmeyen ilk adres sağdan alınır (uvicorn davranışı; testle kanıtlanır). B (reddedildi): kendi `client_ip()` yardımcısı — uvicorn zaten sunuyor, ikinci ayrıştırıcı tutarsızlık riski.

**Kilitleme kolu (R-15-0001 MINOR-1, IP kovası doğrulamadan önce):** `TRUSTED_PROXIES` dolu iken kova gerçek istemci başına olur; tek kaynağın 300 çöp isteği yalnız kendi adresini kilitler (testle). Kova doğrulamadan önce sayılmaya devam eder (kimliksiz uçta DB ve imza işinden önce sınır bu kovanın amacı). Liste boşken (Next rewrite arkasında konsol adresi) kol açık kalır: docs'ta "TRUSTED_PROXIES boşken IP sınırı konsol örneği başınadır" bilinen sınır + kurulum notu. **KARAR-GEREK değil, varsayım:** "kol kapansın" ifadesini "yapılandırılmış dağıtımda kapanır" olarak okuyorum; boş listede de kapatmak için kovayı doğrulamadan sonraya almak gerekir, bu da çöp isteğe DB + imza işi açar. Koordinatör farklı okuyorsa PLAN-ONAY'da söylesin.

**Next tarafı:** `frontend` rewrite'ın `X-Forwarded-For` ekleyip eklemediği (Next `proxyRequest` `xfwd`) koddan/konteynerde doğrulanacak; eklemiyorsa `TRUSTED_PROXIES` yalnız nginx/tls arkasında anlamlıdır ve docs bunu söyler (önyüze başlık ekleyen kod bu PR'da yok, gerekirse ayrı kayıt).

**Kırmızı test:** `backend/tests/unit/test_tr3_252_trusted_proxies.py` (ayar doğrulama: boş, IP, CIDR, geçersiz → hata; ASGI düzeyinde güvenilir/güvenilmez eş + XFF zinciri → `request.client.host`), `backend/tests/integration/test_tr3_252_client_ip.py` (widget `/auth/exchange`: güvenilir proxy + iki farklı XFF → ayrı IP kovaları, birinin 300 çöpü diğerini kilitlemez; boş listede XFF yok sayılır; API anahtarı `allowed_cidrs` XFF istemcisine göre karar verir, güvenilmeyen eşten gelen XFF ile atlatılamaz). Paylaşılan modül (`core/config.py`, `main.py`) → PR-HAZIR öncesi kanalda **tam test-int SORU**.

### 250 · önyüz `name_secret` red nedeni etiketi · [A]

**Semboller:** `frontend/lib/knowledge.ts:44-61` `GATE_REASONS` (`name_secret` yok → `gateReason` ham kod döner); `frontend/messages/{en,tr}.json` `Documents.reasons` (Kapı 0 neden metinleri; GOREV'deki `knowledge` ad alanı yerine gerçek yer bu, `dataDump` vb. burada). Backend kodu: Kapı 0 `name_secret` (fix/secrets-paths).

**Değişiklik:** `name_secret: "nameSecret"` + en/tr metni ("The file name looks like a secret (API key or token); rename the file." / Türkçe karşılığı). Mevcut anahtar eşitliği testi (en/tr anahtar kümesi, `GATE_REASON_KEYS` → mesaj var mı) kırmızı → yeşil.

**Kırmızı test:** Vitest `frontend/lib/__tests__/knowledge*.test.ts` (varsa mevcut dosyaya; yoksa yeni): `gateReason("name_secret").key === "nameSecret"`; mesaj kapsama testi `GATE_REASON_KEYS`'in her birinin en/tr'de olduğunu zaten denetliyorsa ona güvenilir (uygulamada bakılacak).

### 243 · vLLM araç çağrısı bayrakları · [B] (yeni zorunlu yapılandırma değeri, overlay)

**Semboller:** `deploy/docker-compose.vllm.yml` `command` (bayraklar yok); `scripts/compose_preflight.py:253-259` `vllm` profili denetimi; `backend/tests/unit/test_12_95_vllm.py:49` `test_12_5c_vllm_overlay_service`; `.env.example` VLLM_* satırları; `docs/donanim.md` / `docs/kurulum-kapali-ag.md` vLLM bölümü.

**Değişiklik:** `command`'e `--enable-auto-tool-choice` ve `--tool-call-parser ${VLLM_TOOL_CALL_PARSER:?…}` (zorunlu, varsayılansız — model ailesine göre açık seçim, ARCH-10; docs'ta Qwen → `hermes` örneği). Preflight `vllm` profilinde `VLLM_TOOL_CALL_PARSER` boşsa açık hata satırı. `.env.example`'a ad + Türkçe açıklama. Docs: "GPU sunucuda doğrulanmadı; ilk GPU koşusunda bir araç turu + bir onay akışı kabul kriteri" (BLOCKERS 243 PENDING_ENV GPU kalır).

**Kırmızı test:** `test_12_95_vllm.py`'ye: overlay `command` iki bayrağı ve `VLLM_TOOL_CALL_PARSER` zorunluluğunu taşır; `docker compose config` (env ile, tools imajı içinde `--network none`) bayrakları çözer, değişken yokken hata verir; preflight testi (`test_12_compose_preflight.py`) değişken yokken kırmızı satır.

### 248 · kararsız testler · [A] (+ 08t_30b'nin altında bir ürün hatası, aşağıda)

1. **`test_08t_30b`** — kök neden bulundu (kaynakla): `knowledge/raw_ingest.py:253-266` `_text_findings` metadata'yı `ingest_mask.mask_metadata` ile tarar; `raw_staging.metadata_for` (`:215-226`) `kb_id`'yi (rastgele UUID) içerir; `UNMASKED_KEYS = {"source", "source_item_id", "text_filter"}` (`ingest_mask.py:92`) `kb_id`'yi dışlamaz. UUID'nin hex grupları tamamen rakam ve Luhn'u geçtiğinde `CREDIT_CARD` sayılır → `customer_data_suspected` ile ingest durur (15-1 test-int logu: `counts = {'CREDIT_CARD': 1, 'EMAIL_ADDRESS': 1}`, gövdede rakam yok). **Ürün etkisi:** aynı olasılıkla gerçek PRSIM ingest'i de durur ve `mask_metadata` `kb_id`'yi maskeleyip bozar. Düzeltme: `kb_id` `UNMASKED_KEYS`'e (sistem kimliği, içerik değil). Kırmızı test: rakamlı + Luhn geçen sabit UUID ile `_text_findings` → bugün `CREDIT_CARD 1`; sonra 0 ve `kb_id` maskelenmez. (Olasılık uygulamada ölçülür.)
2. **`test_17_2_oidc_no_tokens_stored_or_logged`** — aday (kaynakla): sorgu `users` tablosunun **tüm** satırlarını ve son 1 dakikanın **tüm** audit olaylarını `LIKE '%eyJ%'` ile tarar; başka testlerin kullanıcılarındaki rastgele base64 (parola özeti tuzu vb.) büyük/küçük harf duyarlı `eyJ` içerebilir (gate-fsp: users satırında 1). Düzeltme: sorgu bu testin kişisine (`person` e-postası/id) ve bu oturum açmanın audit olaylarına (request id ya da actor) daraltılır; işaretçi olarak `eyJ` yerine sahte sağlayıcının verdiği gerçek id_token/access token değerleri de aranır (daha güçlü kanıt). Uygulamada önce kaynak doğrulanır (hangi kolon `eyJ` taşıyabilir).
3. **`test_03c_1_service_down_after_5min`** — aday: `alerts.evaluate` tüm global kuralları ve paylaşılan Redis `SERVICE_DOWN_KEY` + DB dedup durumunu kullanır; sabit `now` (2026-10-31 12:00) başka bir 03c testinin aynı anda/öncesinde yazdığı durumla çakışabilir (sıra bağımlılığı) ya da yığındaki gerçek uyarı döngüsü (worker) aynı anahtarı yazar. Uygulamada: `alerts.evaluate`'in dedup ve anahtar kaynağı okunur, kök neden kanıtlanır (ilgili testleri ters sırayla/tekrarlı koşturma). Düzeltme test yalıtımı (anahtar ve dedup kaydı test başında temizlenir ya da test kendi `now`'ını benzersiz kullanır); ürün kodu yalnız gerçek hata çıkarsa.

**Kanıt:** her biri için düzeltme öncesi kırmızıyı üreten deterministik test (08t_30b: sabit UUID; 17_2: başka kullanıcıya `eyJ` içeren satır ekleyip eski sorgunun düştüğünü göster) + `pytest --count`/döngüyle 20× tekrar koşu logu.

### Değişecek dosyalar (touch-zone)

- `backend/ffcore/runtime/graph.py` (249, tek satır)
- `backend/ffcore/guardrails/rules.py` (251, 253)
- `backend/ffcore/core/config.py`, `backend/ffcore/main.py`, `backend/Dockerfile` (252)
- `backend/ffcore/knowledge/ingest_mask.py` (248/08t_30b)
- `frontend/lib/knowledge.ts`, `frontend/messages/{en,tr}.json` `Documents.reasons` (250)
- `deploy/docker-compose.vllm.yml`, `scripts/compose_preflight.py`, `.env.example` (243)
- testler: `backend/tests/unit/test_tr3_*.py`, `backend/tests/integration/test_tr3_252_client_ip.py`, `backend/tests/unit/test_12_95_vllm.py`, `backend/tests/unit/test_12_compose_preflight.py`, `backend/tests/integration/{test_17_2_oidc_flow,test_03c_alerts}.py`, Vitest dosyası
- docs: `docs/guardrail.md` (249/251/253), `docs/kanallar.md` + kurulum dokümanı (252), `docs/donanim.md` / `docs/kurulum-kapali-ag.md` (243), `docs/degisiklikler.md`
- `api/widget.py`: **dokunulmayabilir** (A seçiminde IP `request_context`'ten gelir); dokunulursa yalnız triage-3'te (K-GEN-0103).

### Sözleşme, yapılandırma, profil etkisi

- Yeni ayar `TRUSTED_PROXIES` (varsayılan boş = bugünkü davranış), yeni zorunlu `VLLM_TOOL_CALL_PARSER` (yalnız vllm overlay'inde). Donmuş sözleşme değişmez; OpenAPI değişmez. İki profil: 252 ve secrets testleri iki profilde koşar; 243 yalnız airgap+vllm profilinde anlamlı (preflight testi profili zorlar).
- Migration yok.

### Geri alma

Madde başına commit'ler bağımsız `git revert` edilebilir; `TRUSTED_PROXIES` boş bırakılınca davranış bugünküdür.

### Durma koşulları

- 252'de Next rewrite `X-Forwarded-For` göndermiyor ve düzeltmesi önyüz kodu istiyorsa: dururum, SORU.
- 248/03c'nin kök nedeni ürün kodunda (uyarı motoru) çıkarsa: kapsamı SORU ile sorarım.
- uvicorn `ProxyHeadersMiddleware` CIDR'ı ya da sağdan güvenilmeyen ilk adresi desteklemiyorsa: B'ye geçmeden SORU.

### Felsefe kontrolü

1. **ARCH-07:** Her madde mevcut bir yanlış pozitifi, güvenlik açığını ya da kararsızlığı kapatır; çekirdeğe kalıcı karmaşıklık: 251 küçük bir yardımcı, 253 dar bir anahtar+yol deseni, 252 bir ayar + platform middleware'i. Yeni kavram yok.
2. **ARCH-09:** 252'de kendi XFF ayrıştırıcısı yerine uvicorn `ProxyHeadersMiddleware`; 243 vLLM'in kendi bayrakları; 249 mevcut `_name_spans` ve `document_names` parametresi.
3. **ARCH-10 / ARCH-06:** `TRUSTED_PROXIES` açık liste, varsayılan kapalı, geçersiz giriş açılışta hata; uvicorn'un örtük `127.0.0.1` güveni `--no-proxy-headers` ile kapatılır (gizli davranış kalkar). `VLLM_TOOL_CALL_PARSER` varsayılansız zorunlu (`auto` yok). Eşik gevşemez; muafiyetler dar ve testli; 251 maskelemede sessiz açık bırakmayı kapatır.

## Varsayımlar ve sorular (PLAN-ONAY'da teyit)

- V1 dal adı uygulamanın verdiği `claude/fix-followup-triage-3-fc32d7`.
- V2 (249) A: adlar geçirilir.
- V3 (252) A: uvicorn middleware + `--no-proxy-headers`; kilitleme kolu yalnız yapılandırılmış dağıtımda kapanır, boş listede docs sınırı.
- V4 (253) muafiyet yalnız `*_FILE|_PATH|_DIR` anahtarlı mutlak yol; anahtarsız yol bilinen sınır.
- V5 (248) 08t_30b'nin ürün düzeltmesi (`kb_id` maskeden muaf) bu pakette.
- V6 sıra: secrets (253, 251, 249) → 248 → 250 → 243 → 252 (paylaşılan modül sona, tam test-int slotu onunla).

## PLAN-ONAY (K-TR3-0002) ve kesişim kuralı (K-152-0002)

- V1-V6 A onaylandı. 252: Dockerfile `--no-proxy-headers` komut bayrağı, sınıf [B]; PR notunda davranış değişikliği olarak yazılacak: **uvicorn'un örtük `127.0.0.1` proxy güveni kalktı**.
- **15-2 ile kesişim:** `backend/ffcore/core/auth.py` triage-3'e **yasak** (yalnız 15-2'de). `backend/ffcore/core/config.py`'ye yalnız **yeni satır** eklenir (`trusted_proxies` alanı ve doğrulayıcısı); mevcut satır değiştirilmez, yeniden sıralanmaz. İkinci merge rebase eder.
- `main.py`'de de yalnız ekleme (middleware satırı); 15-2 de `main.py`'ye dokunuyor, mevcut satır değişmez.

## Uygulama (PLAN-ONAY K-TR3-0002, 252 B K-TR3-0003, zone eki K-TR3-0004)

**Dal:** `claude/fix-followup-triage-3-fc32d7` · K-GEN-0105 ile `git rebase --onto main e28c00ed` (main `38d159a7`) · **son HEAD `802eda961b7c6f036493ce5cd4ef0f193d2a5310`** (27 commit; önceki uç `8694a1dc`, yedek dal `backup/tr3-pre-rebase-8694a1dc`). Aşağıdaki tablolarda SHA'lar taşıma öncesidir; eşleme bölüm sonunda. Commit düzeni madde başına test → kod; docs tek commit (`88f7d851`); bir stil commit'i (`8c96de74`, ruff).

### Madde başına sonuç

| Madde | Sınıf | Test commit → kod commit | Sonuç |
|---|---|---|---|
| 253 `*_FILE`/`_PATH`/`_DIR` mutlak yol | [A] | `71d38f7f` → `786ab330` (+ `1353724a` f247 sabiti) | anahtarlı mutlak yol muaf; segment ≥ 24 karakter, `_FILE`'sız ad, göreli yol, PASSWORD ataması bulgu kalır |
| 251 kaybedenin dış aralığı | [A] | `f5b5cfb6` → `18071ff5` | `find_secrets`/`find_api_tokens` kalıntıyı ayrı bulgu yapar; `resolve_overlaps` (PII) değişmez |
| 249 `tool.post` arama sonucu adları | [A] | `6591b0e7` → `778b0060` | yalnız `search_documents` sonucu `ctx.document_names` ile; diğer araçlar ad almaz |
| 248 `test_08t_30b` (ürün hatası) | [A] | `a33f22c6` → `841cae22` | `kb_id` `UNMASKED_KEYS`'te |
| 248 `test_17_2` | [A] | `b319e8cb` (tuzak kullanıcı, kırmızı) → `66694f99` (kapsam) | sorgu bu oturum açmanın satırlarına daraldı |
| 248 `test_03c_1` | [A] | `c919f972` (worker tiki, kırmızı) → `69ef8afb` (test anahtarı) | test kendi Redis anahtarını kullanır |
| 250 `name_secret` etiketi | [A] | `9c46c6e3` → `9f3898bb` | `GATE_REASONS` + `Documents.reasons` en/tr |
| 243 vLLM araç bayrakları | [B] | `b27088b0` → `ef8d2a43` | `--enable-auto-tool-choice`, `--tool-call-parser ${VLLM_TOOL_CALL_PARSER:?}`, preflight `vllm_tool_call_parser_missing`, `.env.example` |
| 252 `TRUSTED_PROXIES` | [B] | `96d3bf99` → `238c3818`; `98b7a5e7` → `466e0db2`; `49c2f1cb` → `290fe54e`; `cb991899` (entegrasyon); `8694a1dc` (compose) | uvicorn `ProxyHeadersMiddleware`, ayar doğrulaması, `--no-proxy-headers`, nginx `/api/` → backend, `x-app-env` satırı |

### Kök nedenler (248)

- **`test_08t_30b`:** `raw_ingest._text_findings` metadata'yı `mask_metadata` ile tarıyor; `metadata_for` rastgele `kb_id` UUID'sini içeriyor. Hex grupları 13+ rakam ve Luhn'u geçen UUID `CREDIT_CARD` sayılıyor → `customer_data_suspected` ile ingest duruyor ve `kb_id` maskeleniyor. Ölçüm: 200 000 rastgele uuid4'te 469 (%0,23, ~1/430) (`probe-248-uuid-rate.log`). Gerçek PRSIM ingest'i de aynı olasılıkla durur → ürün düzeltmesi.
- **`test_17_2_oidc_no_tokens_stored_or_logged`:** `LIKE '%eyJ%'` `users` tablosunun tamamında ve son 1 dakikanın tüm audit olaylarında arıyordu; paylaşılan test DB'sindeki başka kullanıcıların argon2 özetleri (base64 tuz + özet, ~65 karakter) `eyJ` içerebilir (≈1/4000 özet; `make_user` her testte yeni özet). Tuzak kullanıcıyla deterministik kırmızı.
- **`test_03c_1_service_down_after_5min`:** yığındaki `agent-worker` `evaluate_alerts`'i her dakikanın 15. saniyesinde (`cron(second=15)`) gerçek `/readyz` ile koşuyor ve aynı `ffcore:alerts:service_down_since` anahtarını siliyor/yazıyor. gate-fsp2 düşüşü 17:15:15,5'te (log zaman damgası), kapıda `ffmain-agent-worker-1` ayakta. Worker tikini taklit eden adımla deterministik kırmızı; düzeltme testin kendi anahtarı (`monkeypatch` modül sabiti).

### 252 güven zinciri (K-TR3-0003 şartları)

- Next 15.5.28 `router-utils/proxy-request.js`: dış rewrite http-proxy'yi `xfwd` olmadan kuruyor → istemci adresi eklenmiyor, istemcinin `X-Forwarded-For`'u aynen geçiyor. Bu yüzden Next güvenilmez; nginx `/api/` → backend.
- **Şart 1:** `location /api/` `proxy_buffering off`; `proxy_read_timeout 600s` http düzeyinde ortak (statik test `test_tr3_252_nginx_sends_the_api_straight_to_the_backend`).
- **Şart 2 (C6):** gerçek nginx 1.28 probu (`nginx-probe-252.log`): `/api/v1/auth/exchange`, `/api/v1/runs/x/stream` backend'e; `Host: ffcore.probe.test`, `Origin: https://ffcore.probe.test`, `Cookie` aynen; XFF `10.9.9.9, 127.0.0.1` (istemcinin sahte girişi solda, nginx'in gördüğü eş sağda); `Set-Cookie` dönüyor; `nginx -t` başarılı. `check_same_origin` `Origin`'i `CONSOLE_ORIGINS` ile karşılaştırır, çerezin `secure` bayrağı ayardan gelir (şemadan değil) → tls'de değişmez.
- **Şart 3:** `frontend/middleware.ts` `matcher: ["/widget/:path*"]`; `/api/` yolunda başlık yazmaz.
- **Şart 4:** tls'siz kurulum: `TRUSTED_PROXIES` boş, docs bilinen sınır (`docs/kanallar.md`, `docs/kurulum.md`).
- **Davranış değişikliği:** backend imajı uvicorn'u `--no-proxy-headers` ile başlatır; **uvicorn'un örtük `127.0.0.1` proxy güveni kalktı**, tek kaynak `TRUSTED_PROXIES`.
- Ayar doğrulaması fail-loud: ad, `*`, geçersiz CIDR (`10.0.0.0/33`, host bitli `10.0.0.1/8`) açılışı durdurur (uvicorn bunları sessizce literal sayardı).
- Sarmalayıcı (`core/proxies.py`) ayarı istek bağımlılığından okur, liste değişince yeniden kurar (test override'ı; `98b7a5e7` kırmızı).
- Bilinen sınır: proxy konteynerinin adresi yeniden yaratılınca değişebilir (docs: `up` sonrası kontrol). Sabit adres (compose `ipv4_address`) bu PR'da yok.

### Varsayımlar ve sapmalar

- 251 kalıntı süzgeci (`_is_inert`): ortam değişkeni adı, kimlik anahtar sözcüğü, kelime, kısa etiket ya da sayıdan oluşan kalıntı bulgu olmaz (`DB_PASSWORD=`, `POSTGRES_PASSWORD=`); planda yoktu, ilk uygulama `DB_PASSWORD=<token>` satırında anahtar adını da maskeliyordu (aşırı maskeleme). Bilinen sınır: büyük harfli token parçası ad sayılır (docs).
- 253 planındaki "anahtar adı `is_plain_identifier`'dan geçer" koşulu uygulanmadı: `LITELLM_CONFIG_PATH`, `POSTGRES_PASSWORD_FILE` gibi gerçek adlar kelime testinden geçmiyor; anahtar biçimi (`[A-Z][A-Z0-9_]*_(FILE|PATH|DIR)`) yeterli koruma, yol segment sınırı eşiği tutuyor.
- 250 mesajları `knowledge` değil `Documents.reasons` (K-TR3-0002 kabul).
- `api/widget.py`'ye dokunulmadı (IP `request.client.host`'tan, middleware ile).
- Önyüz testleri kendi `ffcore-tr3-nm` hacmimde (isci-c'nin `ffcore-15-nm` hacminden salt okunur kopya; onun hacmine yazılmadı).

### Çalıştırılan komutlar (tools `ffcore/tools:0.0.0-main`, `docker run --rm --network none`; kanıtlar `state/evidence/triage-3/`)

| Koşu | Sonuç | Kanıt |
|---|---|---|
| kırmızı 253 @ `71d38f7f` | 9 failed, 8 passed | `red-253-llmaas.log` |
| kırmızı 251 @ `f5b5cfb6` | 3 failed, 3 passed | `red-251-llmaas.log` |
| kırmızı 249 @ `6591b0e7` | 1 failed, 2 passed | `red-249-llmaas.log` |
| kırmızı 248 `kb_id` @ `a33f22c6` | 3 failed | `red-248-kbid-llmaas.log` |
| kırmızı 250 Vitest (`ffcore-tr3-nm`) | 1 failed, 8 passed | `red-250-vitest.log` |
| kırmızı 243 (çalışma ağacı, kod öncesi) | 3 failed, 45 passed | `red-243-airgap.log` |
| kırmızı 252 birim @ `96d3bf99` / nginx @ `49c2f1cb` / yeniden kurma @ `98b7a5e7` | 13 failed / 1 failed 23 passed / 1 failed 13 passed | `red-252-*.log` |
| yeşil guardrails etkileyen 55 dosya (env dosyasız) | 1041 passed, 28 failed: 27 `Settings` ortam + f247 sabiti (`1353724a` ile güncellendi) | `green-secrets-llmaas.log` |
| yeşil düşen 12 dosya `--env-file .env.test` | 241 passed | `green-secrets-envtest-llmaas.log` |
| yeşil 249 + fsp_4 + 08t_source_egress | 24 passed | `green-249-llmaas.log` |
| yeşil 248 `kb_id` + ingest_mask/raw_ingest testleri | 60 passed | `green-248-kbid-llmaas.log` |
| yeşil 243 (airgap) | 48 passed | `green-243-airgap.log` |
| `docker compose config` vLLM overlay | bayraklar çözülüyor; değişken yokken hata | `compose-config-243.log` |
| önyüz kapısı (lint, typecheck, check:api, Vitest) | 0; 70 dosya 406 test | `green-250-frontend-gate.log` |
| nginx 1.28 başlık probu (iç ağ, sahte backend) | şart 2 kanıtı | `nginx-probe-252.log` |
| ruff check + format --check | temiz, 651 dosya | (stil commit'i `8c96de74`) |
| tam birim + sözleşme llmaas (env dosyasız) @ `8694a1dc` | 2634 passed, 42 failed: hepsi `Settings` alanı eksik (env dosyasız ortam kümesi) | `full-unit-llmaas.log` |
| tam birim + sözleşme airgap (env dosyasız) @ `8694a1dc` | 2634 passed, 42 failed; düşen küme llmaas ile birebir aynı | `full-unit-airgap.log` |
| ilk test-int denemesi | yığın kuruldu ama disk 14,9 GiB < 15 GB, test koşmadan `down -v` (B-TR3-0007, K-TR3-0005 A) | `up-test-int.log` |
| yığın `ffcore-tr3` (K-TR3-0006, B-TR3-0009) @ `8694a1dc` | `up --wait --build` yeşil; disk build sonrası 16 895 MiB (≥ 15 GB) | `up-test-int-2.log` |
| **tam test-int llmaas** @ `8694a1dc` | 1495 passed, 42 skipped, **1 failed**: `test_05b_s2_request_quota_blocks_the_call` (aşağıda: bu dalla ilgisiz zaman kararsızlığı) | `test-int-full.log` |
| **tam test-int airgap** @ `8694a1dc` | 1496 passed, 42 skipped, 0 failed | `test-int-full-airgap.log` |
| kırmızı 252 entegrasyon @ `96d3bf99` ağacı + `test_tr3_252_client_ip.py` (`ffcore` arşivden yüklendi) | 2 failed (kilit kolu 429, `allowed_cidrs` 403), 1 passed (varsayılan davranış) | `red-252-integration.log` |
| 248 + 05b + 252 tekrar (17_2, 03c_alerts, 08t_30, 05b, tr3_252) × 3 | 57 passed × 3 | `repeat-248-run{1,2,3}.log` |
| env dosyasız düşen 42'nin 22 dosyası `--env-file .env.test` | llmaas 249 passed, airgap 249 passed | `env42-envtest-{llmaas,airgap}.log` |
| **taşınmış SHA** `802eda96` birim (tr3, f247, compose, vllm; `.env.test`) | llmaas 160 passed, airgap 160 passed | `rebased-unit-{llmaas,airgap}.log` |
| taşınmış SHA birim 252 (env dosyasız) | llmaas 14 passed, airgap 14 passed | `rebased-unit-252-{llmaas,airgap}.log` |
| taşınmış SHA test-int (17_2, 03c_alerts, 08t_30, tr3_252, 15_1 widget, 03c_keys) llmaas | 110 passed | `rebased-int-llmaas.log` |
| `down -v` | 0 konteyner, `ffcore-tr3_*` hacimleri silindi; disk 16 968 MiB | - |

**Taşıma (K-GEN-0105):** `git range-diff` 27 commit'in hepsi `=` (yama birebir); main'in getirdiği yalnız `state/`, `assets/` (icons dışı), `KARARLAR.md`, `.gitignore`; `git diff 8694a1dc 802eda96 -- . ':!state' ':!assets' ':!KARARLAR.md' ':!.gitignore'` boş → kod ağacı aynı, tam koşular geçerli. `main..HEAD` yalnız bu paketin 27 commit'i; diff'te `assets/` yok. Önyüz kapısı (Vitest) yeniden koşulmadı: `frontend/` ağacı aynı.

**`test_05b_s2_request_quota_blocks_the_call` (ilgisiz, kararsız):** kota `rpm` UTC takvim dakikası (`api/quotas_schemas.py` "Calls per minute (UTC)", `services/quota.py` `REQUEST_WINDOWS`). Log: birinci çağrı 04:24:59,982, ikinci 04:25:00,111 → dakika sınırını aştı, iki çağrı ayrı pencerede, ikincisi geçti. Bu dal `mcp_publish`/kota koduna dokunmuyor; airgap tam koşuda ve 3 tekrarda geçti. Öneri FOLLOWUP: testi dakika sınırından uzak başlat ya da saati sabitle (`rph` gibi geniş pencere de olur).

**SHA eşlemesi (eski → taşınmış):** 71d38f7f→82e89a95 786ab330→f56f22a2 f5b5cfb6→dbbe4bfb 18071ff5→759b58eb 1353724a→c95050f8 6591b0e7→8ea4051d 778b0060→c731cd97 a33f22c6→be9899f1 841cae22→6c662640 b319e8cb→87f5c233 66694f99→106f0a05 c919f972→735a48a1 69ef8afb→519b96d1 9c46c6e3→8bbd49d6 9f3898bb→5ce4e0da b27088b0→842f3ec2 ef8d2a43→18f9e4ed 96d3bf99→624f5511 238c3818→f0670af9 8c96de74→0a662c9e 49c2f1cb→2f997532 290fe54e→9741f2d1 98b7a5e7→b758c751 466e0db2→0783d361 cb991899→c4fa2654 88f7d851→4c91e908 8694a1dc→802eda96

## r2 (K-TR3-0009 DUZELT): `/0` ağı reddi

**HEAD `30e7c5ba842d93307d022d19d7063a4228308a32`** (taban main `38d159a7`; `main..HEAD` 30 commit = r1'in 27'si + 3).

| Commit | İçerik |
|---|---|
| `20cd5b30` test | `test_tr3_252_every_address_network_stops_the_start`: `0.0.0.0/0`, `::/0`, `10.0.0.5,0.0.0.0/0`, ` ::/0 ` açılışı durdurur, mesaj "every address" |
| `e5fe5c61` kod | `core/config.py` `_trusted_proxies`: `prefixlen == 0` ağ → `ValueError` ("covers every address; list the proxy's own address or network"). Değişen satırlar bu PR'ın eklediği doğrulayıcı (K-152-0002: main'deki satıra dokunulmadı) |
| `30e7c5ba` docs | `docs/kurulum.md`, `docs/degisiklikler.md`, `.env.example` yorumu |

| Koşu | Sonuç | Kanıt |
|---|---|---|
| kırmızı @ `802eda96` + test dosyası (= `20cd5b30` içeriği) | 4 failed (yeni parametreler), 14 passed | `red-252-r2-llmaas.log` |
| yeşil @ `30e7c5ba` 252 birim + compose preflight, llmaas / airgap | 58 passed / 58 passed | `green-252-r2-{llmaas,airgap}.log` |
| ruff check + format --check (değişen 2 dosya) | temiz | - |

Kapsam: yalnız `/0`; `/1` gibi geniş ağlar reddedilmez (talimat `/0`; geniş ağ listelemek docs'taki "yalnız proxy'yi listele" kuralının ihlali, kod onu ayırt edemez). Tam test-int koşulmadı (K-TR3-0009: gerekmez).
