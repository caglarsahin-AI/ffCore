# 16-5 · Dakikalık takvim ve senkron modunun adı

**Karar:** kullanıcı, 14 Aralık 2026 (konsoldaki veri kaynağı formunu kullanırken): en kısa aralık 5 dakika; "Changes only" davranışı kalır (yeni + değişen), adı netleşir. Madde 3 koordinatör eki. **Sınıf:** [B] (additive; göç, yeni bağımlılık, yeni ortam değişkeni yok). **Taban:** `feat/16-4-atlassian-basic` (aynı form dosyası).

## Davranış

1. Yeni takvim türü `{"kind": "minutes", "every": 5 | 10 | 15 | 30}` (UTC saatine hizalı dilimler: `every` 15 ise :00, :15, :30, :45). Başka değer, eksik ya da fazla alan `422 schedule_invalid`. Öteki türler değişmez. Var olan kurallar aynen geçerli: hiç senkronlanmamış kaynak kendiliğinden başlamaz; koşu sürerken yenisi başlamaz; kaçan dilimler için tek koşu; `FULL_SYNC_EVERY_DAYS` tam koşusu.
2. Konsol: Takvim listesinde "Every few minutes" / "Dakikada bir" benzeri açık ad, yanında aralık seçimi (varsayılan 15). Yardım metni: her koşu kaynağa istek gönderir, işlenen kayıtlar CPU'da sohbeti yavaşlatabilir. Liste ve ayrıntı sayfasındaki takvim özeti de yeni türü yazar. Senkron modu "Changes only" → "New and changed" / "Yeni ve değişenler"; yardım metni yeni kayıtları da söyler. API değerleri (`delta`, `full`) değişmez.
3. **Reddedilen giriş takvimi durdurur.** Kaynağın son raw koşusu `source_auth_failed` ile bittiyse takvim o kaynağı başlatmaz; bir kişinin başlattığı raw koşu başarıyla bitince takvim sürer. Gerekçe: 5 dakikalık takvimde süresi dolmuş bir parola yarım saatte 6 hatalı giriş yapar ve hesabı kilitler. Durma görünür olmalı (ARCH-06): kaynağın sayfasında ve listesinde nedeni ve ne yapılacağı (bilgileri düzelt, "Sync now") yazar; tick'te günlük satırı. Her takvim türüne ve her kaynak türüne uygulanır. Yeni sütun yok: kural `sync_runs`'tan okunur.

## Dokunma alanı

`backend/ffcore/sources/{schedule,scheduler}.py`, `backend/ffcore/api/{sources,sources_schemas}.py` (yalnız gerekiyorsa), `backend/openapi/16.yaml` ve `frontend/lib/api/schema-16.d.ts` (yalnız üreteçle), `frontend/components/data-sources/**`, `frontend/app/(console)/data-sources/**` (takvim özeti, durma uyarısı), `frontend/messages/{en,tr}.json`, `docs/{veri-kaynaklari,degisiklikler}.md`, testler (`test_16_5_*`, adı değişen metni okuyan testler).

## Kabul

| # | Kriter | Kanıt |
|---|---|---|
| 1 | Dilimler, hizalama, gün ve saat sınırı, ret kodları; eski türler değişmedi | birim |
| 2 | Tick 5 dakikada bir koşu açar, süren koşu varken açmaz, hiç koşmamış kaynağı açmaz | integration |
| 3 | `source_auth_failed` sonrası takvim durur; kişinin başarılı koşusu sonrası sürer; başka hata takvimi durdurmaz | integration |
| 4 | Form yeni türü gönderir, saklı değeri gösterir; özet ve durma uyarısı en/tr | vitest |
| 5 | OpenAPI ve üretilen tip güncel; birim + sözleşme ve 16 test-int iki profilde, lint, vitest, tsc yeşil | `state/evidence/16-5-*` |

## Felsefe

ARCH-07: her canlı kaynak türüne yarar, bir takvim türü ekler. ARCH-09: zamanlayıcı mevcut dakika tick'i. ARCH-10/06: sabit seçenekler, cron yok; durma görünür ve kayıtlı.
