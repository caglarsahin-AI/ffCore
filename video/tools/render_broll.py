# -*- coding: utf-8 -*-
"""broll.html#N -> broll-0N.png, tam 1280x720 (Chrome --window-size pencere çubuğunu da sayar, alt bant bırakır)."""
import os, sys
from playwright.sync_api import sync_playwright
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.normpath(os.path.join(HERE, "..", "broll"))
url = "file:///" + os.path.join(OUT, "broll.html").replace("\\", "/")
n = int(sys.argv[1]) if len(sys.argv) > 1 else 10
with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width": 1280, "height": 720})
    for i in range(1, n + 1):
        pg.goto("%s#%d" % (url, i)); pg.reload(); pg.wait_for_timeout(400)
        pg.screenshot(path=os.path.join(OUT, "broll-%02d.png" % i))
        print("broll-%02d.png" % i)
    b.close()
