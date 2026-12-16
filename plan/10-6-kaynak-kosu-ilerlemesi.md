# 10-6 · Veri kaynağı koşusunun ilerlemesi ve belge durum özeti (0.2.5)

**Kaynak:** kullanıcı isteği, 16 Aralık 2026 (FOLLOWUP-310): büyük yükleme sunucuda SQL çalıştırmadan konsoldan izlensin. Kapsam onayı: "FOLLOWUP-310 geliştirmesinide yapalım ve 0.2.5 içerisine alalım". **Sınıf:** [C], additive göç ve API alanları. **Taban ve dal:** `feat/025-birlesik` → `feat/10-6-kaynak-ilerlemesi`.

## Durum (kodda doğrulandı)

- Silver ve gold koşusunun sayaçları yalnız dilim sonunda (yaklaşık 5 dk) yazılıyor, raw koşusununki yalnız bitince. Koşunun toplamı hiçbir yerde yok; `listed` konsolda gösterilmiyor.
- Kaynağın belgelerinin durumu yalnız satır satır (`items`) görünüyor; özet yok.

## Kararlar

1. `sync_runs.total` (int, null olabilir; göç `10_0002`): koşunun ele alacağı öğe sayısı, ilk dilimde bir kez yazılır. Silver: kapsamdaki öğeler (delta'da yalnız bekleyenler). Gold: kapsamdaki belgeler. Raw: yalnız bütün kaynağı listeleyen koşuda kaynağın sayısı; delta raw'da kaynak toplamı bilinmez, null kalır. Boşaltmada da null: silme tek adımda yapılır, sayaç yürümez (R-106-0001 MINOR-2).
2. Sayaçlar koşu sürerken en geç 5 saniyede bir yazılır. Yalnız gösterim içindir: yazılamazsa günlüğe düşer, koşuyu durdurmaz.
3. `GET …/data-sources/{id}/document-status`: etkin öğeler durumlarına göre (`indexed`, `skipped`, `failed`, `timeout`, `in_progress`, `not_loaded`); toplamları `items`. `in_progress`: belgesi yarıda ya da ilk silver'ını bekleyen; değişen belge eski sürümü arandığı için eski durumunda sayılır (MINOR-1). `not_loaded`: kapı 0'ın atladığı ya da okunamayan, belgesi hiç olmayacak öğe.
4. **Yetki:** kaynak uçları zaten geliştirici ve üstüne açık ve öğelerin tamamını başlık ve durumla listeliyor (`list_items`). Özet aynı kurala uyar, yeni bilgi vermez; K-04a-0017 süzgeci bilgi tabanı uçlarının kuralıdır.
5. Konsol: kaynak sayfasında sekmelerin üstünde süren koşu (katman, işlenen / toplam, yüzde, hata sayısı) ve belge özeti; koşu tablosunda "İşlenen" sütunu. Başarısız belge varsa koşu `completed` olsa da görünür. Koşu bitince tablo ve özet bir kez daha okunur.

## Kabul

| # | Kriter | Kanıt |
|---|---|---|
| 1 | Toplam: tam ve delta silver, gold, tam raw, delta raw ve boşaltma (null) | integration |
| 2 | Sayaçlar dilim bitmeden görünür; dilimler arasında toplam değişmez | integration |
| 3 | Gösterim yazılamazsa koşu sürer | birim |
| 4 | Özetin toplamı öğe sayısına eşit; altı durumun her biri | integration |
| 5 | Geliştirici okur, altı roldeki okuyamaz; başka projenin kaynağı 404 | integration |
| 6 | Konsol: yüzde, toplamı bilinmeyen koşu, `completed` yanında başarısız; EN/TR, iki tema | vitest + e2e |
| 7 | Göç ileri/geri, tek head; API belgesi; bütün testler | `state/evidence/10-6-*` |

## Felsefe

ARCH-06: koşu ne yaptığını gösterir. ARCH-07: her kaynağa değer katar. ARCH-09: yeni tablo, kuyruk ya da izleme aracı yok.
