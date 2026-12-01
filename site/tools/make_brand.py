# -*- coding: utf-8 -*-
"""Axentra brand assets (PIL). Usage: py -3.12 -X utf8 site/tools/make_brand.py

Source: src/img/brand/ff-mark.png (two-F icon, no text).
Outputs (src/img/brand/):
  ff-mark-512.png          ff-mark upscaled to 512 wide (LANCZOS)
  axentra-logo.svg         FF icon (embedded PNG) + AXENTRA wordmark, dark text
  axentra-logo-dark.png    lockup for dark backgrounds (light text, transparent)
  axentra-logo-light.png   lockup for light backgrounds (dark text, transparent)
  axentra-wordmark.svg     text only, fill="currentColor", tight viewBox
Wordmark font: Inter Bold if installed, else Segoe UI Bold. The PNGs are drawn
directly with PIL; the SVGs place each glyph at the same x positions.
"""
import base64
import io
import os

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
BRAND = os.path.normpath(os.path.join(HERE, "..", "src", "img", "brand"))
FONTS = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
LOCAL_FONTS = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "Windows", "Fonts")

WORD = "AXENTRA"
TEXT_DARK = "#0A192F"   # on light backgrounds
TEXT_LIGHT = "#F4F1FF"  # on dark backgrounds
TRACKING = 0.08         # letter spacing, em
W, H, PAD = 900, 240, 24
ICON_H = 168            # height of the cropped icon in the lockup
GAP = 34                # icon to wordmark


def pick_font():
    for d in (FONTS, LOCAL_FONTS):
        for name in ("Inter-Bold.ttf", "Inter-Bold.otf", "InterDisplay-Bold.ttf"):
            p = os.path.join(d, name)
            if os.path.exists(p):
                return p, "Inter"
    p = os.path.join(FONTS, "segoeuib.ttf")
    if not os.path.exists(p):
        raise SystemExit("no wordmark font: Inter Bold or segoeuib.ttf required")
    return p, "Segoe UI"


FONT_PATH, FONT_NAME = pick_font()


def layout(size):
    """Glyph x offsets (from pen start), ink left/right, cap top for a font size."""
    f = ImageFont.truetype(FONT_PATH, size)
    xs, x = [], 0.0
    for i, ch in enumerate(WORD):
        xs.append(x)
        x += f.getlength(ch) + (TRACKING * size if i < len(WORD) - 1 else 0)
    first = f.getbbox(WORD[0], anchor="ls")
    last = f.getbbox(WORD[-1], anchor="ls")
    tops = [f.getbbox(ch, anchor="ls")[1] for ch in WORD]
    bottoms = [f.getbbox(ch, anchor="ls")[3] for ch in WORD]
    return f, xs, first[0], xs[-1] + last[2], min(tops), max(bottoms)


def draw_word(img, f, xs, x0, baseline, color):
    d = ImageDraw.Draw(img)
    for ch, x in zip(WORD, xs):
        d.text((x0 + x, baseline), ch, fill=color, font=f, anchor="ls")


def main():
    src = Image.open(os.path.join(BRAND, "ff-mark.png")).convert("RGBA")

    big = src.resize((512, round(src.height * 512 / src.width)), Image.LANCZOS)
    big.save(os.path.join(BRAND, "ff-mark-512.png"), optimize=True)

    # Lockup icon: crop transparent padding, scale from the 512 version for detail.
    crop = big.crop(big.getchannel("A").getbbox())
    icon = crop.resize((round(crop.width * ICON_H / crop.height), ICON_H), Image.LANCZOS)

    # Largest font size whose wordmark fits the remaining width.
    avail = W - 2 * PAD - icon.width - GAP
    size = 200
    while True:
        f, xs, ink_l, ink_r, top, bottom = layout(size)
        if ink_r - ink_l <= avail:
            break
        size -= 1
    content_w = icon.width + GAP + (ink_r - ink_l)
    left = (W - content_w) / 2
    icon_x, icon_y = round(left), (H - ICON_H) // 2
    pen_x = left + icon.width + GAP - ink_l
    cap_h = -top
    baseline = H / 2 + cap_h / 2  # center cap height on the icon's center

    for name, color in (("axentra-logo-dark.png", TEXT_LIGHT), ("axentra-logo-light.png", TEXT_DARK)):
        img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        img.alpha_composite(icon, (icon_x, icon_y))
        draw_word(img, f, xs, pen_x, baseline, color)
        img.save(os.path.join(BRAND, name), optimize=True)
        print(name, img.size, "font", FONT_NAME, size)

    family = "Inter, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif"
    text_attrs = (f'font-family="{family}" font-weight="700" font-size="{size}" '
                  'style="font-kerning:none" text-rendering="geometricPrecision"')

    buf = io.BytesIO()
    src.save(buf, "PNG", optimize=True)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    # Place the full (uncropped) source so the cropped ink lands where the PNG has it.
    bb = src.getchannel("A").getbbox()
    k = ICON_H / (bb[3] - bb[1])
    full_x = icon_x - bb[0] * k
    full_y = icon_y - bb[1] * k
    xattr = " ".join(f"{pen_x + x:.1f}" for x in xs)
    logo_svg = f'''<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="Axentra">
  <title>Axentra</title>
  <image x="{full_x:.1f}" y="{full_y:.1f}" width="{src.width * k:.1f}" height="{src.height * k:.1f}" preserveAspectRatio="none" href="data:image/png;base64,{b64}" xlink:href="data:image/png;base64,{b64}"/>
  <text x="{xattr}" y="{baseline:.1f}" fill="{TEXT_DARK}" {text_attrs}>{WORD}</text>
</svg>
'''
    with open(os.path.join(BRAND, "axentra-logo.svg"), "w", encoding="utf-8", newline="") as fh:
        fh.write(logo_svg.replace("\r\n", "\n"))
    print("axentra-logo.svg")

    # Wordmark: font size 100, pen at x=0, baseline y=0; tight viewBox from ink bounds.
    f, xs, ink_l, ink_r, top, bottom = layout(100)
    xattr = " ".join(f"{x:.2f}" for x in xs)
    vb = f"{ink_l:.2f} {top:.2f} {ink_r - ink_l:.2f} {bottom - top:.2f}"
    word_svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="{vb}" role="img" aria-label="Axentra">
  <text x="{xattr}" y="0" fill="currentColor" font-family="{family}" font-weight="700" font-size="100" style="font-kerning:none" text-rendering="geometricPrecision">{WORD}</text>
</svg>
'''
    with open(os.path.join(BRAND, "axentra-wordmark.svg"), "w", encoding="utf-8", newline="") as fh:
        fh.write(word_svg)
    print("axentra-wordmark.svg viewBox", vb)


if __name__ == "__main__":
    main()
