# fix/secrets-paths r3 inceleme (kısa)

**Paket:** fix/secrets-paths (BUG-246) · **Dal:** `claude/secrets-paths-r3` · **SHA:** `5bb58fdd12851b3fdd11a692aaa01d5ea29347e0`
**Delta:** `4f502b57..5bb58fdd`, 3 commit: `2a2d16c0` test, `a0facf0a` kod, `5bb58fdd` docs
**İstek:** K-SEC-0012 · **İnceleyici:** ffcore-inceleyici-d9b (Opus 5.5) · **Tarih:** 2026-11-27 · **Yığın:** yok

**Sonuç: ONAY** · B0 M0 m0 N4

Ürün diffi tek satır: `gate0_upload`, `find_api_tokens(PurePosixPath(filename).name)` çağırıyor. Confluence yolları artık Kapı 0'dan geçiyor. Dosya adındaki sır hâlâ reddediliyor; r1 MAJOR-1 de korunuyor. Klasördeki sır Kapı 0'dan geçiyor ve egress'te yakalanıyor. Bu, K-SEC-0010'da kararı verilmiş bilinen sınır.

## Yöntem

- Kopyalar `git archive` ile alındı: `5bb58fdd` ve `2a2d16c0`.
- Koşular tools imajı `ffcore/tools:0.0.0-rv` içinde, `--network none` ile.
- Prob: `state/reviews/probes/fix-secrets-paths/rv_sec_r3_probe.py` (dal dışında).
  - Q1: Kapı 0'ı 20 adla sınar.
  - Q2: Klasördeki sırrı gerçek `prompting.user_message` SOURCES başlığından ve gerçek motordan (`evaluate`) geçirir; egress `enforce` ve `monitor` kipleriyle koşar.
- Kanıt: `state/evidence/fix-secrets-paths-r3-rv-{probe,unit}.log` (ikisi de `HEAD=5bb58fdd…` satırıyla başlar).

## Odaklar

### (1) Taban ad tüm çağıranlarda doğru

Ad denetimi `gate0_upload`'ın içinde. Bu yüzden her çağıran aynı kuralı alıyor:

| Çağıran | Gelen ad |
|---|---|
| Elle yükleme (`ingest.py:297`; API `api/knowledge.py:430` aynı yoldan) | `upload.filename` |
| Ek (`ingest.py:400`) | Gerçek ek adı |
| Ham ingest (`ingest.py:740`) | `document.filename`, yani `document_filename(source_key, external_id, …)` göreli yolu |
| `engine.py:524` ve `:638` | `gate0.decide`, o da `gate0_upload`'ı çağırıyor |

Bağlayıcı yolları (`confluence/DEMO/2001/2001.md`, `confluence/ENG/12345678/architecture-overview.md`) `upload` ve `decide` ile `ok` dönüyor. r2'de tam yol `API_TOKEN` olarak reddediliyordu (Q1, `full_path_api` sütunu).

