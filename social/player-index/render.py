#!/usr/bin/env python3
"""CBBQuant Player Power Rankings: weekly social graphic generator.

Reads the live dataset (players.json, data.json, assets/logos/manifest.json) and renders
  out/<date>/feed.png   1080x1350  Instagram post
  out/<date>/story.png  1080x1920  Instagram story
  out/<date>/x.png      1600x900   X / Twitter
and records the edition (editions/<date>.json) so the next edition can show rank movement.

Photos: put a licensed, transparent PNG cutout at photos/<player-id>.png (id = the ESPN id
digits from players.json, e.g. photos/5312256.png). With no photo, the slot shows the team's
licensed logo on a metallic plate. The script never fetches or generates player images.

Usage:  python3 social/player-index/render.py [--date YYYY-MM-DD] [--n 5]
"""
import argparse, base64, datetime as dt, html, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
TITLE = "PLAYER POWER RANKINGS"
SIZES = {"feed": (1080, 1350), "story": (1080, 1920), "x": (1600, 900)}
ORANGE = "#ff7a1a"


def rj(p, d=None):
    try:
        return json.load(open(p))
    except Exception:
        return d


def b64(path, mime):
    return f"data:{mime};base64," + base64.b64encode(open(path, "rb").read()).decode()


def hexrgb(h):
    h = (h or "#888888").lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def lum(h):
    r, g, b = (c / 255 for c in hexrgb(h))
    return .2126 * r + .7152 * g + .0722 * b


def light_color(h):
    """Team color for glow; very dark colors are lifted so the light still reads."""
    r, g, b = hexrgb(h)
    k = 1.0 if lum(h) > .22 else 1.9
    return f"rgb({min(255, int(r * k + 25))},{min(255, int(g * k + 25))},{min(255, int(b * k + 25))})"


def load(n):
    P = rj(os.path.join(ROOT, "players.json"))
    D = rj(os.path.join(ROOT, "data.json"))
    S = rj(os.path.join(ROOT, "status.json"), {}) or {}
    M = rj(os.path.join(ROOT, "assets", "logos", "manifest.json"), {}) or {}
    K = P["keys"]
    rows = [dict(zip(K, r)) for r in P["rows"]]
    teams = {t["id"]: t for t in D["teams"]}
    ranked = sorted((r for r in rows if r.get("rk")), key=lambda r: r["rk"])
    if len(ranked) < n:
        sys.exit(f"only {len(ranked)} ranked players")
    out = []
    for r in ranked[:n]:
        t = teams.get(r["t"], {"name": r["t"], "color": "#888888"})
        pid = str(r["pid"]).split(":")[-1]
        lg = M.get(r["t"]) if (M.get(r["t"]) or {}).get("status") == "ok" else None
        photo = next((os.path.join(HERE, "photos", pid + e) for e in (".png", ".webp") if os.path.exists(os.path.join(HERE, "photos", pid + e))), None)
        out.append({"rk": r["rk"], "pid": r["pid"], "name": r["n"], "team": t["name"], "tid": r["t"], "conf": r.get("c") or t.get("conf"),
                    "pos": r.get("rl") or r.get("ps"), "cls": r.get("y"), "ht": r.get("ht"), "ptar": r["ptar"], "ppg": r.get("ppg"),
                    "rpg": r.get("rpg"), "apg": r.get("apg"), "gp": r.get("gp"), "color": t.get("color") or "#888888",
                    "logo": os.path.join(ROOT, "assets", "logos", f"{r['t']}-256.png") if lg else None, "dark": bool(lg and lg.get("dark")),
                    "photo": photo})
    stamp = S.get("players", {}).get("asOf") if isinstance(S.get("players"), dict) else None
    return out, P.get("asOf"), stamp or P.get("asOf"), P.get("eligible"), len(ranked)


def movement(top, date):
    ed = os.path.join(HERE, "editions")
    prev = sorted(f for f in os.listdir(ed) if f.endswith(".json") and f[:-5] < date) if os.path.isdir(ed) else []
    if not prev:
        for p in top:
            p["move"] = None
        return None
    last = rj(os.path.join(ed, prev[-1]), {})
    ranks = {r["pid"]: r["rk"] for r in last.get("ranks", [])}
    for p in top:
        was = ranks.get(p["pid"])
        p["move"] = "new" if was is None else (was - p["rk"])
    return prev[-1][:-5]


