# fix/secrets-paths r5 inceleme (kısa)

**Paket:** fix/secrets-paths (BUG-246) · **Dal:** `claude/secrets-paths-r4` · **SHA:** `955b4cd8efc7abb5fd2e928f45639f9f010f8085`
**Delta:** `6ce95122..955b4cd8`, 5 commit: `221f88a1` test, `9cf601b9` kod, `a9630c1b` docs, `19aedda3` test guard UUID, `955b4cd8` satır bölme
**İstek:** K-SEC-0021 · **İnceleyici:** ffcore-inceleyici-d9b (Opus 5.5) · **Tarih:** 2026-11-28 · **Yığın:** yok

**Sonuç: ONAY** · B0 M0 m0 N3

r4 MAJOR-1 kapandı. `guard_in` ve `model` düğümleri ad kümesini checkpoint'teki `state["sources"]`'tan yeniden kuruyor. Bu liste yalnız egress'ten geçen kaynakları tutuyor. R1 probum r5'te `allow` veriyor; düzeltme kaldırılınca aynı prob r4'teki gibi `guardrail_block` veriyor.

## Yöntem

- Kopyalar `git archive` ile alındı: `955b4cd8` (yeşil) ve `221f88a1` (kırmızı, test commit'i).
- Koşular tools imajı `ffcore/tools:0.0.0-rv` içinde, `--network none` ile.
- Prob `state/reviews/probes/fix-secrets-paths/rv_sec_r5_probe.py` dalın dışında duruyor. r4'teki R1'i taze bağlamla tekrarlıyor: gerçek `_restore_document_names`, `_egress_messages`, `_egress_sources`, `_source_payload` ve gerçek motor.
- Kanıt: `state/evidence/fix-secrets-paths-r5-rv-{probe,unit}.log`. İkisi de `HEAD=955b4cd8…` satırıyla başlıyor.

## Odaklar

### (1) MAJOR-1 kapandı: R1 r5'te `allow`

| Yol (taze bağlam, aynı `messages` + `sources`) | r5 (restore ile) | restore olmadan (r4 davranışı) |
|---|---|---|
| Erişim yolu: SOURCES mesajı | `allow`, iki ad | `StopRun(guardrail_block)`, `[]` |
| Arama aracı sonucu | `allow`, bir ad | `StopRun(guardrail_block)`, `[]` |

İşçinin `test_fsp_5_egress_names_resume.py` testleri gerçek graph, runner ve checkpointer üzerinde koşuyor; her denemede yeni bir `RunContext` kuruluyor. Kapsanan yollar: onay sonrası devam, `ask_user` sonrası devam (arama aracıyla) ve bloklanan kaynak. `-rA` logunda üçü de `PASSED`.

### (2) `state["sources"]` yalnız egress'ten geçenleri tutuyor

- **Erişim (`retrieve`):** `with_text`, `kept` listesinden kuruluyor (graph 182). `guard_in` bunu `_source_payload(_sources(state))` ile metinsiz biçimde yeniden yazıyor (199).
- **Arama aracı:** `_search_tool`, `_egress_sources` sonrası kalan `hits` için `_source_payload(hits)` döndürüyor. `tools` düğümü bunu `state["sources"]`'a ekliyor (676).
- **Bloklanan parça:** yalnız `sources` olayının `blocked` alanında geçiyor; duruma yazılmıyor.

Prob R5:
- Anahtar taşıyan `CONF` parçası bloklandı; `kept=[ARCH]`.
- Devam eden çalıştırmada küme `[ARCH]`.
- `[1] CONF` başlığı `block` veriyor.
- Yalnız `kept`'ten kurulmuş SOURCES mesajı `allow`.
- `ARCH` başlığı altında anahtar taşıyan parça `block` veriyor.

`test_fsp_5_blocked_source_name_not_rebuilt_on_resume` gerçek bir test:
- Gerçek motorla, devam eden denemenin her egress çağrısındaki ad kümesini kaydediyor.
- `CONFLUENCE` hiçbir çağrıda yok; boş olmayan her küme `(ARCHITECTURE,)`.
- Düzeltme öncesi `graph.py` ile kırmızı (`r5-test-int-red`: 3 failed, `guardrail_block`).

### (3) `_restore_document_names` başka düğümde gerekli mi

Gerekmiyor. Adlarla egress yapan yalnız iki çağrı yolu var:
- `guard_in` → `_egress_text`;
- `model` → `_egress_messages` → `_egress_text` / `_egress_call`.

İkisi de restore çağırıyor. Öteki egress çağrıları ad kullanmıyor:
- `_egress_sources` (`retrieve` ve arama aracı) bilerek `names=()` ile çağırıyor.
- `tools` düğümü egress yapmıyor; yalnız `tool.post` var (r4 NOTE-2).
- `ask_user` ve `approval` düğümleri egress yapmıyor.

Çalıştırma dışında `memory/jobs.py:107`, hafıza çıkarımı istemini egress'ten geçiriyor. Bu istem soru ve cevaptan kuruluyor, SOURCES başlığı yok. Modelin cevabında geçen bir ad zaten docs'taki "modelin kendi metni" bilinen sınırına giriyor (NOTE-1).

### (4) Kırmızı ve yeşil kanıt

- **Birim kırmızısı:**
  - İşçinin logu: `HEAD=6ce95122 (+ uncommitted r5 unit tests)`, 3 failed, 13 passed.
  - Ben `221f88a1` üzerinde bağımsız ürettim: 3 failed, 13 passed. Düşen testler aynı: `resumed_model_call_allows_sources_message`, `resumed_model_call_allows_search_result`, `guard_in_after_crash_allows`.
- **Test-int kırmızısı:** `HEAD=19aedda3`, `graph.py` geçici olarak `221f88a1`'den alınmış. fsp_5'in üç testi de `AssertionError: guardrail_block` ile 3 failed.
- **Test-int yeşili:** `HEAD=19aedda3 Yigin=ffsecr5`, `-rA` ile 95 passed, 1 skipped. Logda 95 `PASSED` satırı var.
  - Atlanan: `test_19_ingest_raw.py:157`, root dosya kipini yok saydığı için.
  - Logdaki `ingest-raw failed … ValueError` satırları `test_19` testlerinin bilerek ürettiği kayıt dışı yollar; başarısız test değil.
- **İlk kırmızı koşudaki `ValueError`:** İşçinin test guard'ı `reference_id` olarak `"ref"` döndürüyordu. Kırmızı koşu bu yüzden `guardrail_block` yerine `ValueError` verdi. İşçi bunu B-SEC-0014'te açıkça yazdı. `19aedda3` yalnız test dosyasını değiştiriyor (`str(uuid.uuid4())`); kırmızı ve yeşil koşular bu düzeltmeden sonra yeniden alındı. Doğru davranış: kırmızı artık beklenen sebeple düşüyor.
- **Benim hedefli koşum:** `955b4cd8` üzerinde 11 dosya, iki profilde de 154 passed. r4'tekine göre `test_fsp_4`'e 4 yeni test eklendi.
- **Ruff:** r4 ve r5'te değişen 19 Python dosyası temiz.
- **Ortam kümesi:** tam koşu iki profilde 41 failed, 2456 passed. `FAILED` kümesi r4 ile aynı (diff 0, iki profil). `.env.test` ile yeniden koşu 248 / 248.

### (5) Docs

`guardrail.md` ve `degisiklikler.md` yeni cümleyle tutarlı: devam eden çalıştırma adları kayıtlı kaynaklardan alıyor ve bu kaynaklar yalnız egress'ten geçenler. `state.py` yorumu da bunu söylüyor.

## Bulgular

### NOTE-1 · Hafıza çıkarımı egress'i adsız

`memory/jobs.py` çıkarım istemini ad vermeden egress'ten geçiriyor. İstemde SOURCES başlığı yok; yalnız modelin cevabında geçen bir yol bulgu verebilir. Bu, docs'taki "modelin kendi metni" sınırının bir örneği; r5'in kapsamı dışında. Bilgi.

### NOTE-2 · Hedefli ve tam loglar `a9630c1b` üzerinde

Sonraki iki commit yalnız test dosyasını değiştiriyor (UUID ve satır bölme). Test-int `19aedda3`, ruff3 `955b4cd8` üzerinde; benim hedefli koşum da `955b4cd8` üzerinde. Kanıt zinciri tamam.

### NOTE-3 · r4 NOTE-2 (`tool.post`) açık

Kapsam dışı, FOLLOWUP adayı olarak duruyor; r5 bunu değiştirmiyor.

## Koşulan komutlar

| Komut | SHA | Sonuç |
|---|---|---|
| Prob R1 ve R5 | `955b4cd8` | tablolar yukarıda |
| pytest, 11 hedefli dosya | `955b4cd8` | llmaas 154 passed, airgap 154 passed |
| pytest `test_fsp_4_egress_names.py` | `221f88a1` | 3 failed, 13 passed (beklenen kırmızı) |
| ruff check ve format --check (19 dosya) | `955b4cd8` | temiz |
| r4 / r5 tam koşu `FAILED` diff | işçi logları | 0 (iki profil) |

Koşu sonunda açık `ffcore-rv` konteyneri 0, volume'u 0.
