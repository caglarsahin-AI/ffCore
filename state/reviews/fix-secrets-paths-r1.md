# fix/secrets-paths r1 inceleme

**Paket:** fix/secrets-paths (BUG-246) · **Dal:** `claude/secrets-paths-8626a1` · **SHA:** `15826dd8e93df4f9f5cc9e36ab0751c7d624c30e` (baz `941cbf97`, 3 commit: `7b1f5258` test, `b9830b6d` kod, `15826dd8` docs) · **İstek:** K-SEC-0004 · **İnceleyici:** ffcore-inceleyici-d9b (Opus 5.5) · **Tarih:** 2026-11-27 · **Yığın:** yok

**Sonuç: DEGISIKLIK** · B0 M1 m1 N4

`/` segment düzeltmesi (A) doğru ve dar: belge yolları artık bulgu değil, rastgele `/`'lı sırlar hâlâ bulgu. Kapı 0 ad denetimi (B) koordinatörün şüphelendiği yerden delik: parola anahtar sözcüğü bir sırrın önündeyse `resolve_overlaps` API_TOKEN bulgusunu siliyor ve ad Kapı 0'dan `ok` geçiyor (MAJOR-1). Düzeltme küçük; MAJOR-1 kapanınca ONAY.

## Yöntem

- `git archive 15826dd8` ve `git archive 7b1f5258` kopyaları (scratchpad `psec/`, `psecred/`); tools imajı `ffcore/tools:0.0.0-rv`, `--network none`, `.env.test`.
- Prob `state/reviews/probes/fix-secrets-paths/rv_sec_r1_probe.py` (dal dışı): P1 Kapı 0 + parola sözcüğü, P2 `/` bölmesinin yanlış negatifleri (seed 246, şekil başına 2.000), P3 aynı adın egress kararı.
- Kanıt: `state/evidence/fix-secrets-paths-r1-rv-probe.log`, `state/evidence/fix-secrets-paths-r1-rv-unit.log` (ikisi de `HEAD=15826dd8…` ile başlar).

## Bulgular

### MAJOR-1 · Parola sözcüğünden sonra gelen sır Kapı 0'dan geçiyor (odak 2, doğrulandı)

`find_secrets` (`backend/ffcore/guardrails/rules.py:137`) çakışan bulguları `resolve_overlaps` ile eliyor; sıralama önce skor (`recognizers/regex.py:141`). `password-<sır>` biçiminde `_ASSIGNMENT` değeri `-<sır>.txt` (PASSWORD 0.9), `_TOKEN` ise `password-<sır>` (API_TOKEN 0.8); ikisi çakışıyor, PASSWORD kalıyor. `scope.gate0_upload` (`backend/ffcore/knowledge/scope.py:58`) yalnız `category == "API_TOKEN"` sorduğu için boş görüyor ve ad geçiyor.

P1 (prob logu; `raw` = çakışma elemeden önceki bulgular):

| Ad | `gate0_upload` | Çözülmüş | Ham |
|---|---|---|---|
| `anahtar-Zx9qT2mK7vB4nR8wL1pY6sD3h.txt` (K4 kontrolü) | `skipped/name_secret` | API_TOKEN | API_TOKEN |
| `password-Zx9qT2mK7vB4nR8wL1pY6sD3h.txt` | **`ok`** | PASSWORD | PASSWORD, API_TOKEN |
| `pwd-…`, `Şifre-…docx`, `password …txt` (boşluk) | **`ok`** | PASSWORD | PASSWORD, API_TOKEN |
| `it/password-policy/Zx9q….md` (sır klasörden sonra) | **`ok`** | PASSWORD | PASSWORD, API_TOKEN |
| `password-reset/wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY.md` | **`ok`** | PASSWORD | PASSWORD, API_TOKEN |
| `password_…pdf`, `parola_…txt` (`_` sözcük karakteri, `\b` yok) | `skipped/name_secret` | API_TOKEN | API_TOKEN |
| `password-AKIA…`, `password-ghp_…` (vendor 0.95) | `skipped/name_secret` | API_TOKEN | — |