def save_edition(date, src_asof, all_ranked):
    os.makedirs(os.path.join(HERE, "editions"), exist_ok=True)
    json.dump({"date": date, "asOf": src_asof, "ranks": all_ranked}, open(os.path.join(HERE, "editions", f"{date}.json"), "w"), indent=0)


def chip(p, big=False):
    m = p.get("move")
    if m is None:
        return ""
    if m == "new":
        txt, col = "NEW", ORANGE
    elif m > 0:
        txt, col = f"▲ {m}", "#2fd27a"
    elif m < 0:
        txt, col = f"▼ {-m}", "#ff5c5c"
    else:
        txt, col = "—", "#8b98a8"
    return f'<span class="chip{" chip-lg" if big else ""}" style="color:{col};border-color:{col}55">{txt}</span>'


def visual(p, cls):
    """Photo cutout if supplied, otherwise the team's licensed logo on a metal plate. Never a fabricated face."""
    glow = light_color(p["color"])
    inner = ""
    if p["photo"]:
        inner = f'<img class="cut" src="{b64(p["photo"], "image/png")}">'
    elif p["logo"]:
        inner = f'<div class="plate{" dk" if p["dark"] else ""}"><img src="{b64(p["logo"], "image/png")}"></div>'
    else:
        inner = f'<div class="plate mono" style="--c:{p["color"]}"><span>{html.escape("".join(w[0] for w in p["team"].split()[:2]).upper())}</span></div>'
    return f'<div class="vis {cls}{" has-photo" if p["photo"] else ""}" style="--glow:{glow}">{inner}</div>'


def esc(s):
    return html.escape(str(s if s is not None else ""))