**`\` ayırıcı:** Bkz. NOTE-2. Güvenli yönde: sırrı gözden kaçırmıyor, Windows yoluna da yanlış red vermiyor.

### (2) r1 MAJOR-1 korunuyor

- r1 P1 adlarının yedisi de `skipped/name_secret`: `password-`, `pwd-`, `Şifre-`, boşluklu, `it/password-policy/<sır>.md`, `anahtar-`, `password_`.
- Meşru adlar `ok`: `password-reset-guide.md`, `şifre-sıfırlama-talimatı.docx`, `ik-paylasim/...`.
- `test_fsp_3_secret_in_file_name_still_refused` aynı davranışı bağlayıcı yolu altında sabitliyor (`confluence/DEMO/2001/password-<sır>.txt`).

### (3) `SECRET_NAMES[1]` sınır iddiası ve egress testi

- Testte kullanılan `find_secrets` gerçek fonksiyon. Ancak SOURCES başlığı elle kurulmuş: `[1] <yol> (score 0.82)`. Gerçek biçim `[n] <ad> (updated <gün>) <breadcrumb>`.
- Q2 aynı denetimi gerçek `user_message` ve gerçek motorla koştu. Klasörde sır taşıyan altı adın hepsi bulgu verdi:
  - `export/wJalr…`, `AKIA…/notes.md`, `confluence/<sır>/2001/2001.md`, `keys/Zx9qT2mK7vB4/nR8wL1pY6sD3hQ.md` ve `export\<sır>\notes.md`: `API_TOKEN`.
  - `password-reset/<sır>/notes.md`: `PASSWORD`.
  - Altısında da `enforce` → `block`, `monitor` → `allow`.
- Testteki elle kurulmuş başlık sonucu değiştirmiyor; iddia doğru.

### (4) Test-int ve tam koşu kanıtı

- İşçinin `r3-test-int-*` logları `HEAD=5bb58fdd… Yigin=ffsecr3` satırıyla başlıyor.
  - Üç test: 4 passed (`test_08t_22` dosyasının 3 testi ve `test_19_r1`).
  - `test_19_ingest_raw.py` ile `test_08t_22` birlikte: 24 passed, 1 skipped.
- Yığın `0.0.0-main` imajıyla açıldı. Yine de r3 kodu sınandı: bu testler ingest'i test sürecinde çağırıyor (`raw_ingest.ingest_tree`, `_run`), kod da `.:/work` ile bağlanmış. Yani sınanan, imajdaki main kodu değil. YIGIN-AC / YIGIN-KAPA kayıtları kanalda (B-SEC-0006 / 0007).
- Env dosyası olmadan tam koşu iki profilde 41 failed, 2440 passed. Başarısız küme r2 ile aynı (diff 0, iki profil). `.env.test` ile yeniden koşu 248 / 248.

### (5) Docs

`bilgi-tabani.md`, `degisiklikler.md`, `guardrail.md` "Paths" bölümü ve `scope.py` docstring'i tutarlı: yalnız dosya adı denetleniyor, klasördeki anahtar egress'e kalıyor.

## Bulgular

### NOTE-1 · Klasördeki sır `monitor`'da dışarı çıkıyor (karar verilmiş sınır)

- Q2'ye göre klasördeki sır Kapı 0'dan geçiyor. Egress'te:
  - `enforce`'ta o belgeye dayanan her cevap bloklanıyor;
  - `monitor`'da (`secrets` için varsayılan) ad dışarı çıkıyor.
- Anahtarın bir parçası klasörde, bir parçası dosya adındaysa da aynı sınır geçerli: `keys/Zx9qT2mK7vB4/nR8wL1pY6sD3hQ.md`'nin dosya adı parçası 24 karakterin altında, Kapı 0'dan `ok` dönüyor.
- K-SEC-0010 bu sınırı bilerek kabul etti; docs "left to egress" diyor. Bilgi olarak not edildi. İstenirse docs'a "monitor kipinde ad dışarı çıkar" cümlesi eklenebilir.

### NOTE-2 · `\` ayırıcı

- `PurePosixPath` `\` karakterinden bölmüyor; böyle bir adın tamamı denetleniyor.
- `_TOKEN` sınıfında `\` yok, bu yüzden tokenlar `\`'te zaten kesiliyor:
  - `C:\Users\a\confluence\DEMO\2001.md` → `ok`, yanlış red yok;
  - `export\<sır>\notes.md` ve `C:\Users\a\<sır>.txt` → `name_secret`.
- Sonuç: `\`'li klasördeki sır, `/`'li klasördekinden daha sıkı ele alınıyor. Tutarsız ama güvenli yönde.
- Bu adlar nereden gelebilir:
  - Elle yüklemede ad `upload.filename` olarak olduğu gibi alınıyor; modern tarayıcılar yalnız taban adı gönderiyor.
  - Bağlayıcılar Linux konteynerinde ve yollar `/` ile kuruluyor (`document_filename`).

### NOTE-3 · İşçinin hedefli r3 koşusunda `test_08_egress_enforce.py` yok

- `r3-green-targeted-*` logunun `FILES=` satırında yalnız fsp 1-3 ile `08t_secrets_{linear,short}` var (89 test). PR notu "fsp 1-3 + 08 secrets" diyor.
- Bu dosyayı da katarak koştum: iki profilde 120 passed.
- Tam koşu da kapsıyor: `test_08_egress_enforce` başarısız kümede yok.

### NOTE-4 · Kırmızı log commit edilmemiş ağaçta

- İşçinin `r3-red` logu `HEAD=4f502b57 (+ uncommitted r3 tests)` diyor; işçi bunu açıkça yazmış.
- Aynı kırmızıyı test commit'i `2a2d16c0` üzerinde bağımsız olarak ürettim: 9 failed, 33 passed. Düşen testler aynı: 3 + 3 bağlayıcı yolu ve 3 klasör sırrı.
- Test-int logları `-q` ile alınmış; komut satırı ve test kimlikleri logda yok. Sayılar PR notuyla tutuyor.

## Koşulan komutlar

| Komut | SHA | Sonuç |
|---|---|---|
| prob Q1 ve Q2 | `5bb58fdd` | tablolar yukarıda |
| pytest fsp_1, fsp_2, fsp_3, 08_egress_enforce, 08t_secrets_short, 08t_secrets_linear | `5bb58fdd` | llmaas 120 passed, airgap 120 passed |
| pytest fsp_2 ve fsp_3 | `2a2d16c0` | 9 failed, 33 passed (beklenen kırmızı) |
| ruff check ve format --check (değişen 3 dosya) | `5bb58fdd` | temiz |

Koşu sonunda açık `ffcore-rv` konteyneri 0, volume'u 0.
