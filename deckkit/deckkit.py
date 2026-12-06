# -*- coding: utf-8 -*-
"""Ortak deste parçaları: FF ailesi görsel dili (1280x720 kanvas). Exporgin ve genel FFCore desteleri bunu kullanır."""
import re

import os as _os
CSS = open(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "deck.css"), encoding="utf-8").read()

ICONS = {
 "moon":'<path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/>',
 "box":'<path d="M21 8 12 3 3 8v8l9 5 9-5z"/><path d="M3 8l9 5 9-5M12 13v8"/>',
 "radar":'<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><path d="M12 12l6-6"/>',
 "cite":'<path d="M6 3h9l4 4v14H6z"/><path d="M15 3v4h4M9 12h6M9 16h6"/>',
 "shield":'<path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z"/><path d="M9 12l2 2 4-4"/>',
 "chart":'<path d="M4 20h16M6 16l4-5 4 3 5-7"/>',
 "mask":'<path d="M3 12s3-6 9-6 9 6 9 6-3 6-9 6-9-6-9-6z"/><path d="M4 4l16 16"/>',
 "globe":'<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c3 3.5 3 14.5 0 18M12 3c-3 3.5-3 14.5 0 18"/>',
 "lang":'<path d="M4 5h9M8.5 3v2M11 5c-.8 4-3.5 7.5-7 9M6 9c1.3 2.5 3.5 4.5 6 5.5M13 20l4-10 4 10M14.5 16.5h5"/>',
 "pay":'<rect x="3" y="6" width="18" height="12" rx="2"/><path d="M3 10h18M7 15h3"/>',
 "check":'<path d="M5 12l4 4L19 6"/>',
 "lock":'<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>',
 "cloud":'<path d="M7 18a4 4 0 0 1-.5-8 6 6 0 0 1 11.5 1.5A3.5 3.5 0 0 1 17.5 18z"/>',
 "server":'<rect x="4" y="4" width="16" height="6" rx="1.5"/><rect x="4" y="14" width="16" height="6" rx="1.5"/><path d="M8 7h.01M8 17h.01"/>',
 "cal":'<rect x="4" y="5" width="16" height="15" rx="2"/><path d="M4 10h16M8 3v4M16 3v4"/>',
 "user":'<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
 "tag":'<path d="M3 12V4h8l10 10-8 8z"/><circle cx="7.5" cy="8.5" r="1.3"/>',
 "bolt":'<path d="M13 2 4 14h7l-1 8 9-12h-7z"/>',
 "db":'<ellipse cx="12" cy="6" rx="8" ry="3"/><path d="M4 6v12c0 1.7 3.6 3 8 3s8-1.3 8-3V6M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/>',
}

def ic(name, cls="icon"): return '<span class="%s"><svg viewBox="0 0 24 24">%s</svg></span>' % (cls, ICONS[name])
def pic_ic(name): return '<div class="ic"><svg viewBox="0 0 24 24">%s</svg></div>' % ICONS[name]

def svg_from(src, label):
    m = re.search(r'<svg class="d" viewBox="[^"]*" role="img" aria-label="%s">.*?</svg>' % re.escape(label), src, flags=re.S)
    assert m, label
    return m.group(0)

def pic(name, alt, img="img"):
    return '<img src="%s/%s-dark.png" alt="%s">' % (img, name, alt)  # her zaman koyu tema

def card(title, icon, body, cls=""):
    return '<div class="card %s"><h3>%s%s</h3>%s</div>' % (cls, ic(icon) if icon else "", title, body)
def pi(icon, t, d, cls=""):
    return '<div class="pi %s">%s<div><div class="ti">%s</div><div class="de">%s</div></div></div>' % (cls, pic_ic(icon), t, d)
def callout(text, logo=False, icon="check", logo_src="img/ffcore-logo.png"):
    inner = '<img src="%s" alt="FF">' % logo_src if logo else '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="#fff" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">%s</svg>' % ICONS[icon]
    return '<div class="callout"><div class="ci">%s</div><div class="ct">%s</div></div>' % (inner, text)
def frame(inner, bar, cls="", cap=""):
    return '<div class="fw"><div class="frame %s"><div class="bar"><i></i><i></i><i></i><span>%s</span></div><div class="in">%s</div></div>%s</div>' % (cls, bar, inner, '<p class="cap">%s</p>' % cap if cap else "")
def framef(inner, bar, cls=""):
    return '<div class="frame %s"><div class="bar"><i></i><i></i><i></i><span>%s</span></div><div class="in">%s</div></div>' % (cls, bar, inner)

