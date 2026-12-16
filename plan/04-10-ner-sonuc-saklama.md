# 04-10 · Ad bulma (NER) sonuçlarını saklamak (0.2.6)

**Kaynak:** kullanıcı, 17 Aralık 2026: "2,3 ve 4' ü bir sonraki sürümde geliştirelim"; başlatma onayı "Evet, başlat" (K-106-0037, K-106-0050). FOLLOWUP-320a. **Sınıf:** [C], additive göç. **Taban ve dal:** `main` → `feat/04-10-ner-saklama`.

## Durum (kodda doğrulandı)

- `pii_ner` süzgeci (`knowledge/ingest_mask.py` `PiiNerFilter.mask`) her metni `HttpNer.find` ile API'ye sorar; aynı metin her silver koşusunda yeniden hesaplanır. PayCore PRSIM koşusunda (0.2.4) bu adım 169 dk, 30.710 istek.
- Model tek kilit arkasında ve yalnız CPU'da çalışır.

## Kararlar

1. Sonuç yalnız ingest yolunda saklanır. Sohbet ve guardrail motoru bu kaydı okumaz, yazmaz.
2. Saklanan: bulgu başına tür, başlangıç, bitiş, puan. **Metin, ad ya da belge kimliği saklanmaz.**
3. Anahtar: metnin anahtarlı özeti (HMAC-SHA256). Düz özet olmaz: başlık gibi kısa metinlerde ad sözlükle geri bulunur. Anahtar kurulumun var olan bir sırrından türetilir; yeni `.env` anahtarı gerekiyorsa önce koordinatöre sor. Özete model, sürüm (`NER_REVISION`), tür listesi ve sonucu değiştiren her ayar (pencere, örtüşme, `STRIDE`, birleştirme) girer; biri değişirse kayıt bulunmaz, sessizce eski sonuç kullanılmaz.
4. Yer: Postgres tablosu (yeni Alembic revizyonu, `10_0003` üstüne). Redis değil: kayıt yeniden başlatmada kalmalı.
5. Maskeleme kuralı saklanmaz: regex bulguları ve `trim_names` her koşuda yeniden çalışır; `pii_regex` sürümü değişince NER sonucu yeniden kullanılabilir.
6. NER hatası saklanmaz. Okunan kayıt metnin sınırları dışındaysa ya da bozuksa hata günlüğe yazılır ve metin yeniden sorulur; maskesiz yazım asla olmaz. Saklama yazılamazsa belge düşmez, günlüğe düşer.
7. Temizlik: uzun süre okunmayan kayıt var olan temizlik işiyle silinir; süre ve yer işçinin önerisi, gerekçesi PR notunda. Sınırsız büyüme yok.
8. Görünürlük: silver koşusunun günlüğünde kaç metnin saklanandan, kaçının modelden geldiği.

## Kabul

| # | Kriter | Kanıt |
|---|---|---|
| 1 | Aynı metnin ikinci silver'ında NER isteği 0, silver dosyası bayt bayt aynı | integration |
| 2 | Model, sürüm, tür listesi ya da pencere değişince yeniden sorulur | birim |
| 3 | Tabloda metin, ad, düz özet yok | integration |
| 4 | Bozuk kayıt, yazma hatası, NER kapalı: 6. karardaki davranış | birim |
| 5 | Sohbet ve guardrail yolu tabloya dokunmaz | birim |
| 6 | Temizlik; belge silinince metne giden iz kalmaması | integration |
| 7 | Göç ileri/geri, tek head; `docs/bilgi-tabani.md`, `docs/guardrail.md`, `docs/degisiklikler.md` | integration |
| 8 | Önce/sonra süre, aynı yapay belgelerle, gerçek NER modeli yerelde varsa | `state/evidence/04-10-*` |

## Kapsam dışı

Birden çok belgeyi aynı anda işleme (320b), maskeleme sırası (320c), gömme sonuçları.

## Felsefe

ARCH-06: sonuç neye ait olduğunu bilir, şüphede yeniden hesaplanır. ARCH-07: maskeli her kaynağa değer katar. ARCH-09: yeni servis yok, Postgres yeter.
