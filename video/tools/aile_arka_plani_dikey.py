# -*- coding: utf-8 -*-
"""Dikey video (1080x1920) için ürün ailesi arka planı: üstte sitedeki ürün ailesi görseli (hafif bulanık), altı konuşmacıya ve içeriğe boş.
"Buna FFCore diyoruz" cümlesinden kapanışa kadar konuşmacı sahnelerinde kullanılır (kullanıcı kararı 6 Aralık 2026);
soru bölümünde kullanılmaz (orada ürün gösterilmez; bkz. soru_sahnesi_dikey.py).

Görsel, site worktree'sinin üretilmiş çıktısından koyu temada alınır; yeni bir çizim değildir.
Kullanım (sunum worktree kökünden):
  py -3.12 -X utf8 -I video/tools/aile_arka_plani_dikey.py <site_docs_klasörü> <çıktı.png> [--onizleme] [--bulanik 3]
  örn. site_docs_klasörü = C:/ai_paycore/ffcore-pazarlama/site/docs"""
import argparse, base64, pathlib
from playwright.sync_api import sync_playwright

ap = argparse.ArgumentParser()
ap.add_argument("site_docs"); ap.add_argument("out"); ap.add_argument("--onizleme", action="store_true"); ap.add_argument("--bulanik", type=float, default=3.0)
a = ap.parse_args()
src = (pathlib.Path(a.site_docs) / "tr" / "index.html").resolve()
assert src.exists(), src
BASE = "#0d0e12"   # düz zemin; destenin düz tasarımı (ffcore-sunum/style.css), parıltı yok
with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width": 1440, "height": 1000}, color_scheme="dark", device_scale_factor=2)
    pg.goto(src.as_uri() + "?reveal=0"); pg.wait_for_timeout(800)
    pg.evaluate("""() => {
      const f = document.querySelector('figure.fam3');
      let e = f; while (e && e !== document.body) { if (getComputedStyle(e).display === 'none') e.style.display = 'block'; e.style.opacity = '1'; e.style.visibility = 'visible'; e.style.transform = 'none'; e = e.parentElement; }
      document.querySelectorAll('figure.fam:not(.fam3), header, .fam3-cap').forEach(x => x.style.display = 'none');
      f.scrollIntoView();
    }""")
    pg.wait_for_timeout(400)
    el = pg.query_selector("figure.fam3 svg"); assert el, "ürün ailesi görseli bulunamadı (figure.fam3 svg)"
    fam = base64.b64encode(el.screenshot()).decode("ascii")
    ph = ('<div style="position:absolute;left:50%;top:560px;width:560px;height:640px;margin-left:-280px;border:3px dashed #6a6d8a;border-radius:280px 280px 40px 40px;'
          'display:flex;align-items:center;justify-content:center;color:#a7a4c0;font-size:40px;font-family:Segoe UI,sans-serif">Konuşmacı</div>') if a.onizleme else ""
    html = ('<!doctype html><html><head><meta charset="utf-8"><style>*{margin:0;padding:0}html,body{width:1080px;height:1920px;overflow:hidden;background:#0d0e12}'
            '.bg{position:absolute;inset:0;background:%s}img{position:absolute;left:50%%;top:40px;width:560px;margin-left:-280px;mix-blend-mode:lighten;filter:blur(%gpx)}'
            '</style></head><body><div class="bg"></div><img src="data:image/png;base64,%s">%s</body></html>') % (BASE, a.bulanik, fam, ph)
    pg2 = b.new_page(viewport={"width": 1080, "height": 1920})
    pg2.set_content(html); pg2.wait_for_timeout(400)
    pathlib.Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    pg2.screenshot(path=a.out)
    b.close()
print(a.out)
