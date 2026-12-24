#!/usr/bin/env python3
"""Seasonal editorial specials (Christmas, New Year's, Selection Sunday, ...): one-off holiday carousels with their own
art direction, built only from the live model file. Each builder returns (slides_html[], facts, caption_lines, x_line).

    python3 social/player-index/seasonal.py preview --kind christmas --date 2026-12-24 --out /tmp/xmas

Packaging, scheduling and the fact check are the same as every other post (see editorial_engine.package()).
Every number on a slide is read from data.json at render time and frozen into post.json "facts".
"""
import argparse, datetime as dt, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import concepts as C
import daily as DL

ROOT = DL.ROOT
W, H = 1080, 1350

# Holiday palette: evergreen night, warm gold, cranberry, paper cream. No CBBQuant orange frame on purpose.
NIGHT, NIGHT2, GOLD, GOLD2, BERRY, CREAM, INK = "#0a1d16", "#04100b", "#d9b45a", "#f3dc9b", "#b3283a", "#f4ecdc", "#1d2a22"

# Recognizable programs for the cover garland (only marks approved in the logo manifest are used).
GARLAND = ["kentucky", "duke", "kansas", "north-carolina", "uconn", "gonzaga", "indiana", "houston", "illinois", "ucla", "villanova", "arizona"]

SNOW = ("radial-gradient(2.4px 2.4px at 8% 12%,rgba(255,255,255,.85),transparent 60%),"
        "radial-gradient(1.6px 1.6px at 22% 38%,rgba(255,255,255,.7),transparent 60%),"
        "radial-gradient(2px 2px at 37% 8%,rgba(255,255,255,.8),transparent 60%),"
        "radial-gradient(1.4px 1.4px at 51% 27%,rgba(255,255,255,.6),transparent 60%),"
        "radial-gradient(2.6px 2.6px at 66% 15%,rgba(255,255,255,.85),transparent 60%),"
        "radial-gradient(1.5px 1.5px at 79% 41%,rgba(255,255,255,.6),transparent 60%),"
        "radial-gradient(2.2px 2.2px at 91% 9%,rgba(255,255,255,.8),transparent 60%),"
        "radial-gradient(1.3px 1.3px at 14% 63%,rgba(255,255,255,.5),transparent 60%),"
        "radial-gradient(2px 2px at 44% 71%,rgba(255,255,255,.55),transparent 60%),"
        "radial-gradient(1.6px 1.6px at 72% 66%,rgba(255,255,255,.5),transparent 60%),"
        "radial-gradient(2.3px 2.3px at 95% 77%,rgba(255,255,255,.55),transparent 60%),"
        "radial-gradient(1.4px 1.4px at 4% 88%,rgba(255,255,255,.45),transparent 60%)")

CSS = f"""
.night{{position:absolute;inset:0;background:radial-gradient(120% 80% at 50% 0%,#123526 0%,{NIGHT} 45%,{NIGHT2} 100%)}}
.snow{{position:absolute;inset:0;background:{SNOW};background-size:540px 540px;opacity:.9}}
.snow2{{position:absolute;inset:0;background:{SNOW};background-size:330px 330px;background-position:120px 60px;opacity:.45}}
.kick{{font-family:DMSans;font-weight:800;letter-spacing:7px;color:{GOLD};font-size:20px}}
.script{{font-family:Cardo;font-style:italic;color:{GOLD2}}}
.hl{{font-family:Anton;color:#fff;line-height:.92;text-transform:uppercase}}
.body{{font-family:DMSans;font-weight:600;color:#cfd8d2;line-height:1.35}}
.mark{{position:absolute;left:0;right:0;bottom:46px;text-align:center;font-family:DMSans;font-weight:800;letter-spacing:6px;font-size:17px;color:rgba(243,220,155,.75)}}
.mark i{{font-style:normal;color:rgba(255,255,255,.55)}}
.rule{{height:2px;background:linear-gradient(90deg,transparent,{GOLD},transparent)}}
.orn{{position:absolute;display:flex;flex-direction:column;align-items:center}}
.orn .str{{width:2px;background:linear-gradient(180deg,rgba(217,180,90,.15),{GOLD})}}
.orn .cap{{width:30px;height:20px;border-radius:5px 5px 3px 3px;background:linear-gradient(180deg,{GOLD2},#9c7a2e);box-shadow:0 2px 4px rgba(0,0,0,.5)}}
.orn .ball{{border-radius:50%;display:grid;place-items:center;margin-top:-3px;
  background:radial-gradient(circle at 34% 28%,#ffffff 0%,#f6f0e2 18%,#e3d6b8 55%,#b9a47a 100%);
  box-shadow:inset -10px -14px 24px rgba(80,60,20,.35),inset 6px 8px 14px rgba(255,255,255,.6),0 18px 30px rgba(0,0,0,.55)}}
.card{{background:rgba(255,255,255,.04);border:1px solid rgba(217,180,90,.35);border-radius:22px}}
.paper{{position:absolute;inset:0;background:radial-gradient(130% 90% at 50% 10%,#fbf5e9 0%,{CREAM} 55%,#e6dac2 100%)}}
.tag{{position:relative;background:{CREAM};border-radius:14px 14px 14px 14px;color:{INK};box-shadow:0 16px 30px rgba(0,0,0,.45)}}
.tag::before{{content:"";position:absolute;left:34px;top:26px;width:16px;height:16px;border-radius:50%;background:{NIGHT};box-shadow:inset 0 0 0 3px {GOLD}}}
"""


def _team(D, tid):
    return D.team(tid)


