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
Özel alan adı **fastflowsuite.com** (kalıcı, 1 Aralık 2026): `--pages` üretimi `docs/CNAME` yazar; GitHub → Settings → Pages → Custom domain alanına
`fastflowsuite.com` girilir ve "Enforce HTTPS" açılır. DNS (alan adı sağlayıcısında, kullanıcı yapar): kök `A` kayıtları 185.199.108.153,
185.199.109.153, 185.199.110.153, 185.199.111.153; `www` için `CNAME` → `caglarsahin-ai.github.io`. Geçiş süresince
`https://caglarsahin-ai.github.io/ffCore/` çalışmaya devam eder; site göreli bağlantı kullandığı için her iki adreste de açılır.
