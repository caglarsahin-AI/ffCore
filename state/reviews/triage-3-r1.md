# triage-3 r1 inceleme (kod + güvenlik turu)

**Dal:** `claude/fix-followup-triage-3-fc32d7` · **SHA:** `802eda961b7c6f036493ce5cd4ef0f193d2a5310` · **Taban:** yeni main `38d159a7`
**Delta:** 27 commit, 34 dosya +953/−31 (FOLLOWUP-243, 248-253)
**İstek:** K-TR3-0008 · **İnceleyici:** ffcore-inceleyici-d9b (Opus 5.5) · **Tarih:** 2026-12-01 · **Yığın:** yok

**Sonuç: ONAY** · B0 M0 m1 N6

Yedi maddenin hepsi kodda ve testte karşılığını buluyor. 252'nin güven zinciri doğru kurulmuş:
- boş liste bugünkü davranış;
- sahte `X-Forwarded-For` yalnız güvenilir eşten ve yalnız en sağdaki adresle kabul ediliyor;
- Next zincirden çıktı.

Tek MINOR bir tutarsızlık: `*` reddediliyor, aynı etkiyi yapan `0.0.0.0/0` ve `::/0` kabul ediliyor. Merge'e engel değil.

## Yöntem

- **Kopya ve koşu:** `git archive 802eda96`; tools imajı `ffcore/tools:0.0.0-rv`, `--network none`, env dosyasız. İmajdaki uvicorn sürümü `0.54.0`, `uv.lock` ile aynı.
- **Prob:** `state/reviews/probes/triage-3/rv_tr3_r1_probe.py`. Kapsam:
  - `TRUSTED_PROXIES` doğrulayıcısı, 11 girdi;
  - gerçek `TrustedProxyHeaders` sarmalayıcısı, httpx ASGI üzerinden 12 eş/başlık vakası ve listenin değişmesi;
  - 253 için 17 metin, 251 için 4 metin, 248 için `UNMASKED_KEYS`.
- **Hedefli testler:** 13 dosya ×2 profil; kırmızı koşular 252 (`624f5511`) ve 253 (`82e89a95`) test commit'lerinde; ruff.
- **Kanıt:** `state/evidence/triage-3-r1-rv-{probe,unit}.log`, ikisi de `HEAD=802eda96…` satırıyla başlıyor.
- **Taşıma kontrolü:**
  - `git range-diff e28c00ed..8694a1dc 38d159a7..802eda96`: 27 commit'in hepsi `=`.
  - `git diff e28c00ed 38d159a7 -- backend frontend deploy scripts .env.example` boş; tabanda kod değişikliği yok.
  - Bu yüzden işçinin `8694a1dc`'deki tam koşuları bu SHA için geçerli.
- **İşçi kanıtı:** `state/evidence/triage-3/*.log` (35 dosya) ve `state/pr/triage-3.md` okundu.

## Odaklar

### (1) 252: istemci IP güven zinciri

**Ayar doğrulayıcı** (prob `V`):
- Boş ya da `" , "` → `[]`.
- IP, CIDR ve IPv6 kabul ediliyor.
- `*`, `tls-proxy` ve host bitleri dolu `10.0.0.1/8` → başlangıç hatası.
- `0.0.0.0/0` kabul ediliyor → MINOR-1.

**Sarmalayıcı** (`core/proxies.py`, prob `M`):

| Vaka | Sonuç |
|---|---|
| Boş liste, eş 172.18.0.9, XFF 203.0.113.7 | host = eş, scheme `http` (başlık yok sayılıyor; bugünkü davranış) |
| Güvenilir eş, XFF 203.0.113.7 | host 203.0.113.7, scheme `https` |
| Güvenilir eş, `1.1.1.1, 203.0.113.7` | 203.0.113.7 (soldaki sahte girdi yok sayılıyor) |
| Güvenilir eş, `203.0.113.7, <proxy>` | 203.0.113.7 (güvenilir hop atlanıyor) |
| Güvenilmeyen eş (Next 172.18.0.5) + XFF | host = eş |
| 127.0.0.1 eş, boş liste | 127.0.0.1 (örtük loopback güveni yok) |
| CIDR, IPv6 ve iki güvenilir hop | doğru istemci |
| Liste değişiyor (dolu → boş) | bir sonraki istekte uygulanıyor |
| Güvenilir eş, XFF `not-an-ip` | host `not-an-ip` → NOTE-2 |

