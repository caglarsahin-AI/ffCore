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
Özel alan adı **fastflowsuite.com** (kalıcı, 1 Aralık 2026): `site.yaml → pages_cname: true` iken `--pages` üretimi `docs/CNAME` yazar.
Sıra önemli: önce DNS GitHub'a çevrilir ve yayılır, sonra `pages_cname: true` + push, sonra GitHub → Settings → Pages → Custom domain alanına
`fastflowsuite.com` girilir ve "Enforce HTTPS" açılır. DNS (alan adı sağlayıcısında, kullanıcı yapar): kök `A` kayıtları 185.199.108.153,
185.199.109.153, 185.199.110.153, 185.199.111.153; `www` için `CNAME` → `caglarsahin-ai.github.io`. Dikkat: CNAME ya da Custom domain
girildiği anda `https://caglarsahin-ai.github.io/ffCore/` alan adına yönlenir; DNS hazır değilse site iki adresten de açılmaz
(1 Aralık 2026'da yaşandı, geri alındı). Site göreli bağlantı kullandığı için her iki adreste de çalışır.

## Düz tasarım (3 Aralık 2026)

"Yapay zekâ ile üretildi" hissini azaltmak için görsel dil sadeleştirildi: tek vurgu rengi, renk geçişi, parıltı ve gölge yok;
kart ızgaraları yerine ince çizgili sütunlar; ana sayfa hero'sunda gerçek ürün ekranı. Kurallar `site/src/site.css` sonundaki
"Düz tasarım" bloğunda; blok üstteki eski kuralları ezer. Yeni düzen seçenekleri (verilmezse eski görünüm):
`hero.shot` (çerçevesiz ekran görüntüsü, `theme: true` ise -dark/-light çifti), `products.layout: rows` + `shots`,
`use_cases.layout: list`, `principles|features.layout: plain`. Önce/sonra görüntüleri depo dışında: `ffcore-pazarlama/_deneme-anasayfa/shots`.

## Sürüm damgası (3 Aralık 2026)

Her üretim çıktıya bir sürüm yazar; hangi sürümün yayında olduğu buradan doğrulanır. Mantık `deckkit/buildinfo.py` içinde.

- Site: her sayfada `<meta name="build-version">` ve `docs/version.json`. Yayını doğrulamak için `https://fastflowsuite.com/version.json` ile yereldeki `docs/version.json` karşılaştırılır.
- Alanlar: `version` (YYYY.AA.GG.NN, o günün kaçıncı farklı içeriği), `build_date`, `source_hash` (kaynak dosyaların özeti, sürümün asıl kimliği),
  `git_parent` (üretim anındaki HEAD; çıktı kaynakla aynı commit'e girdiği için kendi commit'i yazılamaz, bir önceki yazılır).
- Kaynak değişmediyse sürüm ve dosyalar değişmez; yeniden üretim boş fark üretir. Satır sonu farkı (CRLF) sürümü değiştirmez.