def css(fonts):
    ff = "".join(f"@font-face{{font-family:'{n}';src:url({b64(os.path.join(HERE, 'fonts', f), 'font/' + ('ttf' if f.endswith('ttf') else 'otf'))});font-weight:{w}}}"
                 for n, f, w in [("Anton", "Anton-Regular.ttf", 400), ("Inter", "Inter-Regular.otf", 400), ("Inter", "Inter-Medium.otf", 500),
                                 ("Inter", "Inter-SemiBold.otf", 600), ("Inter", "Inter-Bold.otf", 700), ("Inter", "Inter-ExtraBold.otf", 800),
                                 ("Inter", "Inter-Black.otf", 900)])
    noise = ("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='240' height='240'><filter id='n'><feTurbulence type='fractalNoise' "
             "baseFrequency='.9' numOctaves='3' stitchTiles='stitch'/><feColorMatrix values='0 0 0 0 1  0 0 0 0 1  0 0 0 0 1  0 0 0 .55 0'/></filter>"
             "<rect width='100%' height='100%' filter='url(%23n)'/></svg>")
    return ff + """
*{box-sizing:border-box;margin:0;padding:0}
html,body{background:#06080b}
.c{position:relative;overflow:hidden;color:#e6edf3;font-family:Inter,sans-serif;word-spacing:.06em;font-kerning:normal;text-rendering:geometricPrecision;
 background:radial-gradient(130% 70% at 50% -10%,#18202b 0%,#0b1017 45%,#06080b 100%)}
.c::before{content:"";position:absolute;inset:0;background:url("NOISE");opacity:.07;mix-blend-mode:overlay;pointer-events:none;z-index:0}
.c::after{content:"";position:absolute;inset:0;pointer-events:none;z-index:0;
 background:repeating-linear-gradient(90deg,rgba(255,255,255,.012) 0 1px,transparent 1px 3px),
            linear-gradient(115deg,transparent 30%,rgba(255,255,255,.035) 46%,transparent 60%)}
.z{position:relative;z-index:2}
.brand{display:flex;align-items:center;gap:14px}
.brand img{width:58px;height:58px}
.brand b{font:800 30px/1 Inter;letter-spacing:-.5px}.brand b i{font-style:normal;color:#ff7a1a}
.ed{font:700 15px/1 Inter;letter-spacing:3px;color:#8b98a8;text-transform:uppercase;text-align:right}
.ed em{font-style:normal;color:#ff7a1a}
.t1{font-family:Anton;line-height:.86;letter-spacing:1px;text-transform:uppercase;
 background:linear-gradient(180deg,#ffffff 0%,#dfe5ec 48%,#9aa6b3 52%,#e9edf2 100%);-webkit-background-clip:text;color:transparent;
 filter:drop-shadow(0 4px 14px rgba(0,0,0,.6))}
.t2{display:flex;align-items:center;gap:14px;font:600 25px/1 Inter;color:#c4ccd6;letter-spacing:.3px}
.t2::before{content:"";width:44px;height:5px;border-radius:3px;background:#ff7a1a}
.t2 span{color:#ff7a1a}
.hero{position:relative;border-radius:30px;overflow:hidden;border:1px solid rgba(255,255,255,.09);
 background:linear-gradient(160deg,rgba(255,255,255,.06),rgba(255,255,255,0) 40%),linear-gradient(180deg,#121923,#0b1017);
 box-shadow:inset 0 1px 0 rgba(255,255,255,.12),0 30px 60px rgba(0,0,0,.55)}
.hero::before{content:"";position:absolute;inset:0;background:radial-gradient(60% 75% at var(--gx,74%) 55%,var(--glow) 0%,transparent 70%);opacity:.55}
.hero::after{content:"";position:absolute;left:0;right:0;bottom:0;height:6px;background:linear-gradient(90deg,var(--team),#ff7a1a)}
.big{position:absolute;font-family:Anton;line-height:.8;color:transparent;-webkit-text-stroke:3px rgba(255,255,255,.22);
 background:linear-gradient(180deg,rgba(255,255,255,.16),rgba(255,255,255,0) 85%);-webkit-background-clip:text;letter-spacing:-4px}
.crown{font:800 17px/1 Inter;letter-spacing:4px;color:#ff7a1a;text-transform:uppercase;display:flex;align-items:center;gap:10px}
.crown::after{content:"";height:1px;width:80px;background:linear-gradient(90deg,#ff7a1a,transparent)}
.hname{font-family:Anton;text-transform:uppercase;line-height:.9;letter-spacing:.5px;color:#fff;text-shadow:0 6px 24px rgba(0,0,0,.6)}
.meta{font:600 21px/1.25 Inter;color:#aeb8c4}.meta b{color:#fff;font-weight:800}
.rate{display:flex;align-items:flex-end;gap:12px}
.rate .v{font-family:Anton;line-height:.8;color:#ff7a1a;text-shadow:0 0 34px rgba(255,122,26,.35)}
.rate .l{font:800 16px/1.15 Inter;letter-spacing:2px;color:#e6edf3;padding-bottom:6px}
.rate .l small{display:block;font:600 12.5px/1.3 Inter;letter-spacing:.4px;color:#8b98a8;text-transform:none;margin-top:4px;max-width:190px}
.line{position:relative;z-index:3;display:flex;gap:22px;padding:12px 18px;border-radius:14px;background:rgba(8,11,16,.62);backdrop-filter:blur(10px);border:1px solid rgba(255,255,255,.08);font:600 17px/1 Inter;color:#8b98a8;letter-spacing:.5px}.line b{color:#e6edf3;font-weight:800;font-size:22px;margin-right:5px}
.vis{position:absolute;display:grid;place-items:center}
.vis::before{content:"";position:absolute;inset:-12%;border-radius:50%;background:radial-gradient(closest-side,var(--glow),transparent 75%);opacity:.75;filter:blur(6px)}
.vis.has-photo::before{inset:-5% -20% 10% -20%}
.hero .vis.has-photo{top:18px!important;bottom:6px;height:auto!important;width:46%!important;right:8px!important}
.card .vis.has-photo{top:10px!important;bottom:0;height:auto!important;width:34%!important;right:6px!important}
.cut{position:absolute;bottom:0;left:50%;transform:translateX(-50%);height:100%;width:auto;max-width:140%;object-fit:contain;filter:drop-shadow(0 18px 30px rgba(0,0,0,.6))}
.plate{position:relative;width:100%;height:100%;border-radius:24%;display:grid;place-items:center;padding:16%;
 background:radial-gradient(120% 90% at 30% 12%,#46505c 0%,#262e38 45%,#12171e 100%);
 box-shadow:inset 0 2px 0 rgba(255,255,255,.22),inset 0 -2px 0 rgba(0,0,0,.6),inset 0 0 0 1px rgba(255,255,255,.07),0 24px 50px rgba(0,0,0,.6)}
.plate::before{content:"";position:absolute;inset:0;border-radius:inherit;background:repeating-linear-gradient(90deg,rgba(255,255,255,.03) 0 1px,rgba(0,0,0,.04) 1px 2px)}
.plate::after{content:"";position:absolute;inset:0;border-radius:inherit;background:linear-gradient(155deg,rgba(255,255,255,.2),rgba(255,255,255,0) 45%)}
.plate img{position:relative;z-index:1;width:100%;height:100%;object-fit:contain;filter:drop-shadow(0 4px 5px rgba(0,0,0,.55)) drop-shadow(0 -1px 0 rgba(255,255,255,.2))}
.plate.dk{background:radial-gradient(120% 90% at 30% 12%,#f6f8fa 0%,#d6dbe1 50%,#a7afb8 100%)}
.plate.dk img{filter:drop-shadow(0 3px 3px rgba(0,0,0,.3))}
.plate.mono span{position:relative;z-index:1;font-family:Anton;color:var(--c);font-size:3em}
.card{position:absolute;border-radius:24px;overflow:hidden;border:1px solid rgba(255,255,255,.08);
 background:linear-gradient(160deg,rgba(255,255,255,.055),rgba(255,255,255,0) 45%),#0e141c;box-shadow:inset 0 1px 0 rgba(255,255,255,.1),0 18px 36px rgba(0,0,0,.45)}
.card::before{content:"";position:absolute;inset:0;background:radial-gradient(70% 90% at 88% 60%,var(--glow) 0%,transparent 70%);opacity:.38}
.card::after{content:"";position:absolute;left:0;top:0;bottom:0;width:5px;background:var(--team)}
.card .rk{position:absolute;font-family:Anton;line-height:.8;color:#fff;letter-spacing:-1px}
.card .rk sup{font:800 .22em/1 Inter;color:#ff7a1a;vertical-align:top;letter-spacing:1px;margin-left:4px}
.card .nm{position:absolute;font-family:Anton;text-transform:uppercase;line-height:.95;color:#fff;letter-spacing:.3px}
.card .sc{position:absolute;font:600 17px/1.2 Inter;color:#9aa6b3}
.card .rv{position:absolute;display:flex;align-items:baseline;gap:8px}
.card .rv b{font-family:Anton;color:#ff7a1a;line-height:.8}
.card .rv span{font:800 12.5px/1 Inter;letter-spacing:2px;color:#c9d1da}
.chip{display:inline-flex;align-items:center;font:800 13px/1 Inter;letter-spacing:1.5px;border:1.5px solid;border-radius:999px;padding:6px 10px;background:rgba(0,0,0,.35)}
.chip.chip-lg{font-size:16px;padding:8px 14px}
.foot{display:flex;justify-content:space-between;align-items:flex-end}
.foot .u{font:900 30px/1 Inter;letter-spacing:1px}.foot .u i{font-style:normal;color:#ff7a1a}
.foot .s{font:600 14px/1.45 Inter;color:#8b98a8;text-align:right;letter-spacing:.3px}.foot .s b{color:#c9d1da;font-weight:700}
""".replace("NOISE", noise)


