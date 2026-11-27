# fix/secrets-paths r2 inceleme (kısa)

**Paket:** fix/secrets-paths (BUG-246) · **Dal:** `claude/secrets-paths-8626a1` · **SHA:** `9d3b323ec99f5dfe6fc11379b158ff065bde8718`
**Delta:** `15826dd8..9d3b323e`, 3 commit: `dba52b8b` test, `7f429241` kod, `9d3b323e` docs
**İstek:** K-SEC-0007 · **İnceleyici:** ffcore-inceleyici-d9b (Opus 5.5) · **Tarih:** 2026-11-27 · **Yığın:** yok

**Sonuç: ONAY** · B0 M0 m0 N1

r1'in MAJOR-1 ve MINOR-1 bulguları kapandı. `find_secrets` çıktısı r1 ile bayt bayt aynı.

## Yöntem

- Kopyalar `git archive` ile alındı: `9d3b323e`, `dba52b8b` ve r1'in `15826dd8` kopyası.
- Koşular tools imajı `ffcore/tools:0.0.0-rv` içinde, `--network none` ile.
- Eşitlik probu: `state/reviews/probes/fix-secrets-paths/rv_sec_r2_parity.py` (dal dışında).
  - Derlem 3.026 girdi: 26 sabit girdi ve 3.000 rastgele girdi (seed 247).
  - Rastgele girdiler parola, şifre ve token sözcüklerini, vendor öneklerini, bağlantı dizesi parçalarını, `/` ve `:` karakterlerini karıştırır.
  - Her girdi için `find_secrets` bulgusu (kategori, başlangıç, bitiş, skor, kanıt) JSON satırı olarak yazıldı; iki SHA'nın satırları karşılaştırıldı.
- Kanıt dosyaları:
  - `state/evidence/fix-secrets-paths-r2-rv-probe.log`
  - `state/evidence/fix-secrets-paths-r2-rv-unit.log`
  - İkisi de `HEAD=9d3b323e…` satırıyla başlar.

## Odaklar

### (1) MAJOR-1 kapandı

r1 P1 adlarının `gate0_upload` ve `gate0.decide` sonuçları:

| Ad | r1 (`15826dd8`) | r2 (`9d3b323e`) |
|---|---|---|
| `password-<sır>.txt` | `ok` | `skipped/name_secret` |
| `pwd-<sır>.md` | `ok` | `skipped/name_secret` |
| `Şifre-<sır>.docx` | `ok` | `skipped/name_secret` |
| `password <sır>.txt` | `ok` | `skipped/name_secret` |
| `it/password-policy/<sır>.md` | `ok` | `skipped/name_secret` |
| `anahtar-<sır>.txt` | `skipped/name_secret` | `skipped/name_secret` |
| `password_<sır>.pdf` | `skipped/name_secret` | `skipped/name_secret` |
| `password-reset-guide.md` | `ok` | `ok` |
| `şifre-sıfırlama-talimatı.docx` | `ok` | `ok` |
| `parola_politikasi.pdf` | `ok` | `ok` |
| `ik-paylasim/politikalar/izin.md` | `ok` | `ok` |

`gate0.decide` her satırda `gate0_upload` ile aynı sonucu veriyor.

Testler:
- Test commit'i `dba52b8b`'de `test_fsp_2` kırmızı: 6 failed, 15 passed. Düşenler beş yeni ad ve `decide` testi.
- `9d3b323e`'de hedefli koşu (fsp ve 08 secrets dosyaları) yeşil: llmaas 99 passed, airgap 99 passed.
- Ruff temiz.

### (2) `find_secrets` çıktısı r1 ile aynı

- Derlemin SHA256 özeti iki SHA'da da `27892700…826a10b`; satır farkı 0.
- Yapı doğru:
  - `find_secrets`, `resolve_overlaps(_secret_hits(text, passwords=True))` hâline geldi; tek değişiklik iç yeniden düzen.
  - `find_api_tokens` PASSWORD kollarını atlıyor: `_ASSIGNMENT` ve bağlantı dizesi deseni. Çakışmalar yalnız API_TOKEN bulguları arasında çözülüyor.
  - Bağlantı dizesi deseninin Kapı 0'da atlanması beklenen davranış (V2 A).
- Yeni test `test_fsp_2_egress_findings_unchanged`, beş adda `find_secrets`'ın hâlâ `["PASSWORD"]` döndüğünü sabitliyor. Egress davranışı değişmedi.

### (3) MINOR-1 kapandı

- Kanıt dizinindeki r2 loglarının hepsi `HEAD=` satırıyla başlıyor.
  - red `dba52b8b`;
  - targeted ve ruff `7f429241` (`7f429241..9d3b323e` farkı yalnız 2 docs dosyası);
  - full ve rerun `9d3b323e`.
- Rerun logunda dosya listesini veren `FILES=` satırı var.
- Env dosyası olmadan tam koşu iki profilde 41 failed. Başarısız test kümesi r1'deki `green-full-*` kümesiyle birebir aynı (diff 0, iki profil).
- `r2-full-envtest-wrongmethod-*` loglarını kanıt saymadım. PR notu bu logları hatalı yöntem olarak açıkça işaretliyor.

### (4) Docs

- `docs/bilgi-tabani.md`: "an API token after a password keyword still counts, so `password-<key>.txt` is refused" cümlesi doğru ve r1 önerisiyle örtüşüyor.
- `docs/degisiklikler.md`: aynı bilgiyi parantez içinde veriyor.
- `scope.py` modül docstring'i ve `find_api_tokens` docstring'i davranışı doğru anlatıyor.

## Bulgular

### NOTE-1 · `find_api_tokens` vendor PASSWORD kolunu kategori adıyla atlıyor

`_secret_hits` PASSWORD kolunu `category == "PASSWORD"` karşılaştırmasıyla atlıyor. `_VENDOR` listesine ileride PASSWORD kategorisinde yeni bir desen eklenirse o desen de Kapı 0'da kendiliğinden atlanır. Bu V2 A kararıyla tutarlı; yalnız bilgi olarak not edildi.

## Koşulan komutlar

| Komut | SHA | Sonuç |
|---|---|---|
| eşitlik probu (3.026 girdi) | `15826dd8` ve `9d3b323e` | özet aynı, fark 0 |
| P1 Kapı 0 sonuçları | `9d3b323e` | 7 `name_secret`, 4 `ok` (tablo) |
| pytest fsp_1, fsp_2, 08_egress_enforce, 08t_secrets_short, 08t_secrets_linear | `9d3b323e` | llmaas 99 passed, airgap 99 passed |
| pytest fsp_2 | `dba52b8b` | 6 failed, 15 passed (beklenen kırmızı) |
| ruff check ve format --check (değişen 3 dosya) | `9d3b323e` | temiz |

Koşu sonunda açık `ffcore-rv` konteyneri 0, volume'u 0.

**Ortam notu:** Kopya dizinlerini temizlemek için yazdığım değişkenli `rm -rf` komutunu Claude Code güvenlik denetimi engelledi. Dizinler henüz yoktu; komutu silmesiz yeniden koştum. Scratchpad'deki `psec*` kopyaları yerinde duruyor.
