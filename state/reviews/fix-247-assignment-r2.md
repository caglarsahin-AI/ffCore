# fix/247-assignment r2 inceleme (kısa)

**Paket:** fix/247-assignment (BUG-247) · **Dal:** `claude/fix-247-assignment-6ce196` · **SHA:** `0f31733e7a578f40acc368cdc1bc297cca154a55`
**Delta:** `ce7d2bb6..0f31733e`, 3 commit: `40c78ee8` test, `d14a31ab` kod, `0f31733e` docs
**İstek:** K-247-0007 · **İnceleyici:** ffcore-inceleyici-d9b (Opus 5.5) · **Tarih:** 2026-11-30 · **Yığın:** yok

**Sonuç: ONAY** · B0 M0 m1 N3

## Özet

r1 MAJOR-1 kapandı. A kuralı istendiği gibi uygulanmış:
- Kelime + rakam biçimli değerler yine `PASSWORD`: `Summer.2024`, `Ankara-2025`, `Kedi-123`, `Galatasaray_1905`, `Çağlar.1990`, `istanbul.34`.
- Tırnakla başlayan değerler de `PASSWORD`: `"letmein!"`, `'Sunshine'`.
- Hedefler bulgu değil: `password-2025-policy.pdf`, `password-reset-guide.md`, SSS cümlesi, `pwd /home/user/projects`.
- `find_api_tokens` ve Kapı 0 özetleri tabanla yine aynı.

**`Ankara-2025-plan` sınırı:** bu, r1'de önerdiğim A kuralının beklenen sonucu; işçi kuralı doğru uygulamış. Ancak aynı sınır `Blue-Horse-42` ve `Mavi.At.1923` gibi parola cümlesi (passphrase) biçimlerini de kapsıyor. Ucuz bir daraltmayla kapatılabilir (MINOR-1, karar koordinatörün).

## Yöntem

- Kopyalar `git archive` ile alındı: `0f31733e` ve `40c78ee8` (kırmızı). r1 kopyaları (taban `b6e9ba94`, r1 `ce7d2bb6`) yerinde duruyordu.
- Koşular tools imajı `ffcore/tools:0.0.0-rv` içinde, `--network none` ile.
- r1 probu `rv_247_r1_probe.py` r2'de koşuldu ve taban ile karşılaştırıldı.
- Ek prob `rv_247_r2_extra.py` (20 girdi) tabanda, r1'de ve r2'de koşuldu. İkisi de `state/reviews/probes/fix-247-assignment/` altında, dalın dışında.
- Kanıt: `state/evidence/fix-247-assignment-r2-rv-{probe,unit}.log`. İkisi de `HEAD=0f31733e…` satırıyla başlıyor.

## Odaklar

### (1) MAJOR-1 kapandı

r1 tablosunun r2 sütunu:

