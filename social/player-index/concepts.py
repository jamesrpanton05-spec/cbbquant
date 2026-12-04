#!/usr/bin/env python3
"""Three design concepts for the CBBQuant Power Rankings post (1080x1350), rendered from the live data.
Concept 1 Editorial · 2 Broadcast · 3 Minimalist.  Output: out/concepts/<name>.png
Players without an approved photo get a typography-first treatment (no logo cards)."""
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


# ---------------------------------------------------------------- 1 EDITORIAL (magazine cover)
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


def editorial(top, date):
    import json
    from PIL import Image
    M = json.load(open(os.path.join(R.ROOT, "assets", "logos", "manifest.json")))
    P1, rest = top[0], top[1:]
    img = photo(P1)
    f1, l1 = split(P1["name"])
    COL = 490                      # right edge of the rankings column (all ratings align here)
    STRIP = 1236                   # top of the torn-paper footer
    # photo placement adapts to the cutout's proportions: large, bleeding off the right edge, base hidden by the footer
    ph = ""
    if img:
        iw, ih = Image.open(P1["photo"]).size
        h = int(min(1120, 860 * ih / iw))
        w = int(h * iw / ih)
        left = max(COL + 44, W - int(w * .86))          # ~14% bleeds off the right edge: intentional crop
        topy = int(1350 - h * .90)                      # bottom 10% runs under the footer and off canvas
        ph = f'<img class="ph" src="{img}" style="height:{h}px;left:{left}px;top:{topy}px">'
    else:   # typography-first: giant numeral instead of a photo
        ph = f'<div class="ph num">1</div>'
    css = f"""
.bg{{position:absolute;inset:0;background:radial-gradient(70% 55% at 72% 46%,#474747 0%,#292929 55%,#161616 100%)}}
.bg2{{position:absolute;inset:0;background:radial-gradient(38% 30% at 78% 40%,rgba(255,106,19,.18),transparent 70%)}}
.kick{{position:absolute;left:48px;top:44px;font-family:Archivo;font-size:28px;letter-spacing:7px;color:{ORANGE};z-index:6}}
.mast{{position:absolute;left:44px;top:86px;font-family:Anton;color:#f3f0ea;text-transform:uppercase;z-index:2;letter-spacing:-1px}}
.mast div{{line-height:.9;white-space:nowrap}}
.ph{{position:absolute;z-index:4;filter:drop-shadow(0 30px 40px rgba(0,0,0,.6)) contrast(1.05)}}
.ph.num{{right:30px;top:300px;font-family:Anton;font-size:980px;line-height:.8;color:transparent;-webkit-text-stroke:4px rgba(255,106,19,.85)}}
.tag{{position:absolute;left:40px;top:446px;z-index:7;background:{ORANGE};color:#111;font-family:Archivo;font-size:44px;
      padding:9px 20px 5px;transform:rotate(-2.5deg);letter-spacing:1px;box-shadow:0 10px 24px rgba(0,0,0,.45)}}
.list{{position:absolute;left:48px;width:{COL - 48}px;top:556px;z-index:8;text-shadow:0 3px 14px rgba(0,0,0,.85)}}
.lg{{display:inline-grid;place-items:center;flex:none}}
.lg img{{max-width:100%;max-height:100%;object-fit:contain;
  filter:drop-shadow(0 -1px 0 rgba(255,255,255,.35)) drop-shadow(0 2px 0 rgba(0,0,0,.55)) drop-shadow(0 7px 10px rgba(0,0,0,.5)) contrast(1.05) saturate(1.05)}}
.lg.rim img{{filter:drop-shadow(0 0 1.2px rgba(243,240,234,.85)) drop-shadow(0 -1px 0 rgba(255,255,255,.35)) drop-shadow(0 2px 0 rgba(0,0,0,.55)) drop-shadow(0 7px 10px rgba(0,0,0,.5))}}
.one{{display:grid;grid-template-columns:auto 1fr;column-gap:16px;align-items:end}}
.one .rk{{font-family:Anton;font-size:128px;line-height:.78;color:{ORANGE}}}
.one .fn{{font-family:Cardo;font-style:italic;font-size:32px;color:#f3f0ea;line-height:1}}
.one .ln{{font-family:Anton;color:#fff;line-height:.88;text-transform:uppercase;white-space:nowrap}}
.one-meta{{display:flex;align-items:center;gap:14px;margin-top:16px}}
.sch{{font-family:DMSans;font-weight:700;letter-spacing:3px;text-transform:uppercase;color:#e4ded3}}
.rt{{font-family:Anton;color:{ORANGE};line-height:1;margin-left:auto}}
.hdr{{font-family:DMSans;font-weight:700;font-size:13px;letter-spacing:3px;color:#a9a397;text-align:right;margin:22px 0 6px}}
.row{{display:flex;align-items:center;gap:14px;border-top:2px solid rgba(243,240,234,.3);height:{{RH}}px}}
.row .n{{font-family:Anton;font-size:50px;width:58px;line-height:1;color:transparent;-webkit-text-stroke:1.8px #f3f0ea}}
.row .tx{{min-width:0;flex:1}}
.row .nm{{font-family:Anton;color:#fff;line-height:1;text-transform:uppercase;white-space:nowrap;letter-spacing:.3px}}
.row .sch{{font-size:13px;margin-top:6px}}
.row .rt{{font-size:44px}}
.strip{{position:absolute;left:0;right:0;bottom:0;height:{1350 - STRIP}px;z-index:9}}
.strip .t{{position:absolute;left:48px;right:48px;bottom:36px;display:flex;justify-content:space-between;align-items:baseline}}
.strip .u{{font-family:Archivo;font-size:34px;color:#141414;letter-spacing:1px}}.strip .u i{{font-style:normal;color:{ORANGE}}}
.strip .d{{font-family:DMSans;font-weight:700;font-size:18px;letter-spacing:4px;color:#3a3a3a}}
"""
    rows_top = 556 + 128 * .78 + 16 + 64 + 22 + 13 + 6      # after the No. 1 block and column header
    RH = int(min(112, (STRIP - 40 - rows_top) / 4))
    css = css.replace("{RH}", str(RH))
    namew = COL - 48 - 58 - 14 - 44 - 14 - 14 - 78         # room left for a name between logo and rating
    def nm(p):
        sz = fit(p["name"], namew, k=.45, cap=38)
        if sz >= 27:
            return f'<div class="nm" style="font-size:{sz}px">{esc(p["name"])}</div>'
        a_, b_ = split(p["name"])                       # long name: two lines, still phone-legible
        sz = fit(max(a_, b_, key=len), namew, k=.45, cap=30)
        return f'<div class="nm" style="font-size:{sz}px;line-height:.95">{esc(a_)}<br>{esc(b_)}</div>'
    rows = "".join(
        f'<div class="row"><div class="n">{p["rk"]:02d}</div>{_logo(p, 44, M)}'
        f'<div class="tx">{nm(p)}'
        f'<div class="sch">{esc(p["team"])}</div></div><div class="rt">{p["ptar"]:.1f}</div></div>' for p in rest)
    one = (f'<div class="one"><div class="rk">01</div><div><div class="fn">{esc(f1)}</div>'
           f'<div class="ln" style="font-size:{fit(l1, COL - 48 - 150, k=.47, cap=100)}px">{esc(l1)}</div></div></div>'
           f'<div class="one-meta">{_logo(P1, 64, M)}<span class="sch" style="font-size:19px">{esc(P1["team"])}</span>'
           f'<span class="rt" style="font-size:64px">{P1["ptar"]:.1f}</span></div>')
    mast = (f'<div class="mast"><div style="font-size:{fit("POWER", 600, k=.47, cap=196)}px">POWER</div>'
            f'<div style="font-size:{fit("RANKINGS", 660, k=.47, cap=176)}px">RANKINGS</div></div>')
    strip = (f'<svg class="strip" viewBox="0 0 {W} {1350 - STRIP}" preserveAspectRatio="none"><polygon points="{torn(W, 1350 - STRIP, 7, 14)}" fill="#ECE7DD"/></svg>'
             f'<div class="strip"><div class="t"><div class="u">CBBQUANT<i>.COM</i></div><div class="d">{esc(date.upper())}</div></div></div>')
    body = (f'<div class="bg"></div><div class="bg2"></div><div class="kick">CBBQUANT</div>{mast}{ph}'
            f'<div class="tag">TOP 5 PLAYERS</div><div class="list">{one}<div class="hdr">CBBQUANT RATING</div>{rows}</div>{strip}')
    return page(body, css, "#1d1d1d")


