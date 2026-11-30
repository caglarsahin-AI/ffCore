# fix/15-1-widget-e2e r1 inceleme (kısa)

**Dal:** `fix/15-1-widget-e2e` (taban main `818feba6`) · **SHA:** `047d4784eb6506839a96589cac1fc10598e1ed35`
**Delta:** 2 commit: `fa7707d6` test (spec +7/−2), `047d4784` docs (`kanallar.md` +5) · ürün kodu yok
**İstek:** K-15-0019 · **İnceleyici:** ffcore-inceleyici-d9b (Opus 5.5) · **Tarih:** 2026-11-30 · **Yığın:** yok

**Sonuç: ONAY** · B0 M0 m0 N4

Kök neden test kurgusunda, ürün kodunda değil. İzin yalnız widget bağlamına veriliyor ve güvenlik iddialarının hiçbirini gevşetmiyor. Docs notu doğru. Kanıt zinciri tutarlı: main'de kırmızı, ilk koşuda eski imaj yüzünden `:111`, yeniden kurulan imajla 2 passed.

## Yöntem

- Diff ve spec'in tamamı `git show 047d4784:` ile okundu; checkout ve konteyner yok.
- Kanıt logları okundu:
  - `state/evidence/gate-d10a-e2e-full.log` (main kırmızısı)
  - `state/evidence/15-1/k17-widget-e2e.log` ve `k17-widget-e2e-outer.log` (ilk koşu)
  - `state/evidence/15-1/k17-widget-e2e-rebuilt.log` (yeşil)
- İşçinin tanısı (C-15-0024) ve PR-HAZIR mesajı (C-15-0027) okundu.
- Benim log: `state/evidence/fix-15-1-widget-e2e-r1-rv-check.log` (HEAD satırlı; diff, spec satırları ve kanıt loglarından alıntılar).

## Odaklar

### (1) İzin yalnız widget bağlamında; güvenlik kanıtı zayıflamıyor

- `permissions: ["local-network-access"]` yalnız `:73`'teki ikinci bağlama (`widget`) veriliyor:
  - Konsol adımı (`page`, `context`) bu izni almıyor.
  - `test_15_1_widget_frame_refusals` (`:120-153`) değişmedi; zaten tarayıcı yüklemesi değil, `page.request` ile başlık sınaması yapıyor.
- **CSP ve çerçeve iddiaları aynı:**
  - `:83` `frame-ancestors https://intranet.e2e.test`;
  - `:127-128` `'none'` ve `DENY`;
  - `:131` ve `:143` bilinmeyen ve kapalı kanal için `'none'`.
- **Airgap iddiası (`:97`) aynı:** izin istek kümesini değiştirmiyor; yeşil koşuda yine yalnız iki origin var.
- **r1 MAJOR-1 iddiası (`:110-112`) aynı:** API çağrısı Node `fetch`'iyle yapılıyor, tarayıcı izninden etkilenmiyor.
- **LNA tarayıcı tarafı bir koruma.** FFCore'un `frame-ancestors` kuralıyla ilgisi yok; izin, sayfanın FFCore betiğini yükleyebilmesini sağlıyor yalnızca. İzinsiz koşuda çerçeve hiç oluşmadığı için olumlu yol (`:82-93`) aslında hiç sınanmıyordu. Şimdi ilk kez uçtan uca koşuyor.
- **30 sn zaman aşımı:** reddedilen çerçeve 6 dakika asılı kalmak yerine `:82`'de hızlı ve açık düşüyor. Fail-loud yönünde.
- Playwright `1.64.1` (`package.json:36`). İzni tanıdığı yeşil koşudan belli: tanınmayan izin `newContext`'i hemen "Unknown permission" ile düşürürdü.

### (2) Docs notu doğru

- **"Public adresteki sayfa → özel ya da loopback adresten betik, izin ya da politika gerekir":** Chromium Local Network Access davranışıyla uyumlu.
- **"Aynı özel ağdaki intranet etkilenmez":** doğru, özelden özele istek denetime girmiyor.
- **Konsol mesajı** ("Permission was denied ... address space") işçinin trace'ten aktardığı hatayla aynı (C-15-0024). Trace'i ben açmadım.
- **"Sohbet düğmesi görünmez" doğru:** betik yüklenmediği için gömme hiç başlamıyor.
- Not "Known limits" altında doğru yerde. Spec yorumu docs'a atıf yapıyor.

