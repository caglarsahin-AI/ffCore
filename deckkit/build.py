# -*- coding: utf-8 -*-
"""Klasör tabanlı sunum üretici.

Kullanım:  py -3.12 deckkit/build.py assets/<deste-klasörü>
Girdi:     <deste>/slides.yaml, <deste>/img/*, isteğe bağlı <deste>/parts/*.svg (ortak parçayı ezer)
Çıktı:     <deste>/index.html  (tek dosya; stil ve çizimler gömülü, çift tıkla açılır)
Ortak:     deckkit/deck.css, deckkit/parts/*.svg, deckkit/deckkit.py (ikonlar)

slides.yaml şeması (kısa):
  deck: {title, brand: {logo, text, logo2} | {lockup, text}, foot_right}
  slides:
    - cover: {cls, logos: [{img, pill}|{img, text}|{lockup, text}], title, tag, badges: [{text, cls}], kpis: [{val, lbl}], notes, foot: [l, r]}
    - {title, sub, foot, notes, bg, body: [blok...]}
  bloklar:
    card {t, icon, cls, p | list | ol | html}      cards {cols, style, items: [card...]}
    grid {cols, cls, style, items: [blok...]}      col {style, items: [blok...]}
    split {left: [..], right: [..], r, cols, style}
    pains [{icon, t, d, cls}]                       callout {text, logo, icon}
    frame {part | img | chat | html, bar, fit, cap, style}   part {name, maxw, style}
    steps [{t, d}]      phases [{t, badge, list}]   catalog [{t, items: [[durum, ad, açıklama]]}]
    chat {msgs: [{u}, {a, src, tool, appr, warn}], style}   html "..."
  Metin alanları HTML kabul eder (<b>, <span class="accent">, <br>).
"""
import io, os, re, sys, html as H
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import yaml
from deckkit import ICONS, JS

CSS = io.open(os.path.join(HERE, "deck.css"), encoding="utf-8").read()

def ic(name, cls="icon"): return '<span class="%s"><svg viewBox="0 0 24 24">%s</svg></span>' % (cls, ICONS[name])
def pic_ic(name): return '<div class="ic"><svg viewBox="0 0 24 24">%s</svg></div>' % ICONS[name]
CITE = '<svg width="12" height="12" viewBox="0 0 24 24">%s</svg>' % ICONS["cite"]

