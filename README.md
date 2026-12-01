# Axentra · FF ürün ailesi web sitesi (dal: `site`)

Pazarlama dalı; ürün kodundan ayrıdır ve yalnız GitHub'a (`origin`) gönderilir, Bitbucket'a (`paycore`) gitmez.
Yerel yeri: `C:\ai_paycore\ffcore-pazarlama\site\` (ffCore deposunun worktree'si).

| Klasör | İçerik |
|---|---|
| `site/` | üretici (`build.py`), içerik YAML, kaynaklar, `dist/` (yerel çıktı); ayrıntı `site/README.md` |
| `docs/` | GitHub Pages kökü: `py -3.12 -X utf8 site/build.py --pages` ile `dist/` buraya aynalanır |
| `deckkit/` | ortak ikonlar, çizimler ve CSS token'ları (sunum dalıyla aynı kopya) |
| `brand/` | Axentra ve FF ürün işaretleri: vektör/raster kaynak, arşiv |
| `pazarlama/` | mesaj çerçevesi, ad ve logo kararları |

Yayın: GitHub → Settings → Pages → Source "Deploy from a branch", branch `site`, folder `/docs`.
Adres `https://<kullanıcı>.github.io/ffCore/`; site göreli bağlantı kullanır, alt yol sorun çıkarmaz. Özel alan adı bağlanınca `site/content/site.yaml → base_url` güncellenir.
