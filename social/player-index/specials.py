#!/usr/bin/env python3
"""CBBQuant editorial specials: reusable templates driven only by data in the repo.

  python3 specials.py build --date D --series fraud|stock|contenders|market|players --at "HH:MM" [--preview DIR]

Series (all numbers come from data.json, players.json, social/data/ap_poll.json and history.json):
  fraud       THE FRAUD INDEX: AP-ranked teams whose results lean most on things that rarely last
              (the site's Fraud Index: hot shooting vs expectation, opponents' 3PT/FT misses, close-game luck)
  stock       THE CBBQUANT STOCK EXCHANGE: BUY = undervalued/improving, SELL = overvalued/regression risk
  contenders  CONTENDERS OR PRETENDERS?: the champions' efficiency bar (top 25 offense and defense) applied to the AP top tier
  market      THE MARKET IS WRONG: teams CBBQuant ranks well above the AP poll
  players     PLAYER POWER RANKINGS (special edition): top 10 by pTAR, approved photo for the hero only if licensed
Packages land in social/posts/<date>/<slug>/ like every other post and go through the same publisher, fact check,
duplicate protection and kill switch. These templates are not scheduled automatically: run them on demand.
"""
import argparse, datetime as dt, json, os, re, sys
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import daily as DL
import concepts as C
import closing as CL
import editorial as E

ROOT, CT, UTC = DL.ROOT, ZoneInfo("America/Chicago"), dt.timezone.utc
LG3, LGFT = 33.0, 71.5                      # league constants used by the site's Fraud Index (index.html LG)
GREEN, RED, GOLD = "#2fd27a", "#ff4d4d", "#f5c542"


# ------------------------------------------------------------------ data
class Ctx:
    def __init__(self, date):
        self.D = DL.Data(date)
        self.T = self.D.teams
        ap = json.load(open(os.path.join(ROOT, "social", "data", "ap_poll.json")))
        self.ap_meta = ap
        self.AP = {r["id"]: r for r in ap["teams"] if r.get("id")}
        ids = list(self.T)
        self.rkO = {t: i + 1 for i, t in enumerate(sorted(ids, key=lambda k: -self.T[k]["adjO"]))}
        self.rkD = {t: i + 1 for i, t in enumerate(sorted(ids, key=lambda k: self.T[k]["adjD"]))}
        self.N = len(ids)

    def fraud(self, tid):
        t = self.T[tid]
        parts = {"shooting": (t["eFG"] - t["xEFG"]) * .95, "opp3": (LG3 - t["opp3P"]) * 1.1,
                 "oppft": (LGFT - t["oppFT"]) * .2, "luck": t["luck"] * 12}
        return sum(parts.values()), parts

    def luck_wins(self, tid):
        t = self.T[tid]
        return t["luck"] * (t["w"] + t["l"])

    def rec(self, tid):
        t = self.T[tid]
        return f'{t["w"]}-{t["l"]}'


