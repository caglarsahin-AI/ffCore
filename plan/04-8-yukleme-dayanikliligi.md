# 04-8 · Büyük yüklemede dayanıklılık (0.2.5)

**Kaynak:** ilk büyük PRSIM yüklemesi (0.2.4, 16 Aralık 2026): Qdrant yazmayı reddetti, 4.078 belge `failed` oldu, koşu başarılı göründü. Kullanıcı kapsamı onayladı ("Hepsi 0.2.5'e"). **Sınıf:** [B], göç ve yeni ayar yok. **Taban:** yerel main. **Dal:** `feat/04-8-yukleme-dayanikliligi`. **Kayıtlar:** BUG-299, 300, 301, 302 (`state/kanal/koordinator.md`, K-FU-0299..0302).

## Durum (0.2.4 ve main kodunda doğrulandı)

- `sources/engine.py` `_silver_item`: `IngestReport.status` okunmuyor; başarısız belge `added` sayılıyor ve `silver_hash` yazılıyor, "New and changed" onu bir daha almıyor.
- `knowledge/ingest.py` `_reindex_slice`: başarısızlık sayılmıyor; yalnız `TimeoutError` yakalanıyor, tek belgedeki beklenmeyen hata bütün yeniden üretimi bitiriyor.
- NUL (0x00) txt, log, md ve eml'de dönüştürmeden ve `clean_markdown`'dan geçiyor; PostgreSQL metinde reddediyor (`state/evidence/fu-nul-probe.log`).
- `store.register_upload` yeni sürümde `silver_path`'i bırakıyor; dönüşümü düşen belge tam gold koşusunda eski metniyle `indexed` oluyor.
- `deploy/docker-compose.yml` `qdrant`: açık dosya sınırı yok (konteyner varsayılanı 1024 doldu).

## Yapılacak

1. **Durum sayılır (BUG-299):** silver koşusunda `failed`/`timeout` biten belge, hata koduyla koşunun hatalarına yazılır; `added`/`updated` sayılmaz. Gold ve `_reindex_slice` de sayar: `ReindexReport`'a `embedded` satırından hemen sonra aynen `failed: int = 0` eklenir (10-5 aynı satırı ekler).
2. **Yeniden deneme:** yayım hatasında (vektör deposu) `silver_hash` yazılmaz, sonraki "New and changed" belgeyi alır. **Dönüştürme hatası** (bozuk dosya, bellek, süre) bugünkü gibi işaretlenir ama hata sayılır: yoksa dakikalık takvim aynı bozuk dosyayı durmadan çevirir.
3. **Erken durma:** art arda 5 belgede altyapı hatası (vektör deposu ya da embedding) olursa koşu o kodla `failed` biter; kalan belgelere dokunulmaz. Yeni ayar yok. Arada başarılı bir belge sayacı sıfırlar. Yeniden üretim işi de aynı kuralla, anlaşılır bir hata koduyla durur.
4. **Tek belge koşuyu bitirmez:** `_reindex_slice` bir belgedeki beklenmeyen hatayı `failed` ve sabit bir kodla (hata türü; içerik yok) yazar, sürer. Veritabanına ulaşılamaması bunun dışındadır, iş bugünkü gibi hata verir.
5. **NUL (BUG-301):** NUL ve eşsiz surrogate, silver'a ve veritabanına yazılmadan önce metinden, ek metninden, başlık ve `metadata`'dan çıkar. Ham dosya değişmez; `normalizer_config_id` değişmez.
6. **Eski metin (BUG-302):** son sürümü dönüştürülemeyen belge gold'a girmez. Silver dosyası sahipsiz kalmaz: belge silindiğinde eski dosya da silinebilmelidir (kişisel veri).
7. **Qdrant (BUG-300):** `ulimits.nofile` soft ve hard 65536; `docs`'ta kendi Qdrant'ını işletene aynı sınır ve nasıl denetleneceği.

## Dokunma alanı

`backend/ffcore/knowledge/{ingest,store,normalize,raw_ingest}.py`, `backend/ffcore/knowledge/convert/**`, `backend/ffcore/sources/engine.py`, `deploy/docker-compose.yml`, `docs/{bilgi-tabani,veri-kaynaklari,degisiklikler}.md` (hangi adla duruyorsa), testler `test_04_8_*`. **Dokunma:** `knowledge/worker.py`, `models/**`, `alembic/**`, `api/**`, `frontend/**`, OpenAPI (10-5), `mail_clean.py`, `gates.py`.

## Kabul

| # | Kriter | Kanıt |
|---|---|---|
| 1 | Depo hata verirken silver koşusu belgeyi hata sayar, `silver_hash` yazmaz; depo düzelince "New and changed" onu dizine alır | integration, önce kırmızı |
| 2 | Art arda 5 altyapı hatasında koşu durur, kalan belgelerin durumu değişmez; araya başarı girerse durmaz | birim + integration |
| 3 | Bozuk dosya hata sayılır ve ikinci delta koşusunda yeniden çevrilmez | integration |
| 4 | "All documents" silver ve gold: ortadaki bir belge beklenmeyen hata verir, öbürleri biter, `failed` doğru | integration |
| 5 | NUL'lu txt, log, md, eml, ek ve başlık dizine girer; metin aranır | birim + integration |
| 6 | Güncellenen belgenin dönüşümü düşer; gold onu eski metinle aramaya almaz; belge silinince dosya kalmaz | integration |
| 7 | Compose'ta sınır var | `tests/deploy` |
| 8 | Birim + sözleşme iki profilde, lint yeşil | `state/evidence/04-8-*` |

## Felsefe

ARCH-06/10: başarısız olan başarılı görünmez. ARCH-07: her kaynağa değer katar. ARCH-09: yeni tablo, kuyruk ya da ayar yok.
