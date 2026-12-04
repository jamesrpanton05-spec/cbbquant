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


def page(body, css, bg):
    return (f"<!doctype html><html><head><meta charset='utf-8'><style>{font_css()}"
            "*{margin:0;padding:0;box-sizing:border-box}html,body{background:#000}"
            f"#cv{{position:relative;width:{W}px;height:{HH}px;overflow:hidden;background:{bg}}}"
            f".grain{{position:absolute;inset:0;background:{GRAIN};mix-blend-mode:overlay;opacity:.55;pointer-events:none;z-index:50}}"
            f"{css}</style></head><body><div id='cv'>{body}<div class='grain'></div></div></body></html>")


# ---------------------------------------------------------------- 1 EDITORIAL (magazine cover)
def editorial(top, date):
    P1, rest = top[0], top[1:]
    img = photo(P1)
    f1, l1 = split(P1["name"])
    css = f"""
.bg{{position:absolute;inset:0;background:radial-gradient(70% 55% at 68% 42%,#4a4a4a 0%,#2a2a2a 55%,#161616 100%)}}
.bg2{{position:absolute;inset:0;background:radial-gradient(40% 30% at 70% 30%,rgba(255,106,19,.22),transparent 70%)}}
.mast{{position:absolute;left:34px;top:92px;font-family:Anton;color:#f3f0ea;line-height:.80;letter-spacing:-2px;text-transform:uppercase;z-index:2}}
.kick{{position:absolute;left:40px;top:38px;font-family:Archivo;font-size:30px;letter-spacing:7px;color:{ORANGE};z-index:6}}
.date{{position:absolute;right:40px;top:44px;font-family:DMSans;font-weight:700;font-size:18px;letter-spacing:4px;color:#cfc9bf;z-index:6}}
.ph{{position:absolute;z-index:4;filter:drop-shadow(0 30px 40px rgba(0,0,0,.6)) contrast(1.06)}}
.tag{{position:absolute;left:30px;top:572px;z-index:7;background:{ORANGE};color:#111;font-family:Archivo;font-size:50px;
      padding:10px 22px 6px;transform:rotate(-3deg);letter-spacing:1px;box-shadow:0 10px 24px rgba(0,0,0,.45)}}
.lines{{position:absolute;left:42px;top:672px;width:420px;z-index:8;text-shadow:0 3px 14px rgba(0,0,0,.85)}}
.l1{{display:grid;grid-template-columns:118px 1fr;align-items:end}}
.l1 .rk{{font-family:Anton;font-size:132px;line-height:.78;color:{ORANGE}}}
.l1 .fn{{font-family:Cardo;font-style:italic;font-size:30px;color:#f3f0ea;line-height:1}}
.l1 .ln{{font-family:Anton;color:#fff;line-height:.9;text-transform:uppercase}}
.meta{{display:flex;justify-content:space-between;align-items:baseline;font-family:DMSans;font-weight:700;letter-spacing:3px;
       text-transform:uppercase;color:#d9d3c9}}
.meta b{{font-family:Anton;letter-spacing:0;color:{ORANGE};font-weight:400}}
.row{{display:grid;grid-template-columns:62px 1fr auto;align-items:center;border-top:2px solid rgba(243,240,234,.28);padding:10px 0 8px}}
.row .rr{{font-family:Anton;font-size:34px;color:{ORANGE};padding-left:10px}}
.row .n{{font-family:Anton;font-size:44px;color:transparent;-webkit-text-stroke:1.6px #f3f0ea;line-height:1}}
.row .nm{{font-family:Anton;font-size:32px;color:#fff;line-height:1;text-transform:uppercase;letter-spacing:.3px}}
.hdr{{font-family:DMSans;font-weight:700;font-size:13px;letter-spacing:3px;color:#a9a397;text-align:right;margin:18px 0 4px}}
.strip{{position:absolute;left:0;right:0;bottom:0;height:120px;z-index:9}}
.strip .t{{position:absolute;left:42px;right:42px;bottom:34px;display:flex;justify-content:space-between;align-items:baseline}}
.strip .u{{font-family:Archivo;font-size:34px;color:#141414;letter-spacing:1px}}.strip .u i{{font-style:normal;color:{ORANGE}}}
.strip .d{{font-family:DMSans;font-weight:700;font-size:18px;letter-spacing:4px;color:#3a3a3a}}
"""
    mast = '<div class="mast"><div style="font-size:268px">POWER</div><div style="font-size:236px">RANKINGS</div></div>'
    ph = (f'<img class="ph" src="{img}" style="height:1080px;left:470px;top:340px">' if img else
          f'<div class="ph" style="right:-30px;top:330px;font-family:Anton;font-size:900px;line-height:.8;color:rgba(255,106,19,.9)">1</div>')
    rows = "".join(f'<div class="row"><div class="n">{p["rk"]:02d}</div><div><div class="nm" style="font-size:{fit(p["name"], 270, k=.46, cap=32)}px">{esc(p["name"])}</div>'
                   f'<div class="meta" style="font-size:13px;margin-top:4px"><span>{esc(p["team"])}</span></div></div><div class="rr">{p["ptar"]:.1f}</div></div>'
                   for p in rest)
    lines = (f'<div class="lines"><div class="l1"><div class="rk">01</div><div><div class="fn">{esc(f1)}</div>'
             f'<div class="ln" style="font-size:{fit(l1, 300, k=.47, cap=96)}px">{esc(l1)}</div></div></div>'
             f'<div class="meta" style="font-size:17px;margin-top:10px"><span>{esc(P1["team"])}</span><b style="font-size:48px">{P1["ptar"]:.1f}</b></div>'
             f'<div class="hdr">CBBQUANT RATING</div>{rows}</div>')
    strip = (f'<svg class="strip" viewBox="0 0 {W} 120" preserveAspectRatio="none"><polygon points="{torn(W, 120, 7, 14)}" fill="#ECE7DD"/></svg>'
             f'<div class="strip"><div class="t"><div class="u">CBBQUANT<i>.COM</i></div><div class="d">{esc(date.upper())}</div></div></div>')
    body = (f'<div class="bg"></div><div class="bg2"></div><div class="kick">CBBQUANT</div>'
            f'{mast}{ph}<div class="tag">TOP 5 PLAYERS</div>{lines}{strip}')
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


def main():
    import datetime as dt
    top, *_ = R.load(5)
    date = dt.date(2026, 12, 4).strftime("%B %-d, %Y")
    out = os.path.join(HERE, "out", "concepts"); os.makedirs(out, exist_ok=True)
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        for name, fn in (("1-editorial", editorial), ("2-broadcast", broadcast), ("3-minimalist", minimalist)):
            p = os.path.join(out, name + ".html"); open(p, "w").write(fn(top, date))
            pg = b.new_page(viewport={"width": W, "height": HH}); pg.goto("file://" + p); pg.wait_for_timeout(500)
            pg.locator("#cv").screenshot(path=os.path.join(out, name + ".png")); os.remove(p)
        b.close()
    print(out)


if __name__ == "__main__":
    main()