def _ord(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def _ranks(D):
    T = list(D.teams.values())
    rO = {t["id"]: i + 1 for i, t in enumerate(sorted(T, key=lambda t: -t["adjO"]))}
    rD = {t["id"]: i + 1 for i, t in enumerate(sorted(T, key=lambda t: t["adjD"]))}
    rT = {t["id"]: i + 1 for i, t in enumerate(sorted(T, key=lambda t: -t["adjT"]))}
    return rO, rD, rT


def _ok_logo(D, tid):
    return (D.M.get(tid) or {}).get("status") == "ok"


def christmas_facts(D):
    T = list(D.teams.values())
    rO, rD, rT = _ranks(D)
    unbeaten = sorted([t for t in T if t["l"] == 0 and t["w"] >= 8], key=lambda t: t["rank0"])
    top = sorted(T, key=lambda t: t["rank0"])[:12]
    bestO = max(T, key=lambda t: t["adjO"])
    bestD = min(T, key=lambda t: t["adjD"])
    fast = max(T, key=lambda t: t["adjT"])
    # biggest TAR-rank climb among today's top 25, measured from each team's first archived rank this season
    climbs = []
    for t in T:
        h = t.get("hist") or []
        if t["rank0"] <= 25 and h:
            climbs.append((h[0][1] - t["rank0"], t, h[0][0], h[0][1]))
    climb = max(climbs, key=lambda x: x[0]) if climbs else None
    f = {
        "as_of": D.d.get("asOf"),
        "unbeaten": [{"id": t["id"], "name": _team(D, t["id"])["name"], "w": t["w"], "l": t["l"], "rank0": t["rank0"],
                      "o_rank": rO[t["id"]], "d_rank": rD[t["id"]], "tar": round(t["tar0"], 1)} for t in unbeaten],
        "top12": [{"id": t["id"], "name": _team(D, t["id"])["name"], "w": t["w"], "l": t["l"], "rank0": t["rank0"],
                   "tar": round(t["tar0"], 1)} for t in top],
        "gifts": {
            "offense": {"id": bestO["id"], "name": _team(D, bestO["id"])["name"], "value": bestO["adjO"]},
            "defense": {"id": bestD["id"], "name": _team(D, bestD["id"])["name"], "value": bestD["adjD"]},
            "pace": {"id": fast["id"], "name": _team(D, fast["id"])["name"], "value": fast["adjT"]},
        },
        "garland": [t for t in GARLAND if t in D.teams and _ok_logo(D, t)][:9],
    }
    if climb and climb[0] > 0:
        f["gifts"]["climb"] = {"id": climb[1]["id"], "name": _team(D, climb[1]["id"])["name"], "from": climb[3],
                               "to": climb[1]["rank0"], "since": climb[2]}
    return f


def _mark():
    return '<div class="mark">CBB<i>QUANT</i></div>'


def _bg():
    return '<div class="night"></div><div class="snow"></div><div class="snow2"></div>'


def slide_cover(D, f):
    g = f["garland"]
    # garland: ornaments hang from the top edge on strings of varying length (a gentle swag), sizes alternate
    n = len(g)
    xs = [90 + i * (900 / max(1, n - 1)) for i in range(n)]
    orn = ""
    for i, (tid, x) in enumerate(zip(g, xs)):
        mid = (n - 1) / 2
        sag = 1 - ((i - mid) / max(1, mid)) ** 2                     # parabola: longest strings in the middle
        size = 150 if i % 2 == 0 else 128
        strl = int(70 + 200 * sag + (34 if i % 2 else 0))
        orn += (f'<div class="orn" style="left:{x - size / 2:.0f}px;top:0;width:{size}px">'
                f'<div class="str" style="height:{strl}px"></div><div class="cap"></div>'
                f'<div class="ball" style="width:{size}px;height:{size}px">{DL.logo_box(tid, D, int(size * .62), int(size * .62), bg="#efe6d2", fill=.86)}</div></div>')
    ub = f["unbeaten"]
    words = {2: "Two", 3: "Three", 4: "Four", 5: "Five", 6: "Six"}
    no1 = f["top12"][0]
    if ub:
        lead = (f"{words.get(len(ub), len(ub))} teams are still perfect." if len(ub) > 1 else f"{ub[0]['name']} is still perfect.")
        twist = ("None of them is our No. 1." if all(u["id"] != no1["id"] for u in ub) else f"{no1['name']} is perfect and No. 1 in our ratings.")
    else:
        lead, twist = "Nobody is perfect anymore.", f"{no1['name']} is No. 1 in our ratings."
    hook = lead + " " + twist
    body = (_bg() + orn +
            f'<div style="position:absolute;left:70px;right:70px;top:560px;text-align:center">'
            f'<div class="kick">COLLEGE BASKETBALL · HOLIDAY EDITION</div>'
            f'<div class="script" style="font-size:96px;margin-top:22px;line-height:1">Merry Christmas,</div>'
            f'<div class="hl" style="font-size:150px;margin-top:6px">College Hoops</div>'
            f'<div class="rule" style="margin:34px 120px 30px"></div>'
            f'<div class="body" style="font-size:32px;color:#e9efe9">{C.esc(hook)}<br>'
            f'Here is college basketball on Christmas Eve.</div>'
            f'<div style="font-family:DMSans;font-weight:800;letter-spacing:6px;font-size:18px;color:{GOLD};margin-top:34px">SWIPE&nbsp;&nbsp;→</div>'
            f'</div>' + _mark())
    return C.page(body, CSS, NIGHT2, W, H)


def slide_unbeaten(D, f, kick="UNBEATEN ON CHRISTMAS EVE", bg=None, css=None, base=None, mark=None):
    ub = f["unbeaten"][:4]
    rows = ""
    for u in ub:
        t = _team(D, u["id"])
        rows += (f'<div class="card" style="display:flex;align-items:center;gap:30px;padding:34px 34px;margin-top:26px">'
                 f'{DL.logo_box(u["id"], D, 150, 130, bg=NIGHT)}'
                 f'<div style="flex:1;min-width:0">'
                 f'<div class="hl" style="font-size:{min(70, C.fit(t["name"].upper(), 430, k=.45))}px">{C.esc(t["name"])}</div>'
                 f'<div class="body" style="font-size:23px;margin-top:10px;color:#b9c6be">No. {u["rank0"]} in TAR · '
                 f'{_ord(u["o_rank"])} offense · {_ord(u["d_rank"])} defense</div></div>'
                 f'<div style="text-align:right"><div class="hl" style="font-size:88px;color:{GOLD2}">{u["w"]}-0</div></div></div>')
    n = len(f["unbeaten"])
    words = {2: "Two", 3: "Three", 4: "Four", 5: "Five", 6: "Six"}
    title = {0: "Nobody's perfect", 1: "The last unbeaten"}.get(n, f"{words.get(n, n)} still perfect")
    body = ((bg if bg is not None else _bg()) +
            f'<div style="position:absolute;left:64px;right:64px;top:96px">'
            f'<div class="kick" style="color:{GOLD if base is None else NY_GOLD}">{C.esc(kick)}</div>'
            f'<div class="hl" style="font-size:118px;margin-top:16px">{C.esc(title)}</div>'
            f'<div class="body" style="font-size:27px;margin-top:16px">Every Division I team without a loss, by where our ratings have them.</div>'
            f'{rows}'
            f'<div class="body" style="font-size:21px;margin-top:26px;color:#8fa298">TAR = our team rating. Ranks are schedule-adjusted, out of {len(D.teams)} D-I teams.</div>'
            f'</div>' + (mark if mark is not None else _mark()))
    return C.page(body, css or CSS, base or NIGHT2, W, H)


def slide_nice_list(D, f):
    li = ""
    for i, r in enumerate(f["top12"]):
        t = _team(D, r["id"])
        li += (f'<div style="display:flex;align-items:center;gap:22px;height:72px;border-bottom:2px dashed rgba(29,42,34,.18)">'
               f'<div style="width:62px;font-family:Anton;font-size:44px;color:{BERRY};text-align:right">{r["rank0"]}</div>'
               f'{DL.logo_box(r["id"], D, 64, 56, bg=CREAM)}'
               f'<div style="flex:1;font-family:Anton;font-size:40px;color:{INK};text-transform:uppercase;white-space:nowrap;overflow:hidden">{C.esc(t["name"])}</div>'
               f'<div style="font-family:DMSans;font-weight:700;font-size:25px;color:#5b6a60;width:96px;text-align:right">{r["w"]}-{r["l"]}</div>'
               f'<div style="font-family:Anton;font-size:36px;color:{NIGHT};width:110px;text-align:right">+{r["tar"]:.1f}</div></div>')
    body = ('<div class="paper"></div>'
            f'<div style="position:absolute;left:0;right:0;top:0;height:16px;background:repeating-linear-gradient(90deg,{BERRY} 0 40px,{CREAM} 40px 56px,#1f5e3f 56px 96px,{CREAM} 96px 112px)"></div>'
            f'<div style="position:absolute;left:70px;right:70px;top:84px">'
            f'<div style="font-family:DMSans;font-weight:800;letter-spacing:7px;font-size:20px;color:{BERRY}">CHECKED TWICE</div>'
            f'<div style="display:flex;align-items:baseline;gap:22px;margin-top:10px">'
            f'<div style="font-family:Anton;font-size:120px;line-height:.92;color:{INK}">THE NICE LIST</div></div>'
            f'<div style="font-family:Cardo;font-style:italic;font-size:30px;color:#4d5a52;margin-top:10px">Our top 12 teams on Christmas Eve, by TAR rating (points per 100 possessions better than an average team).</div>'
            f'<div style="margin-top:22px;border-top:3px solid {INK}">{li}</div>'
            f'<div style="font-family:DMSans;font-weight:700;letter-spacing:2px;font-size:17px;color:#6b776f;margin-top:18px">RECORD · TAR RATING · DATA THROUGH {C.esc((f["as_of"] or "").upper())}</div>'
            f'</div>'
            f'<div style="position:absolute;left:0;right:0;bottom:40px;text-align:center;font-family:DMSans;font-weight:800;letter-spacing:6px;font-size:17px;color:rgba(29,42,34,.55)">CBBQUANT</div>')
    return C.page(body, CSS, CREAM, W, H)


def slide_gifts(D, f):
    g = f["gifts"]
    items = [("offense", "BEST OFFENSE IN AMERICA", f'{g["offense"]["value"]:.1f}', "points per 100 possessions, schedule-adjusted"),
             ("defense", "BEST DEFENSE IN AMERICA", f'{g["defense"]["value"]:.1f}', "points allowed per 100 possessions, schedule-adjusted"),
             ("pace", "FASTEST TEMPO IN AMERICA", f'{g["pace"]["value"]:.1f}', "adjusted possessions per 40 minutes")]
    if g.get("climb"):
        c = g["climb"]
        items.append(("climb", "BIGGEST CLIMB IN THE TOP 25", f'{c["from"]} → {c["to"]}', f'TAR rank since {c["since"]}'))
    tags = ""
    for key, label, val, unit in items:
        r = g[key]
        t = _team(D, r["id"])
        tags += (f'<div class="tag" style="display:flex;align-items:center;gap:26px;padding:26px 34px 26px 76px;margin-top:24px">'
                 f'<div style="flex:1;min-width:0"><div style="font-family:DMSans;font-weight:800;letter-spacing:4px;font-size:18px;color:{BERRY}">{label}</div>'
                 f'<div style="font-family:Anton;font-size:{min(62, C.fit(t["name"].upper(), 470, k=.45))}px;line-height:1;margin-top:8px;text-transform:uppercase">{C.esc(t["name"])}</div>'
                 f'<div style="font-family:DMSans;font-weight:600;font-size:20px;color:#5b6a60;margin-top:8px">{C.esc(unit)}</div></div>'
                 f'<div style="font-family:Anton;font-size:64px;color:{NIGHT};white-space:nowrap">{C.esc(val)}</div>'
                 f'{DL.logo_box(r["id"], D, 104, 96, bg=CREAM)}</div>')
    body = (_bg() +
            f'<div style="position:absolute;left:64px;right:64px;top:96px">'
            f'<div class="kick">UNDER THE TREE</div>'
            f'<div class="hl" style="font-size:112px;margin-top:16px">Gifts the numbers gave us</div>'
            f'<div class="body" style="font-size:27px;margin-top:14px">The best of the first two months, straight from the model.</div>'
            f'{tags}</div>' + _mark())
    return C.page(body, CSS, NIGHT2, W, H)


def slide_signoff(D, f):
    body = (_bg() +
            f'<div style="position:absolute;left:80px;right:80px;top:330px;text-align:center">'
            f'<div class="script" style="font-size:84px;line-height:1.05">From our family to yours,</div>'
            f'<div class="hl" style="font-size:132px;margin-top:20px">Merry Christmas</div>'
            f'<div class="rule" style="margin:40px 150px 36px"></div>'
            f'<div class="body" style="font-size:32px;color:#e9efe9">Enjoy the time with your people.<br>The best part of the season is almost here.</div>'
            f'<div style="font-family:DMSans;font-weight:800;letter-spacing:5px;font-size:20px;color:{GOLD};margin-top:60px">FOLLOW FOR DAILY COLLEGE BASKETBALL ANALYTICS</div>'
            f'</div>' + _mark())
    return C.page(body, CSS, NIGHT2, W, H)


def christmas(D, date):
    f = christmas_facts(D)
    slides = [slide_cover(D, f)]
    if f["unbeaten"]:
        slides.append(slide_unbeaten(D, f))
    slides += [slide_nice_list(D, f), slide_gifts(D, f), slide_signoff(D, f)]
    ub = f["unbeaten"]; t1 = f["top12"][0]; g = f["gifts"]
    cap = ["Merry Christmas from all of us at CBBQuant. 🎄", "",
           "Where college basketball stands on Christmas Eve:"]
    if ub:
        cap.append("• Still perfect: " + ", ".join(f'{u["name"]} ({u["w"]}-0)' for u in ub))
    cap += [f'• No. 1 on our list: {t1["name"]} ({t1["w"]}-{t1["l"]}, TAR +{t1["tar"]:.1f})',
            f'• Best offense: {g["offense"]["name"]} · Best defense: {g["defense"]["name"]} · Fastest pace: {g["pace"]["name"]}', "",
            "Who's the team you want under your tree for March? Tell us below. 👇", "",
            f"Ratings through {f['as_of']}."]
    x = (f"Merry Christmas, college hoops. 🎄 " + (f"{len(ub)} teams still perfect on Christmas Eve: " +
         ", ".join(u["name"] for u in ub) + "." if ub else "") + f" {t1['name']} sits No. 1 in our ratings.")
    facts = {"seasonal": "christmas", **f, "teams": {r["id"]: {"name": r["name"], "rank0": r["rank0"]} for r in f["top12"] + f["unbeaten"]}}
    return slides, facts, cap, x


# ------------------------------------------------------------------ New Year's Eve: midnight navy, champagne gold
NY_BG, NY_GOLD, NY_INK = "#070b1a", "#e8c872", "#ffffff"
NY_CSS = CSS + f"""
.ny{{position:absolute;inset:0;background:radial-gradient(110% 70% at 50% 0%,#18224a 0%,{NY_BG} 60%)}}
.conf{{position:absolute;inset:0;background:
 radial-gradient(3px 9px at 12% 18%,{NY_GOLD},transparent 70%),radial-gradient(3px 9px at 28% 9%,#ffffff,transparent 70%),
 radial-gradient(3px 9px at 46% 22%,{NY_GOLD},transparent 70%),radial-gradient(3px 9px at 63% 7%,#9fb4ff,transparent 70%),
 radial-gradient(3px 9px at 81% 16%,{NY_GOLD},transparent 70%),radial-gradient(3px 9px at 92% 30%,#ffffff,transparent 70%),
 radial-gradient(3px 9px at 6% 40%,#9fb4ff,transparent 70%),radial-gradient(3px 9px at 37% 36%,#ffffff,transparent 70%);background-size:520px 520px;opacity:.8}}
"""


def new_year(D, date):
    f = christmas_facts(D)
    y = dt.date.fromisoformat(date).year + 1
    top = f["top12"][:10]
    rows = ""
    for r in top:
        t = _team(D, r["id"])
        rows += (f'<div style="display:flex;align-items:center;gap:22px;height:84px;border-bottom:1px solid rgba(232,200,114,.18)">'
                 f'<div style="width:64px;font-family:Anton;font-size:46px;color:{NY_GOLD};text-align:right">{r["rank0"]}</div>{DL.logo_box(r["id"], D, 70, 62, bg=NY_BG)}'
                 f'<div style="flex:1;font-family:Anton;font-size:42px;color:#fff;text-transform:uppercase">{C.esc(t["name"])}</div>'
                 f'<div style="font-family:DMSans;font-weight:700;font-size:25px;color:#aab3d6;width:100px;text-align:right">{r["w"]}-{r["l"]}</div>'
                 f'<div style="font-family:Anton;font-size:38px;color:#fff;width:110px;text-align:right">+{r["tar"]:.1f}</div></div>')
    mark = '<div class="mark" style="color:rgba(232,200,114,.7)">CBB<i>QUANT</i></div>'
    cover = C.page('<div class="ny"></div><div class="conf"></div>' +
                   f'<div style="position:absolute;left:70px;right:70px;top:300px;text-align:center"><div class="kick" style="color:{NY_GOLD}">COLLEGE BASKETBALL · NEW YEAR\'S EVE</div>'
                   f'<div class="script" style="font-size:96px;margin-top:30px;color:{NY_GOLD}">Happy New Year</div>'
                   f'<div class="hl" style="font-size:300px;margin-top:10px">{y}</div><div class="rule" style="margin:30px 150px"></div>'
                   f'<div class="body" style="font-size:32px;color:#dfe5ff">Conference play takes over from here. This is where every team stands as the calendar flips.</div>'
                   f'<div style="font-family:DMSans;font-weight:800;letter-spacing:6px;font-size:18px;color:{NY_GOLD};margin-top:40px">SWIPE&nbsp;&nbsp;→</div></div>' + mark, NY_CSS, NY_BG, W, H)
    board = C.page('<div class="ny"></div>' +
                   f'<div style="position:absolute;left:64px;right:64px;top:96px"><div class="kick" style="color:{NY_GOLD}">ENTERING {y}</div>'
                   f'<div class="hl" style="font-size:112px;margin-top:14px">The top 10</div>'
                   f'<div class="body" style="font-size:25px;margin-top:12px;color:#aab3d6">Our ratings through {C.esc(f["as_of"] or "")}. TAR = points per 100 possessions better than an average team.</div>'
                   f'<div style="margin-top:26px">{rows}</div></div>' + mark, NY_CSS, NY_BG, W, H)
    slides = [cover, board]
    if f["unbeaten"]:
        slides.append(slide_unbeaten(D, f, kick=f"UNBEATEN ENTERING {y}", bg='<div class="ny"></div>', css=NY_CSS, base=NY_BG, mark=mark))
    t1 = top[0]
    cap = [f"Happy New Year from CBBQuant. 🎆 Here's where college basketball stands entering {y}:", "",
           f"• No. 1 in our ratings: {t1['name']} ({t1['w']}-{t1['l']})"]
    if f["unbeaten"]:
        cap.append("• Still unbeaten: " + ", ".join(f"{u['name']} ({u['w']}-0)" for u in f["unbeaten"]))
    cap += ["", f"Who wins it all in {y}? 👇"]
    x = f"Happy New Year, college hoops. 🎆 Entering {y}, {t1['name']} is No. 1 in our ratings."
    facts = {"seasonal": "new_year", **f, "teams": {r["id"]: {"name": r["name"], "rank0": r["rank0"]} for r in top + f["unbeaten"]}}
    return slides, facts, cap, x


BUILDERS = {"christmas": christmas, "new_year": new_year}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["preview"])
    ap.add_argument("--kind", default="christmas")
    ap.add_argument("--date", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    D = DL.Data(a.date)
    slides, facts, cap, x = BUILDERS[a.kind](D, a.date)
    os.makedirs(a.out, exist_ok=True)
    for i, h in enumerate(slides, 1):
        DL.shoot(h, os.path.join(a.out, f"post-{i}.png"))
    print(json.dumps(DL.qa_summary(a.out, [f"post-{i}.png" for i in range(1, len(slides) + 1)]), indent=1))
    print("\n".join(cap)); print("X:", x)


# ================================================================== year-round calendar builders
# Each returns (slides, facts, caption_lines, x) or None when the data does not support a real story that day.
import engine_concepts as EC


def _ctx(D, date):
    S = EC.Ctx(date)
    return S


def _st(bg, acc, ink="#ffffff"):
    return {"bg": bg, "ink": ink, "accent": acc, "motif": "grid" if bg != "#f1e9da" else "paper"}


def _rows(S, st, items, big_w=150):
    s = ""
    for lab, tid, big, small in items:
        s += (f'<div class="row" style="gap:22px;height:104px;border-bottom:1px solid rgba(255,255,255,.08)">{EC.logo(S, tid, 80, 72, st["bg"])}'
              f'<div style="flex:1;min-width:0"><div class="h" style="color:{st["ink"]};font-size:{EC.fs(lab, 520, 46)}px">{C.esc(lab)}</div>'
              f'<div class="b" style="color:#9aa4ae;font-size:21px;margin-top:4px">{C.esc(small)}</div></div>'
              f'<div class="h" style="width:{big_w}px;text-align:right;color:{st["accent"]};font-size:54px">{C.esc(big)}</div></div>')
    return s


def _cover(st, kick, title, sub, logos_html="", S=None, tids=None):
    if S is not None and tids:
        n = min(6, len(tids)); w = min(170, int(900 / n))
        logos_html = (f'<div class="row" style="position:absolute;left:0;right:0;top:820px;justify-content:space-between;gap:10px">'
                      + "".join(EC.logo(S, t, w, int(w * .9), st["bg"]) for t in tids[:n]) + '</div>')
        return EC.page(st, f'<div style="position:absolute;left:64px;right:64px;top:150px"><div class="k" style="color:{st["accent"]}">{C.esc(kick)}</div>'
                           f'<div class="h" style="color:{st["ink"]};font-size:{EC.fs(title, 1800, 150)}px;margin-top:30px">{C.esc(title)}</div>'
                           f'<div class="b" style="color:{"#4a4036" if st["ink"] != "#ffffff" else "#c2cad3"};font-size:33px;margin-top:34px">{C.esc(sub)}</div>'
                           f'{logos_html}<div class="k" style="position:absolute;top:1080px;color:{st["accent"]}">SWIPE →</div></div>')
    return EC.page(st, f'<div style="position:absolute;left:64px;right:64px;top:150px"><div class="k" style="color:{st["accent"]}">{C.esc(kick)}</div>'
                       f'<div class="h" style="color:{st["ink"]};font-size:{EC.fs(title, 1800, 150)}px;margin-top:30px">{C.esc(title)}</div>'
                       f'<div class="b" style="color:{"#4a4036" if st["ink"] != "#ffffff" else "#c2cad3"};font-size:33px;margin-top:34px">{C.esc(sub)}</div>{logos_html}'
                       f'<div class="k" style="color:{st["accent"]};margin-top:50px">SWIPE →</div></div>')


def _list(st, kick, title, rows, note=""):
    return EC.page(st, f'<div style="position:absolute;left:64px;right:64px;top:90px"><div class="k" style="color:{st["accent"]}">{C.esc(kick)}</div>'
                       f'<div class="h" style="color:{st["ink"]};font-size:{EC.fs(title, 1800, 100)}px;margin-top:12px">{C.esc(title)}</div>'
                       f'<div style="margin-top:22px">{rows}</div>'
                       + (f'<div class="b" style="color:{"#5a4f44" if st["ink"] != "#ffffff" else "#8b95a1"};font-size:20px;margin-top:18px">{C.esc(note)}</div>' if note else "") + '</div>', 2, 2)


def _champs():
    try:
        h = json.load(open(os.path.join(ROOT, "history.json")))
    except Exception:
        return []
    cols = h["cols"]
    return sorted([dict(zip(cols, r)) for r in h["rows"] if r[cols.index("rd")] == 6], key=lambda r: -r["y"])


def opening_night(D, date):
    """First Monday of November: a historical retrospective of recent champions (no predictions)."""
    S = _ctx(D, date); st = _st("#0b0d17", "#ffcf5c")
    ch = _champs()[:10]
    if len(ch) < 5:
        return None
    rows = "".join(f'<div class="row" style="height:84px;border-bottom:1px solid rgba(255,255,255,.08)"><div class="h" style="width:120px;color:{st["accent"]};font-size:44px">{c["y"]}</div>'
                   f'<div class="h" style="flex:1;color:#fff;font-size:44px">{C.esc(c["team"].replace(".", ""))}</div>'
                   f'<div class="b" style="color:#9aa4ae;font-size:22px;width:330px;text-align:right">offense {EC.ordn(c["rkO"])} · defense {EC.ordn(c["rkD"])}</div></div>' for c in ch)
    slides = [_cover(st, "OPENING NIGHT", "It's back.", "A new season tips off tonight. Here's what the last ten champions looked like by the numbers."),
              _list(st, "THE LAST TEN CHAMPIONS", "Every one was elite on both ends", rows, "Final-season adjusted ranks (BartTorvik).")]
    both = sum(1 for c in ch if c["rkO"] <= 25 and c["rkD"] <= 25)
    best_o = max(c["rkO"] for c in ch)
    cap = ["College basketball is back. 🏀", "",
           f"The last {len(ch)} champions all finished top {best_o} in offense; {both} of them were top 25 on both ends.",
           "Who's this year's team?"]
    return slides, {"champions": ch, "teams": {}}, cap, "College basketball is back. The last ten champions, by the numbers."


def thanksgiving(D, date):
    S = _ctx(D, date); st = _st("#1a0f08", "#ffb15c")
    T = list(S.T.values())
    ub = sorted([t for t in T if t["l"] == 0 and t["w"] >= 4], key=lambda t: t["rank0"])
    climbs = sorted([(t["hist"][0][1] - t["rank0"], t) for t in T if t.get("hist") and t["rank0"] <= 25], key=lambda x: -x[0])
    items = [("Best offense", max(T, key=lambda t: t["adjO"])["id"], f'{max(T, key=lambda t: t["adjO"])["adjO"]:.1f}', "adj. points per 100"),
             ("Best defense", min(T, key=lambda t: t["adjD"])["id"], f'{min(T, key=lambda t: t["adjD"])["adjD"]:.1f}', "adj. points allowed per 100")]
    if climbs and climbs[0][0] > 0:
        items.append(("Biggest climb", climbs[0][1]["id"], f'+{climbs[0][0]}', f'rank spots since {climbs[0][1]["hist"][0][0]}'))
    if ub:
        items.append(("Still perfect", ub[0]["id"], f'{ub[0]["w"]}-0', f'{len(ub)} unbeaten teams'))
    rows = _rows(S, st, [(f"{a}: {EC.name(S, t)}", t, b, c) for a, t, b, c in items])
    slides = [_cover(st, "THANKSGIVING", "What we're thankful for", "Four things the first weeks of the season gave us.", S=S, tids=[i[1] for i in items]),
              _list(st, "GIVING THANKS", "The season so far", rows)]
    cap = ["Happy Thanksgiving from CBBQuant. 🦃", ""] + [f"• {a}: {EC.name(S, t)} ({b})" for a, t, b, c in items] + ["", "What are you most thankful for this season?"]
    return slides, {"items": items, "teams": EC.team_facts(S, [i[1] for i in items])}, cap, "Happy Thanksgiving. What the season has given us so far."


def conf_tourneys(D, date):
    """Start of championship week: the favorite in every major league by our ratings."""
    S = _ctx(D, date); st = _st("#07121c", "#5cc8ff")
    confs = ["ACC", "B10", "B12", "SEC", "BE", "WCC", "A10", "American", "MWC"]
    items = []
    for c in confs:
        ts = sorted([t for t in S.ids if S.T[t]["conf"] == c], key=S.r)
        if ts:
            items.append((f"{c}: {EC.name(S, ts[0])}", ts[0], f"No. {S.r(ts[0])}", f'{S.T[ts[0]]["w"]}-{S.T[ts[0]]["l"]}'))
    if len(items) < 5:
        return None
    slides = [_cover(st, "CHAMPIONSHIP WEEK", "Every league's favorite", "Conference tournaments start now. The top-rated team in each major league, by our ratings.", S=S, tids=[i[1] for i in items]),
              _list(st, "THE FAVORITES", "Who should cut down the nets", _rows(S, st, items[:9]), "Favorite = highest-rated team in the league by our ratings. Not a guarantee: that's why they play.")]
    cap = ["Championship week. 🏆", ""] + [f"• {x[0]}" for x in items] + ["", "Which favorite goes down first?"]
    return slides, {"favorites": items, "teams": EC.team_facts(S, [i[1] for i in items])}, cap, "Championship week: every major league's favorite by our ratings."


def selection_sunday(D, date):
    S = _ctx(D, date); st = _st("#0c0a18", "#a78bff")
    top = sorted(S.ids, key=S.r)[:16]
    rows = ""
    for i in range(4):
        line = top[i * 4:(i + 1) * 4]
        rows += (f'<div class="row" style="gap:14px;height:150px;border-bottom:1px solid rgba(255,255,255,.08)"><div class="h" style="width:150px;color:{st["accent"]};font-size:48px">{i + 1}-LINE</div>'
                 + "".join(f'<div style="flex:1;text-align:center">{EC.logo(S, t, 90, 80, st["bg"])}<div class="b" style="color:#fff;font-size:19px;margin-top:6px">{C.esc(EC.name(S, t))}</div></div>' for t in line) + '</div>')
    slides = [_cover(st, "SELECTION SUNDAY", "Our top 16", "If the seed lines followed our ratings alone. Not a bracket projection: the committee weighs résumés, we weigh performance.", S=S, tids=top[:4]),
              _list(st, "SEED LINES BY OUR RATINGS", "The top four lines", rows, "Ordered by our team rating through " + str(S.D.d.get("asOf")))]
    cap = ["Selection Sunday. 📋", "", "Our top 16, seeded purely by our ratings: " + ", ".join(EC.name(S, t) for t in top[:4]) + " on the top line.",
           "", "Who does the committee get wrong tonight?"]
    return slides, {"top16": top, "teams": EC.team_facts(S, top)}, cap, "Selection Sunday: our top 16 if seed lines followed our ratings."


def tournament_preview(D, date):
    """Final Four Saturday / title Monday: only if today's slate has those games in data.json."""
    S = _ctx(D, date); st = _st("#0b0b0b", "#ffd23f")
    games = S.D.d.get("games") or []
    if not 1 <= len(games) <= 2:
        return None
    blocks = ""
    for g in games:
        a, b = g.get("a"), g.get("b")
        if a not in S.T or b not in S.T or g.get("wp") is None:
            return None
        blocks += (f'<div class="row" style="gap:30px;padding:30px 0;border-bottom:1px solid rgba(255,255,255,.1)">{EC.logo(S, a, 150, 130, st["bg"])}'
                   f'<div style="flex:1;text-align:center"><div class="h" style="color:#fff;font-size:44px">{C.esc(EC.name(S, a))} vs. {C.esc(EC.name(S, b))}</div>'
                   f'<div class="h" style="color:{st["accent"]};font-size:64px;margin-top:8px">{(1 - g["wp"]) * 100:.0f}% · {g["wp"] * 100:.0f}%</div>'
                   f'<div class="b" style="color:#9aa4ae;font-size:21px">our pregame win probability</div></div>{EC.logo(S, b, 150, 130, st["bg"])}</div>')
    title = "Final Four" if len(games) == 2 else "For the title"
    slides = [_cover(st, title.upper(), title, "Our numbers for every team still standing.", S=S, tids=[x for g in games for x in (g["a"], g["b"])]),
              _list(st, "THE MATCHUPS", "Who we lean toward", blocks, "Win probabilities from our pregame model. Archived before tipoff.")]
    cap = [f"{title}. 🏆", "", "Our pregame numbers are on slide 2.", "", "Who's cutting down the nets?"]
    return slides, {"games": games, "teams": EC.team_facts(S, [x for g in games for x in (g["a"], g["b"])])}, cap, f"{title}: our pregame win probabilities."


def season_review(D, date):
    """First Monday of May: the final top 10 of the season by our ratings (data.json holds the final season ratings)."""
    S = _ctx(D, date); st = _st("#0d1117", "#7ee787")
    top = sorted(S.ids, key=S.r)[:10]
    rows = _rows(S, st, [(EC.name(S, t), t, f"+{S.T[t]['tar0']:.1f}", f"{S.T[t]['w']}-{S.T[t]['l']} · No. {S.r(t)}") for t in top])
    slides = [_cover(st, "SEASON IN REVIEW", "The final word", "The season's ten best teams by our final ratings.", S=S, tids=top[:6]),
              _list(st, "FINAL TOP 10", "By our ratings", rows, "TAR: points per 100 possessions better than an average team.")]
    cap = ["The season's final top 10 by our numbers.", "", "Who did we have too high?"]
    return slides, {"top10": top, "teams": EC.team_facts(S, top)}, cap, "The season's final top 10 by our ratings."


def draft_season(D, date):
    """June: the best freshmen of the season by our player rating (season stats, no draft projections)."""
    S = _ctx(D, date); st = _st("#0a0f1a", "#ff7a59")
    fr = sorted([p for p in S.D.players if p.get("y") == "Fr" and (p.get("gp") or 0) >= 15 and p.get("t") in S.T and p.get("ptar") is not None],
                key=lambda p: -p["ptar"])
    seen, top = set(), []
    for p in fr:
        if p["t"] not in seen:
            top.append(p); seen.add(p["t"])
        if len(top) == 6:
            break
    if len(top) < 4:
        return None
    rows = _rows(S, st, [(p["n"], p["t"], f"{p['ppg']:.1f}", f"{EC.name(S, p['t'])} · {p['rpg']} RPG · {p['apg']} APG") for p in top], 120)
    slides = [_cover(st, "DRAFT SEASON", "The freshman class", "The best first-year players of the season by our player rating.", S=S, tids=[p["t"] for p in top]),
              _list(st, "TOP FRESHMEN", "By our player rating", rows, "Points per game shown. Season statistics; not a draft projection.")]
    cap = ["Draft season. The best freshmen of the year by our numbers.", "", "Who's the best pro of the group?"]
    return slides, {"players": [{"n": p["n"], "t": p["t"], "ppg": p["ppg"], "ptar": p["ptar"]} for p in top], "teams": EC.team_facts(S, list(seen))}, cap, "Draft season: the year's best freshmen by our player rating."


def last_dance(D, date):
    """Day after the title game: the best seniors of the season (their college careers are over)."""
    S = _ctx(D, date); st = _st("#120d0a", "#e0b25a")
    sr = sorted([p for p in S.D.players if p.get("y") == "Sr" and (p.get("gp") or 0) >= 15 and p.get("t") in S.T and p.get("ptar") is not None], key=lambda p: -p["ptar"])
    seen, top = set(), []
    for p in sr:
        if p["t"] not in seen:
            top.append(p); seen.add(p["t"])
        if len(top) == 6:
            break
    if len(top) < 4:
        return None
    rows = _rows(S, st, [(p["n"], p["t"], f"{p['ppg']:.1f}", f"{EC.name(S, p['t'])} · {p['rpg']} RPG · {p['apg']} APG") for p in top], 120)
    slides = [_cover(st, "THE LAST DANCE", "Thank you, seniors", "The best seniors of the season by our player rating.", S=S, tids=[p["t"] for p in top]),
              _list(st, "TOP SENIORS", "Their final season", rows, "Points per game shown. Listed by class in our player data.")]
    cap = ["The last dance. The season's best seniors by our numbers.", "", "Whose college career will you miss most?"]
    return slides, {"players": [{"n": p["n"], "t": p["t"], "ppg": p["ppg"]} for p in top], "teams": EC.team_facts(S, list(seen))}, cap, "The last dance: the season's best seniors."


def champions_ranked(D, date):
    """Summer history: every champion since 2008 ranked by final efficiency margin (history.json)."""
    S = _ctx(D, date); st = _st("#f1e9da", "#a4372b", "#1b1712")
    try:
        h = json.load(open(os.path.join(ROOT, "history.json")))
    except Exception:
        return None
    cols = h["cols"]
    ch = [dict(zip(cols, r)) for r in h["rows"] if r[cols.index("rd")] == 6]
    if len(ch) < 8:
        return None
    ch.sort(key=lambda c: -(c["O"] - c["D"]))
    rows = "".join(f'<div class="row" style="height:68px;border-bottom:1px solid rgba(27,23,18,.15)"><div class="h" style="width:70px;color:{st["accent"]};font-size:38px">{i + 1}</div>'
                   f'<div class="h" style="flex:1;color:{st["ink"]};font-size:38px">{c["y"]} {C.esc(c["team"].replace(".", ""))}</div>'
                   f'<div class="h" style="color:{st["ink"]};font-size:38px">+{c["O"] - c["D"]:.1f}</div></div>' for i, c in enumerate(ch[:12]))
    slides = [_cover(st, "THE ARCHIVES", "Best champion of the era?", f"Every national champion since {min(c['y'] for c in ch)}, ranked by final efficiency margin."),
              _list(st, "BY EFFICIENCY MARGIN", "The most dominant champions", rows, "Adjusted offense minus adjusted defense, final season (BartTorvik). Top 12 shown.")]
    cap = [f"Best champion since {min(c['y'] for c in ch)}? By final efficiency margin, it's {ch[0]['y']} {ch[0]['team'].replace('.', '')}.", "", "Who's ranked too low?"]
    return slides, {"ranked": [(c["y"], c["team"], round(c["O"] - c["D"], 1)) for c in ch], "teams": {}}, cap, "Every champion since 2008, ranked by efficiency margin."


def preseason(D, date):
    """Mid-October: last season's final top 10 by our ratings, framed as a question (no predictions claimed)."""
    S = _ctx(D, date); st = _st("#0b1020", "#5ec8ff")
    top = sorted(S.ids, key=S.r)[:10]
    rows = _rows(S, st, [(EC.name(S, t), t, f"No. {S.r(t)}", f"{S.T[t]['w']}-{S.T[t]['l']} last season") for t in top])
    slides = [_cover(st, "PRESEASON", "Who runs it back?", "Last season's top 10 by our final ratings. Rosters turned over. Which of them is still standing in March?", S=S, tids=top[:6]),
              _list(st, "LAST SEASON'S TOP 10", "Our final ratings", rows, "Final ratings from last season. Not a preseason projection.")]
    cap = ["Preseason question: who from last year's top 10 runs it back?", "", "Give us your top 3 for this season. 👇"]
    return slides, {"top10": top, "teams": EC.team_facts(S, top)}, cap, "Who from last season's top 10 runs it back?"


BUILDERS.update({"opening_night": opening_night, "thanksgiving": thanksgiving, "conf_tourneys": conf_tourneys,
                 "selection_sunday": selection_sunday, "tournament_preview": tournament_preview, "season_review": season_review,
                 "draft_season": draft_season, "last_dance": last_dance, "champions_ranked": champions_ranked, "preseason": preseason})