# ---------------------------------------------------------------- 2 BROADCAST
def broadcast(top, date):
    P1 = top[0]
    img = photo(P1)
    css = f"""
.bg{{position:absolute;inset:0;background:linear-gradient(180deg,#05070c 0%,#0b1220 55%,#070a10 100%)}}
.beam{{position:absolute;top:-200px;width:420px;height:1500px;background:linear-gradient(180deg,rgba(255,255,255,.16),rgba(255,255,255,0) 75%);filter:blur(28px);transform-origin:top center}}
.floor{{position:absolute;left:-10%;right:-10%;bottom:-120px;height:420px;background:radial-gradient(50% 60% at 35% 40%,rgba(255,106,19,.30),transparent 70%)}}
.slash{{position:absolute;background:{ORANGE};transform:skewX(-18deg)}}
.ph{{position:absolute;z-index:4;filter:drop-shadow(0 26px 40px rgba(0,0,0,.7)) drop-shadow(0 0 30px rgba(255,106,19,.25))}}
.hd{{position:absolute;left:44px;top:40px;z-index:8}}
.hd .k{{font-family:Archivo;font-size:26px;letter-spacing:8px;color:{ORANGE}}}
.hd .t{{font-family:Anton;font-size:128px;line-height:.86;color:#fff;letter-spacing:-.5px;margin-top:6px;text-shadow:0 6px 24px rgba(0,0,0,.6)}}
.hd .s{{display:inline-block;margin-top:14px;background:#fff;color:#0a0d14;font-family:Archivo;font-size:34px;padding:8px 18px 4px;transform:skewX(-12deg)}}
.hd .s span{{display:inline-block;transform:skewX(12deg)}}
.board{{position:absolute;right:0;top:470px;width:610px;z-index:9}}
.r{{position:relative;height:150px;margin-bottom:8px}}
.r .pl{{position:absolute;inset:0 0 0 40px;background:rgba(6,9,15,.86);clip-path:polygon(34px 0,100% 0,100% 100%,0 100%);
        border-top:1px solid rgba(255,255,255,.08)}}
.r .tc{{position:absolute;left:40px;top:0;bottom:0;width:46px;clip-path:polygon(34px 0,46px 0,12px 100%,0 100%)}}
.r .n{{position:absolute;left:66px;top:18px;font-family:Anton;font-size:118px;line-height:.9;color:#fff}}
.r .nm{{position:absolute;left:206px;right:132px;top:20px;font-family:Anton;color:#fff;text-transform:uppercase;line-height:.92;white-space:nowrap}}
.r .sc{{position:absolute;left:208px;bottom:16px;font-family:DMSans;font-weight:700;font-size:16px;letter-spacing:3px;text-transform:uppercase;color:#9fb0c6}}
.r .rt{{position:absolute;right:30px;top:38px;font-family:Anton;font-size:64px;color:#fff;line-height:1}}
.r.one .pl{{background:rgba(255,106,19,.96)}}.r.one .n,.r.one .rt{{color:#0a0d14}}.r.one .sc{{color:#2a1608}}.r.one .nm{{color:#0a0d14}}
.rh{{position:absolute;right:32px;top:440px;z-index:9;font-family:DMSans;font-weight:700;font-size:13px;letter-spacing:3px;color:#9fb0c6}}
.tick{{position:absolute;left:0;right:0;bottom:0;height:72px;background:#05070c;z-index:10;display:flex;align-items:center;justify-content:space-between;padding:0 40px 0 0;border-top:3px solid {ORANGE}}}
.tick .u{{height:100%;display:flex;align-items:center;padding:0 34px;background:{ORANGE};font-family:Archivo;font-size:28px;color:#0a0d14;clip-path:polygon(0 0,100% 0,calc(100% - 26px) 100%,0 100%);padding-right:60px}}
.tick .d{{font-family:DMSans;font-weight:700;font-size:18px;letter-spacing:4px;color:#e6ebf2}}
"""
    beams = "".join(f'<div class="beam" style="left:{x}px;transform:rotate({r}deg)"></div>' for x, r in ((60, 16), (330, 4), (640, -10)))
    ph = (f'<img class="ph" src="{img}" style="height:1060px;left:-200px;top:300px">' if img else "")
    rows = []
    for p in top:
        one = p["rk"] == 1
        sz = fit(p["name"], 560 - 206 - 118, k=.44, cap=58)
        fn, ln = split(p["name"])
        nm = (f'<div style="font-size:24px;opacity:.85">{esc(fn)}</div><div style="font-size:{fit(ln, 270, k=.5, cap=56)}px">{esc(ln)}</div>')
        rows.append(f'<div class="r{" one" if one else ""}"><div class="pl"></div><div class="tc" style="background:{p["color"] if not one else "#0a0d14"}"></div>'
                    f'<div class="n">{p["rk"]}</div><div class="nm">{nm}</div><div class="sc">{esc(p["team"])}</div><div class="rt">{p["ptar"]:.1f}</div></div>')
    board = f'<div class="rh">CBBQUANT RATING</div><div class="board">{"".join(rows)}</div>'
    body = (f'<div class="bg"></div>{beams}<div class="floor"></div>'
            f'<div class="slash" style="left:120px;top:250px;width:150px;height:1200px;opacity:.95"></div>'
            f'<div class="slash" style="left:300px;top:250px;width:36px;height:1200px;opacity:.6"></div>'
            f'{ph}<div class="hd"><div class="k">CBBQUANT</div><div class="t">POWER<br>RANKINGS</div>'
            f'<div class="s"><span>TOP 5 PLAYERS</span></div></div>{board}'
            f'<div class="tick"><div class="u">CBBQUANT.COM</div><div class="d">{esc(date.upper())}</div></div>')
    return page(body, css, "#05070c")