def hero_block(p, W, H, s):
    """s = scale factor; hero is laid out in its own box."""
    nm = p["name"].split(" ", 1)
    first, last = (nm[0], nm[1]) if len(nm) > 1 else ("", nm[0])
    return p, first, last


def page(fmt, top, date_label, stamp, eligible, prev_date):
    W, H = SIZES[fmt]
    P1, rest = top[0], top[1:]
    q = b64(os.path.join(ROOT, "assets", "q-192.png"), "image/png")
    nm = P1["name"].split(" ", 1)
    first, last = (nm[0], nm[1]) if len(nm) > 1 else ("", nm[0])
    lastsz = lambda base, box: min(base, int(box / max(1, len(last)) * 1.9))
    stats = f'<div class="line"><span><b>{P1["ppg"]}</b>PPG</span><span><b>{P1["rpg"]}</b>RPG</span><span><b>{P1["apg"]}</b>APG</span></div>'
    meta = f'<div class="meta"><b>{esc(P1["team"])}</b> · {esc(P1["cls"])} · {esc(P1["pos"])} · {esc(P1["ht"])}</div>'
    rate = (f'<div class="rate"><div class="v" style="font-size:{{RV}}px">{P1["ptar"]:.1f}</div><div class="l">pTAR'
            f'<small>Points per 100 possessions above an average D-I starter</small></div>{chip(P1, True)}</div>')
    mv_note = (f"Movement vs. {dt.date.fromisoformat(prev_date).strftime('%b %-d')} edition" if prev_date else "First edition · movement tracking starts next week")
    foot_s = (f'Powered by the <b>CBBQuant Player Model</b><br>Data through {esc(stamp)} · {mv_note}<br>'
              f'{eligible} eligible players · independent, not affiliated with the NCAA or its schools')
    head = (f'<div class="brand"><img src="{q}"><b>CBB<i>Quant</i></b></div>'
            f'<div class="ed">Weekly edition<br><em>{esc(date_label)}</em></div>')

    def card(p, x, y, w, h, rks, nms, vis):
        nmp = p["name"].split(" ", 1)
        fn, ln = (nmp[0], nmp[1]) if len(nmp) > 1 else ("", nmp[0])
        glow = light_color(p["color"])
        x0 = 26 + int(rks * 1.12)
        v = visual(p, "").replace('class="vis ', f'style="right:{24 if w < 700 else 30}px;top:{(h - vis) // 2}px;width:{vis}px;height:{vis}px" class="vis ', 1)
        if w < 700:   # stacked card (2x2 grid)
            col = w - x0 - vis - 44
            ls = min(nms, int(col / (len(ln) * .46)))
            txt = (f'<div style="position:absolute;left:{x0}px;top:26px;width:{col}px">'
                   f'<div style="font:700 15px/1 Inter;letter-spacing:2.5px;color:#9aa6b3;text-transform:uppercase">{esc(fn)}</div>'
                   f'<div class="nm" style="position:static;font-size:{ls}px;margin-top:8px;white-space:nowrap">{esc(ln)}</div>'
                   f'<div class="sc" style="position:static;margin-top:8px;font-size:15px">{esc(p["team"])} · {esc(p["cls"])} · {esc(p["pos"])}</div></div>'
                   f'<div class="rv" style="left:{x0}px;bottom:24px"><b style="font-size:{int(rks * .6)}px">{p["ptar"]:.1f}</b><span>pTAR</span>{chip(p)}</div>')
            rk = f'<div class="rk" style="left:24px;top:22px;font-size:{rks}px">{p["rk"]:02d}</div>'
        else:         # wide row card (story / X)
            rcol = 150
            col = w - x0 - vis - rcol - 60
            ls = min(nms, int(col / (len(ln) * .46)))
            top = (h - (15 + 8 + ls * .95 + 8 + 16)) / 2
            txt = (f'<div style="position:absolute;left:{x0}px;top:{top:.0f}px;width:{col}px">'
                   f'<div style="font:700 15px/1 Inter;letter-spacing:2.5px;color:#9aa6b3;text-transform:uppercase">{esc(fn)}</div>'
                   f'<div class="nm" style="position:static;font-size:{ls}px;margin-top:8px;white-space:nowrap">{esc(ln)}</div>'
                   f'<div class="sc" style="position:static;margin-top:8px;font-size:15px">{esc(p["team"])} · {esc(p["cls"])} · {esc(p["pos"])}</div></div>'
                   f'<div style="position:absolute;right:{vis + 54}px;top:0;bottom:0;width:{rcol}px;display:flex;flex-direction:column;justify-content:center;align-items:flex-end;gap:8px">'
                   f'<div class="rv" style="position:static"><b style="font-size:{int(rks * .72)}px">{p["ptar"]:.1f}</b><span>pTAR</span></div>{chip(p)}</div>')
            rk = f'<div class="rk" style="left:24px;top:{(h - rks * .8) / 2:.0f}px;font-size:{rks}px">{p["rk"]:02d}</div>'
        return (f'<div class="card" style="left:{x}px;top:{y}px;width:{w}px;height:{h}px;--glow:{glow};--team:{p["color"]}">{rk}{v}{txt}</div>')

    if fmt == "feed":
        body = f'''
<div class="z" style="position:absolute;left:56px;right:56px;top:50px;display:flex;justify-content:space-between;align-items:center">{head}</div>
<div class="z" style="position:absolute;left:56px;top:140px"><div class="t1" style="font-size:112px">{TITLE.replace(" RANKINGS","<br>RANKINGS")}</div></div>
<div class="z t2" style="position:absolute;left:56px;top:352px">College Basketball's Top 5 <span>|</span> {esc(date_label)}</div>
<div class="hero z" style="position:absolute;left:40px;top:404px;width:1000px;height:470px;--glow:{light_color(P1["color"])};--team:{P1["color"]};--gx:76%">
  <div class="big" style="left:26px;top:22px;font-size:300px">01</div>
  {visual(P1, "").replace('class="vis ', 'style="right:58px;top:66px;width:320px;height:320px" class="vis ', 1)}
  <div style="position:absolute;left:44px;top:112px;width:560px">
    <div class="crown">No. 1 in the country</div>
    <div class="hname" style="font-size:44px;margin-top:16px;color:#cfd6de">{esc(first)}</div>
    <div class="hname" style="font-size:{lastsz(104, 560)}px">{esc(last)}</div>
    <div style="margin-top:14px">{meta}</div>
  </div>
  <div style="position:absolute;left:44px;bottom:32px;right:44px;display:flex;justify-content:space-between;align-items:flex-end">
    {rate.replace("{RV}", "92")}{stats}
  </div>
</div>
{card(rest[0], 40, 894, 490, 196, 74, 40, 112)}{card(rest[1], 550, 894, 490, 196, 74, 40, 112)}
{card(rest[2], 40, 1106, 490, 196, 74, 40, 112)}{card(rest[3], 550, 1106, 490, 196, 74, 40, 112)}
'''
        foot = ""  # feed footer is integrated below to keep the grid tight
        body += f'<div class="z foot" style="position:absolute;left:56px;right:56px;bottom:-200px"></div>'
        return W, H, body, foot_s
    if fmt == "story":
        body = f'''
<div class="z" style="position:absolute;left:60px;right:60px;top:150px;display:flex;justify-content:space-between;align-items:center">{head}</div>
<div class="z" style="position:absolute;left:60px;top:240px"><div class="t1" style="font-size:118px">{TITLE.replace(" RANKINGS","<br>RANKINGS")}</div></div>
<div class="z t2" style="position:absolute;left:60px;top:462px">College Basketball's Top 5 <span>|</span> {esc(date_label)}</div>
<div class="hero z" style="position:absolute;left:40px;top:520px;width:1000px;height:530px;--glow:{light_color(P1["color"])};--team:{P1["color"]};--gx:74%">
  <div class="big" style="left:26px;top:22px;font-size:300px">01</div>
  {visual(P1, "").replace('class="vis ', 'style="right:56px;top:56px;width:330px;height:330px" class="vis ', 1)}
  <div style="position:absolute;left:44px;top:128px;width:560px">
    <div class="crown">No. 1 in the country</div>
    <div class="hname" style="font-size:46px;margin-top:16px;color:#cfd6de">{esc(first)}</div>
    <div class="hname" style="font-size:{lastsz(110, 560)}px">{esc(last)}</div>
    <div style="margin-top:14px">{meta}</div>
  </div>
  <div style="position:absolute;left:44px;bottom:34px;right:44px;display:flex;justify-content:space-between;align-items:flex-end">
    {rate.replace("{RV}", "96")}{stats}
  </div>
</div>
{card(rest[0], 40, 1070, 1000, 122, 68, 44, 92)}{card(rest[1], 40, 1206, 1000, 122, 68, 44, 92)}
{card(rest[2], 40, 1342, 1000, 122, 68, 44, 92)}{card(rest[3], 40, 1478, 1000, 122, 68, 44, 92)}
'''
        return W, H, body, foot_s
    # x
    body = f'''
<div class="z" style="position:absolute;left:56px;top:44px;right:56px;display:flex;justify-content:space-between;align-items:center">{head}</div>
<div class="z" style="position:absolute;left:56px;top:124px"><div class="t1" style="font-size:84px">{TITLE}</div></div>
<div class="z t2" style="position:absolute;left:56px;top:222px;font-size:22px">College Basketball's Top 5 <span>|</span> {esc(date_label)}</div>
<div class="hero z" style="position:absolute;left:40px;top:272px;width:760px;height:520px;--glow:{light_color(P1["color"])};--team:{P1["color"]};--gx:74%">
  <div class="big" style="left:24px;top:20px;font-size:260px">01</div>
  {visual(P1, "").replace('class="vis ', 'style="right:40px;top:56px;width:270px;height:270px" class="vis ', 1)}
  <div style="position:absolute;left:40px;top:96px;width:420px">
    <div class="crown">No. 1 in the country</div>
    <div class="hname" style="font-size:38px;margin-top:14px;color:#cfd6de">{esc(first)}</div>
    <div class="hname" style="font-size:{lastsz(84, 420)}px">{esc(last)}</div>
    <div style="margin-top:12px">{meta}</div>
    <div style="margin-top:18px;display:inline-block">{stats}</div>
  </div>
  <div style="position:absolute;left:40px;bottom:30px;right:40px;display:flex;align-items:flex-end">
    {rate.replace("{RV}", "80")}
  </div>
</div>
{card(rest[0], 820, 272, 740, 115, 62, 38, 88)}{card(rest[1], 820, 407, 740, 115, 62, 38, 88)}
{card(rest[2], 820, 542, 740, 115, 62, 38, 88)}{card(rest[3], 820, 677, 740, 115, 62, 38, 88)}
'''
    return W, H, body, foot_s