def ordinal(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def pick_fraud(X, n=5):
    """AP-ranked teams with elevated Fraud Index that CBBQuant also ranks below the AP (most interesting)."""
    c = [(X.fraud(t)[0], t) for t in X.AP if X.T[t]["rank0"] > X.AP[t]["rank"]]
    return [t for f, t in sorted(c, reverse=True) if f >= 4][:n]


def pick_market(X, n=5, avoid=()):
    rows = []
    for tid, t in X.T.items():
        if tid in avoid or t["rank0"] > 25:
            continue
        a = X.AP.get(tid)
        diff = (a["rank"] - t["rank0"]) if a else 26 - t["rank0"]       # unranked counts as AP 26 for ordering only
        if diff >= 7:
            rows.append((diff, tid, bool(a)))
    out, nr = [], 0
    for d, t, ranked in sorted(rows, reverse=True):
        if not ranked:
            if nr >= 2:
                continue                                                 # keep it mostly about ranked teams the poll undersells
            nr += 1
        out.append(t)
    return out[:n]


def pick_stock(X, avoid=()):
    buy, sell = [], []
    for tid, t in X.T.items():
        if tid in avoid:
            continue
        f, _ = X.fraud(tid)
        move = (t.get("prevRank") or t["rank0"]) - t["rank0"]
        if t["rank0"] <= 40 and f <= -2.5:                                # results understate the team
            buy.append((-f + max(0, move) * .15 + (4 if tid in X.AP and X.AP[tid]["rank"] > t["rank0"] + 5 else 0), tid))
        a = X.AP.get(tid)
        if a and t["rank0"] - a["rank"] >= 10:                            # poll far ahead of the numbers
            sell.append(((t["rank0"] - a["rank"]) * .3 + max(0, f) - min(0, t["form"]) * .1, tid))
    return [t for s, t in sorted(buy, reverse=True)][:3], [t for s, t in sorted(sell, reverse=True)][:3]


def champions_bar():
    h = json.load(open(os.path.join(ROOT, "history.json")))
    rows = [dict(zip(h["cols"], r)) for r in h["rows"]]
    ch = [r for r in rows if r["rd"] == 6]
    return {"n": len(ch), "first": min(r["y"] for r in ch), "last": max(r["y"] for r in ch),
            "top25": sum(1 for r in ch if r["rkO"] <= 25 and r["rkD"] <= 25), "top40": sum(1 for r in ch if r["rkO"] <= 40 and r["rkD"] <= 40)}


def pick_contenders(X, avoid=()):
    tier = sorted([t for t in X.AP if X.AP[t]["rank"] <= 12 and t not in avoid], key=lambda t: X.AP[t]["rank"])
    con = [t for t in tier if X.rkO[t] <= 25 and X.rkD[t] <= 25][:3]
    pre = sorted([t for t in tier if X.rkO[t] > 40 or X.rkD[t] > 40], key=lambda t: X.AP[t]["rank"])[:3]
    return con, pre


# ------------------------------------------------------------------ rendering
CSS = DL.COVER_CSS + f"""
.kick{{position:absolute;display:flex;align-items:center;gap:14px;font-family:DMSans;font-weight:800;letter-spacing:6px;color:#fff}}
.kick i{{display:block;width:44px;height:8px;background:var(--a)}}
.big{{position:absolute;font-family:Anton;color:#fff;line-height:.9;text-transform:uppercase;text-shadow:0 10px 40px rgba(0,0,0,.55)}}
.big .a{{color:var(--a)}}
.logos{{position:absolute;display:flex;justify-content:center;align-items:center;flex-wrap:wrap}}
.chip{{display:inline-flex;flex-direction:column;padding:18px 26px;border-radius:14px;background:rgba(255,255,255,.07);border:1px solid rgba(255,255,255,.12);min-width:150px}}
.chip .k{{font-family:DMSans;font-weight:800;font-size:17px;letter-spacing:4px;color:#9aa0a8}}
.chip .v{{font-family:Anton;font-size:76px;line-height:1;color:#fff;margin-top:6px}}
.chip.hot{{background:color-mix(in srgb,var(--a) 22%,transparent);border-color:var(--a)}}
.chip.hot .v{{color:#fff}}
.why{{font-family:DMSans;font-weight:600;color:#e6e8eb;line-height:1.3}}
.why li{{list-style:none;position:relative;padding-left:40px;margin-bottom:26px}}
.why li::before{{content:"";position:absolute;left:0;top:20px;width:20px;height:8px;background:var(--a)}}
.row{{display:flex;align-items:center;gap:26px;padding:22px 0;border-bottom:1px solid rgba(255,255,255,.12)}}
.row .nm{{font-family:Anton;font-size:56px;color:#fff;line-height:1;text-transform:uppercase}}
.row .sub{{font-family:DMSans;font-weight:700;font-size:20px;color:#c9ccd0;margin-top:8px;letter-spacing:.3px}}
.row .num{{font-family:Anton;font-size:44px;color:var(--a);min-width:64px}}
.arrow{{font-family:Anton;font-size:70px;line-height:1}}
.tex{{position:absolute;inset:0;opacity:.5}}
"""


def bg(colors, accent):
    g = [f"radial-gradient(60% 45% at {15 + 70 * i / max(1, len(colors) - 1):.0f}% 30%,{C._rgba(c, .28)},transparent 70%)" for i, c in enumerate(colors[:5])]
    g.append(f"radial-gradient(70% 50% at 50% 110%,{C._rgba(accent, .25)},transparent 70%)")
    g.append("linear-gradient(180deg,#14161b,#08090c 80%)")
    return f'<div class="bgp" style="background:{",".join(g)}"></div>'


def stock_texture(w, h):
    import random
    rnd = random.Random(7)
    x, y, out = 40, h * .55, []
    for i in range(30):
        o = y; y = max(h * .25, min(h * .8, y + rnd.uniform(-40, 34))); hi, lo = min(o, y) - rnd.uniform(5, 30), max(o, y) + rnd.uniform(5, 30)
        col = GREEN if y < o else RED
        out.append(f'<line x1="{x + 9}" x2="{x + 9}" y1="{hi:.0f}" y2="{lo:.0f}" stroke="{col}" stroke-width="2" opacity=".35"/>'
                   f'<rect x="{x}" y="{min(o, y):.0f}" width="18" height="{max(4, abs(o - y)):.0f}" fill="{col}" opacity=".28"/>')
        x += 34
    grid = "".join(f'<line x1="0" x2="{w}" y1="{yy}" y2="{yy}" stroke="rgba(255,255,255,.05)"/>' for yy in range(120, h, 90))
    return f'<svg class="tex" viewBox="0 0 {w} {h}" width="{w}" height="{h}">{grid}{"".join(out)}</svg>'


def brand(top, pad=54, right=None):
    q = C.b64(os.path.join(ROOT, "assets", "q-192.png"), "image/png")
    r = f'<div style="position:absolute;right:{pad}px;top:{top + 12}px;font-family:DMSans;font-weight:800;font-size:16px;letter-spacing:5px;color:rgba(255,255,255,.7)">{C.esc(right)}</div>' if right else ""
    return f'<div class="brand" style="left:{pad}px;top:{top}px"><img src="{q}"><span>CBB<i>QUANT</i></span></div>{r}'


def foot(label, extra=""):
    return (f'<div class="foot" style="left:54px;right:54px;bottom:30px"><div class="u" style="font-size:22px">CBBQUANT<i>.COM</i></div>'
            f'<div class="d" style="font-size:15px">{C.esc(extra or label.upper())}</div></div>')


def cover(X, kicker, lines, accent, tids, label, sub, swipe="SWIPE", texture=""):
    w, h = 1080, 1350
    D = X.D
    n = len(tids)
    per = n if n <= 3 else 3                                   # rows of three: wordmarks and crests both fit
    sz = 250 if n <= 3 else 190
    cell = 1000 // per
    marks = "".join(f'<div style="width:{cell}px;height:{sz + 40}px;display:grid;place-items:center;overflow:hidden">{DL._mark(D.team(t), D, sz)}</div>' for t in tids)
    title = "<br>".join(f'<span class="{"a" if i == len(lines) - 1 else ""}">{C.esc(s)}</span>' for i, s in enumerate(lines))
    fs = min(150, min(C.fit(s, 960, k=.43, cap=150) for s in lines))
    body = (f'{bg([D.team(t).get("color") for t in tids], accent)}{texture}'
            f'{brand(40, right=label.upper())}'
            f'<div class="kick" style="left:54px;top:132px;font-size:22px;--a:{accent}"><i></i>{C.esc(kicker)}</div>'
            f'<div class="big" style="left:50px;right:50px;top:186px;font-size:{fs}px;--a:{accent}">{title}</div>'
            f'<div class="logos" style="left:30px;right:30px;top:{186 + int(fs * .9 * len(lines)) + 50}px">{marks}</div>'
            f'<div style="position:absolute;left:54px;right:54px;bottom:150px;font-family:DMSans;font-weight:700;font-size:26px;color:#c9ccd0;line-height:1.35">{C.esc(sub)}</div>'
            f'<div class="swipe" style="bottom:86px;font-size:20px">{C.esc(swipe)} {DL.ARROW}</div>'
            f'{foot(label)}')
    return C.page(body, CSS.replace("var(--a)", accent), "#08090c", w, h)


def team_slide(X, tid, accent, label, kicker, chips, bullets, num=None):
    D = X.D
    t = D.team(tid)
    chip_html = "".join(f'<div class="chip{" hot" if hot else ""}"><span class="k">{C.esc(k)}</span><span class="v">{C.esc(v)}</span></div>' for k, v, hot in chips)
    lis = "".join(f"<li>{C.esc(b)}</li>" for b in bullets)
    nm = t["name"].upper()
    wm = DL._mark(t, D, 560)
    body = (f'{bg([t.get("color"), t.get("color")], accent)}'
            f'<div style="position:absolute;right:-90px;bottom:-60px;opacity:.07;filter:grayscale(.3)">{wm}</div>'
            f'{brand(40, right=kicker)}'
            f'<div style="position:absolute;left:54px;top:140px;display:flex;align-items:center;gap:30px">'
            f'{DL._mark(t, D, 340)}<div>{f"""<div style="font-family:Anton;font-size:40px;color:{accent}">NO. {num}</div>""" if num else ""}'
            f'<div class="big" style="position:static;white-space:nowrap;font-size:{C.fit(nm, 470, k=.5, cap=104)}px">{C.esc(nm)}</div>'
            f'<div style="font-family:DMSans;font-weight:800;font-size:20px;letter-spacing:4px;color:#c9ccd0;margin-top:10px">{C.esc(X.rec(tid))} · {C.esc(t.get("conf") or "")}</div></div></div>'
            f'<div style="position:absolute;left:54px;right:54px;top:560px;display:flex;gap:18px;flex-wrap:wrap">{chip_html}</div>'
            f'<ul class="why" style="position:absolute;left:54px;right:54px;top:830px;font-size:40px">{lis}</ul>'
            f'{foot(label)}')
    return C.page(body, CSS.replace("var(--a)", accent), "#08090c", 1080, 1350)


def trio_slide(X, tids, accent, label, kicker, head, rows, arrow=None, texture=""):
    D = X.D
    out = ""
    for tid, (sub, chips) in zip(tids, rows):
        t = D.team(tid)
        ch = "".join(f'<div class="chip" style="min-width:0;padding:8px 14px"><span class="k" style="font-size:13px">{C.esc(k)}</span><span class="v" style="font-size:36px">{C.esc(v)}</span></div>' for k, v in chips)
        ar = f'<div class="arrow" style="color:{accent}">{arrow}</div>' if arrow else ""
        out += (f'<div class="row">{DL._mark(t, D, 170)}<div style="flex:1;min-width:0"><div style="display:flex;align-items:center;gap:16px">'
                f'<div class="nm" style="font-size:{C.fit(t["name"].upper(), 520, k=.45, cap=60)}px">{C.esc(t["name"].upper())}</div>{ar}</div>'
                f'<div class="sub">{C.esc(sub)}</div><div style="display:flex;gap:10px;margin-top:12px">{ch}</div></div></div>')
    body = (f'{bg([D.team(t).get("color") for t in tids], accent)}{texture}'
            f'{brand(40, right=kicker)}'
            f'<div class="big" style="left:54px;top:118px;font-size:120px;color:{accent}">{C.esc(head)}</div>'
            f'<div style="position:absolute;left:54px;right:54px;top:250px">{out}</div>'
            f'{foot(label)}')
    return C.page(body, CSS.replace("var(--a)", accent), "#08090c", 1080, 1350)


def statement(accent, label, kicker, title, paras, texture=""):
    ps = "".join(f'<p style="margin-bottom:22px">{C.esc(p)}</p>' for p in paras)
    fs = min(C.fit(s, 960, k=.43, cap=130) for s in title)
    body = (f'{bg(["#333333", "#222222"], accent)}{texture}{brand(40, right=kicker)}'
            f'<div class="big" style="left:50px;right:50px;top:170px;font-size:{fs}px">{"<br>".join(C.esc(s) for s in title)}</div>'
            f'<div style="position:absolute;left:54px;right:54px;top:{170 + int(fs * .9 * len(title)) + 60}px;padding:34px 36px;border-left:8px solid {accent};background:rgba(255,255,255,.05);'
            f'font-family:DMSans;font-weight:600;font-size:29px;line-height:1.4;color:#e6e8eb">{ps}</div>'
            f'{foot(label)}')
    return C.page(body, CSS, "#08090c", 1080, 1350)


def logo_box(D, tid, w, h):
    """Team logo trimmed to its artwork and fitted, centred, inside a fixed w x h box (same visual weight for crests
    and wordmarks; no stray padding pushing a mark off-centre). Metallic depth as everywhere else."""
    import io, base64
    from PIL import Image
    e = D.M.get(tid) or {}
    f = os.path.join(ROOT, "assets", "logos", f"{tid}-256.png")
    if e.get("status") != "ok" or not os.path.exists(f):
        return DL._mark(D.team(tid), D, min(w, h))
    im = Image.open(f).convert("RGBA"); im = im.crop(im.getchannel("A").getbbox())
    b = io.BytesIO(); im.save(b, "PNG")
    rim = " rim" if (e.get("contrast") or 9) < 4 else ""
    return (f'<span class="lg{rim}" style="width:{w}px;height:{h}px;display:grid;place-items:center">'
            f'<img src="data:image/png;base64,{base64.b64encode(b.getvalue()).decode()}" style="max-width:{w}px;max-height:{h}px;width:auto;height:auto"></span>')


def fit_logo(tid, size, box_w):
    """Mark size so wide wordmarks fit the same box as crests (_mark0 widens wordmarks up to 1.45x)."""
    ar = DL._logo_aspect(tid)
    return size if ar <= 1.5 else int(min(size, box_w / min(1.45, .75 * ar)))


def player_rows(D, P, accent, start, rh=150, logo=96, label=None):
    """Ranking rows on a fixed grid: rank | logo box | name + bio | rating, every cell vertically centred,
    logos fitted inside the same box whatever their shape."""
    out = ""
    rkw = 150 if label and any(C._move(p, label) for p in P) else 96     # room for a badge only when there is one
    for p in P:
        t = D.team(p["t"])
        nm = p["n"].upper()
        out += (f'<div style="display:grid;grid-template-columns:{rkw}px {logo + 54}px 1fr 150px;align-items:center;height:{rh}px;border-bottom:1px solid rgba(255,255,255,.12)">'
                f'<div style="font-family:Anton;font-size:72px;line-height:1;color:{accent};white-space:nowrap">{p["rk"]}'
                f'{C._move(p, label, 16).replace("margin-left:12px", "margin-left:6px") if label else ""}</div>'
                f'<div style="width:{logo + 30}px;height:{logo}px;display:grid;place-items:center">{logo_box(D, t["id"], logo + 24, logo - 10)}</div>'
                f'<div style="min-width:0;padding-left:8px"><div style="font-family:Anton;font-size:{C.fit(nm, 520, k=.47, cap=56)}px;line-height:1;color:#fff;white-space:nowrap">{C.esc(nm)}</div>'
                f'<div style="font-family:DMSans;font-weight:700;font-size:21px;color:#c9ccd0;margin-top:10px;letter-spacing:.3px;white-space:nowrap">{C.esc(t["name"])} · {C.esc(p.get("y") or "")} · {C.esc(p.get("ht") or "")} · {p["ppg"]:.1f} PPG</div></div>'
                f'<div style="text-align:right"><div style="font-family:DMSans;font-weight:800;font-size:15px;letter-spacing:4px;color:#9aa0a8">PTAR</div>'
                f'<div style="font-family:Anton;font-size:64px;color:#fff;line-height:1">{p["ptar"]:.1f}</div></div></div>')
    return out


def players_slide1(D, P, label, accent):
    p1 = P[0]
    t1 = D.team(p1["t"])
    ph = os.path.join(HERE, "photos", f'{str(p1["pid"]).split(":")[-1]}.png')
    hero = ""
    if DL.photo_ok(p1["pid"]) and os.path.exists(ph):
        hero = f'<img src="{C.b64(ph, "image/png")}" style="position:absolute;right:-20px;top:70px;height:620px;object-fit:contain;filter:drop-shadow(0 20px 40px rgba(0,0,0,.6))">'
    nm = p1["n"].upper()
    body = (f'{bg([t1.get("color"), t1.get("color"), "#222222"], accent)}{hero}'
            f'{brand(40, right="FRIDAY EDITION")}'
            f'<div class="kick" style="left:54px;top:126px;font-size:20px;--a:{accent}"><i></i>CBBQUANT PLAYER POWER RANKINGS</div>'
            f'<div style="position:absolute;left:54px;top:180px;font-family:Anton;font-size:150px;color:{accent};line-height:.9">NO. 1</div>'
            f'<div class="big" style="left:54px;top:330px;font-size:{C.fit(nm.split(" ", 1)[-1], 560, k=.45, cap=120)}px;max-width:620px">{C.esc(nm)}</div>'
            f'<div style="position:absolute;left:54px;top:{560}px;display:flex;align-items:center;gap:18px">{DL._mark(t1, D, 90)}'
            f'<div><div style="font-family:DMSans;font-weight:800;font-size:22px;letter-spacing:4px;color:#fff">{C.esc(t1["name"].upper())}</div>'
            f'<div style="font-family:DMSans;font-weight:700;font-size:20px;color:#c9ccd0;margin-top:6px">PTAR {p1["ptar"]:.1f} · {p1["ppg"]:.1f} PPG · {p1["rpg"]:.1f} RPG</div></div></div>'
            f'<div style="position:absolute;left:54px;right:54px;top:700px">{player_rows(D, P[1:5], accent, 2)}</div>'
            f'{foot(label, "SWIPE FOR 6–10")}')
    return C.page(body, CSS.replace("var(--a)", accent), "#08090c", 1080, 1350)


def players_slide2(D, P, label, accent):
    body = (f'{bg([D.team(p["t"]).get("color") for p in P], accent)}{brand(40, right="FRIDAY EDITION")}'
            f'<div class="kick" style="left:54px;top:126px;font-size:20px;--a:{accent}"><i></i>CBBQUANT PLAYER POWER RANKINGS</div>'
            f'<div class="big" style="left:54px;top:170px;font-size:120px;color:{accent}">6–10</div>'
            f'<div style="position:absolute;left:54px;right:54px;top:330px;border-top:1px solid rgba(255,255,255,.12)">{player_rows(D, P, accent, 6, rh=186, logo=112, label=label)}</div>'
            + (f'<div style="position:absolute;left:0;right:0;bottom:34px;text-align:center;font-family:DMSans;font-weight:800;font-size:13px;letter-spacing:3px;color:#9aa0a8">'
               f'<span style="color:#2fd27a">&#9650;</span><span style="color:#ff4d4d">&#9660;</span> CHANGE VS. LAST WEEK</div>' if any(C._move(p, label) for p in P) else "")
            + f'{foot(label)}')
    return C.page(body, CSS.replace("var(--a)", accent), "#08090c", 1080, 1350)


# ------------------------------------------------------------------ series builders: (slides html, teams, caption text, facts extras, cta)
def build_fraud(X, label):
    tids = pick_fraud(X)
    A = "#ff3b30"
    slides = [cover(X, "THE LUCK INDEX", ["WHICH RANKED", "TEAMS ARE", "RIDING LUCK?"], A, tids, label,
                    "Five AP Top 25 teams whose results lean hardest on things that rarely last.")]
    names = {"shooting": "Hot shooting vs. expectation", "opp3": "Opponents missing threes", "oppft": "Opponents missing free throws", "luck": "Close-game luck"}
    for t in tids:
        f, parts = X.fraud(t)
        tt = X.T[t]
        b = []
        for k, v in sorted(parts.items(), key=lambda kv: -kv[1])[:2]:
            if v <= 0:
                continue
            if k == "opp3":
                b.append(f"Opponents shoot {tt['opp3P']:.1f}% from three (D-I baseline {LG3:.0f}%): +{v:.1f}")
            elif k == "shooting":
                b.append(f"eFG% {tt['eFG']:.1f} vs. {tt['xEFG']:.1f} expected: +{v:.1f}")
            elif k == "oppft":
                b.append(f"Opponents shoot {tt['oppFT']:.1f}% at the line (baseline {LGFT}%): +{v:.1f}")
            else:
                b.append(f"{X.luck_wins(t):+.1f} wins vs. what their efficiency projects: +{v:.1f}")
        weak = min(X.rkO[t], X.rkD[t]) and (("Offense", X.rkO[t]) if X.rkO[t] > X.rkD[t] else ("Defense", X.rkD[t]))
        if weak[1] > 30:
            b.append(f"{weak[0]} ranks {ordinal(weak[1])} nationally in adjusted efficiency")
        slides.append(team_slide(X, t, A, label, "THE LUCK INDEX",
                                 [("AP POLL", f"#{X.AP[t]['rank']}", False), ("CBBQUANT", f"#{X.T[t]['rank0']}", False), ("LUCK INDEX", f"{f:+.1f}", True)], b))
    slides.append(statement(A, label, "THE LUCK INDEX", ["WHO'S THE MOST", "OVERVALUED TEAM IN", "COLLEGE HOOPS?"],
                            ["The Luck Index adds up how much of a team's results come from things that usually don't hold: shooting above expectation, opponents missing threes and free throws, and close-game luck. Above +2.5 means the results are running ahead of the numbers.",
                             "It measures potential overvaluation on the court. It says nothing about anyone's conduct."]))
    cap = ("The Luck Index: which ranked teams are riding luck?\n\n" +
           "\n".join(f"{X.D.team(t)['name']}: AP #{X.AP[t]['rank']}, CBBQuant #{X.T[t]['rank0']}, Luck Index {X.fraud(t)[0]:+.1f}" for t in tids) +
           "\n\nThe Luck Index measures how much of a team's record rests on shooting luck, opponents' misses and close-game luck. Potential overvaluation, not misconduct.")
    return slides, tids, cap, "Who's the most overvalued team in college basketball?", "rankings_wrong"


def build_market(X, label, avoid=()):
    tids = pick_market(X, avoid=avoid)
    A = C.ORANGE
    slides = [cover(X, "THE MARKET IS WRONG", ["THE AP POLL IS", "SLEEPING ON", "THESE TEAMS."], A, tids, label,
                    "Five teams CBBQuant ranks well above the AP Top 25.")]
    for t in tids:
        tt = X.T[t]
        a = X.AP.get(t)
        diff = f"+{a['rank'] - tt['rank0']}" if a else "UNRANKED"
        b = [f"Adjusted offense {ordinal(X.rkO[t])}, defense {ordinal(X.rkD[t])} nationally",
             f"CBBQuant rating (TAR): {tt['tar0']:+.1f}, #{tt['rank0']} of {X.N} teams"]
        lw = X.luck_wins(t)
        if lw <= -1:
            b.append(f"Record is {abs(lw):.1f} wins worse than its efficiency projects")
        elif tt["form"] >= 5:
            b.append(f"Last three games: {tt['form']:+.1f} net points per 100 possessions above its season level")
        slides.append(team_slide(X, t, A, label, "THE MARKET IS WRONG",
                                 [("AP POLL", f"#{a['rank']}" if a else "NR", False), ("CBBQUANT", f"#{tt['rank0']}", True), ("GAP", diff, False)], b))
    cap = ("The AP poll is sleeping on these teams.\n\n" +
           "\n".join(f"{X.D.team(t)['name']}: CBBQuant #{X.T[t]['rank0']} · AP {('#' + str(X.AP[t]['rank'])) if t in X.AP else 'unranked'}" for t in tids) +
           f"\n\nAP rankings: {X.ap_meta.get('poll')}, {X.ap_meta.get('week')}. CBBQuant rankings: True Adjusted Rating.")
    return slides, tids, cap, "Which team is the AP most wrong about?", "ranked_higher"


def build_stock(X, label, avoid=()):
    buy, sell = pick_stock(X, avoid)
    tex = stock_texture(1080, 1350)
    def row(t, side):
        tt = X.T[t]
        a = X.AP.get(t)
        f, _ = X.fraud(t)
        if side == "buy":
            lw = X.luck_wins(t)
            mv = (tt.get("prevRank") or tt["rank0"]) - tt["rank0"]
            sub = (f"{abs(lw):.1f} wins below its efficiency" if lw <= -.8 else f"Up {mv} spots since yesterday's ratings" if mv >= 5 else "Underlying numbers better than results")
        else:
            sub = (f"AP #{a['rank']} but CBBQuant #{tt['rank0']}" + (f" · offense {ordinal(X.rkO[t])}" if X.rkO[t] > 40 else f" · defense {ordinal(X.rkD[t])}" if X.rkD[t] > 40 else ""))
        return (sub, [("CBBQUANT", f"#{tt['rank0']}"), ("AP", f"#{a['rank']}" if a else "NR"), ("LUCK IDX", f"{f:+.1f}")])
    slides = [cover(X, "THE CBBQUANT STOCK EXCHANGE", ["BUY", "OR SELL?"], GREEN, buy + sell, label,
                    "Three teams to buy, three to sell, by the numbers under the record.", texture=tex),
              trio_slide(X, buy, GREEN, label, "STOCK EXCHANGE", "BUY ▲", [row(t, "buy") for t in buy], arrow="▲", texture=tex),
              trio_slide(X, sell, RED, label, "STOCK EXCHANGE", "SELL ▼", [row(t, "sell") for t in sell], arrow="▼", texture=tex),
              statement(GREEN, label, "STOCK EXCHANGE", ["WHOSE STOCK", "ARE YOU BUYING?"],
                        ["BUY: teams whose shooting, opponents' misses and close-game luck have run against them (a negative Luck Index), so results should catch up to the numbers.",
                         "SELL: teams the AP ranks at least 10 spots higher than CBBQuant does. Ratings are a metaphor for team strength, not financial advice."], texture=tex)]
    cap = ("The CBBQuant Stock Exchange: buy or sell?\n\nBUY: " + ", ".join(X.D.team(t)["name"] for t in buy) +
           "\nSELL: " + ", ".join(X.D.team(t)["name"] for t in sell) +
           "\n\nBuys have a negative Luck Index (results trail the underlying numbers). Sells sit 10+ spots higher in the AP poll than in CBBQuant's ratings.")
    return slides, buy + sell, cap, "Whose stock are you buying?", "send_fan"


def build_contenders(X, label, avoid=()):
    con, pre = pick_contenders(X, avoid)
    bar = champions_bar()
    def row(t, good):
        return ((f"AP #{X.AP[t]['rank']} · {X.rec(t)} · CBBQuant #{X.T[t]['rank0']}"),
                [("OFFENSE", ordinal(X.rkO[t])), ("DEFENSE", ordinal(X.rkD[t]))])
    slides = [cover(X, "CONTENDERS OR PRETENDERS?", ["CONTENDERS", "OR PRETENDERS?"], GOLD, con + pre, label,
                    f"{bar['top40']} of the last {bar['n']} national champions ranked top 40 in both adjusted offense and defense. Who passes the test?"),
              trio_slide(X, con, GOLD, label, "CONTENDERS OR PRETENDERS?", "CONTENDERS", [row(t, True) for t in con]),
              trio_slide(X, pre, RED, label, "CONTENDERS OR PRETENDERS?", "PRETENDERS?", [row(t, False) for t in pre]),
              statement(GOLD, label, "CONTENDERS OR PRETENDERS?", ["THE CHAMPIONSHIP", "BAR"],
                        [f"Since {bar['first']}, {bar['top25']} of {bar['n']} national champions ranked top 25 nationally in both adjusted offense and adjusted defense, and {bar['top40']} of {bar['n']} ranked top 40 in both.",
                         "Contenders clear the top-25 bar today. Pretenders sit in the AP's top 12 with at least one side of the ball outside the top 40."])]
    cap = (f"Contenders or pretenders?\n\nContenders (top 25 in adjusted offense and defense): " + ", ".join(X.D.team(t)["name"] for t in con) +
           "\nPretenders? (AP top 12, one side outside the top 40): " + ", ".join(f"{X.D.team(t)['name']} ({'offense ' + ordinal(X.rkO[t]) if X.rkO[t] > 40 else 'defense ' + ordinal(X.rkD[t])})" for t in pre) +
           f"\n\n{bar['top40']} of the last {bar['n']} champions were top 40 in both.")
    return slides, con + pre, cap, "Who's the biggest pretender in the AP top 12?", "save_gameday"


def build_players(X, label):
    D = X.D
    P = sorted((p for p in D.players if p.get("rk")), key=lambda p: p["rk"])[:10]
    A = C.ORANGE
    first = players_slide1(D, P[:5], label, A)
    if all(DL.photo_ok(p["pid"]) for p in P[:5]):          # every top-5 photo approved: the photo-led Featured Five
        import render as R
        top, *_ = R.load(5)
        if [str(x["pid"]) for x in top] == [str(p["pid"]) for p in P[:5]]:
            first = C.featured_five(top, label)
    slides = [first, players_slide2(D, P[5:10], label, A)]
    cap = ("CBBQuant Player Power Rankings: Friday edition.\n\n" +
           "\n".join(f"{p['rk']}. {p['n']} ({D.team(p['t'])['name']}) · PTAR {p['ptar']:.1f}" for p in P) +
           "\n\nPTAR is CBBQuant's proprietary player rating.")
    return slides, [], cap, "Who should be ranked higher?", "ranked_higher", [p["pid"] for p in P[:5]]


SERIES = {"fraud": ("THE LUCK INDEX", build_fraud, "#TheLuckIndex"), "market": ("THE MARKET IS WRONG", build_market, "#APPoll"),
          "stock": ("THE CBBQUANT STOCK EXCHANGE", build_stock, "#BuyOrSell"), "contenders": ("CONTENDERS OR PRETENDERS", build_contenders, "#MarchMadness"),
          "players": ("PLAYER POWER RANKINGS", build_players, "#PlayerRankings")}


def package(date, key, at_ct, avoid=(), preview=None):
    import shutil, glob
    X = Ctx(date)
    label = dt.date.fromisoformat(date).strftime("%B %-d, %Y")
    series, fn, tag = SERIES[key]
    res = fn(X, label) if key in ("fraud", "players") else fn(X, label, avoid)
    slides, tids, cap, ask, cta = res[:5]
    top5 = res[5] if len(res) > 5 else None
    name = E.slug(series + ("-friday-edition" if key == "players" else "") + "-" + date)
    out = os.path.join(preview or DL.POSTS, date, name)
    os.makedirs(out, exist_ok=True)
    for f in glob.glob(os.path.join(out, "*.png")):
        os.remove(f)
    names = []
    for i, hh in enumerate(slides, 1):
        DL.shoot(hh, os.path.join(out, f"post-{i}.png")); names.append(f"post-{i}.png")
    sw, sh_ = DL.SIZES["story"]
    for i, n in enumerate(names, 1):
        DL.shoot(DL.framed(os.path.join(out, n), "story"), os.path.join(out, f"story-{i}.png"), sw, sh_)
    xw, xh = DL.SIZES["x"]
    DL.shoot(DL.framed(os.path.join(out, names[0]), "x"), os.path.join(out, "x.png"), xw, xh)
    close = {"cta": cta, "text": CL.CTAS[cta][1], "icon": CL.CTAS[cta][0]}
    n = f"post-{len(names) + 1}.png"
    DL.shoot(CL.render(cta, "feed", series), os.path.join(out, n))
    DL.shoot(CL.render(cta, "story", series), os.path.join(out, f"story-{len(names) + 1}.png"), sw, sh_)
    names.append(n)
    tags = " ".join(dict.fromkeys([E.team_tag(X.D.team(t)) for t in tids[:4]] + [tag, "#CollegeBasketball", "#CBB", "#CBBQuant"]))
    caption = f"{cap}\n\nCBBQuant · Beyond the Box Score · cbbquant.com\n\n{ask}\n\n{tags}\n"
    open(os.path.join(out, "caption.txt"), "w").write(caption)
    d = dt.date.fromisoformat(date)
    hh, mm = map(int, at_ct.split(":"))
    pub = dt.datetime.combine(d, dt.time(hh, mm), CT).astimezone(UTC)
    facts = {"teams": {t: {"name": X.D.team(t).get("name"), "rank0": X.T[t].get("rank0")} for t in tids}}
    if top5:
        facts["top5"] = top5
    meta = {"id": f"{date}/{name}", "date": date, "series": series, "kind": "feature", "teams": tids, "why": f"special: {key}",
            "score": 90, "slides": names, "story": [f"story-{i}.png" for i in range(1, len(names) + 1)], "tipoff_utc": None,
            "publish_at": pub.isoformat(), "stale_after": dt.datetime.combine(d, dt.time(23, 55), CT).astimezone(UTC).isoformat(),
            "validate": False, "sha256": DL.slides_sha(out, names), "status": "scheduled", "facts": facts, "closing": close, "special": key}
    json.dump(meta, open(os.path.join(out, "post.json"), "w"), indent=1)
    for f in glob.glob(os.path.join(out, "*.html")):
        os.remove(f)
    return meta


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    b = sp.add_parser("build"); b.add_argument("--date", required=True); b.add_argument("--series", required=True, choices=list(SERIES))
    b.add_argument("--at", required=True, help="publish time, CT, HH:MM"); b.add_argument("--avoid", default=""); b.add_argument("--preview")
    a = ap.parse_args()
    m = package(a.date, a.series, a.at, [x for x in a.avoid.split(",") if x], a.preview)
    print(json.dumps({k: m[k] for k in ("id", "teams", "publish_at", "slides")}))