# ---------------------------------------------------------------- 3 MINIMALIST
def minimalist(top, date):
    P1 = top[0]
    img = photo(P1)
    css = f"""
.bg{{position:absolute;inset:0;background:#ECE8E0}}
.ph{{position:absolute;z-index:3}}
.sun{{position:absolute;right:-200px;top:250px;width:640px;height:640px;border-radius:50%;background:{ORANGE};z-index:2}}
.k{{position:absolute;left:64px;top:64px;font-family:DMSans;font-weight:700;font-size:18px;letter-spacing:6px;color:#111}}
.k i{{font-style:normal;color:{ORANGE}}}
.t{{position:absolute;left:58px;top:104px;font-family:Anton;font-size:150px;line-height:.84;color:#111;z-index:4;letter-spacing:-1px}}
.sub{{position:absolute;left:64px;top:372px;z-index:4;font-family:Archivo;font-size:44px;color:#111;letter-spacing:1px}}
.sub span{{color:{ORANGE}}}
.list{{position:absolute;left:64px;top:480px;width:500px;z-index:5}}
.hd{{display:flex;justify-content:flex-end;font-family:DMSans;font-weight:700;font-size:12px;letter-spacing:3px;color:#6b665d;padding-bottom:8px;border-bottom:2px solid #111}}
.r{{display:grid;grid-template-columns:96px 1fr auto;align-items:center;padding:22px 0 20px;border-bottom:1px solid rgba(17,17,17,.25)}}
.r .n{{font-family:Anton;font-size:64px;line-height:.9;color:#111}}
.r .nm{{font-family:Anton;font-size:40px;line-height:.95;color:#111;text-transform:uppercase}}
.r .sc{{font-family:DMSans;font-weight:500;font-size:16px;letter-spacing:2.5px;color:#6b665d;text-transform:uppercase;margin-top:6px}}
.r .rt{{font-family:Anton;font-size:52px;color:#111;padding-left:14px}}
.r.one .n,.r.one .rt{{color:{ORANGE}}}.r.one .nm{{font-size:52px}}.r.one .n{{font-size:84px}}.r.one .rt{{font-size:64px}}
.foot{{position:absolute;left:0;right:0;bottom:0;height:96px;background:#ECE8E0;z-index:6;border-top:2px solid #111;margin:0 64px;
       display:flex;justify-content:space-between;align-items:center}}
.foot .u{{font-family:Archivo;font-size:28px;color:#111;letter-spacing:1px}}.foot .u i{{font-style:normal;color:{ORANGE}}}
.foot .d{{font-family:DMSans;font-weight:700;font-size:16px;letter-spacing:4px;color:#111}}
.footbg{{position:absolute;left:0;right:0;bottom:0;height:96px;background:#ECE8E0;z-index:6}}
"""
    ph = (f'<div class="sun"></div><img class="ph" src="{img}" style="height:1040px;left:640px;top:230px;filter:drop-shadow(0 18px 24px rgba(0,0,0,.25))">' if img else
          f'<div class="sun"></div>')
    rows = "".join(f'<div class="r{" one" if p["rk"] == 1 else ""}"><div class="n">{p["rk"]:02d}</div>'
                   f'<div><div class="nm" style="font-size:{fit(p["name"], 330, k=.44, cap=52 if p["rk"] == 1 else 40)}px">{esc(p["name"])}</div>'
                   f'<div class="sc">{esc(p["team"])}</div></div><div class="rt">{p["ptar"]:.1f}</div></div>' for p in top)
    body = (f'<div class="bg"></div>{ph}<div class="k">CBB<i>QUANT</i></div><div class="t">POWER<br>RANKINGS</div>'
            f'<div class="sub">TOP <span>5</span> PLAYERS</div>'
            f'<div class="list"><div class="hd">CBBQUANT RATING</div>{rows}</div>'
            f'<div class="footbg"></div><div class="foot"><div class="u">CBBQUANT<i>.COM</i></div><div class="d">{esc(date.upper())}</div></div>')
    return page(body, css, "#ECE8E0")