class Builder:
    def __init__(self, deck_dir):
        self.dir = deck_dir
        self.spec = yaml.safe_load(io.open(os.path.join(deck_dir, "slides.yaml"), encoding="utf-8"))
        self.meta = self.spec.get("deck", {})
        # appendix: true olan slaytlar sayaca girmez (sonda durmalıdır); sayaçta ve başlıkta "Ek" yazar.
        ax = [bool(s.get("appendix")) for s in self.spec["slides"]]
        self.total = len(ax) - sum(ax)
        assert not any(ax[:self.total]), "appendix slaytları destenin sonunda olmalı"

    # ---- parçalar ----
    def part(self, name):
        for d in (os.path.join(self.dir, "parts"), os.path.join(HERE, "parts")):
            p = os.path.join(d, name + ".svg")
            if os.path.exists(p):
                return io.open(p, encoding="utf-8").read()
        raise FileNotFoundError("parça yok: %s" % name)

    def pic(self, name, alt=""):
        # deste her zaman koyu zeminlidir; ekran görüntüsü de her zaman koyu temadan (kullanıcı kararı, 6 Aralık 2026)
        if name.endswith("-desktop"):
            base = name[:-8]; return '<img src="img/%s-dark-desktop.png" alt="%s">' % (base, H.escape(alt))
        return '<img src="img/%s-dark.png" alt="%s">' % (name, H.escape(alt))

    # ---- bloklar ----
    def blocks(self, items):
        return "".join(self.block(b) for b in (items or []))

    def block(self, b):
        if isinstance(b, str):
            return b
        (kind, v), = b.items() if len(b) == 1 else [next(iter(b.items()))]
        if len(b) > 1 and "t" in b and "kind" not in b:  # kısa yazım: doğrudan kart
            return self.card(b)
        f = getattr(self, "b_" + kind, None)
        if not f: raise ValueError("bilinmeyen blok: %s" % kind)
        return f(v)

    def card(self, c):
        body = ""
        if c.get("p"): body += "<p>%s</p>" % c["p"]
        if c.get("list"): body += "<ul>%s</ul>" % "".join("<li>%s</li>" % x for x in c["list"])
        if c.get("ol"): body += "<ol>%s</ol>" % "".join("<li>%s</li>" % x for x in c["ol"])
        if c.get("html"): body += c["html"]
        if c.get("part"): body += '<div style="margin-top:12px">%s</div>' % self.part(c["part"])
        return '<div class="card %s">%s%s</div>' % (c.get("cls", ""), ('<h3>%s%s</h3>' % (ic(c["icon"]) if c.get("icon") else "", c["t"])) if c.get("t") else "", body)
    def b_card(self, v): return self.card(v)
    def b_cards(self, v):
        return '<div class="g%d %s" style="%s">%s</div>' % (v.get("cols", 3), v.get("cls", ""), v.get("style", ""), "".join(self.card(c) for c in v["items"]))
    def b_grid(self, v):
        return '<div class="g%d %s" style="%s">%s</div>' % (v.get("cols", 3), v.get("cls", ""), v.get("style", ""), self.blocks(v["items"]))
    def b_col(self, v):
        if isinstance(v, list): v = {"items": v}
        return '<div class="col" style="%s">%s</div>' % (v.get("style", ""), self.blocks(v["items"]))
    def b_split(self, v):
        style = v.get("style", "")
        if v.get("cols"): style = "grid-template-columns:%s;%s" % (v["cols"], style)
        return '<div class="split %s" style="%s">%s%s</div>' % ("r" if v.get("r") else "", style, self.one_or_col(v.get("left")), self.one_or_col(v.get("right")))
    def one_or_col(self, items):
        items = items or []
        if len(items) == 1: return self.block(items[0])
        return '<div class="col">%s</div>' % self.blocks(items)
    def b_pains(self, v):
        return '<div class="pain">%s</div>' % "".join('<div class="pi %s">%s<div><div class="ti">%s</div><div class="de">%s</div></div></div>' % (p.get("cls", ""), pic_ic(p.get("icon", "check")), p["t"], p.get("d", "")) for p in v)
    def b_callout(self, v):
        if isinstance(v, str): v = {"text": v}
        inner = '<img src="img/%s" alt="FF">' % self.meta.get("logo", "ffcore-logo.png") if v.get("logo") else '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="#fff" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">%s</svg>' % ICONS[v.get("icon", "check")]
        return '<div class="callout"><div class="ci">%s</div><div class="ct">%s</div></div>' % (inner, v["text"])
    def b_frame(self, v):
        if v.get("part"): inner = self.part(v["part"])
        elif v.get("img"): inner = self.pic(v["img"], v.get("alt", v.get("bar", "")))
        elif v.get("chat"): inner = self.b_chat(v["chat"])
        else: inner = v.get("html", "")
        fr = '<div class="frame %s"><div class="bar"><i></i><i></i><i></i><span>%s</span></div><div class="in">%s</div></div>' % ("fit" if v.get("fit") else "", v.get("bar", ""), inner)
        cap = '<p class="cap">%s</p>' % v["cap"] if v.get("cap") else ""
        if v.get("bare"): return fr
        return '<div class="fw" style="%s">%s%s</div>' % (v.get("style", ""), fr, cap)
    def b_part(self, v):
        if isinstance(v, str): v = {"name": v}
        style = "flex:0 0 auto;width:100%%;margin:0 auto;%s" % v.get("style", "")
        if v.get("maxw"): style += "max-width:%spx;" % v["maxw"]
        return '<div style="%s">%s</div>' % (style, self.part(v["name"]))
    def b_steps(self, v):
        return '<div class="steps">%s</div>' % "".join('<div class="ph"><div class="n">%d</div><h4>%s</h4><p>%s</p></div>' % (i + 1, s["t"], s.get("d", "")) for i, s in enumerate(v))
    def b_phases(self, v):
        if isinstance(v, dict): items, style = v["items"], v.get("style", "")
        else: items, style = v, ""
        out = []
        for i, p in enumerate(items):
            badge = ' <span class="badge %s">%s</span>' % (p.get("badge_cls", "b-green"), p["badge"]) if p.get("badge") else ""
            body = "<ul>%s</ul>" % "".join("<li>%s</li>" % x for x in p.get("list", [])) if p.get("list") else "<p>%s</p>" % p.get("p", "")
            out.append('<div class="ph"><div class="n">%d</div><h4>%s%s</h4>%s</div>' % (i + 1, p["t"], badge, body))
        return '<div class="phases" style="%s">%s</div>' % (style, "".join(out))
    def b_catalog(self, v):
        cards = "".join('<div class="card plain"><h3>%s</h3><ul>%s</ul></div>' % (g["t"], "".join('<li class="%s">%s <small>%s</small></li>' % (it[0], it[1], ", ".join(str(x) for x in it[2:])) for it in g["items"])) for g in v)
        return '<div class="g3 cat" style="flex:1">%s</div>' % cards
    def b_chat(self, v):
        msgs = v["msgs"] if isinstance(v, dict) else v
        out = []
        for m in msgs:
            if "u" in m: out.append('<div class="bub u">%s</div>' % m["u"])
            elif "tool_only" in m: out.append('<div class="tool">%s</div>' % m["tool_only"])
            else:
                inner = ""
                if m.get("tool"): inner += '<div class="tool">%s</div>' % m["tool"]
                inner += m.get("a", "")
                if m.get("src"): inner += '<div class="src">%s<span><b>Kaynak:</b> %s</span></div>' % (CITE, m["src"])
                if m.get("appr"): inner += '<div class="appr" style="margin-top:6px">%s</div>' % m["appr"]
                out.append('<div class="bub a"%s>%s</div>' % (' style="border-color:var(--warn)"' if m.get("warn") else "", inner))
        style = v.get("style", "") if isinstance(v, dict) else ""
        return '<div class="chat" style="%s">%s</div>' % (style, "".join(out))
    def b_appr(self, v):
        btn = '<div class="row"><span class="btn p">Onayla</span><span class="btn">Reddet</span></div>' if v.get("buttons", True) else ""
        return '<div style="padding:12px"><div class="appr"><b>%s</b><br><span style="color:var(--sub)">%s</span>%s</div></div>' % (v["t"], v.get("d", ""), btn)
    def b_html(self, v): return v

    # ---- slaytlar ----
    def brand(self):
        b = self.meta.get("brand", {})
        if b.get("lockup"):  # yatay lockup: sözcük görselde, metin yok
            s = '<img class="lockup" src="img/%s" alt="%s">' % (b["lockup"], b.get("text", ""))
        else:
            s = '<img src="img/%s" alt="">%s' % (b.get("logo", "ffcore-logo.png"), b.get("text", "FFCORE"))
        if b.get("logo2"): s += '<img class="x" src="img/%s" alt="">' % b["logo2"]
        return s

    def cover(self, c, n):
        logos = ""
        for l in c.get("logos", []):
            if l.get("pill"): logos += '<span class="pill"><img src="img/%s" alt=""></span>' % l["img"]
            elif l.get("plus"): logos += '<span class="plus">+</span>'
            elif l.get("lockup"): logos += '<span class="ff"><img class="lockup" src="img/%s" alt="%s"></span>' % (l["lockup"], l.get("text", ""))
            else: logos += '<span class="ff"><img src="img/%s" alt="">%s</span>' % (l["img"], l.get("text", ""))
        badges = "".join('<span class="badge %s">%s</span>' % (b.get("cls", "b-blue"), b["text"]) for b in c.get("badges", []))
        kpis = "".join('<div class="kpi"><div class="val">%s</div><div class="lbl">%s</div></div>' % (k["val"], k["lbl"]) for k in c.get("kpis", []))
        foot = c.get("foot", ["", ""])
        return ('<section class="slide cover%s%s"><div class="logos">%s</div><h1>%s</h1><p class="tag">%s</p><div class="meta">%s</div><div class="kpis">%s</div>'
                '<div class="notes"><b>Not:</b> %s</div><div class="slide-foot"><span>%s</span><span>%s</span></div></section>') % ((" " + c["cls"]) if c.get("cls") else "", " active" if n == 1 else "", logos, c["title"], c.get("tag", ""), badges, kpis, c.get("notes", ""), foot[0], foot[1])

    def slide(self, s, n):
        extra = ' bg-image" style="--bg-img:url(img/%s)' % s.get("bg_img", self.meta.get("bg_img", "bg-network.jpg")) if s.get("bg") else ''
        return ('<section class="slide %s%s%s"><div class="slide-head"><div class="brand">%s</div><div class="slide-num">%s</div></div>'
                '<h1 class="t">%s</h1><p class="sub">%s</p><div class="body">%s</div><div class="notes"><b>Not:</b> %s</div>'
                '<div class="slide-foot"><span>%s — %s</span><span>%s</span></div></section>') % (
            " active" if n == 1 else "", " appx" if s.get("appendix") else "", extra, self.brand(), "Ek" if s.get("appendix") else "%02d / %02d" % (n, self.total), s["title"], s.get("sub", ""), self.blocks(s.get("body")), s.get("notes", ""), "Ek" if s.get("appendix") else "%02d" % n, s.get("foot", ""), self.meta.get("foot_right", ""))

    def extra_css(self):
        """Deste klasöründe style.css varsa ortak deck.css'in üstüne eklenir (desteye özel görünüm; yoksa hiçbir şey değişmez)."""
        p = os.path.join(self.dir, "style.css")
        return "\n" + io.open(p, encoding="utf-8").read() if os.path.exists(p) else ""

    def html(self):
        secs = []
        for i, s in enumerate(self.spec["slides"], 1):
            secs.append(self.cover(s["cover"], i) if "cover" in s else self.slide(s, i))
        head = "<!-- ÜRETİLMİŞ DOSYA: elle düzenlemeyin. Kaynak: slides.yaml · Üretim: py -3.12 deckkit/build.py %s -->\n" % os.path.basename(os.path.normpath(self.dir))
        return head + ('<!doctype html><html lang="tr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>%s</title><style>%s</style></head><body>'
                '<div class="progress" id="progress"></div><div class="deck">%s</div>'
                '<div class="nav"><button id="prev" aria-label="Önceki">‹</button><span class="counter" id="counter">1 / %d</span><button id="next" aria-label="Sonraki">›</button><button id="notesb" aria-label="Notlar" title="Notlar (N)">N</button></div>'
                '<script>%s</script></body></html>') % (self.meta.get("title", "FFCore sunumu"), CSS + self.extra_css(), "\n".join(secs), self.total, JS)

