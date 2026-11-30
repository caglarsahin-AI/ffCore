# fix/247-assignment r3 inceleme (kısa)

**Paket:** fix/247-assignment (BUG-247) · **Dal:** `claude/fix-247-assignment-6ce196` · **SHA:** `5b91f040895f6edd3eaef1d18ede25a14d4ee077`
**Delta:** `0f31733e..5b91f040`, 3 commit: `f68acd6a` test, `960ec55d` kod, `5b91f040` docs
**İstek:** K-247-0010 · **İnceleyici:** ffcore-inceleyici-d9b (Opus 5.5) · **Tarih:** 2026-11-30 · **Yığın:** yok

**Sonuç: ONAY** · B0 M0 m0 N2

r2 MINOR-1 kapandı. Rakam parçası olan bir değer artık yalnız anahtar sözcüğe bitişikse ad sayılıyor; bu koşul `m.start("value") == m.end("keyword")` ile sınanıyor. Boşluktan sonra gelen parola cümleleri yine `PASSWORD`. Hedef adlar ve harf-only çok parçalı değerler değişmedi.

## Yöntem

- Kopyalar `git archive` ile alındı: `5b91f040` ve `f68acd6a` (kırmızı). Taban ve r2 kopyaları yerinde duruyordu.
- Koşular tools imajı `ffcore/tools:0.0.0-rv` içinde, `--network none` ile.
- r1 probu (`rv_247_r1_probe.py`) r3'te koşuldu; P1, P2 ve derlem r2 ile karşılaştırıldı. Ek prob (`rv_247_r2_extra.py`) r2'de ve r3'te koşuldu.
- Kanıt: `state/evidence/fix-247-assignment-r3-rv-{probe,unit}.log`. İkisi de `HEAD=5b91f040…` satırıyla başlıyor.
- İlk koşu betiği sed ile türetildiği için bozuktu; yalnız prob dosyalarını kopyalarken düştü. Yazdığı loglar düzeltilmiş betikle (`rv_247_r3b_run_20261130.sh`) baştan yazıldı.

## Odaklar

### (1) MINOR-1 kapandı

Ek prob, r2'den r3'e değişenler:

| Girdi | r2 | r3 |
|---|---|---|
| `password Blue-Horse-42`, `password 42-Blue-Horse` | — | PASSWORD |
| `şifre Mavi.At.1923` | — | PASSWORD |
| `parola Ankara-2025-plan`, `password Ankara.2025.tr` | — | PASSWORD |
| `password 1905_Galatasaray_SK` | — | PASSWORD |

Değişmeyenler:
- **Bulgu olmayanlar:**
  - `password correct-horse-battery-staple` (harf-only, docs'ta bilinen sınır);
  - `şifre-2026-yenileme-talimatı.docx` (bitişik ad);
  - `password (Sunshine)`, `password ("letmein!")` (r2 NOTE-1).
- **Bulgu olanlar:** `password-2025.pdf` ve `password-v2-guide.md` (r2 NOTE-2), ayrıca `Summer.2024` ve tırnaklı değerler.

r1 probunun P1 ve P2 satırları r2 ile birebir aynı, fark 0. Yani:
- `password-2025-policy.pdf`, `password-reset-guide.md`, SSS cümlesi, `pwd /home/user/projects` ve `cd $(pwd)/build` hâlâ bulgu değil;
- r1 ve r2'nin tüm pozitifleri yerinde.

Kırmızı: `f68acd6a` üzerinde 4 failed, 55 passed (r3'ün 4 yeni vakası). Bu, işçinin logunu (`HEAD=f68acd6a`, 4 failed, 55 passed) doğruluyor.

### (2) r2 → r3 yalnız bulgu ekliyor

- 5.003 girdilik derlemde `find_secrets` çıktısı r2 ile birebir aynı (değişen satır 0). Derlem boşluktan sonra gelen çok parçalı ve rakamlı bir değer üretmemiş.
- Ek probda 7 vaka bulgu kazandı, hiçbiri bulgu kaybetmedi.
- Kod okuması da aynı sonucu veriyor: yalnız harf-only olmayan dal daraldı (`joined and letters >= 2`). Harf-only dal değişmedi. `joined=True` iken davranış r2 ile aynı.

### (3) `find_api_tokens` ve Kapı 0

Derlem özetleri tabanla aynı: `find_api_tokens` `cffa5a8c…`, `gate0_upload` `1d40bde0…`. Değişiklik yine yalnız `passwords=True` kolunda.

### (4) İki profil ve doğrusallık

- **Hedefli koşum:** `5b91f040` üzerinde 10 dosya; llmaas 229 passed, airgap 229 passed.
- **Doğrusallık:** `m4` ×3, her koşu 7 passed. Desene yalnız adlandırılmış bir grup (`keyword`) eklendi; geri izleme yapısı değişmedi.
- **Ruff:** temiz.
- **İşçinin logları** `960ec55d` üzerinde.
  - Env dosyasız koşu iki profilde 863 passed, 12 failed. 12 hatanın kümesi r2 ile aynı (diff 0, iki profil).
  - `.env.test` ile yeniden koşu 32 / 32.

## Bulgular

### NOTE-1 · Harf-only çok parçalı parola cümlesi geçiyor (karar verilmiş sınır)

`password correct-horse-battery-staple` bulgu değil. K-247-0008 bunu bilerek kabul etti: aksi hâlde `pwd /home/user/projects` yeniden bulgu olurdu. Docs bilinen sınır listesinde yazıyor. Bilgi.

### NOTE-2 · İşçinin yeşil logları docs commit'inden önce

Yeşil loglar `960ec55d` üzerinde. `5b91f040` yalnız docs değiştiriyor; probe-limits logu ve benim hedefli koşum `5b91f040` üzerinde.

## Koşulan komutlar

| Komut | SHA | Sonuç |
|---|---|---|
| r1 probu (r2 ile fark) | `5b91f040` | P1, P2 ve derlem farkı 0; API ve Kapı 0 özetleri aynı |
| Ek prob, 20 girdi | `0f31733e`, `5b91f040` | 7 yeni PASSWORD, kayıp yok |
| pytest, 10 hedefli dosya | `5b91f040` | llmaas 229 passed, airgap 229 passed |
| pytest `test_f247_assignment.py` | `f68acd6a` | 4 failed, 55 passed (beklenen kırmızı) |
| `test_08t_secrets_linear.py -k m4` ×3 | `5b91f040` | her koşu 7 passed |
| ruff check ve format --check (3 dosya) | `5b91f040` | temiz |

Koşu sonunda açık `ffcore-rv` konteyneri 0, volume'u 0.
