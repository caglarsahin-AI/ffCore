# 04-9 · Sessiz içerik kaybı: dönüştürücü belleği, tablolar, draw.io (0.2.5)

**Kaynak:** PayCore'un PRSIM ve Confluence ölçümleri (0.2.4), 16 Aralık 2026; FOLLOWUP-311, 312, 313. Kapsam onayı: "Üçü de girsin" (0.2.5). **Sınıf:** [C] (kapı ve parça davranışı, varsayılan sınır). **Taban ve dal:** `feat/10-6-kaynak-ilerlemesi` → `feat/04-9-icerik-kaybi`.

## Durum (kodda ve örnekle doğrulandı)

- **311:** tek uzun ömürlü dönüştürücü süreç; `RLIMIT_AS` toplam adres alanı. `MemoryError` süreci değiştirmiyor, sıradaki dosyalar düşüyor. Ekin hata kodu saklanmıyor (`error`).
- **312:** (a) `_LINK_LINE` her tablo satırını bağlantı sayıyor; (b) 2.000 karakterin altındaki tablo `no_prose` ile eleniyor, parçaların çoğu bu boyda; (c) bir parçaya sığmayan tablo sözcüklerden bölünüyor, satırlar tek satıra yapışıyor, başlık yalnız ilk parçada.
- **313:** `_drawio` açılan metni URL'den çözmüyor; `<object label>` okunmuyor. Okunan etiketler de `no_prose` ile eleniyor.

## Kararlar

1. Dönüştürücü: bellek hatası, çökme ya da adres alanının %90'ı aşıldıktan sonra süreç değişir. Dosya, daha önce dosya işlemiş bir süreçte böyle düştüyse yeni süreçte **bir kez** daha denenir; yeni süreçte de düşerse hata dosyanındır. Süre ve CPU sınırı yeniden denenmez.
2. `CONVERT_MEMORY_LIMIT_MB` varsayılanı 32768: sınır adres alanını sayar, gerçek bellek koruması `WORKER_MEM_LIMIT`'tir (6g, değişmez). Ölçüm: gerçek kullanım 1,8-3 GB iken adres alanı 10,3-11,3 GB.
3. Ekin `gate2_reason`'ı dönüştürme hatasında hata kodudur.
4. Tablo satırı ancak dolu hücrelerinin yarıdan fazlası bağlantıysa bağlantı satırıdır. Panel içindeki (`> | a |`) satır da tablo satırıdır.
5. 2000 karakterin altındaki metin, satırlarının çoğu tabloysa ve tablo sözcük taşıyorsa (en az 3 satır, 10 ayrı sözcük, harfi rakamından çok, satırlarının çoğunda zaman + log düzeyi yok) `no_prose` ile elenmez, `flagged` olur (aranır). Küçük ve kendini tekrarlayan tablo elenir. 2000 karakterden uzun metin eskisi gibi `flagged`; parçaları ayrı değerlendirilir (R-049-0002 M-4).
6. Altında `|---|` satırı olan tablo parçaya sığmazsa satır sınırından bölünür, başlığı her parçada yinelenir, son parça önceki ile dengelenir. Böyle bir tablo taşımayan metnin parçaları değişmez (kabuk, ızgara ve log satırları dahil).
7. draw.io: URL çözme, `label=`; çizim etiketleri tek sütunlu tablo olarak yazılır, böylece 5. kural onlara da uygulanır (`.vsdx` dahil).

## Kabul

| # | Kriter | Kanıt |
|---|---|---|
| 1 | Süreç yorulunca sıradaki dosya düşmez; kendi hatası olan dosya bir kez denenir; süre ve CPU aşımı yinelenmez | birim |
| 2 | Ekte hata kodu | birim |
| 3 | Kısa, uzun ve bölünen tablo iki düzeyde de kalır; bağlantı tablosu, log tablosu, sayı tablosu ve küçük tablo elenir | birim |
| 4 | Başlık her parçada, satır bölünmez, sınır aşılmaz; tablosuz metin değişmez | birim |
| 5 | Sıkıştırılmış gerçek biçimli draw.io okunur ve aranır | birim + integration |
| 6 | Bütün testler, belge, bağımsız inceleme | `state/evidence/04-9-*` |

## Felsefe

ARCH-06: sessiz kayıp yok. ARCH-07: her bilgi tabanına değer katar. ARCH-09: yeni kütüphane ya da servis yok.