# ---------------------------------------------------------------- 4 PHOTO-FIRST (official direction)
def photo_first(top, date):
    """Full-bleed action photo (original proportions, no cutout) over the top ~58%; compact rankings below."""
    import json
    from PIL import Image
    M = json.load(open(os.path.join(R.ROOT, "assets", "logos", "manifest.json")))
    hero = next((p for p in top if os.path.exists(os.path.join(HERE, "photos", str(p["pid"]).split(":")[-1] + "-full.jpg"))), None)
    q = b64(os.path.join(R.ROOT, "assets", "q-192.png"), "image/png")
    bg = ""
    if hero:
        f = os.path.join(HERE, "photos", str(hero["pid"]).split(":")[-1] + "-full.jpg")
        iw, ih = Image.open(f).size
        h = W * ih / iw                          # full width, original proportions (no squash, no extra crop)
        lift = int(min(55, max(0, h - HH * .70)))   # raise the subject a little; keeps headroom above the hair
        bg = f'<img class="photo" src="{b64(f, "image/jpeg")}" style="width:{W}px;height:{h:.0f}px;top:{-lift}px">'
    css = f"""
.photo{{position:absolute;left:0;object-fit:fill;filter:contrast(1.07) saturate(.9) brightness(.96)}}
.grade{{position:absolute;inset:0;background:
   radial-gradient(120% 70% at 50% 25%,transparent 55%,rgba(0,0,0,.45) 100%),
   linear-gradient(180deg,rgba(0,0,0,.55) 0%,rgba(0,0,0,0) 14%,rgba(0,0,0,0) 40%,rgba(8,9,12,.78) 52%,rgba(8,9,12,.96) 60%,#08090c 68%)}}
.warm{{position:absolute;inset:0;background:linear-gradient(180deg,rgba(255,106,19,.06),rgba(20,40,80,.06));mix-blend-mode:soft-light}}
.brand{{position:absolute;left:44px;top:40px;display:flex;align-items:center;gap:12px;z-index:5}}
.brand img{{width:50px;height:50px}}
.brand span{{font-family:DMSans;font-weight:800;font-size:22px;letter-spacing:5px;color:#fff;text-shadow:0 2px 10px rgba(0,0,0,.6)}}
.brand span i{{font-style:normal;color:{ORANGE}}}
.head{{position:absolute;left:44px;right:44px;top:{{HEAD}}px;z-index:5}}
.head .t{{font-family:Anton;font-size:96px;line-height:.9;color:#fff;letter-spacing:.5px;text-shadow:0 6px 30px rgba(0,0,0,.55)}}
.head .s{{display:flex;justify-content:space-between;align-items:center;margin-top:14px;padding-bottom:12px;border-bottom:2px solid {ORANGE}}}
.head .s b{{font-family:DMSans;font-weight:800;font-size:22px;letter-spacing:5px;color:{ORANGE}}}
.head .s span{{font-family:DMSans;font-weight:700;font-size:13px;letter-spacing:3px;color:#9aa0a8}}
.rows{{position:absolute;left:44px;right:44px;top:{{ROWS}}px;z-index:5}}
.row{{display:flex;align-items:center;gap:18px;height:{{RH}}px;border-bottom:1px solid rgba(255,255,255,.13)}}
.row .n{{font-family:Anton;font-size:46px;width:44px;color:#fff;line-height:1;text-align:center}}
.row .n.one{{color:{ORANGE}}}
.lg{{display:inline-grid;place-items:center;flex:none}}
.lg img{{max-width:100%;max-height:100%;object-fit:contain;
  filter:drop-shadow(0 -1px 0 rgba(255,255,255,.35)) drop-shadow(0 2px 0 rgba(0,0,0,.55)) drop-shadow(0 6px 9px rgba(0,0,0,.5)) contrast(1.05)}}
.lg.rim img{{filter:drop-shadow(0 0 1.2px rgba(240,240,240,.85)) drop-shadow(0 -1px 0 rgba(255,255,255,.35)) drop-shadow(0 2px 0 rgba(0,0,0,.55)) drop-shadow(0 6px 9px rgba(0,0,0,.5))}}
.row .tx{{flex:1;min-width:0}}
.row .nm{{font-family:Anton;color:#fff;line-height:1;text-transform:uppercase;white-space:nowrap;letter-spacing:.4px}}
.row .sc{{font-family:DMSans;font-weight:700;font-size:14px;letter-spacing:3px;color:#9aa0a8;text-transform:uppercase;margin-top:6px}}
.row .rt{{font-family:Anton;font-size:46px;color:{ORANGE};line-height:1}}
.foot{{position:absolute;left:44px;right:44px;bottom:26px;z-index:5;display:flex;justify-content:space-between;align-items:center}}
.foot .u{{font-family:DMSans;font-weight:800;font-size:22px;letter-spacing:2px;color:#fff}}.foot .u i{{font-style:normal;color:{ORANGE}}}
.foot .d{{font-family:DMSans;font-weight:700;font-size:15px;letter-spacing:4px;color:#9aa0a8}}
"""
    HEAD, ROWS, FOOT = 602, 780, 1350 - 72
    RH = int((FOOT - ROWS) / 5)
    css = css.replace("{HEAD}", str(HEAD)).replace("{ROWS}", str(ROWS)).replace("{RH}", str(RH))
    namew = W - 88 - 44 - 18 - 50 - 18 - 18 - 80
    def nm(p):
        sz = fit(p["name"], namew, k=.45, cap=38)
        if sz >= 28:
            return f'<div class="nm" style="font-size:{sz}px">{esc(p["name"])}</div>'
        a_, b_ = split(p["name"]); sz = fit(max(a_, b_, key=len), namew, k=.45, cap=30)
        return f'<div class="nm" style="font-size:{sz}px;line-height:.95">{esc(a_)} {esc(b_)}</div>'
    rows = "".join(f'<div class="row"><div class="n{" one" if p["rk"] == 1 else ""}">{p["rk"]}</div>{_logo(p, 50, M)}'
                   f'<div class="tx">{nm(p)}<div class="sc">{esc(p["team"])}</div></div><div class="rt">{p["ptar"]:.1f}</div></div>' for p in top)
    body = (f'{bg}<div class="warm"></div><div class="grade"></div>'
            f'<div class="brand"><img src="{q}"><span>CBB<i>QUANT</i></span></div>'
            f'<div class="head"><div class="t">POWER RANKINGS</div><div class="s"><b>TOP 5 PLAYERS</b><span>CBBQUANT RATING</span></div></div>'
            f'<div class="rows">{rows}</div>'
            f'<div class="foot"><div class="u">CBBQUANT<i>.COM</i></div>'
            + (f'<div class="lgd"><span style="color:#2fd27a">&#9650;</span><span style="color:#ff4d4d">&#9660;</span> CHANGE VS. LAST WEEK</div>' if any(MOVES.values()) else "")
            + f'<div class="d">{esc(date.upper())}</div></div>')
    return page(body, css, "#08090c")