def build_html(fmt, top, date_label, stamp, eligible, prev_date):
    W, H, body, foot_s = page(fmt, top, date_label, stamp, eligible, prev_date)
    fb = {"feed": 30, "story": 200, "x": 30}[fmt]
    footer = (f'<div class="z foot" style="position:absolute;left:56px;right:56px;bottom:{fb}px">'
              f'<div class="u">CBBQUANT<i>.COM</i></div><div class="s">{foot_s}</div></div>')
    if fmt == "feed":
        footer = footer.replace("bottom:30px", "bottom:-500px")  # feed uses the compact footer line below
        footer += (f'<div class="z" style="position:absolute;left:56px;right:56px;bottom:14px;display:flex;justify-content:space-between;'
                   f'align-items:center;font:600 13px/1 Inter;color:#8b98a8;letter-spacing:.3px">'
                   f'<span style="font:900 22px/1 Inter;letter-spacing:1px;color:#e6edf3">CBBQUANT<i style="font-style:normal;color:#ff7a1a">.COM</i></span>'
                   f'<span>Powered by the <b style="color:#c9d1da">CBBQuant Player Model</b> · Data through {esc(stamp)}</span></div>')
    return (f'<!doctype html><html><head><meta charset="utf-8"><style>{CSS}</style></head><body>'
            f'<div class="c" id="cv" style="width:{W}px;height:{H}px">{body}{footer}</div></body></html>')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=dt.date.today().isoformat())
    ap.add_argument("--n", type=int, default=5)
    ap.add_argument("--html-only", action="store_true")
    a = ap.parse_args()
    global CSS
    CSS = css(None)
    top, asof, stamp, eligible, nranked = load(a.n)
    prev = movement(top, a.date)
    d = dt.date.fromisoformat(a.date)
    label = d.strftime("%B %-d, %Y")
    out = os.path.join(HERE, "out", a.date)
    os.makedirs(out, exist_ok=True)
    pages = {f: build_html(f, top, label, stamp, eligible, prev) for f in SIZES}
    for f, h in pages.items():
        open(os.path.join(out, f + ".html"), "w").write(h)
    if not a.html_only:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            for f, (W, H) in SIZES.items():
                pg = b.new_page(viewport={"width": W, "height": H}, device_scale_factor=1)
                pg.goto("file://" + os.path.join(out, f + ".html"))
                pg.wait_for_timeout(400)
                pg.evaluate("document.fonts.ready")
                pg.locator("#cv").screenshot(path=os.path.join(out, f + ".png"))
            b.close()
        for f in SIZES:
            os.remove(os.path.join(out, f + ".html"))
    P = rj(os.path.join(ROOT, "players.json"))
    K = P["keys"]
    allr = sorted(({"pid": r[K.index("pid")], "rk": r[K.index("rk")], "ptar": r[K.index("ptar")]} for r in P["rows"] if r[K.index("rk")]), key=lambda r: r["rk"])[:100]
    save_edition(a.date, asof, allr)
    json.dump({"date": a.date, "dataAsOf": stamp, "previousEdition": prev,
               "top": [{k: p[k] for k in ("rk", "pid", "name", "team", "cls", "pos", "ptar", "ppg", "rpg", "apg", "move")} | {"photo": bool(p["photo"])} for p in top]},
              open(os.path.join(out, "edition.json"), "w"), indent=1)
    print(json.dumps({"out": out, "top": [(p["rk"], p["name"], p["team"], p["ptar"], p["move"]) for p in top], "prev": prev}))


if __name__ == "__main__":
    main()