- **Dockerfile:** `--no-proxy-headers`. uvicorn'un 127.0.0.1 için örtük güveni kapalı; tek kaynak ayar.
- **Katman:** `main.py`'da en son eklendiği için en dıştaki katman. Bu yüzden erişim logundan önce çalışıyor.
- **Tek yol:** `request.client.host` okuyan yalnız iki yer var (`core/audit.py:194`, `services/keys.py:139`) ve widget kovası audit/istek istemcisini kullanıyor. Başka `X-Forwarded-For` okuyucusu yok (`git grep`). Audit `ip`, widget IP kovası ve `allowed_cidrs` aynı kaynaktan besleniyor.
- **nginx `/api/` → backend:**
  - Location kendi `proxy_set_header`'ını tanımlamıyor, dolayısıyla http düzeyindeki `Host $host`, `X-Forwarded-For $proxy_add_x_forwarded_for` ve `X-Forwarded-Proto https` geçerli.
  - `proxy_buffering off` (SSE).
  - İşçinin gerçek nginx probu (`nginx-probe-252.log`): `/api/v1/runs/x/stream` backend'e gidiyor; istemcinin kendi `10.9.9.9`'u solda kalıyor, en sağda nginx'in gördüğü adres var; `Origin` ve çerez geçiyor.
  - `frontend/app` altında Next'in kendi `/api` route'u yok. Next rewrite'ı yalnız `/api/v1/:path*` idi; `/api/` → backend bir şeyi kırmıyor.
- **C6 ve çerez:**
  - `check_same_origin`, `Origin` başlığını `CONSOLE_ORIGINS` ayarıyla ve `Sec-Fetch-Site` ile karşılaştırıyor; Host ya da scheme kullanmıyor.
  - Çerezin `Secure` bayrağı ayardan geliyor.
  - `X-Forwarded-Proto https` artık `request.url.scheme`'i değiştiriyor, ama backend'de scheme'e dayanan URL üretimi yok (`url_for`, `base_url` ya da `request.url` kullanılmıyor).
  - tls altında C6 davranışı değişmiyor.
- **Entegrasyon testi** (`test_tr3_252_client_ip.py`):
  - Kilit kolu: bir kaynağın çöpü 429 alıyor, diğer kaynak 200.
  - Varsayılan davranış korunuyor.
  - `allowed_cidrs`: güvenilmeyen eşten gelen sahte başlık 403; soldaki istemci girdisi inanılmıyor.
  - İşçinin kırmızısı 2 failed, 1 passed (beklenen); yeşili `rebased-int-llmaas` 110 passed ve tam test-int'te.

### (2) 251: kaybeden aralık maskeleniyor

- `_resolve_keeping_residue`: `resolve_overlaps` değişmedi, PII yolu etkilenmiyor. Kaybeden adayın kazananlar dışında kalan parçası aynı kategoride ek bulgu oluyor.
- Yalnız ayraçtan, sayıdan ya da ortam değişkeni adından oluşan parçalar "inert" sayılıp bulguya dönüşmüyor.
- **Prob `O`:**
  - `AbCdEfGhIjKl_pwd=Zx9…` → API_TOKEN (sol parça) + PASSWORD.
  - `DB_PASSWORD=Zx9…` → yalnız PASSWORD; ad bulgu değil.
- `block` sonucu değişmiyor. `redact` testi parçanın göründüğü bir şey bırakmadığını gösteriyor.
- **Bilinen sınır:** tamamen büyük harfli bir parça ad gibi okunuyor. Docstring'de yazıyor. Vendor desenleri (`AKIA…`) ayrı bulgu olduğu için pratik etkisi dar.

### (3) 253: `*_FILE|_PATH|_DIR` mutlak yol muafiyeti

**Dar:**
- Muafiyet yalnız şu koşulları birlikte sağlayan atamada geçerli: büyük harfli ad, `_FILE`, `_PATH` ya da `_DIR` son eki, `:` ya da `=`, değerin `/` ile başlaması.
- **Prob `P` (muafiyet uygulanmayan vakalar):** göreli yol, küçük harfli ad, `_FILEX`, yol içinde `=` → bulgu kalıyor.
- **Vendor desenleri muafiyetten etkilenmiyor:** `sk-proj-…` ve `ghp_…` yol içinde de bulgu.
- 24 karakter ve üstü segment hâlâ denetleniyor (birim testi).
- `find_api_tokens` (Kapı 0) aynı yardımcıdan geçiyor. f247 sabiti güncel (`c95050f8`).

Sınır: segment başına < 24, toplam uzunlukta sınır yok → NOTE-3.