`gate0.decide` de aynı sonucu veriyor (veri kaynağı ve ek yolu). Önemli bir ayrıntı: `_ASSIGNMENT` değeri boşluğa kadar her şeyi alıyor. Bu yüzden yolun herhangi bir yerindeki `password-`/`pwd-`/`şifre-` parçası, arkasındaki bütün yolu (klasörler ve dosya adı) Kapı 0'ın gözünden saklıyor.

**Etki.** Kapı 0'ın hedefi, yani "anahtar taşıyan ad bilgi tabanına girmez" (`test_fsp_2` docstring'i, `docs/bilgi-tabani.md`), bu sınıf için tutmuyor. Egress'te aynı ad PASSWORD bulgusu üretiyor (P3):
- `enforce`: kendini gösteren ad cevabı engelliyor (`block`). Bu durumda belge girdikten sonra kendisine dayanan her cevabı kalıcı olarak engeller: kayıtlı bir Kapı 0 reddi yerine tekrarlanan `guardrail_block` olur.
- `monitor` (`secrets` için varsayılan politika, `docs/guardrail.md` tablo 151): cevap geçiyor (`allow`), yani ad SOURCES başlığıyla dışarı çıkıyor.

V2 A kararı (K-SEC-0002) "PASSWORD bulguları adda sayılmaz" diyordu, "PASSWORD'ün arkasındaki API token sayılmaz" demiyordu. Bu kararın yan etkisi, bilinçli bir sınır değil.

**Öneri.** Kapı 0, API_TOKEN bulgularını çakışma elemesinden önce, PASSWORD olmadan değerlendirsin. Bunun için `rules.py`'de `find_secrets(text, *, categories=None)`, PASSWORD kolunu atlayıp `resolve_overlaps`'tan önce süzebilir, ya da ayrı bir `has_api_token(text)` yardımcısı yazılabilir. `scope.gate0_upload` onu çağırır. Egress davranışı değişmez.

**Kabul testleri** (`test_fsp_2`'ye kırmızı → yeşil):
- `password-<sır>.txt`, `pwd-<sır>.md`, `Şifre-<sır>.docx`, `password <sır>.txt` ve `it/password-policy/<sır>.md` → `skipped/name_secret`.
- `password-reset-guide.md`, `şifre-sıfırlama-talimatı.docx` ve `parola_politikasi.pdf` → `ok` (mevcut testler).
- `gate0.decide` aynı sonucu verir.

### MINOR-1 · İşçi kanıt loglarında `HEAD=` satırı yok

`state/evidence/fix-secrets-paths/*.log` dosyalarının 8'inin de ilk satırı pytest ya da ruff çıktısı; hangi SHA'da koşulduklarını log kendisi söylemiyor. Kural, her logun `HEAD=<sha>` satırıyla başlamasını istiyor. PR notu da docs commit'inin tam koşu sırasında atıldığını yazıyor. Bu MINOR'u bağımsız koşum hafifletiyor:
- `7b1f5258`'de 9 failed, 11 passed; işçinin `red-20261127.log`'uyla aynı 9 test.
- `15826dd8`'de hedefli 89 passed, hem llmaas hem airgap; işçinin sayısıyla aynı.
- Ruff temiz.

Düzeltme turunda loglar `HEAD=` ile başlasın.

### NOTE-1 · `/` bölmesinin yanlış negatifleri (odak 1)

P2 (2.000 rastgele değer, seed 246; eski `[-_]`, yeni `[-_/]`):

| Şekil | Eski | Yeni | Kaybedilen |
|---|---|---|---|
| base64, 40 karakter | 1999 | 1999 | 0 |
| AWS secret biçimi, 40 karakter | 2000 | 2000 | 0 |
| 4×10 harf+rakam, `/`'lı | 2000 | 2000 | 0 |
| 3×9 rastgele küçük harf, `/`'lı | 2000 | 2000 | 0 |
| 3×9 küçük harf+rakam, `/`'lı | 2000 | 2000 | 0 |
| 3×8 sesli-sessiz sırayla ("sinunibe/lopenufe/dirupupo") | 1642 | 0 | 1642 |

Gerçekçi sır biçimlerinde kayıp yok. Kayıp yalnız telaffuz edilebilir uydurma sözcüklerde; bunlar `-` ile birleşince zaten muaftı (`is_plain_identifier` tasarımı). `/` aynı muafiyeti alıyor. Bilinçli ve tutarlı; yeni bir zayıflık değil.

### NOTE-2 · Kapı 0 sırası ve yollar (odak 3)

- Ad denetimi `gate0_upload`'ın başında, biçim ve boyuttan önce. `gate0.decide`'de önce `name_invalid`, sonra ad.
- Çağıranların hepsi `gate0_upload`'dan geçiyor:
  - elle yükleme (`ingest.py:297`, API `api/knowledge.py:439` aynı fonksiyon);
  - ek dosya (`ingest.py:400`, gerçek dosya adı `name` ile);
  - ham ingest (`ingest.py:740`, `document.filename` = `document_filename(source.key, …)` tam yol);
  - kaynak motoru (`sources/engine.py:524` ve `:638`, `gate0.decide` üzerinden).
- Küçük not: `engine.py:524` erken denetimi yalnız `item.size` biliniyorsa ve yalnız dosya adının son parçasıyla koşuyor. Tam yol `ingest_from_raw` içinde, `fetch_raw` sonrasında denetleniyor ve belge orada `skipped/name_secret` oluyor. Ham içerik bu arada kurum içi raw alanına yazılmış oluyor; dışarı çıkış yok. Bilgi.
- Mevcut belgeler yeniden denetlenmiyor. Bu bilinçli ve docs'ta yazılı (`docs/degisiklikler.md` "To do"; PR notu "Kalan riskler").

### NOTE-3 · Testler (odak 4)

- K1, K3 ve K4 kırmızıdan yeşile geçiyor (bağımsız koşu, yukarıda).
- K3 gerçek motoru kullanıyor: `engine.evaluate` ve gerçek `prompting.user_message`, iki veri kaynağı yolu, `secrets` kuralı `enforce`'ta egress → `allow`. Kod yokken `block` / `secrets#0 failed`.
- K2 kod öncesinde de yeşildi; işçi bunu açıkça yazmış. Testin amacı muafiyetin genişlemediğini göstermek; doğru.
- Eksik: K4'te parola sözcüğü + sır ad vakası yok (MAJOR-1'in testi).