if __name__ == "__main__":
    d = sys.argv[1]
    b = Builder(d)
    out = b.html()
    # kırık görsel denetimi: img/ altındaki her atıf (src ve çizimlerdeki href) diskte olmalı; yoksa üretim durur (3 Aralık 2026: veri-temeli çiziminde eksik logo fark edilmedi)
    import re
    missing = sorted({m for m in re.findall(r'(?:src|href)="(img/[^"]+)"', out) if not os.path.exists(os.path.join(d, m))})
    if missing: sys.exit("HATA: eksik görsel: " + ", ".join(missing))
    # üretim damgası (deckkit/buildinfo.py): kaynak = deste klasörü + deckkit; kaynak aynıysa sürüm ve dosyalar değişmez
    import buildinfo
    vj = os.path.join(d, "version.json")
    info = buildinfo.stamp([d, HERE], vj, d, skip_files=[os.path.join(d, "index.html"), vj])
    out = out.replace('<meta charset="utf-8">', '<meta charset="utf-8">' + buildinfo.meta_tags(info), 1)
    io.open(os.path.join(d, "index.html"), "w", encoding="utf-8", newline="").write(out)
    buildinfo.write(info, vj)
    print("%s/index.html  %d slayt  %d KB | v%s (kaynak %s)" % (d, b.total, len(out.encode("utf-8")) // 1024, info["version"], info["source_hash"]))