### (4) 249: arama aracının adları

- `graph.py:657`: yalnız `name == SEARCH_TOOL` iken `ctx.document_names`; başka araç `()`.
- `document_names` yalnız egress'ten geçen kaynaklardan dolduruluyor (`_egress_sources:270`, bloklanan eklenmiyor).
- `_name_spans` yalnız satır başındaki `[n] <ad>` biçimini muaf sayıyor. Parça metni tam denetleniyor; bulgu adın tamamen içinde olmalı.

### (5) 248: `kb_id` ve iki test düzeltmesi

- **`kb_id`:** `UNMASKED_KEYS`'e eklendi. Üst düzeyde, tam anahtar eşleşmesi (`k in UNMASKED_KEYS`); başka bir anahtarı açmıyor. Oran probu: uuid4 başına ≈ 1/430 (`probe-248-uuid-rate.log` 469 / 200000).
- **17_2:** Kök neden makul: paylaşılan veritabanında başka kullanıcıların argon2 tuzu ve özeti `eyJ` içerebiliyor. Daraltma yine bu oturum açmanın kullanıcı satırını ve başlangıçtan beri yazılan audit olaylarını tarıyor. Satırın varlığı da doğrulanıyor. Kanıt zayıflamıyor.
- **03c:** Kök neden gerçek: yığındaki agent-worker aynı Redis anahtarını her dakikanın 15. saniyesinde siliyor. Test artık kendi anahtarını kullanıyor; worker tiki taklit ediliyor. 3 tekrar ×57 passed.

### (6) 243: vLLM araç çağrısı ayrıştırıcısı

- `${VLLM_TOOL_CALL_PARSER:?…}` varsayılansız ve yalnız `docker-compose.vllm.yml`'de.
- Preflight boş değeri `vllm_tool_call_parser_missing` ile durduruyor.
- `.env.example` ve kapalı ağ docs'u güncel. GPU'da koşulmadı; docs bunu "Not verified" olarak yazıyor.

### (7) 250: messages en/tr

`nameSecret` iki dilde de var ve `GATE_REASONS`'a eklendi. Vitest kırmızısı 1 failed; önyüz kapısı 406 test.

### (8) Kanıtlar

| Kanıt | HEAD | Sonuç |
|---|---|---|
| İşçi tam test-int llmaas | `8694a1dc` (= `802eda96` kodu) | 1495 passed, 42 skipped, **1 failed** (`test_05b_s2_request_quota_blocks_the_call`; UTC dakika sınırı, iki çağrı 04:24:59,982 / 04:25:00,111) |
| İşçi tam test-int airgap | `8694a1dc` | 1496 passed, 42 skipped, 0 failed |
| İşçi tam birim ×2 (env dosyasız) | `8694a1dc` | 2634 passed, 42 failed (ortam kümesi, iki profilde aynı) |
| İşçi, 42'nin 22 dosyası `.env.test` ile ×2 | — | 249 / 249 passed |
| İşçi, taşınmış SHA birim ×2 ve int llmaas | `802eda96` | 160 / 160; 110 passed |
| Ben, hedefli 13 dosya ×2 | `802eda96` | llmaas 221, airgap 221 passed |
| Ben, kırmızı 252 | `624f5511` | 13 failed (tamamı) |
| Ben, kırmızı 253 | `82e89a95` | 9 failed, 8 passed (işçininkiyle aynı) |
| Ben, ruff check ve format (19 dosya) | `802eda96` | temiz |

05b düşüşü bu dalın dokunmadığı kota koduna ait. Airgap'ta ve 3 tekrarda geçti. Açıklama makul; FOLLOWUP önerisine katılıyorum.

## Bulgular

### MINOR-1 · `0.0.0.0/0` ve `::/0` kabul ediliyor; `*` ile aynı etki

- Doğrulayıcı `*`'ı fail-loud gerekçesiyle reddediyor, ama `0.0.0.0/0` (prob: `['0.0.0.0/0']`) ve `::/0` geçiyor.
- uvicorn bunları her eşi güvenilir sayacak biçimde uyguluyor (prob `cidr_trusted` aynı mekanizma).
- Sonuç: herhangi bir istemci `X-Forwarded-For` ile adres seçebiliyor; `allowed_cidrs` atlatılabiliyor ve audit `ip` sahteleşiyor.
- Docs "List only the proxy" diyor, ama `*` için kurulan koruma eşdeğer girişte yok.