def orgchart():
    def person(x, y, s=1.0):
        return ('<g transform="translate(%g,%g) scale(%g)" fill="var(--text)"><circle cx="0" cy="-22" r="6"/>'
                '<path d="M-7 -14h14l3 18h-4l-1 22h-4l-1-16-1 16h-4l-1-22h-4z"/></g>') % (x, y, s)
    def robot(x, y, s=1.0):
        return ('<g transform="translate(%g,%g) scale(%g)"><line x1="0" y1="-30" x2="0" y2="-24" stroke="#22d3ee" stroke-width="2"/><circle cx="0" cy="-31" r="2.2" fill="#22d3ee"/>'
                '<rect x="-11" y="-24" width="22" height="16" rx="5" fill="#22d3ee"/><circle cx="-4" cy="-16" r="2" fill="#0d0e12"/><circle cx="4" cy="-16" r="2" fill="#0d0e12"/>'
                '<rect x="-9" y="-6" width="18" height="16" rx="5" fill="#22d3ee" opacity=".85"/><rect x="-13" y="-4" width="4" height="9" rx="2" fill="#22d3ee" opacity=".7"/><rect x="9" y="-4" width="4" height="9" rx="2" fill="#22d3ee" opacity=".7"/></g>') % (x, y, s)
    W = 1320
    rows = [("CEO", 1, 128), ("Direktör", 3, 108), ("Müdür", 5, 92), ("Çalışan", 8, 80)]
    ys = [58, 146, 234, 322]
    out = ['<svg class="d" viewBox="0 0 %d 356" role="img" aria-label="Herkesin bir YZ asistanı">' % W]
    centers = []
    for (label, n, lab), y in zip(rows, ys):
        step = W / n
        cs = [step * (i + .5) for i in range(n)]
        centers.append(cs)
        for cx in cs:
            out.append('<text x="%g" y="%g" text-anchor="middle" font-size="%d" font-weight="700" fill="var(--text)">%s</text>' % (cx, y - 36, 13 if n < 8 else 11, label))
            out.append(person(cx - 14, y + 2, .9)); out.append(robot(cx + 16, y + 4, .9))
    # bağlantılar
    for li in range(3):
        parent_y = ys[li] + 22; child_y = ys[li + 1] - 48; mid = (parent_y + child_y) / 2
        px = W / 2
        kids = centers[li + 1]
        out.append('<path d="M%g %g V%g H%g H%g" fill="none" stroke="var(--border)" stroke-width="2"/>' % (px, parent_y, mid, kids[0], kids[-1]))
        for k in kids:
            out.append('<line x1="%g" y1="%g" x2="%g" y2="%g" stroke="var(--border)" stroke-width="2"/>' % (k, mid, k, child_y))
    out.append('</svg>')
    return ''.join(out)


JS = r"""
const DW=1280,DH=720;function applyScale(){const s=Math.min(innerWidth/DW,innerHeight/DH);document.documentElement.style.setProperty('--slide-scale',s.toFixed(4));}
addEventListener('resize',applyScale);applyScale();
const slides=[...document.querySelectorAll('.slide')],total=slides.length,counted=slides.filter(s=>!s.classList.contains('appx')).length;let cur=0;
function go(i){if(i<0||i>=total)return;slides[cur].classList.remove('active');cur=i;slides[cur].classList.add('active');document.getElementById('counter').textContent=cur<counted?(cur+1)+' / '+counted:'Ek';document.getElementById('progress').style.width=(Math.min(cur+1,counted)/counted*100)+'%';location.hash=cur+1;}
const h=parseInt(location.hash.slice(1),10);go(h>=1&&h<=total?h-1:0);
document.addEventListener('keydown',e=>{if(e.key==='ArrowRight'||e.key==='PageDown'||e.key===' '){e.preventDefault();go(Math.min(cur+1,total-1));}else if(e.key==='ArrowLeft'||e.key==='PageUp'){e.preventDefault();go(Math.max(cur-1,0));}else if(e.key==='Home')go(0);else if(e.key==='End')go(total-1);else if(e.key==='n'||e.key==='N')document.body.classList.toggle('show-notes');else if(e.key==='p'||e.key==='P')print();});
document.getElementById('prev').onclick=()=>go(Math.max(cur-1,0));document.getElementById('next').onclick=()=>go(Math.min(cur+1,total-1));document.getElementById('notesb').onclick=()=>document.body.classList.toggle('show-notes');
"""

class Deck:
    def __init__(self, total, brand_html, foot_right, title):
        self.SL = []; self.total = total; self.brand = brand_html; self.foot_right = foot_right; self.title = title
    def raw(self, html): self.SL.append(html)
    def slide(self, title, sub, body, foot, notes, cls="", bg=False, bg_img="img/bg-network.jpg"):
        n = len(self.SL) + 1
        extra = ' bg-image" style="--bg-img:url(%s)' % bg_img if bg else ''
        self.SL.append(('<section class="slide %s%s">' % (cls, extra) +
          '<div class="slide-head"><div class="brand">%s</div><div class="slide-num">%02d / %02d</div></div>' % (self.brand, n, self.total) +
          '<h1 class="t">%s</h1><p class="sub">%s</p><div class="body">%s</div>' % (title, sub, body) +
          '<div class="notes"><b>Not:</b> %s</div>' % notes +
          '<div class="slide-foot"><span>%02d — %s</span><span>%s</span></div></section>' % (n, foot, self.foot_right)))
    def html(self):
        assert len(self.SL) == self.total, (len(self.SL), self.total)
        return ('<!doctype html><html lang="tr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>%s</title><style>%s</style></head><body>'
          '<div class="progress" id="progress"></div><div class="deck">%s</div>'
          '<div class="nav"><button id="prev" aria-label="Önceki">‹</button><span class="counter" id="counter">1 / %d</span><button id="next" aria-label="Sonraki">›</button><button id="notesb" aria-label="Notlar" title="Notlar (N)">N</button></div>'
          '<script>%s</script></body></html>') % (self.title, CSS, chr(10).join(self.SL), self.total, JS)