# ---------------------------------------------------------------- 5 THE FEATURED FIVE (official direction)
def _full(p):
    f = os.path.join(HERE, "photos", str(p["pid"]).split(":")[-1] + "-full.jpg")
    return f if os.path.exists(f) else None


def _rgba(hexc, a):
    h = (hexc or "#777777").lstrip("#")
    return f"rgba({int(h[0:2],16)},{int(h[2:4],16)},{int(h[4:6],16)},{a})"


def _pmetrics(p, ph):
    """Face geometry for a column portrait. Prefers the landmark-standardized headshot (photos/std/<pid>.png:
    eyes at (400,400), eye-to-chin 170 px, from media.py); otherwise measures the cutout (skin tones + silhouette).
    Returns None if there is no usable cutout. Measures only; never changes the photo."""
    import numpy as np
    from PIL import Image, ImageFilter
    pid = str(p["pid"]).split(":")[-1]
    std = os.path.join(HERE, "photos", "std", f"{pid}.png")
    if os.path.exists(std):
        im = Image.open(std).convert("RGBA")
        al = np.asarray(im.getchannel("A")) > 60
        top = int(np.nonzero(al.any(1))[0].min()) if al.any() else 0
        return {"im": im, "top": top, "eye": 400.0, "cx": 400.0, "k": (.183 * ph) / 170.0}   # face size of the approved Dec 4 framing
    f = p.get("photo")
    if not f or not os.path.exists(f):
        return None
    im = Image.open(f).convert("RGBA")
    al = im.getchannel("A").filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(.7))   # trim the backdrop fringe
    im.putalpha(al)
    a = np.asarray(al) > 128
    if a.mean() > .97 or a.mean() < .05:
        return None
    rows = np.nonzero(a.any(1))[0]
    top, bot = rows.min(), rows.max()
    wid = a.sum(1)
    lo, hi = top + int((bot - top) * .25), top + int((bot - top) * .75)
    neck = lo + int(np.argmin(wid[lo:hi]))
    ycc = np.asarray(im.convert("RGB").convert("YCbCr")).astype(int)
    skin = a & (ycc[..., 2] >= 133) & (ycc[..., 2] <= 178) & (ycc[..., 1] >= 77) & (ycc[..., 1] <= 135)
    sr = skin[:neck].sum(1)
    ftop = int(np.argmax(sr > sr.max() * .3)) if sr.max() > 0 else top
    face = max(1, neck - ftop)
    xs = np.nonzero(a[neck])[0]
    k = min((.29 * ph) / face, 3.0)                    # every face the same size
    return {"im": im, "top": top, "eye": ftop + .45 * face, "cx": xs.mean() if len(xs) else im.width / 2, "k": k}


def _eye_line(ms, cw, ph, corner_w=96, corner_h=92):
    """Lowest-risk common eye line: start at 40% of the frame and move down only as far as needed for every
    player's hair to stay clear of the top-left corner where the rank number (and movement badge) sits."""
    import numpy as np
    from PIL import Image
    eye = .37 * ph
    while eye < .48 * ph:
        ok = True
        for m in ms:
            k = m["k"]; a = np.asarray(m["im"].getchannel("A")) > 60
            x0 = cw / 2 - m["cx"] * k; y0 = eye - m["eye"] * k
            xs = np.arange(a.shape[1]) * k + x0; cols = xs < corner_w
            if cols.any():
                ys = np.nonzero(a[:, cols].any(1))[0]
                if len(ys) and ys.min() * k + y0 < corner_h:
                    ok = False; break
        if ok:
            return eye
        eye += 4
    return eye


