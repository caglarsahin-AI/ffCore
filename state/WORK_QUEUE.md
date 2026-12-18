# İş Kuyruğu (tek sahiplik kaynağı)

Durumlar: READY · CLAIMED · PLANNED · IMPLEMENTING · IMPLEMENTED · VERIFIED · REVIEWED · MERGED · BLOCKED (EXECUTION_HANDBOOK 1). Kapı kuralı: paket **doğrudan bağımlılıkları MERGED olunca** READY (E). **Yalnızca koordinatör yazar**; işçi durum değişikliğini kendi `state/kanal/<rol>.md` dosyasına `DURUM` mesajıyla bildirir (MULTI_AGENT_PROTOCOL).

Bu dosya yalnız açık ve sıradaki işleri taşır (bağlam bütçesi, 18 Aralık 2026; hedef 30 KB). 18 Aralık 2026 öncesinin tam içeriği (PoC ve PoC sonrası paket tabloları, kapı kanıtları, kullanım senaryoları tablosu) `state/arsiv/work-queue-dalga10.md` dosyasındadır; daha eskisi `state/arsiv/work-queue-dalga1.md`.

## Özet

| Dönem | Durum | Kanıt |
|---|---|---|
| Plan paketleri 00-19 (dalga 1-10) | DONE; dalga 10 kapanışı 5 Aralık 2026'da onaylandı, etiket `0.2.0` | `state/dalga/dalga-10-kapanis.md`, arşiv tablosu |
| Bakım sürümleri 0.2.1 - 0.2.6 | DONE; etiketler origin ve paycore'da | `docs/degisiklikler.md`, `state/kanal/arsiv/koordinator-*.md` |
| 0.2.7 (FOLLOWUP-347, 346) | DONE; main'e alma cd43992a, etiket 0ab3b8ad (18 Aralık 2026) | K-106-0176, K-106-0177 |

## Açık işler

| Paket | Durum | İşçi | Branch | Son mesaj ID |
|---|---|---|---|---|
| 0.2.7 teslimi (imaj satırları, `IMAGES_COMMIT`, PayCore'a bildirim) | BLOCKED: kullanıcının Jenkins derlemesi bekleniyor | koordinatör | main | K-106-0179 |

Çalışan işçi ya da inceleme oturumu ve test yığını yok.

## Sıradaki: 0.2.8 (kapsam kullanıcı kararı, 17 Aralık 2026; plan ve takvim onayı bekliyor)

Kod başlamadan önce sıralı plan ve kaba takvim kullanıcıya sunulur. Kayıtların açıklaması `state/BLOCKERS.md`'de.

| Sıra | Kayıt | İş | Durum |
|---|---|---|---|
| 1 | FOLLOWUP-314 | Kuruma özel sayfa: önce sözleşme taslağı (kullanıcı, sonra PayCore), sonra kod | PLAN BEKLİYOR |
| 2 | 04b | Sorgu yeniden yazma: önce bugünkü durum doğrulanır | PLAN BEKLİYOR |
| 3 | FOLLOWUP-338 | Taranmış PDF'te süre dolunca okunan sayfalar korunur | PLAN BEKLİYOR |
| 4 | FOLLOWUP-340 | Kaynak koşusu worker kapanışında bekliyor işaretlenir | PLAN BEKLİYOR |
| 5 | FOLLOWUP-336 | Yeniden koşan ilk dilimde `done` sıfırlanması: önce hâlâ geçerli mi | PLAN BEKLİYOR |
| 6 | FOLLOWUP-345 | Tablo kutusu klavyeyle odaklanır; dal `feat/345-tablo-erisilebilirlik` 85fe7130 hazır, e2e B iki temada gerekli | PLAN BEKLİYOR |
| 6a | FOLLOWUP-348 | 347 incelemesinden kalanlar | PLAN BEKLİYOR |
| 7 | FOLLOWUP-324, 329, 333, 342, 343, 344 | Test kusurları ve 320b inceleme kalanları | PLAN BEKLİYOR |

PayCore RAG testlerinden çıkan maddeler eklenebilir; kullanıcı seçer.

## Sonraki: 0.3.0

Kapsam adayları `state/devir-fable-koordinator.md` bölüm 2C ve `plan/pazar-bosluk-analizi.md`; açık kayıtlar FOLLOWUP-322, 328, 332, 334, 335, 341. Kapsamı kullanıcı seçer.
