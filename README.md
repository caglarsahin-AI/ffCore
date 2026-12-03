# FFCore sunumları ve video (dal: `sunum`)

Pazarlama dalı; ürün kodundan ayrıdır ve yalnız GitHub'a (`origin`) gönderilir, Bitbucket'a (`paycore`) gitmez.
Yerel yeri: `C:\ai_paycore\ffcore-pazarlama\sunum\` (ffCore deposunun worktree'si).

| Klasör | İçerik |
|---|---|
| `ffcore-sunum/` | FFCore genel tanıtım destesi: `py -3.12 deckkit/build.py ffcore-sunum` → `index.html` |
| `ffcore-sunum-v2/` | aynı destenin sürüm 2'si (3 Aralık 2026): düz görünüm, üç yeni slayt; karşılaştırma için eskiyle yan yana durur. `py -3.12 deckkit/build.py ffcore-sunum-v2` |
| `exporgin-sunum/` | müşteri destesi, aynı üretici |
| `deckkit/` | ortak üretici, ikonlar, çizimler (site dalıyla aynı kopya) |
| `video/` | HeyGen 1 dk video metni, B-roll üretici ve kareler |

Ekran görüntüleri ürün deposundaki `make seed-mkt` + Playwright mkt testinden gelir; hedef klasör `ffcore-sunum/img/` (docs/onyuz.md).
