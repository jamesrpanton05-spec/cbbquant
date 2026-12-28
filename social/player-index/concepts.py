#!/usr/bin/env python3
"""Shared rendering helpers for the social graphics: fonts, page shell, logos, text fitting."""
import base64, os, random, sys, html as H

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import render as R  # reuse data loading (rankings, teams, photos)

W, HH = 1080, 1350
FONTS = {"Anton": ("Anton-Regular.ttf", "/home/claude/archives/site/fonts/Anton-Regular.ttf"),
         "Archivo": ("ArchivoBlack-Regular.ttf", "/home/claude/archives/site/fonts/ArchivoBlack-Regular.ttf"),
         "Cardo": ("Cardo-Italic.ttf", "/home/claude/archives/site/fonts/Cardo-Italic.ttf"),
         "DMSans": ("DMSans.ttf", "/home/claude/archives/site/fonts/DMSans.ttf")}
ORANGE = "#FF6A13"


def b64(p, mime):
    return f"data:{mime};base64," + base64.b64encode(open(p, "rb").read()).decode()


def font_css():
    out = []
    for fam, (fn, alt) in FONTS.items():
        p = os.path.join(HERE, "fonts", fn)
        p = p if os.path.exists(p) else alt
        out.append(f"@font-face{{font-family:'{fam}';src:url({b64(p, 'font/ttf')})}}")
    return "".join(out)


GRAIN = ("url(\"data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='300' height='300'><filter id='n'>"
         "<feTurbulence type='fractalNoise' baseFrequency='.85' numOctaves='3' stitchTiles='stitch'/>"
         "<feColorMatrix values='0 0 0 0 .5  0 0 0 0 .5  0 0 0 0 .5  0 0 0 1.1 -.25'/></filter>"
         "<rect width='100%' height='100%' filter='url(%23n)'/></svg>\")")


def torn(width, height, seed, rough=10, top=True):
    """SVG polygon with a torn-paper edge (top or bottom)."""
    rnd = random.Random(seed)
    pts, x = [], 0
    while x < width:
        pts.append((x, rnd.uniform(0, rough))); x += rnd.uniform(6, 18)
    pts.append((width, rnd.uniform(0, rough)))
    if top:
        poly = " ".join(f"{x:.0f},{y:.1f}" for x, y in pts) + f" {width},{height} 0,{height}"
    else:
        poly = f"0,0 {width},0 " + " ".join(f"{x:.0f},{height - y:.1f}" for x, y in reversed(pts))
    return poly


def esc(s):
    return H.escape(str(s))


def split(name):
    p = name.split(" ", 1)
    return (p[0], p[1]) if len(p) > 1 else ("", p[0])


def fit(text, width, k=.43, cap=999):
    """Anton font-size so that `text` fits `width` px (Anton caps ~0.43em avg advance)."""
    return int(min(cap, width / max(1, len(text)) / k))


def photo(p):
    return b64(p["photo"], "image/png") if p["photo"] else None


def page(body, css, bg, w=None, h=None):
    w, h = w or W, h or HH
    return (f"<!doctype html><html><head><meta charset='utf-8'><style>{font_css()}"
            "*{margin:0;padding:0;box-sizing:border-box}html,body{background:#000}"
            f"#cv{{position:relative;width:{w}px;height:{h}px;overflow:hidden;background:{bg}}}"
            f".grain{{position:absolute;inset:0;background:{GRAIN};mix-blend-mode:overlay;opacity:.55;pointer-events:none;z-index:50}}"
            f"{css}</style></head><body><div id='cv'>{body}<div class='grain'></div></div></body></html>")


def _logo_t(p, size, M):
    """Team logo trimmed to its artwork (no canvas padding) so it reads at full size; metallic depth; no distortion."""
    import io, base64 as B
    from PIL import Image
    v = M.get(p["tid"]) or {}
    f = os.path.join(R.ROOT, "assets", "logos", p["tid"] + "-256.png")
    if v.get("status") != "ok" or not os.path.exists(f):
        return _logo(p, size, M)
    im = Image.open(f).convert("RGBA"); im = im.crop(im.getchannel("A").getbbox())
    w, h = im.size; k = size / max(w, h); w, h = max(1, round(w * k)), max(1, round(h * k))
    big = Image.open(f).convert("RGBA"); big = big.crop(big.getchannel("A").getbbox())
    b = io.BytesIO(); big.save(b, "PNG")
    rim = (v.get("contrast") or 9) < 4
    return (f'<span class="lg{" rim" if rim else ""}" style="width:{w}px;height:{h}px">'
            f'<img src="data:image/png;base64,{B.b64encode(b.getvalue()).decode()}" style="width:{w}px;height:{h}px"></span>')


def _logo(p, size, M):
    """Standalone team logo with CBBQuant's metallic depth (CSS only; artwork unchanged). Fits any proportion."""
    v = M.get(p["tid"]) or {}
    if v.get("status") != "ok":
        return f'<span class="lg" style="width:{size}px;height:{size}px"></span>'
    rim = (v.get("contrast") or 9) < 4
    return (f'<span class="lg{" rim" if rim else ""}" style="width:{size}px;height:{size}px">'
            f'<img src="{b64(os.path.join(R.ROOT, "assets", "logos", p["tid"] + "-256.png"), "image/png")}"></span>')


def _full(p):
    f = os.path.join(HERE, "photos", str(p["pid"]).split(":")[-1] + "-full.jpg")
    return f if os.path.exists(f) else None


def _rgba(hexc, a):
    h = (hexc or "#777777").lstrip("#")
    return f"rgba({int(h[0:2],16)},{int(h[2:4],16)},{int(h[4:6],16)},{a})"
