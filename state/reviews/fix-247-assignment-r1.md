# fix/247-assignment r1 inceleme

**Paket:** fix/247-assignment (BUG-247) · **Dal:** `claude/fix-247-assignment-6ce196` · **SHA:** `ce7d2bb6b3d82667a83f39be60f8624c4511de35`
**Delta:** `b6e9ba94..ce7d2bb6`, 4 commit: `bfd9a293` test, `8d8a62c3` test (doğrusallık kopyası), `f6e113d5` kod, `ce7d2bb6` docs
**İstek:** K-247-0004 · **İnceleyici:** ffcore-inceleyici-d9b (Opus 5.5) · **Tarih:** 2026-11-30 · **Yığın:** yok

**Sonuç: DEGISIKLIK** · B0 M1 m0 N4

## Özet

İstenen düzeltme çalışıyor:
- SSS cümlesi, `şifre yenileme` ve `password-reset-guide.md` artık bulgu değil.
- V2 A'nın yeni pozitifleri (`DB_PASSWORD="…"`, `POSTGRES_PASSWORD:`, `export X_PASSWORD=`) bulgu veriyor; sağ sınır negatifleri korunuyor.
- `find_api_tokens` ve Kapı 0, 5.003 girdilik derlemde tabanla birebir aynı.
- Yeni desende yeni bir geri izleme yok.

Ancak ayırıcısız koldaki "her parça yalnız harf ya da yalnız rakam ise düzyazıdır" kuralı, yaygın parola biçimlerini de bulgu olmaktan çıkarıyor (MAJOR-1):
- kelime + ayırıcı + rakam: `Summer.2024`, `Ankara-2025`, `Kedi-123`, `Galatasaray_1905`;
- tırnak içindeki tek kelime: `"letmein!"`, `'Sunshine'`.

Bunların hepsi tabanda bulguydu. Docs'taki bilinen sınır listesi yalnız `password hunter`'ı yazıyor.

## Yöntem