### (3) Kanıt zinciri tutarlı

| Koşu | Log | Sonuç |
|---|---|---|
| main kapısı (izin yok) | `gate-d10a-e2e-full.log:238-270` | `:45` 6.0 dk, `waitForResponse: Test ended` (eski `:75`). Tanıyla uyumlu: çerçeve isteği hiç yok. |
| İlk koşu, eski imaj | `k17-widget-e2e.log` (yığın açılışı ve seed) + `k17-widget-e2e-outer.log` | Çerçeve, cevap, kaynak ve airgap geçti; `:111` `Expected 403, Received 200`; `:120` geçti; `exit=1` |
| Yeniden kurulan imaj | `k17-widget-e2e-rebuilt.log` | `HEAD=047d4784 dirty_files=0`; backend ve frontend yeniden kuruldu (`naming to …:0.0.0-15` ×2); `backend image created 12:10:47Z`; `resolver has _bound: True`; **2 passed** (17.8 sn, 4.9 sn); `exit=0` |

**Eski imaj açıklaması tutarlı:**
- İlk koşuda izin işe yaradı ve test LNA adımını geçti. Düşüş tam r1 MAJOR-1'in eski davranışında: widget oturumu konsol run'ını okuyabildi (200).
- `1b073e61` `08:52Z` (git doğruladı).
- İmajın `07:16Z` kurulum saatini doğrulayamadım: o imaj artık yeniden kurulanla değiştirildi. Ama yeni imajın commit'ten sonra kurulduğu ve `_bound` içerdiği logda var.

## Bulgular

### NOTE-1 · `:111` atfı outer logda

K-15-0019 "`k17-widget-e2e.log` :111" diyor. O dosya yalnız yığın açılışı ve seed. Spec `:111` hatası `k17-widget-e2e-outer.log:35-40`'ta. Bilgi.

### NOTE-2 · Outer log `HEAD=` satırıyla başlamıyor

`k17-widget-e2e-outer.log` ilk satırı `Container ffcore-15-backend-1 Healthy`. Aynı koşunun ilk parçası (`k17-widget-e2e.log`) `HEAD=047d4784` taşıyor; ama log kuralı her dosyanın başlamasını istiyor. Yeşil log kurala uyuyor; merge'i etkilemez.

### NOTE-3 · ffmain imajları r1 sonrası kaynaktan kurulmalı (main kapısı için önemli)

İşçinin notuna katılıyorum.
- main kapısında `:45` LNA yüzünden çerçeve adımında düştü; `:111`'e hiç ulaşmadı.
- Bu düzeltme merge edildikten sonra tam e2e koşarken ffmain backend imajı `1b073e61` öncesi kaynaktan kurulmuşsa, aynı 200 ile `:111`'de düşer. Bu ürün hatası değil, imaj tazeliği sorunu.
- Kapı öncesi `resolver has _bound` benzeri bir kontrol önerilir.

### NOTE-4 · Yabancı origin reddi tarayıcıda sınanmıyor (önceden var)

Spec `frame-ancestors` değerini başlıktan sınıyor. Yabancı bir origin sayfasında widget'ın tarayıcı tarafından reddedildiğini görmüyor. Bu PR'ın kapsamında değil ve PR bunu değiştirmiyor. Gelecekte, izinli bağlamda ikinci bir `page.route` origin'iyle tek vaka olarak eklenebilir. Bilgi.

## Koşulan komutlar

| Komut | SHA | Sonuç |
|---|---|---|
| `git diff --stat` ve spec/docs okuması (`git show`) | `047d4784` | 2 dosya +12/−2; izin yalnız `:73` |
| Kanıt loglarında alıntı (`grep`) | — | tablo (3) |
| `git log 1b073e61` | — | `2026-11-30T11:52:47+03:00` |

Yığın açılmadı; açık `ffcore-rv` konteynerim yok.