| Girdi | r1 | r2 |
|---|---|---|
| `parola Ankara-2025`, `password Summer.2024`, `password Galatasaray_1905`, `şifre Çağlar.1990`, `şifrem Kedi-123` | — | PASSWORD |
| `parolam istanbul.34` | — | PASSWORD (`istanbul.34`, aralık artık doğru) |
| `password "letmein!"`, `password 'Sunshine'` | — | PASSWORD |
| `Wi-Fi şifresi Summer.2024` (ek prob) | — | PASSWORD |
| `password hunter`, `şifre Güvenli`, `password Пароль` | — | — (docs'ta her alfabe için bilinen sınır) |
| `password-2025-policy.pdf`, `password-reset-guide.md`, `Şifre sıfırlama talepleri` | — | — |
| `pwd /home/user/projects`, `cd $(pwd)/build` | — | — |

P2'nin 20 satırının hepsi r1 ile aynı: yeni pozitifler, sağ sınır negatifleri ve `\bis\b`.

Derlemde r1 ile r2 arasında `find_secrets` 14 satırda değişti. Hepsi r2'de **eklenen** `PASSWORD` bulgusu; kaldırılan yok. Yani r2 yalnız sıkılaştırıyor. Örnek: `parola/reset/2025` artık bulgu; tek harf parçası ve bir rakam parçası var.

Kırmızı: `40c78ee8` üzerinde 9 failed, 44 passed (r2'nin 9 yeni vakası). Bu, işçinin logunu (`HEAD=40c78ee8`, 9 failed, 44 passed) bağımsız olarak doğruluyor.

### (2) `Ankara-2025-plan` sınırı

**Beklenen sonuç mu?** Evet. A kuralı "rakam parçası varsa en az iki harf parçası" diyor; iki kelime ve bir sayı bu koşulu karşılıyor. Kuralı ben önermiştim ve işçi birebir uygulamış. Docs bu sınırı yazıyor.

**Kapsamı (ek prob, r2'de bulgu değil, tabanda hepsi PASSWORD):**
- `Ankara-2025-plan`, `Ankara.2025.tr`
- `Blue-Horse-42`, `42-Blue-Horse`, `Mavi.At.1923`, `1905_Galatasaray_SK`
- `correct-horse-battery-staple` (harf-only, çok parçalı)

Bunlar parola cümlesi biçimleri ve parola üreticilerinin tipik çıktısı. Docs yalnız `Ankara-2025-plan` örneğini veriyor. Bkz. MINOR-1.

### (3) `find_api_tokens` ve Kapı 0

5.003 girdilik derlemde SHA256 özetleri üç sürümde de (taban, r1, r2) aynı:
- `find_api_tokens`: `cffa5a8c…`;
- `gate0_upload`: `1d40bde0…`.

Değişen yalnız `_is_prose_value`; bu fonksiyon yalnız `passwords=True` kolunda çağrılıyor.

### (4) Doğrusallık ve iki profil

- **Hedefli koşum:** `0f31733e` üzerinde 10 dosya (r1'deki küme), llmaas 223 passed, airgap 223 passed.
- **Doğrusallık:** `m4` 3 kez koşuldu, her biri 7 passed. Desen r1'den beri değişmedi; `_is_prose_value` doğrusal.
- **Ruff:** temiz.
- **İşçinin logları** `d14a31ab` üzerinde, docs commit'inden önce.
  - Env dosyasız koşu iki profilde 857 passed, 12 failed.
  - 12 hatanın kümesi r1'deki ortam kümesiyle aynı. llmaas'ta r1'de 13. olan `[token]` doğrusallık testi bu kez geçti.
  - `.env.test` ile yeniden koşu 32 / 32.
  - `wrongmethod` logları işçinin kendi notuyla kanıt sayılmadı; ben de saymadım.

## Bulgular

### MINOR-1 · Rakamlı iki kelimelik değer, boşluktan sonra da düzyazı sayılıyor

**Ne:** A kuralı ad ile parolayı parça sayısıyla ayırıyor. Hedef adların hepsi anahtar sözcüğe **bitişik**:
- `password-2025-policy.pdf`;
- `şifre-2026-yenileme-talimatı.docx`.

Parola cümleleri ise anahtar sözcükten sonra **boşlukla** geliyor: `password Blue-Horse-42`, `şifre Mavi.At.1923`. Ayırıcısız düzyazı hedeflerinde boşluktan sonra rakam parçası taşıyan hiçbir vaka yok; K1 listesinin hepsi rakamsız.

**Seçenekler:**
- **A (önerim):** rakam parçası olan bir değer, ancak anahtar sözcüğe bitişikse düzyazı sayılsın; yani `m.start("value")` anahtar sözcüğün bitişine eşit olmalı. Uygulaması tek satır.
  - Sonuç: `Blue-Horse-42`, `Ankara-2025-plan`, `Mavi.At.1923` ve `1905_Galatasaray_SK` yine `PASSWORD`; `password-2025-policy.pdf` geçmeye devam eder.
  - Harf-only çok parçalı değer (`correct-horse-battery-staple`) bitişiklikten bağımsız kalmalı; aksi hâlde `pwd /home/user/projects` yeniden bulgu olur. Bu, `hunter` sınırının çok parçalı hâli olarak docs'a yazılır.
- **B:** Kuralı olduğu gibi bırakıp docs'taki sınırı genişletmek: `Blue-Horse-42`, `correct-horse-battery-staple`. Etkisi: parola cümleleri ayırıcısız kolda geçmeye devam eder.

İkisi de birleşmeye engel değil. A seçilirse r3 tek satır kod, bir test ve docs.

### NOTE-1 · Tırnak kuralı yalnız ASCII ve ilk karakterde

- `password ("letmein!")` ve `password (Sunshine)` düzyazı sayılıyor. Parantez kenardan atılıyor ama tırnak kuralı yalnız değerin ilk karakterine bakıyor.
- `«Sunshine»`, `“Sunshine”` ve backtick içindeki değer ise bulgu, çünkü bu karakterler kenar listesinde yok.

Pratik etkisi küçük; tek kelimelik `(Sunshine)` zaten `hunter` sınırına giriyor. İstenirse kural kenar temizliğinden sonra da tırnağa bakabilir. Bilgi.

### NOTE-2 · `password-2025.pdf` yine bulgu

Tek harf parçası (`pdf`) ve bir rakam parçası var, bu yüzden ad sayılmıyor. Tabanda da bulguydu, r1'de değildi. `password-v2-guide.md` de bulgu, çünkü `v2` karışık parça; r1'de ve tabanda da öyleydi. Az görülen ad biçimleri; bilgi.

### NOTE-3 · İşçinin yeşil logları docs commit'inden önce

Yeşil loglar `d14a31ab` üzerinde. `0f31733e` yalnız docs değiştiriyor; probe-limits logu ve benim hedefli koşum `0f31733e` üzerinde.

## Koşulan komutlar

| Komut | SHA | Sonuç |
|---|---|---|
| r1 probu P1, P2, P3 | `0f31733e` (taban karşılaştırmalı) | tablolar yukarıda; API ve Kapı 0 özetleri aynı |
| Ek prob, 20 girdi | `b6e9ba94`, `ce7d2bb6`, `0f31733e` | tablolar yukarıda |
| pytest, 10 hedefli dosya | `0f31733e` | llmaas 223 passed, airgap 223 passed |
| pytest `test_f247_assignment.py` | `40c78ee8` | 9 failed, 44 passed (beklenen kırmızı) |
| `test_08t_secrets_linear.py -k m4` ×3 | `0f31733e` | her koşu 7 passed |
| ruff check ve format --check (3 dosya) | `0f31733e` | temiz |

Koşu sonunda açık `ffcore-rv` konteyneri 0, volume'u 0.