### NOTE-4 · "env dosyasız 41 failure ortam kaynaklı" iddiası (odak 5) doğru

`green-full-{llmaas,airgap}` loglarında 41 failed, 2409 passed. `E` satırları:
- 33 adet `ValidationError … for Settings`;
- 198 adet `Field required` (`obo_jwt_secret`, `offline`, `secret_key`, `fernet_key`, `embed_dim`, `service_token`, `guardrail_egress_*`).

Bir test (`Expected regex: 'eval_advance_interval_invalid'`), Settings doğrulaması önce düştüğü için başka bir hata görüyor; o da aynı kaynaktan. Değişen modüllere (`guardrails`, `scope`, `gate0`) bağlı bir hata yok. `.env.test` ile 21 dosyalık yeniden koşu 248 passed (iki profil). Rerun logu dosya listesini basmıyor; listeyi PR notundan aldım.

### Docs (odak 6)

Docs doğru ve yeterli:
- `docs/guardrail.md`: tablo satırı + "Paths (BUG-246)" bölümü; bilinçli sınırlar ve BUG-247 notu var.
- `docs/bilgi-tabani.md`: format tablosu + Kapı 0 maddesi.
- `docs/veri-kaynaklari.md`: neden tablosu.
- `docs/degisiklikler.md`.

MAJOR-1 düzeltmesiyle `bilgi-tabani.md` cümlesinin genişletilmesi önerilir: "password-keyword rule does not count here" yanında "an API token after a password keyword still counts".

## Koşulan komutlar

| Komut | SHA | Sonuç |
|---|---|---|
| prob P1-P3 | 15826dd8 | MAJOR-1 doğrulandı; P2 tabloda; P3 enforce `block` / monitor `allow` |
| pytest fsp_1, fsp_2, 08_egress_enforce, 08t_secrets_short, 08t_secrets_linear | 15826dd8 | llmaas 89 passed · airgap 89 passed |
| pytest fsp_1, fsp_2 | 7b1f5258 | 9 failed, 11 passed (beklenen kırmızı) |
| ruff check + format --check (değişen 5 Python dosyası) | 15826dd8 | temiz |

Koşu sonunda `ffcore-rv` konteyner 0, volume 0.