def _portrait(m, cw, ph, eye_y):
    """Place a measured cutout: eyes on eye_y, centred on the neck, smooth fade over the photo's own lower third."""
    import io, base64 as B, numpy as np
    from PIL import Image
    im, k = m["im"], m["k"]
    sm = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)
    n = max(1, int(sm.height * .20))
    t = np.linspace(0, 1, n); ramp = np.ones(sm.height, dtype=np.float32); ramp[-n:] = 1 - t * t * (3 - 2 * t)   # smoothstep
    sa = (np.asarray(sm.getchannel("A"), dtype=np.float32) * ramp[:, None]).astype("uint8")
    sm.putalpha(Image.fromarray(sa))
    can = Image.new("RGBA", (int(cw), int(ph)), (0, 0, 0, 0))
    can.paste(sm, (int(cw / 2 - m["cx"] * k), int(eye_y - m["eye"] * k)), sm)
    b = io.BytesIO(); can.save(b, "PNG")
    return "data:image/png;base64," + B.b64encode(b.getvalue()).decode()


MOVE_C = {"up": "#2fd27a", "down": "#ff4d4d", "same": "#8d939b", "new": ORANGE}


def _move(p, date_label, size=20):
    """Ranking movement badge vs. the archived rankings one week earlier; '' when no valid comparison exists."""
    try:
        import datetime as _dt, sys as _s
        _s.path.insert(0, os.path.join(R.ROOT, "pipeline"))
        import rank_archive as RA
        d = _dt.datetime.strptime(date_label, "%B %d, %Y").date().isoformat()
        m = RA.movement(str(p["pid"]), d, 7)
    except Exception:
        m = None
    if not m:
        return ""
    txt = {"up": f"&#9650;{m['n']}", "down": f"&#9660;{m['n']}", "same": "&#8212;", "new": "NEW"}[m["dir"]]
    return (f'<span class="mv" style="font-size:{size}px;color:{MOVE_C[m["dir"]]};border-color:{MOVE_C[m["dir"]]}">{txt}</span>')


def _hero_alt(p):
    """Hero photo for the No. 1 feature: the owner's chosen action shot, else the catalog's best publishable action
    shot (rotated so the same photo isn't reused when there are alternatives), else None."""
    import json
    pid = str(p["pid"]).split(":")[-1]
    try:
        ap0 = json.load(open(os.path.join(HERE, "photos", "approved.json")))
        chosen = [a for a in (ap0.get(pid) or {}).get("alternates", []) if a.get("hero")]
    except Exception:
        chosen = []
    if not chosen:
        try:
            import media
            s = media.select(pid, "no1", mark=False)
            if s and os.path.exists(s["file"]):
                return s["file"]
        except Exception:
            pass
    try:
        ap = json.load(open(os.path.join(HERE, "photos", "approved.json")))
    except Exception:
        return None
    for a in (ap.get(pid) or {}).get("alternates", []):
        f = os.path.join(HERE, "photos", a["file"])
        if a.get("hero") and os.path.exists(f):
            return f
    return None


