# FFCore sunumları ve video (dal: `sunum`)

Pazarlama dalı; ürün kodundan ayrıdır ve yalnız GitHub'a (`origin`) gönderilir, Bitbucket'a (`paycore`) gitmez.
Yerel yeri: `C:\ai_paycore\ffcore-pazarlama\sunum\` (ffCore deposunun worktree'si).

| Klasör | İçerik |
|---|---|
| `ffcore-sunum/` | FFCore genel tanıtım destesi: `py -3.12 deckkit/build.py ffcore-sunum` → `index.html` |
| `ffengine-sunum/` | FFEngine ürün tanıtım destesi (3 Aralık 2026'da masaüstündeki elle yazılmış HTML'den taşındı): `py -3.12 deckkit/build.py ffengine-sunum` |
| `exporgin-sunum/` | müşteri destesi, aynı üretici |
| `deckkit/` | ortak üretici, ikonlar, çizimler (site dalıyla aynı kopya) |
| `video/` | HeyGen 1 dk video metni, B-roll üretici ve kareler |

Ekran görüntüleri ürün deposundaki `make seed-mkt` + Playwright mkt testinden gelir; hedef klasör `ffcore-sunum/img/` (docs/onyuz.md).

## Sürüm damgası (3 Aralık 2026)

Her üretim çıktıya bir sürüm yazar; hangi sürümün yayında olduğu buradan doğrulanır. Mantık `deckkit/buildinfo.py` içinde.

- Deste: `index.html` içinde `<meta name="build-version">` ve deste klasöründe `version.json`.
- Alanlar: `version` (YYYY.AA.GG.NN, o günün kaçıncı farklı içeriği), `build_date`, `source_hash` (kaynak dosyaların özeti, sürümün asıl kimliği),
  `git_parent` (üretim anındaki HEAD; çıktı kaynakla aynı commit'e girdiği için kendi commit'i yazılamaz, bir önceki yazılır).
- Kaynak değişmediyse sürüm ve dosyalar değişmez; yeniden üretim boş fark üretir. Satır sonu farkı (CRLF) sürümü değiştirmez.
