# 10-5 · Belge listesinde sayfalama ve yeniden üretim durumu (0.2.5)

**Kaynak:** kullanıcı isteği, 16 Aralık 2026 (yaklaşık 4.300 belgelik bilgi tabanı). Kapsam onayı: "Hepsi 0.2.5'e". **Sınıf:** [C], additive göç ve API alanları (onay aynı cümle). **Taban:** yerel main. **Dal:** `feat/10-5-belge-listesi`. **Kayıtlar:** FOLLOWUP-293, FOLLOWUP-303.

## Durum (kodda doğrulandı)

- `GET …/knowledge-bases/{kb}/documents` (`api/knowledge.py` `list_documents`) bütün belgeleri döndürüyor; konsol hepsini çiziyor (`components/document-table.tsx`).
- `components/reindex-form.tsx`: başlangıç yalnız kısa süreli `toast`; ilerleme, bitiş ve hata konsolda yok.
- Dönen `documents` sayısı yanlış: kutu seçilmeden de bütün belgeleri sayıyor (silver yalnız `failed`/`timeout`/`pending`, gold yalnız `indexed` alır).

## A. Sayfalama (FOLLOWUP-303)

1. API additive: `limit` (1-200) ve `offset`; yanıta `total`, `limit`, `offset`. `limit` verilmezse bugünkü gibi hepsi döner (donmuş sözleşme). Sıra `filename`, sonra `id`; sayım ve sayfa aynı ACL süzgecinden geçer.
2. Konsol: sayfa başına 20 (varsayılan) ya da 50; önceki/sonraki, "a-b / toplam". Mevcut kalıp `components/data-sources/item-table.tsx`, yeni bileşen kütüphanesi yok. Silme ya da yükleme sonrası boş sayfada kalınmaz; kendiliğinden yenileme yalnız görünen sayfayı çeker.

## B. Yeniden üretim durumu (FOLLOWUP-293)

1. `knowledge_bases.last_reindex` (JSONB, null olabilir; additive göç, tek head): iş kimliği, katman, `full`, `preset`, durum (`queued`, `running`, `completed`, `failed`), kapsamdaki belge sayısı, biten, başarısız, istek, son hareket ve bitiş zamanı, hata kodu. İçerik ve ad yok.
2. API isteği `queued` yazar, worker başlarken, sürerken (en geç 30 saniyede bir ya da dilim sonunda) ve biterken günceller. Daha yeni bir istek varsa eski iş onun kaydını ezmez. İş hata verirse kayıt `failed` olur. Komut satırından (`enqueue_reindex`) başlatılan iş de görünür.
3. Bilgi tabanı yanıtında additive `last_reindex`. `ReindexAccepted.documents` kapsamdaki gerçek sayıyı verir.
4. Konsol: formun altında **kalıcı** durum: katman, hangi belgeler, biten / toplam, başarısız sayısı, başlangıç ve bitiş. Sayfa yenilenince durur; sürerken kendiliğinden yenilenir. Başarısız varsa "tamamlandı" tek başına yazılmaz. 10 dakikadır hareket yoksa bu açıkça yazılır. `toast` kalır. Erişilebilirlik: `role="status"`.
5. Worker'ın saydığı başarısızlık `ReindexReport.failed`'dan gelir. `embedded` satırından hemen sonra aynen `failed: int = 0` ekle; dolduran 04-8'dir.

## Dokunma alanı

`backend/ffcore/api/knowledge.py` ve şemaları, `backend/ffcore/knowledge/worker.py`, `backend/ffcore/models/knowledge.py`, `backend/alembic/versions/` (tek yeni dosya), `backend/ffcore/cli.py` (yalnız `enqueue_reindex`), OpenAPI ve üretilen tipler, `frontend/**` (ilgili bileşen, sorgu, `messages/{en,tr}.json`, testler), `docs/{bilgi-tabani,degisiklikler}.md`, testler `test_10_5_*`. `knowledge/ingest.py`'de yalnız: `ReindexReport.failed` satırı, kapsam sayan bir işlev ve gerekiyorsa `_reindex_slice`'a ilerleme bildiren isteğe bağlı bir parametre (en küçük fark; dosyanın sahibi 04-8). `sources/**`, `store.py`, `deploy/**` dokunulmaz.

## Kabul

| # | Kriter | Kanıt |
|---|---|---|
| 1 | Sayfalar eksiksiz ve yinelemesiz; `total` ACL'ye göre; `limit`'siz yanıt eskisiyle aynı alanları taşır | integration + sözleşme |
| 2 | Konsol 20/50, ilk ve son sayfa, silme sonrası | vitest + e2e |
| 3 | Durum: kuyrukta, sürüyor, bitti, başarısızla bitti, işin kendisi düştü, yeni istek eskisini ezmez | integration |
| 4 | Dönen sayı kapsamla aynı (dört bileşim ve `preset`) | integration |
| 5 | Durum sayfa yenilenince duruyor; EN ve TR, açık ve koyu tema | vitest + e2e |
| 6 | Göç ileri/geri, tek head; API belgesi güncel; lint, `tsc`, `eslint`, `check:api`, birim + sözleşme iki profilde | `state/evidence/10-5-*` |

## Felsefe

ARCH-06: koşu ne yaptığını ve neyi yapamadığını gösterir. ARCH-07: her bilgi tabanına değer katar. ARCH-09: yeni tablo ve kuyruk yok; mevcut liste kalıbı.