**Seçenekler:**
- **A (önerim):** Doğrulayıcı `prefixlen == 0` olan ağları da `*` gibi reddeder; bir parametre ve bir test vakası. Daha geniş ağlar (ör. `/8`) operatörün kararı olarak kalır.
- **B:** Kabul et ve docs'a "`0.0.0.0/0` herkese güvenmek demektir" cümlesini yaz.

Merge'e engel değil. Varsayılan boş ve davranış operatör ayarına bağlı.

### NOTE-1 · Proxy adresi kalıcı değil; docs komutu iki adres yazıyor

- `tls-proxy` iki ağda: `default` ve `ingress`. Docs'taki `docker inspect` komutu ikisini de yazıyor; backend'in gördüğü yalnız `default` ağındaki adres.
- Konteyner yeniden yaratılınca adres değişiyor (docs bilinen sınır diyor). Eski adres güncellenmezse proxy güvenilmez olur ve istemci = proxy adresi olur; bu fail-closed.
- Eski adres başka bir konteynere (ör. istemci başlığını geçiren `frontend`) atanırsa o konteyner güvenilir olur.
- Overlay'de sabit `ipv4_address` (ve sabit alt ağ) operatör adımını ve bu riski kaldırır. Bilgi.

### NOTE-2 · Güvenilir eşin en sağdaki girdisi IP değilse `client.host` o metin oluyor

Prob `trusted_garbage_header`: `not-an-ip`. nginx en sağa daima `$remote_addr` eklediği için bu yapılandırmada ulaşılamaz. Yalnız yanlış davranan bir güvenilir proxy'de audit `inet` yazımı ve `allowed_cidrs` ayrıştırması hata verebilir. uvicorn davranışı; bilgi.

### NOTE-3 · 253 muafiyetinde toplam uzunluk sınırı yok

- `BACKUP_DIR=/<23>/<20>/<16>` (59 rastgele karakter) bulgu değil (prob `file_split_long`). Tek segmentte 16-23 karakter de muaf (`file_r20_seg`); muafiyetsiz aynı değer `KEY_FILE=/…` olarak 30 karakterlik token sayılırdı.
- Çıplak 16-23 karakter zaten yakalanmıyor (`bare_r20` `[]`); kayıp, yol biçimine sokulmuş değerlerle sınırlı.
- Vendor desenleri etkilenmiyor. İsteğe bağlı: yol toplamına bir üst sınır (ör. 128) ya da segment sayısı sınırı. Bilgi.

### NOTE-4 · tls altında `/api/` yanıtları Next'in çerçeve başlıklarını almıyor

- `next.config.ts` `headers()` (`frame-ancestors 'none'`, `X-Frame-Options: DENY`) artık `/api/` yanıtlarına eklenmiyor, çünkü yanıt doğrudan backend'den geliyor.
- nginx'in sunucu düzeyindeki HSTS ve `nosniff` başlıkları geçerli.
- JSON yanıtının çerçevelenmesi tıklama hırsızlığı yüzeyi değil; bilgi.

### NOTE-5 · Üç işçi logu `HEAD=` ile başlamıyor

- `probe-248-uuid-rate.log`: tek satır.
- `red-252-integration.log`: `TREE=96d3bf99…` ile başlıyor; ağaç ve kaynak dosya açık yazılmış.
- `up-test-int-2.log`: BuildKit çıktısıyla başlıyor.

Kırmızı ya da yeşil kanıt bunlara dayanmıyor; bilgi.

### NOTE-6 · Tam test-int taşıma öncesi SHA'da

Tam koşular `8694a1dc`'de yapıldı. `range-diff` birebir aynı ve taban kodu değişmedi (yukarıda doğrulandı); kanıt geçerli. Yalnız llmaas 1 failed, açıklaması (8)'de.

## Koşulan komutlar

| Komut | SHA | Sonuç |
|---|---|---|
| Prob (doğrulayıcı, sarmalayıcı, 253/251/248) | `802eda96` | yukarıdaki tablolar |
| pytest, hedefli 13 dosya ×2, env dosyasız | `802eda96` | 221 / 221 passed |
| pytest `test_tr3_252_trusted_proxies.py` | `624f5511` | 13 failed |
| pytest `test_tr3_253_file_paths.py` | `82e89a95` | 9 failed, 8 passed |
| ruff check ve format --check (19 dosya) | `802eda96` | temiz |
| `git range-diff` ve taban kod diff'i | — | 27 `=`, taban kodu aynı |

Koşu sonunda açık `ffcore-rv` konteyneri 0, volume'u 0.