def featured_five(top, date):
    import json
    from PIL import Image
    M = json.load(open(os.path.join(R.ROOT, "assets", "logos", "manifest.json")))
    P1, rest = top[0], top[1:]
    q = b64(os.path.join(R.ROOT, "assets", "q-192.png"), "image/png")
    HERO = 760                                   # upper ~56%
    f1, l1 = split(P1["name"])
    hero_bg = ""
    f = _full(P1)
    alt = _hero_alt(P1)
    if alt:          # owner-chosen action photo (portrait orientation): full hero height on the right, fading into the dark
        iw, ih = Image.open(alt).size
        hh = int(HERO * 1.28)                     # 28% larger than the hero band; the lower legs run off the bottom
        hw = int(hh * iw / ih)                    # natural proportions
        hero_bg = (f'<div class="hfb" style="background:radial-gradient(70% 90% at 78% 40%,{_rgba(P1["color"], .55)},#0a0b0e 75%)"></div>'
                   f'<img src="{b64(alt, "image/jpeg")}" style="position:absolute;right:130px;top:0;height:{hh}px;width:{hw}px;'
                   f'filter:contrast(1.06) saturate(1.02);-webkit-mask-image:linear-gradient(90deg,transparent 0%,#000 22%,#000 82%,transparent 100%),linear-gradient(180deg,#000 80%,transparent 100%);'
                   f'-webkit-mask-composite:source-in;mask-image:linear-gradient(90deg,transparent 0%,#000 22%,#000 82%,transparent 100%);">')
    elif f:
        iw, ih = Image.open(f).size
        h = W * ih / iw
        lift = int(min(40, max(0, h - HERO)))
        hero_bg = f'<img class="hp" src="{b64(f, "image/jpeg")}" style="width:{W}px;height:{h:.0f}px;top:{-lift}px">'
    else:
        hero_bg = f'<div class="hfb" style="background:linear-gradient(160deg,{_rgba(P1["color"], .55)},#0a0b0e 70%)"></div>'
    css = f"""
.hero{{position:absolute;left:0;top:0;width:{W}px;height:{HERO}px;overflow:hidden;background:#0a0b0e}}
.hp{{position:absolute;left:0;filter:contrast(1.07) saturate(.92) brightness(.97)}}
.hfb{{position:absolute;inset:0}}
.hg{{position:absolute;inset:0;background:
   linear-gradient(90deg,rgba(8,9,12,.88) 0%,rgba(8,9,12,.55) 30%,rgba(8,9,12,0) 52%),
   linear-gradient(180deg,rgba(8,9,12,.45) 0%,rgba(8,9,12,0) 18%,rgba(8,9,12,0) 52%,rgba(8,9,12,.92) 92%,#08090c 100%),
   radial-gradient(90% 70% at 55% 35%,transparent 60%,rgba(0,0,0,.35) 100%)}}
.brand{{position:absolute;left:44px;top:38px;display:flex;align-items:center;gap:12px;z-index:5}}
.brand img{{width:48px;height:48px}}
.brand span{{font-family:DMSans;font-weight:800;font-size:21px;letter-spacing:5px;color:#fff}}.brand span i{{font-style:normal;color:{ORANGE}}}
.hl{{position:absolute;left:44px;top:110px;z-index:5;font-family:Anton;font-size:78px;line-height:.9;color:#fff;text-shadow:0 6px 26px rgba(0,0,0,.6)}}
.hl small{{display:block;font-family:DMSans;font-weight:800;font-size:19px;letter-spacing:5px;color:{ORANGE};margin-top:14px}}
.one{{position:absolute;left:44px;bottom:36px;z-index:5;text-shadow:0 4px 22px rgba(0,0,0,.7)}}
.one .rk{{font-family:Anton;font-size:96px;line-height:.85;color:{ORANGE}}}
.one .fn{{font-family:DMSans;font-weight:800;font-size:40px;letter-spacing:6px;color:#fff;margin-top:10px}}
.one .ln{{font-family:Anton;line-height:.9;color:#fff;text-transform:uppercase;white-space:nowrap}}
.one .sc{{display:flex;align-items:center;gap:14px;margin-top:14px;font-family:DMSans;font-weight:800;font-size:19px;letter-spacing:4px;color:#e9e9e9;text-transform:uppercase}}
.rate1{{position:absolute;right:44px;bottom:36px;z-index:5;text-align:right;text-shadow:0 4px 22px rgba(0,0,0,.7)}}
.rate1 b{{display:block;font-family:Anton;font-size:132px;line-height:.85;color:{ORANGE};font-weight:400}}
.rate1 span{{font-family:DMSans;font-weight:800;font-size:15px;letter-spacing:4px;color:#d7d7d7}}
.lg{{display:inline-grid;place-items:center;flex:none}}
.lg img{{max-width:100%;max-height:100%;object-fit:contain;
  filter:drop-shadow(0 -1px 0 rgba(255,255,255,.35)) drop-shadow(0 2px 0 rgba(0,0,0,.55)) drop-shadow(0 6px 9px rgba(0,0,0,.5)) contrast(1.05)}}
.lg.rim img{{filter:drop-shadow(0 0 1.2px rgba(240,240,240,.85)) drop-shadow(0 -1px 0 rgba(255,255,255,.35)) drop-shadow(0 2px 0 rgba(0,0,0,.55)) drop-shadow(0 6px 9px rgba(0,0,0,.5))}}
.cols{{position:absolute;left:24px;right:24px;top:{HERO + 14}px;bottom:70px;display:grid;grid-template-columns:repeat(4,1fr);gap:12px}}
.col{{position:relative;overflow:hidden;background:#101216}}
.col .cp{{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;filter:contrast(1.06) saturate(.92)}}
.col .cfb{{position:absolute;inset:0}}
.col .shade{{position:absolute;inset:0;background:linear-gradient(180deg,rgba(8,9,12,.25) 0%,rgba(8,9,12,0) 22%,rgba(8,9,12,0) 46%,rgba(8,9,12,.88) 70%,rgba(8,9,12,.98) 100%)}}
.col .bar{{position:absolute;left:0;right:0;top:0;height:5px}}
.col .rk{{position:absolute;left:16px;top:16px;font-family:Anton;font-size:64px;line-height:.9;color:#fff;text-shadow:0 3px 14px rgba(0,0,0,.6)}}
.col .clogo{{position:absolute;left:0;right:0;top:118px;display:flex;justify-content:center}}
.col .info{{position:absolute;left:16px;right:16px;bottom:18px}}
.col .fn{{font-family:DMSans;font-weight:800;font-size:15px;letter-spacing:3px;color:#d7d7d7;text-transform:uppercase}}
.col .ln{{font-family:Anton;color:#fff;line-height:.95;text-transform:uppercase;white-space:nowrap;margin-top:4px}}
.col .row2{{display:flex;justify-content:space-between;align-items:flex-end;margin-top:10px}}
.col .sc{{display:flex;align-items:center;gap:8px;font-family:DMSans;font-weight:700;font-size:13px;letter-spacing:2.5px;color:#b9bec5;text-transform:uppercase;padding-bottom:6px}}
.col .cpw{{position:absolute;left:0;right:0;top:0;height:74%;-webkit-mask-image:linear-gradient(180deg,#000 62%,transparent 100%);mask-image:linear-gradient(180deg,#000 62%,transparent 100%)}}
.col .cp{{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;filter:contrast(1.06) saturate(.92)}}
.col .ghost{{position:absolute;left:0;right:0;top:40px;text-align:center;font-family:Anton;font-size:300px;line-height:1}}
.col .rt{{font-family:Anton;font-size:50px;line-height:.9;color:{ORANGE}}}
.col .rtl{{font-family:DMSans;font-weight:800;font-size:9px;letter-spacing:2px;color:#9aa0a8;margin-bottom:4px;white-space:nowrap}}
.mv{{display:inline-block;vertical-align:middle;margin-left:12px;padding:3px 8px 2px;border:1.5px solid;border-radius:6px;font-family:DMSans;font-weight:800;letter-spacing:1px;line-height:1;background:rgba(8,9,12,.55)}}
.lgd{{font-family:DMSans;font-weight:800;font-size:13px;letter-spacing:3px;color:#9aa0a8}}.lgd span{{margin-right:4px}}
.foot{{position:absolute;left:44px;right:44px;bottom:24px;display:flex;justify-content:space-between;align-items:center}}
.foot .u{{font-family:DMSans;font-weight:800;font-size:21px;letter-spacing:2px;color:#fff}}.foot .u i{{font-style:normal;color:{ORANGE}}}
.foot .d{{font-family:DMSans;font-weight:700;font-size:15px;letter-spacing:4px;color:#9aa0a8}}
"""
    colw = (W - 48 - 36) / 4
    PH = int((1350 - (HERO + 14) - 70) * .78)
    MET = {id(p): _pmetrics(p, PH) for p in rest}
    EYE = _eye_line([m for m in MET.values() if m], colw, PH)   # one eye line; hair clears the rank-number corner
    MOVES = {id(p): _move(p, date) for p in top}
    def col(p):
        pf = _full(p)
        pt = _portrait(MET[id(p)], colw, PH, EYE) if MET.get(id(p)) else None
        if pt:     # cutout on the dark panel with a team-colour glow, identical framing for every player
            vis = (f'<style>.col .shade{{background:linear-gradient(180deg,rgba(8,9,12,.18) 0%,rgba(8,9,12,0) 16%,rgba(8,9,12,0) 60%,rgba(8,9,12,.45) 72%,rgba(8,9,12,.85) 84%,rgba(8,9,12,.97) 100%)}}</style>'
                   f'<div class="cfb" style="background:radial-gradient(75% 55% at 50% 52%,{_rgba(p["color"], .55)},{_rgba(p["color"], .12)} 60%,#101216 100%)"></div>'
                   f'<img src="{pt}" style="position:absolute;left:0;top:0;width:{colw:.0f}px;height:{PH}px;filter:contrast(1.04) saturate(.95);'
                   f'-webkit-mask-image:linear-gradient(180deg,#000 80%,transparent 100%);mask-image:linear-gradient(180deg,#000 80%,transparent 100%)">')
        elif pf:     # player fills ~80% of the photo area (top 72% of the panel), bottom fades into the panel
            vis = f'<div class="cpw"><img class="cp" src="{b64(pf, "image/jpeg")}" style="object-position:{p.get("focus_css", "50% 16%")}"></div>'
        else:      # until a photo is approved: school-colour field + large faint rank numeral (no fake imagery)
            vis = (f'<div class="cfb" style="background:radial-gradient(90% 60% at 50% 30%,{_rgba(p["color"], .5)},{_rgba(p["color"], .1)} 62%,#101216 100%)"></div>'
                   f'<div class="ghost" style="color:{_rgba(p["color"], .35)}">{p["rk"]}</div>')
        logo = ""
        fn, ln = split(p["name"])
        return (f'<div class="col">{vis}<div class="shade"></div><div class="bar" style="background:{p["color"]}"></div>'
                f'<div class="rk">{p["rk"]}{MOVES[id(p)]}</div>{logo}'
                f'<div class="info"><div class="fn">{esc(fn)}</div><div class="ln" style="font-size:{fit(ln, colw - 32, k=.46, cap=44)}px">{esc(ln)}</div>'
                f'<div class="row2"><div class="sc" style="gap:10px;color:#eef0f2;font-weight:800;font-size:14px">{_logo_t(p, 42, M)}<span>{esc(p["team"])}</span></div>'
                f'<div class="rt">{p["ptar"]:.1f}</div></div></div></div>')
    body = (f'<div class="hero">{hero_bg}<div class="hg"></div></div>'
            f'<div class="brand"><img src="{q}"><span>CBB<i>QUANT</i></span></div>'
            f'<div class="hl">POWER<br>RANKINGS<small>TOP 5 PLAYERS</small></div>'
            f'<div class="one" style="bottom:{1350 - HERO + 4}px"><div class="rk">#1{_move(P1, date, 34)}</div><div class="fn">{esc(f1.upper())}</div>'
            f'<div class="ln" style="font-size:{fit(l1, 520, k=.46, cap=150)}px">{esc(l1)}</div>'
            f'<div class="sc">{_logo_t(P1, 82, M)}{esc(P1["team"])}</div></div>'
            f'<div class="rate1" style="bottom:{1350 - HERO + 30}px"><b>{P1["ptar"]:.1f}</b><span>CBBQUANT RATING</span></div>'
            f'<div class="cols">{"".join(col(p) for p in rest)}</div>'
            f'<div class="foot"><div class="u">CBBQUANT<i>.COM</i></div><div class="d">{esc(date.upper())}</div></div>')
    return page(body, css, "#08090c")


def main():
    import datetime as dt
    top, *_ = R.load(5)
    date = dt.date(2026, 12, 4).strftime("%B %-d, %Y")
    out = os.path.join(HERE, "out", "concepts"); os.makedirs(out, exist_ok=True)
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        for name, fn in (("1-editorial", editorial), ("2-broadcast", broadcast), ("3-minimalist", minimalist), ("4-photo", photo_first), ("5-featured-five", featured_five)):
            p = os.path.join(out, name + ".html"); open(p, "w").write(fn(top, date))
            pg = b.new_page(viewport={"width": W, "height": HH}); pg.goto("file://" + p); pg.wait_for_timeout(500)
            pg.locator("#cv").screenshot(path=os.path.join(out, name + ".png")); os.remove(p)
        b.close()
    print(out)


if __name__ == "__main__":
    main()