- Kopyalar `git archive` ile alındı:
  - taban `b6e9ba94`;
  - r1 `ce7d2bb6`;
  - kırmızı `8d8a62c3` (iki test commit'i, düzeltme öncesi).
- Koşular tools imajı `ffcore/tools:0.0.0-rv` içinde, `--network none` ile.
- Prob `state/reviews/probes/fix-247-assignment/rv_247_r1_probe.py` dalın dışında duruyor.
  - Aynı dosya tabanda ve r1'de koşuldu, çıktılar karşılaştırıldı.
  - P1: ayırıcısız değerler.
  - P2: yeni pozitifler ve sağ sınır.
  - P3: tohum 247 ile 5.003 girdilik derlem.
- Kanıt: `state/evidence/fix-247-assignment-r1-rv-{probe,unit}.log`. İkisi de `HEAD=ce7d2bb6…` satırıyla başlıyor.

## Odaklar

### (1) Ayırıcısız kolun yeni yanlış negatifleri (prob P1)

| Girdi | Taban | r1 |
|---|---|---|
| `password hunter` | PASSWORD | — (docs'ta bilinen sınır) |
| `şifre Güvenli` | PASSWORD | — |
| `password Пароль` (Kiril) | PASSWORD | — |
| `parola Ankara-2025` | PASSWORD | — |
| `password Summer.2024` | PASSWORD | — |
| `password Galatasaray_1905` | PASSWORD | — |
| `şifre Çağlar.1990` | PASSWORD | — |
| `şifrem Kedi-123` | PASSWORD | — |
| `parolam istanbul.34` | PASSWORD (`tanbul.34`, yanlış aralık) | — |
| `password "letmein!"` | PASSWORD | — |
| `password 'Sunshine'` | PASSWORD | — |
| `şifre Ankara2025`, `password Ab12cd`, `qwerty123`, `P@ssw0rd`, `ŞİFRE2025`, `123456` | PASSWORD | PASSWORD |
| `password Ab12` (4 karakter) | — | — (6 karakter alt sınırı, değişmedi) |
| `pwd /home/user/projects`, `cd $(pwd)/build` | PASSWORD | — (doğru: yol, parola değil) |
| `password-2025-policy.pdf`, `password-reset-guide.md`, `Şifre sıfırlama talepleri` | PASSWORD | — (hedef) |

Türkçe ve öteki Unicode harfler `str.isalpha()` ile harf sayılıyor. Bu yüzden harf-only sınır her alfabe için geçerli: `Güvenli` ve `Пароль` da geçiyor. Bkz. MAJOR-1.

### (2) V2 A'nın yeni pozitifleri ve sağ sınır (prob P2)

**Yeni pozitifler:** dördü de r1'de `PASSWORD`, tabanda bulgu değildi.
- `user_password = request.form` (değer: `request.form`)
- `POSTGRES_PASSWORD: Zx9qT2mK`
- `export X_PASSWORD=abc12345`
- `DB_PASSWORD="Zx9qT2mK"`

`docs/degisiklikler.md` bu yeni sınıfı ayrıca yazıyor. Böylece K-247-0002'nin ek şartı karşılanmış.

**Sağ sınır negatifleri:** dördü de bulgu değil, tabanla aynı.
- `PASSWORD_MIN_LENGTH=12`
- `password_hash = bcrypt(x)`
- `reset_password_url = '/r'`
- `DB_PASSWORD_FILE=/run/secrets/db` için `PASSWORD` yok. Bu girdi `find_api_tokens`'ta tabandan beri `API_TOKEN` veriyor; işçi bunu sapma olarak not etmiş, bu paketin konusu değil.

**Değişmeyenler:**
- Sol sınır, harf ya da rakamdan sonra gelen anahtar sözcüğü eşleştirmiyor: `mypassword=…` ve `1password=…` bulgu değil (tabanda da değildi).
- `ŞİFRE: Abc12345`, `PAROLA=Abc12345`, `app.password=…`, `password: ${DB_PASSWORD}` ve `  password: changeme` her iki sürümde de `PASSWORD`.

**`\bis\b`:** `The password isolation-policy` tabanda `olation-policy` olarak bulgu veriyordu, çünkü `is` kelimenin içinde ayırıcı sayılıyordu. r1'de bulgu değil; bu doğru.

**Değişmeyen bilinen sınır:** `password is required` ve `Şifre: değiştirilmeli` ayırıcılı düzyazı olduğu için bulgu. Docs bunu yazıyor.

### (3) `find_api_tokens` ve Kapı 0 birebir

- **Derlem:** 5.003 girdi, her girdinin taban adı Kapı 0'a da verildi. SHA256 özetleri iki sürümde aynı:
  - `find_api_tokens`: `cffa5a8c…`;
  - `gate0_upload`: `1d40bde0…`.
- **K3 testinin sabit listesi tabandan mı:** r1 test dosyasını taban kopyasına koyup koştum. `test_f247_api_tokens_and_gate0_unchanged` tabanda da 10 passed. Yani beklenen liste tabandan sabitlenmiş; r1'e göre uydurulmamış.
- **Kod okuması:** `find_api_tokens`, `passwords=False` ile `_ASSIGNMENT` kolunu hiç çalıştırmıyor. Yapı gereği değişmesi mümkün değil.

### (4) Doğrusallık

**Yapı:** desen tabandakiyle aynı iki `\s*` biçiminde.
- Ek olarak sabit genişlikte bir geriye bakış `(?<![^\W_])` var.
- `is` artık `\bis\b`.
- İç içe niceleyici ya da yeni bir alternatif yok.
- `_is_prose_value` yalnız eşleşen değer üzerinde doğrusal çalışıyor.

Geriye bakış boşluk konumlarında da başarılı oluyor; tabandaki `\b` ise orada hemen düşüyordu. Bu her konuma sabit bir ek maliyet getiriyor, karesel değil.

**Tekrar:** `test_08t_secrets_linear.py -k m4` testini 5 kez r1'de, 5 kez tabanda koştum. Her koşu 7 passed: beş anahtar sözcük, tekrar eden sözcükler ve aralık eşitliği.

İşçinin tek seferlik `[token]` oranı 9,18'di. `token` sözcüğü `_ASSIGNMENT` eşleşmesi başlatmıyor; o testteki maliyeti kısa token ve entropi desenleri belirliyor. Bu yüzden 9,18 yükten kaynaklanıyor; işçinin koşusu tam hedefli küme içinde, paralel yükteydi.

`OLD_ASSIGNMENT` kopyasının yeni sınırlara uyarlanması doğru. Aralık eşitliği testi, ürün desenini aynı sınırları kullanan iki `\s*`'lı biçimle karşılaştırıyor.

### (5) Kırmızı ve iki profil kanıtı

- **Kırmızı:** işçinin logu `HEAD=bfd9a293`, 15 failed, 26 passed. Ben `8d8a62c3` (düzeltme öncesi son test commit'i) üzerinde bağımsız ürettim: aynı 15 failed (11 düzyazı, 3 önekli atama, 1 SSS egress), 26 passed.
- **Benim hedefli koşum:** `ce7d2bb6` üzerinde 10 dosya: f247, 08t linear ve short, 08 egress, engine, recognizers, fsp 1-4. Sonuç: llmaas 211 passed, airgap 211 passed.
- **İşçinin yeşil logları** `f6e113d5` üzerinde (docs commit'inden önce).
  - Env dosyasız koşuda llmaas 13 failed, airgap 12 failed.
  - Bunlar NER, reveal ve ingest ortam hataları; llmaas'ta ek olarak `[token]` doğrusallık testi var.
  - O dosyalar `.env.test` ile yeniden koşuldu: iki profilde 39 / 39.
- **Ruff:** değişen 3 Python dosyası temiz.

### (6) Docs

- `guardrail.md` "Password keywords" bölümü kuralı doğru anlatıyor.
- `degisiklikler.md` yeni pozitif sınıfı ayrı madde olarak yazıyor.
- `Paths` bölümündeki BUG-247 cümlesi güncellenmiş.
- Eksik olan: bilinen sınırlar yalnız `password hunter`'ı yazıyor. P1 sınırın daha geniş olduğunu gösteriyor (MAJOR-1).

## Bulgular

### MAJOR-1 · Ayırıcısız kol yaygın parola biçimlerini düzyazı sayıyor

**Ne:** `_is_prose_value`, değeri `-`, `_`, `.` ve `/` karakterlerinden bölüyor. Her parça yalnız harf ya da yalnız rakamsa, ve en az bir parça harfse, değeri düzyazı sayıyor. Ayrıca baştaki ve sondaki `"'()[]{}.:!?-` karakterlerini atıyor. Bu yüzden şu biçimler artık bulgu değil:
- **Kelime + ayırıcı + rakam:** `Summer.2024`, `Ankara-2025`, `Galatasaray_1905`, `Kedi-123`, `Çağlar.1990`, `istanbul.34`. Bu, insanların seçtiği en yaygın parola biçimi.
- **Tırnak içinde tek kelime:** `"letmein!"`, `'Sunshine'`. Tırnak ve `!` kenardan atılıyor, geriye harf kalıyor.
- **Her alfabede harf-only kelime:** `Güvenli`, `Пароль`. `password hunter` sınırının genel hâli.

Hepsi tabanda `PASSWORD` bulgusuydu. Docs bilinen sınır olarak yalnız `password hunter`'ı yazıyor. Kullanıcı "Wi-Fi şifresi Summer.2024" gibi bir cümle yapıştırırsa artık egress'ten geçiyor.

**Neden yalnız docs değil:** Hedef vakalar (`password-reset-guide.md`, `password-2025-policy.pdf`, `şifre-sıfırlama-talimatı.docx`, `Şifre sıfırlama talepleri`) bu biçimlere ihtiyaç duymuyor:
- Ad olan vakaların hepsinde en az **iki** harf parçası var (`reset`, `guide`, `md`; `policy`, `pdf`).
- Düzyazı vakaları tek bir kelime ve rakam içermiyor (`sıfırlama`).
- Hiçbir hedef vaka tırnakla başlamıyor.

Bu yüzden kural, istenen vakaların hiçbirini kaybetmeden daraltılabilir.

**Seçenekler:**
- **A (önerim):** iki koşul eklemek.
  1. Değer bir rakam parçası içeriyorsa, düzyazı sayılması için en az iki harf parçası gereksin. Bunun sonucunda `Ankara-2025`, `Summer.2024` ve `Kedi-123` yine bulgu; `password-2025-policy.pdf` geçmeye devam eder.
  2. Değer tırnakla (`"` ya da `'`) başlıyorsa hiç düzyazı sayılmasın.

  Harf-only tek kelime (`hunter`, `Güvenli`) bilinçli sınır olarak kalır; docs'ta "her alfabede" diye genişletilir. P1 tablosu teste çevrilir: kelime+rakam ve tırnaklı vakalar `PASSWORD` beklenir.
- **B:** Kuralı olduğu gibi bırakıp bilinen sınırlara kelime+ayırıcı+rakam, tırnaklı değer ve her alfabedeki harf-only değeri yazmak. Etkisi: bilinen bir egress kaçağı açık kalır.
- **C:** Ayırıcısız kolda yalnız dosya adı biçimini (uzantılı değer) ve tek kelime düzyazıyı muaf tutmak. A'dan daha dar; ama `Şifre değiştirme: Ayarlar` gibi K1 vakalarını yeniden incelemek gerekir.

### NOTE-1 · Ayırıcıdan sonra 5 karakterlik değer: geri izleme kalıntısı (değişmedi)

Ayırıcı grubu isteğe bağlı olduğu için, ayırıcıdan sonraki değer 6 karakterin altındaysa desen ayırıcıyı da değerin parçası olarak alıyor:
- `password=abcde` → `=abcde`, bulgu;
- `password:abc12` → `:abc12`, bulgu;
- `password: abcde` (boşluklu) → bulgu değil.

r1'de `:` kenar karakteri olduğu için `password:abcde` düzyazı sayılıp atlanıyor; `=` ise kenar değil. Tabanla aynı ve zararsız; tutarsızlık bilgi olarak not edildi.

### NOTE-2 · Çift alt çizgili ad bulgu değil (değişmedi)

`__password__ = 'Zx9qT2mK'` bulgu değil, çünkü anahtar sözcükten sonraki `_` sağ sınırı kesiyor. Tabanla aynı ve sağ sınır kararının doğal sonucu. Bilgi.

### NOTE-3 · PASSWORD, çakışan API_TOKEN'ı bütünüyle eziyor; yeni önekli sınıfta da geçerli

Derlemde `find_secrets` 540 satırda değişti. `PASSWORD`'de 144 bulgu eklendi, 144 kaldırıldı. Değişen 34 girdide de `API_TOKEN` farkı var: 14 aralık r1'de kapsanmıyor, 15 aralık yeni.

Sebep `resolve_overlaps`: 0,9 puanlı `PASSWORD`, çakışan 0,8 puanlı `API_TOKEN`'ı bütünüyle bırakıyor. Token anahtar sözcüğün solundan başlıyorsa sol parçası artık hiçbir bulguda değil. Örnek: `…/qAikkhyecgY/_pwd/izin/…` içinde `qAikkhyecgY`.
- `block` eyleminde fark yok, çünkü metin yine bloklanıyor.
- `redact` ya da `mask` eyleminde bu parça açık kalır.
- Gerçek `DB_PASSWORD=<token>` satırında değer zaten `PASSWORD` aralığında. Sorun yalnız rastgele tokenın içine gömülü anahtar sözcükte çıkıyor.

Mekanizma r4 öncesinden beri var (fix/secrets-paths r1 MAJOR-1 ile aynı sınıf); r1 bunu `_PASSWORD` önekine genişletiyor. Bilgi. İstenirse bir FOLLOWUP açılabilir: çakışmada yüksek puanlının yanında token'ın dışarıda kalan kısmı da tutulabilir.

### NOTE-4 · İşçinin yeşil logları docs commit'inden önce

Yeşil loglar `f6e113d5` üzerinde. `ce7d2bb6` yalnız docs değiştiriyor; probe-limits logu `ce7d2bb6` üzerinde, benim hedefli koşum da öyle. Kanıt zinciri tamam.

## Koşulan komutlar

| Komut | SHA | Sonuç |
|---|---|---|
| Prob P1, P2, P3 | `b6e9ba94` ve `ce7d2bb6` | tablolar yukarıda; API ve Kapı 0 özetleri aynı |
| pytest, 10 hedefli dosya | `ce7d2bb6` | llmaas 211 passed, airgap 211 passed |
| pytest `test_f247_assignment.py` | `8d8a62c3` | 15 failed, 26 passed (beklenen kırmızı) |
| K3 testi taban kopyasında | `b6e9ba94` | 10 passed |
| `test_08t_secrets_linear.py -k m4` ×5 | `ce7d2bb6` ve `b6e9ba94` | her koşu 7 passed |
| ruff check ve format --check (3 dosya) | `ce7d2bb6` | temiz |

Koşu sonunda açık `ffcore-rv` konteyneri 0, volume'u 0.
