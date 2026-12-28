"""CBBQuant editorial franchises: analytical series with their own visual identity.

Each franchise answers one question with a finding (never just a chart of available data), is computed from the
current model file (data.json) and frozen signals, and is rendered in its own look on the shared CBBQuant frame.

    python3 social/player-index/franchise.py render --date D [--only valuation,luck,...] [--out DIR]
    python3 social/player-index/franchise.py plan   --date D      # package the franchise the calendar picks for today

Franchises (validated definitions, see docs in each builder):
  VALUATION GAP      TAR rank vs AP rank: where the numbers and the poll disagree most (both directions)
  THE LUCK FACTOR    results propped up / held down by shooting variance the model expects to fade
  CONTENDER INDEX    teams top-25 nationally in BOTH adjusted offense and adjusted defense (the balance profile)
  RESUME VS REALITY  record vs. underlying quality: who has won more (or less) than their play suggests
  BEHIND THE RANKING one team, four factors on each end vs. the D-I average: why TAR rates them where it does
"""
import argparse, datetime as dt, json, math, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import concepts as C
import daily as DL

ROOT = DL.ROOT
OR = C.ORANGE

# ------------------------------------------------------------------ identities
STYLE = {
    "VALUATION GAP": {"accent": "#a78bfa", "motif": "lines", "kicker": "WHERE TAR AND THE POLL DISAGREE"},
    "THE REGRESSION REPORT": {"accent": "#22d3ee", "motif": "dots", "kicker": "WHAT'S SUSTAINABLE, WHAT ISN'T"},
    "THE IDENTITY REPORT": {"accent": "#f472b6", "motif": "radar", "kicker": "WHO THEY ARE, IN EIGHT NUMBERS"},
    "CONFERENCE WARS": {"accent": "#fb923c", "motif": "lines", "kicker": "LEAGUE VS. LEAGUE"},
    "BUILT DIFFERENT": {"accent": "#e879f9", "motif": "grid", "kicker": "THE OUTLIERS"},
    "ONE STAT THAT EXPLAINS EVERYTHING": {"accent": "#facc15", "motif": "none", "kicker": "ONE NUMBER"},
    "NOBODY WANTS TO PLAY THESE TEAMS": {"accent": "#ef4444", "motif": "bars", "kicker": "THE DANGER ZONE"},
    "IF MARCH STARTED TODAY": {"accent": "#38bdf8", "motif": "bars", "kicker": "TAR'S NO. 1 SEEDS"},
    "BETTER THAN THEIR RECORD": {"accent": "#2dd4bf", "motif": "split", "kicker": "RECORD VS. UNDERLYING QUALITY"},
    "CONTENDER INDEX": {"accent": "#f5c542", "motif": "bars", "kicker": "BUILT ON BOTH ENDS"},
    "RESUME VS REALITY": {"accent": "#2dd4bf", "motif": "split", "kicker": "RECORD VS. UNDERLYING QUALITY"},
    "BEHIND THE RANKING": {"accent": "#60a5fa", "motif": "grid", "kicker": "WHY TAR RATES THEM HERE"},
    "RIVALRY FILES": {"accent": "#d9b77a", "motif": "archive", "kicker": "THE HISTORY BETWEEN THEM"},
    "ERA VS ERA": {"accent": "#e0b25a", "motif": "none", "kicker": "ANY TWO TEAMS. ANY TWO SEASONS."},
}


def motif(kind, col):
    if kind == "lines":
        return (f'<div style="position:absolute;inset:0;background:repeating-linear-gradient(115deg,{C._rgba(col, .07)} 0 2px,transparent 2px 26px)"></div>')
    if kind == "dots":
        return (f'<div style="position:absolute;inset:0;background-image:radial-gradient({C._rgba(col, .16)} 1.6px,transparent 1.8px);background-size:28px 28px;'
                f'mask-image:linear-gradient(180deg,#000,transparent 70%);-webkit-mask-image:linear-gradient(180deg,#000,transparent 70%)"></div>')
    if kind == "bars":
        return (f'<div style="position:absolute;left:0;right:0;top:0;height:12px;background:linear-gradient(90deg,{col},#fff3c4,{col})"></div>'
                f'<div style="position:absolute;inset:0;background:radial-gradient(80% 50% at 50% 0%,{C._rgba(col, .20)},transparent 70%)"></div>')
    if kind == "split":
        return (f'<div style="position:absolute;inset:0;background:linear-gradient(90deg,{C._rgba(col, .12)} 0 50%,{C._rgba("#fb7185", .10)} 50% 100%)"></div>')
    if kind == "radar":
        return (f'<div style="position:absolute;inset:0;background:radial-gradient(circle at 50% 62%,{C._rgba(col, .14)},transparent 55%)"></div>')
    if kind == "grid":
        return (f'<div style="position:absolute;inset:0;background-image:linear-gradient({C._rgba(col, .08)} 1px,transparent 1px),'
                f'linear-gradient(90deg,{C._rgba(col, .08)} 1px,transparent 1px);background-size:54px 54px"></div>')
    if kind == "archive":
        return ('<div style="position:absolute;inset:0;background:radial-gradient(90% 70% at 50% 30%,#3a2c1a,#120d07 80%)"></div>'
                '<div style="position:absolute;inset:0;background-image:radial-gradient(rgba(255,240,210,.05) 1px,transparent 1.2px);background-size:5px 5px"></div>'
                '<div style="position:absolute;inset:26px;border:2px solid rgba(217,183,122,.35);border-radius:6px"></div>')
    return ""


def shell(series, title, sub, body, label, w=1080, h=1350):
    st = STYLE[series]
    col = st["accent"]
    q = C.b64(os.path.join(ROOT, "assets", "q-192.png"), "image/png")
    head = (f'<div style="position:absolute;left:56px;right:56px;top:118px">'
            f'<div style="font-family:DMSans;font-weight:800;font-size:19px;letter-spacing:6px;color:{col}">{C.esc(series)}</div>'
            f'<div style="font-family:Anton;font-size:{min(108, C.fit(title, 968, k=.45))}px;line-height:.95;color:#fff;margin-top:12px">{C.esc(title)}</div>'
            f'<div style="font-family:DMSans;font-weight:600;font-size:24px;color:#c9ccd0;margin-top:14px;line-height:1.3">{C.esc(sub)}</div></div>')
    page = (motif(st["motif"], col) + f'<div class="brand"><img src="{q}"><span>CBB<i>QUANT</i></span></div>' + head + body +
            f'<div class="foot"><div class="u">CBBQUANT<i>.COM</i></div><div class="d">{C.esc(label.upper())}</div></div>')
    import game_coverage as CV
    return C.page(page, CV.CSS, "#08090c", w, h)


def tm(D, tid):
    return D.team(tid)


def logo(D, tid, s):
    return DL.logo_box(tid, D, s, s, "#0d0f13")


def rank_of(vals, reverse=True):
    order = sorted(vals.items(), key=lambda kv: kv[1], reverse=reverse)
    return {k: i + 1 for i, (k, _) in enumerate(order)}


# ------------------------------------------------------------------ data helpers
def teams(D):
    return {t["id"]: t for t in D.d["teams"]}


def adj_ranks(D):
    T = teams(D)
    return rank_of({k: t["adjO"] for k, t in T.items()}), rank_of({k: t["adjD"] for k, t in T.items()}, reverse=False)


def luck_scores(date):
    try:
        S = json.load(open(os.path.join(ROOT, "data", "signals", f"{date}.json")))["teams"]
        return {k: v["score"] for k, v in S.items()}, S
    except Exception:
        return {}, {}


# ------------------------------------------------------------------ builders: each returns (finding, html, facts) or None
def valuation_gap(D, label, date):
    """AP top 25 vs TAR. Overvalued: AP rank much better than TAR rank. Undervalued: TAR top 25, unranked or far
    lower in the poll (unranked counted as AP 30). Finding requires a gap of 15+ spots on each side."""
    T, ap = teams(D), DL._ap()
    rows = []
    for tid, t in T.items():
        r, a = t.get("rank0"), ap.get(tid)
        if not r or (r > 25 and not a):
            continue
        rows.append((tid, a or 30, r, (a or 30) - r))       # positive = TAR likes them more than the poll
    over = sorted([x for x in rows if x[1] <= 25 and x[3] <= -15], key=lambda x: x[3])[:4]
    under = sorted([x for x in rows if x[2] <= 25 and x[3] >= 15], key=lambda x: -x[3])[:4]
    if len(over) < 2 or len(under) < 2:
        return None
    col = STYLE["VALUATION GAP"]["accent"]
    def row(x, y, good):
        tid, a, r, g = x
        c2 = "#4ade80" if good else "#fb7185"
        apl = f"AP {a}" if a <= 25 else "UNRANKED"
        return (f'<div style="position:absolute;left:56px;right:56px;top:{y}px;height:88px;display:flex;align-items:center;gap:22px;'
                f'border-bottom:1px solid rgba(255,255,255,.08)">{logo(D, tid, 76)}'
                f'<div style="flex:1;font-family:Anton;font-size:40px;color:#fff">{C.esc(tm(D, tid)["name"].upper())}</div>'
                f'<div style="width:150px;text-align:right;font-family:DMSans;font-weight:800;font-size:20px;color:#c9ccd0">{apl}</div>'
                f'<div style="width:40px;text-align:center;font-family:Anton;font-size:30px;color:{c2}">→</div>'
                f'<div style="width:150px;font-family:Anton;font-size:40px;color:{c2}">TAR {r}</div></div>')
    body = (f'<div style="position:absolute;left:56px;top:372px;font-family:DMSans;font-weight:800;font-size:20px;letter-spacing:5px;color:#4ade80">UNDERVALUED</div>'
            + "".join(row(x, 404 + i * 90, True) for i, x in enumerate(under)) +
            f'<div style="position:absolute;left:56px;top:{420 + len(under) * 90}px;font-family:DMSans;font-weight:800;font-size:20px;letter-spacing:5px;color:#fb7185">OVERVALUED</div>'
            + "".join(row(x, 452 + len(under) * 90 + i * 90, False) for i, x in enumerate(over)))
    top_u, top_o = under[0], over[0]
    title = "THE VALUATION GAP"
    sub = f"{tm(D, top_u[0])['name']} is No. {top_u[2]} in TAR and {'unranked' if top_u[1] > 25 else 'No. ' + str(top_u[1])} in the poll. {tm(D, top_o[0])['name']} is the reverse."
    html = shell("VALUATION GAP", title, sub, body, label)
    facts = {"under": [x[:3] for x in under], "over": [x[:3] for x in over]}
    cap = [f"The Valuation Gap: where TAR and the AP poll disagree most.", "",
           "Undervalued by the poll:"] + [f"• {tm(D, x[0])['name']}: TAR No. {x[2]}, {'unranked' if x[1] > 25 else 'AP No. ' + str(x[1])}" for x in under] + \
          ["", "Rated higher by the poll than by TAR:"] + [f"• {tm(D, x[0])['name']}: AP No. {x[1]}, TAR No. {x[2]}" for x in over] + \
          ["", "Which gap closes first? Tell us below.", "", "Full TAR ratings for all 365 teams: cbbquant.com"]
    return sub, html, facts, cap


def ordn(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


CONF_NAME = {"B12": "Big 12", "B10": "Big Ten", "BE": "Big East", "P12": "Pac-12", "A10": "Atlantic 10", "MWC": "Mountain West",
             "AAC": "American", "WCC": "WCC", "MVC": "Missouri Valley", "CUSA": "C-USA"}


def cname(c):
    return CONF_NAME.get(c, c)


def _pct(vals, v, higher_better=True):
    xs = sorted(vals)
    k = sum(1 for x in xs if (x < v if higher_better else x > v))
    return round(100 * k / max(1, len(xs) - 1))


def regression_report(D, label, date):
    """Variance that research consistently finds does not persist: opponents' 3PT% and FT% (largely outside a
    defense's control) and close-game results. Own shooting is excluded (its baseline is an estimate). TAR already
    strips this variance out, so a team on the favourable side is NOT rated lower for it; the report is about which
    RESULTS are likely to change, and which teams' underlying play points to a turnaround. Among TAR top 75, 5+ games."""
    L, S = luck_scores(date)
    T = teams(D)
    def var(k):
        p = (S.get(k) or {}).get("parts") or {}
        return p.get("opp3", 0) + p.get("oppft", 0) + p.get("close", 0)
    pool = [k for k in S if (T.get(k, {}).get("rank0") or 999) <= 75 and (T[k].get("w", 0) + T[k].get("l", 0)) >= 5]
    if len(pool) < 12:
        return None
    fav = sorted(pool, key=lambda k: -var(k))[:3]
    unf = sorted(pool, key=lambda k: var(k))[:3]
    if var(fav[0]) < 3 or var(unf[0]) > -3:
        return None
    col = STYLE["THE REGRESSION REPORT"]["accent"]
    mx = max(abs(var(k)) for k in fav + unf) or 1
    why = {"opp3": "opponents' 3PT%", "oppft": "opponents' FT%", "close": "close-game results"}
    def row(k, y, good):
        t, v = T[k], var(k)
        parts = (S.get(k) or {}).get("parts") or {}
        drv = max(("opp3", "oppft", "close"), key=lambda x: abs(parts.get(x, 0)))
        c2 = "#fbbf24" if good else col
        w = 330 * abs(v) / mx
        return (f'<div style="position:absolute;left:56px;right:56px;top:{y}px;height:116px;display:flex;align-items:center;gap:20px;border-bottom:1px solid rgba(255,255,255,.08)">'
                f'{logo(D, k, 74)}<div style="width:300px"><div style="font-family:Anton;font-size:34px;color:#fff">{C.esc(t["name"].upper())}</div>'
                f'<div style="font-family:DMSans;font-weight:700;font-size:16px;color:#c9ccd0;margin-top:4px">{t["w"]}-{t["l"]} · driven by {why[drv]}</div></div>'
                f'<div style="position:relative;flex:1;height:34px"><div style="position:absolute;left:0;top:0;width:{w}px;height:34px;background:{c2};border-radius:6px"></div>'
                f'<div style="position:absolute;left:{w + 10}px;top:2px;font-family:Anton;font-size:26px;color:{c2}">{v:+.1f}</div></div>'
                f'<div style="width:150px;text-align:right"><div style="font-family:DMSans;font-weight:800;font-size:13px;letter-spacing:2px;color:#9aa0a8">UNDERLYING</div>'
                f'<div style="font-family:Anton;font-size:34px;color:#fff">TAR {t["rank0"]}</div></div></div>')
    body = (f'<div style="position:absolute;left:56px;top:366px;font-family:DMSans;font-weight:800;font-size:19px;letter-spacing:4px;color:#fbbf24">FAVORABLE VARIANCE · RESULTS AHEAD OF THE PROCESS</div>'
            + "".join(row(k, 398 + i * 118, True) for i, k in enumerate(fav)) +
            f'<div style="position:absolute;left:56px;top:770px;font-family:DMSans;font-weight:800;font-size:19px;letter-spacing:4px;color:{col}">UNFAVORABLE VARIANCE · TURNAROUND CANDIDATES</div>'
            + "".join(row(k, 802 + i * 118, False) for i, k in enumerate(unf)) +
            f'<div style="position:absolute;left:56px;right:56px;top:1166px;font-family:DMSans;font-weight:600;font-size:16px;color:#9aa0a8;line-height:1.4">'
            f'Points per 100 possessions from opponents\' 3PT/FT shooting and close games, which rarely persist. TAR ratings already remove this.</div>')
    f0, u0 = T[fav[0]], T[unf[0]]
    sub = f"{u0['name']}'s results trail its underlying play by {abs(var(unf[0])):.1f} points per 100 possessions. That kind of gap tends to close."
    html = shell("THE REGRESSION REPORT", "THE REGRESSION REPORT", sub, body, label)
    cap = ["The Regression Report: which results are built to last, and who's due for a turnaround.", "",
           "Turnaround candidates (results trailing their play):"] + [f"• {T[k]['name']} ({T[k]['w']}-{T[k]['l']}, TAR No. {T[k]['rank0']}): {var(k):+.1f}" for k in unf] + \
          ["", "Results running ahead of the process:"] + [f"• {T[k]['name']} ({T[k]['w']}-{T[k]['l']}, TAR No. {T[k]['rank0']}): {var(k):+.1f}" for k in fav] + \
          ["", "Favorable variance doesn't make a team worse. TAR already strips it out of every rating; it tells you which records may move.",
           "", "Who's the turnaround team of the next month? cbbquant.com"]
    return sub, html, {"favorable": fav, "unfavorable": unf, "strength": min(1, abs(var(unf[0])) / 8)}, cap


def identity_report(D, label, date, tid=None):
    """Radar of eight percentiles vs. all 365 teams (four factors on each end; estimated inputs excluded). Subject:
    the highest-interest team in today's marquee games, else the best TAR team not profiled in 14 days."""
    T = teams(D)
    axes = [("eFG", "SHOOTING", True), ("tov", "BALL SECURITY", False), ("orb", "OFF. REBOUNDING", True), ("ftr", "GETTING TO THE LINE", True),
            ("dEFG", "SHOT DEFENSE", False), ("dTOV", "FORCING TURNOVERS", True), ("dORB", "DEF. REBOUNDING", False), ("dFTR", "DEFENDING W/O FOULING", False)]
    if tid is None:
        try:
            mq = json.load(open(os.path.join(ROOT, "data", "marquee", f"{date}.json")))
            cands = [t for g in mq.get("games", [])[:4] for t in g["game"].split("@")]
        except Exception:
            cands = []
        cands += sorted(T, key=lambda k: T[k].get("rank0") or 999)[:20]
        tid = next((k for k in cands if k in T and (T[k].get("rank0") or 999) <= 40), None)
        if not tid:
            return None
    t = T[tid]
    pc = [(_pct([x[k] for x in T.values()], t[k], hb), lab, k) for k, lab, hb in axes]
    cx, cy, R = 540, 800, 300
    import math
    def pt(i, r):
        a = -math.pi / 2 + i * 2 * math.pi / len(pc)
        return cx + r * math.cos(a), cy + r * math.sin(a)
    col = STYLE["THE IDENTITY REPORT"]["accent"]
    rings = "".join(f'<polygon points="{" ".join(f"{x:.0f},{y:.0f}" for x, y in (pt(i, R * q) for i in range(len(pc))))}" fill="none" stroke="rgba(255,255,255,{.10 if q < 1 else .22})" stroke-width="2"/>' for q in (.25, .5, .75, 1))
    spokes = "".join(f'<line x1="{cx}" y1="{cy}" x2="{pt(i, R)[0]:.0f}" y2="{pt(i, R)[1]:.0f}" stroke="rgba(255,255,255,.10)" stroke-width="2"/>' for i in range(len(pc)))
    avg = f'<polygon points="{" ".join(f"{x:.0f},{y:.0f}" for x, y in (pt(i, R * .5) for i in range(len(pc))))}" fill="none" stroke="rgba(255,255,255,.45)" stroke-dasharray="8 8" stroke-width="2"/>'
    shape = f'<polygon points="{" ".join(f"{x:.0f},{y:.0f}" for x, y in (pt(i, R * max(.04, p / 100)) for i, (p, _, _) in enumerate(pc)))}" fill="{C._rgba(col, .35)}" stroke="{col}" stroke-width="5"/>'
    labs = ""
    for i, (p, lab, _) in enumerate(pc):
        x, y = pt(i, R + 62)
        labs += (f'<div style="position:absolute;left:{x - 110:.0f}px;top:{y - 26:.0f}px;width:220px;text-align:center">'
                 f'<div style="font-family:DMSans;font-weight:800;font-size:14px;letter-spacing:2px;color:#c9ccd0">{lab}</div>'
                 f'<div style="font-family:Anton;font-size:28px;color:{"#fff" if p >= 50 else "#9aa0a8"}">{ordn(p).upper()}</div></div>')
    svg = f'<svg style="position:absolute;left:0;top:0" width="1080" height="1350">{rings}{spokes}{avg}{shape}</svg>'
    best = max(pc); worst = min(pc)
    body = svg + labs + (f'<div style="position:absolute;left:{cx - 46}px;top:{cy - 46}px">{logo(D, tid, 92)}</div>'
                         f'<div style="position:absolute;left:56px;right:56px;top:1196px;font-family:DMSans;font-weight:600;font-size:16px;color:#9aa0a8">'
                         f'Percentile vs. all 365 D-I teams. Dashed ring = 50th percentile.</div>')
    sub = f"Built on {best[1].lower()} ({ordn(best[0])} percentile). The question mark: {worst[1].lower()} ({ordn(worst[0])})."
    html = shell("THE IDENTITY REPORT", f"THE IDENTITY REPORT: {t['name'].upper()}", sub, body, label)
    cap = [f"The Identity Report: {t['name']} (TAR No. {t['rank0']}), in eight numbers.", ""] + \
          [f"• {lab.title()}: {ordn(p)} percentile" for p, lab, _ in sorted(pc, reverse=True)] + \
          ["", f"Strength: {best[1].lower()}. Question mark: {worst[1].lower()}.", f"Does that match what you've seen from {t['name']}?", "", "Every team's profile: cbbquant.com"]
    return sub, html, {"team": tid, "percentiles": {k: p for p, _, k in pc}, "strength": .7}, cap


def conference_wars(D, label, date):
    """Heatmap: the eight conferences with the best average TAR rating, by depth (teams in TAR top 25 / top 75), average
    rating, best team and worst team (rank). Colour = rank among the eight on each column."""
    T = teams(D)
    by = {}
    for t in T.values():
        by.setdefault(t["conf"], []).append(t)
    confs = sorted(by, key=lambda c: -sum(t["tar0"] for t in by[c]) / len(by[c]))[:8]
    cols = [("AVG TAR", lambda c: sum(t["tar0"] for t in by[c]) / len(by[c]), True, "{:+.1f}"),
            ("TOP 25", lambda c: sum(1 for t in by[c] if t["rank0"] <= 25), True, "{}"),
            ("TOP 75", lambda c: sum(1 for t in by[c] if t["rank0"] <= 75), True, "{}"),
            ("BEST TEAM", lambda c: min(t["rank0"] for t in by[c]), False, "NO. {}"),
            ("WORST TEAM", lambda c: max(t["rank0"] for t in by[c]), False, "NO. {}")]
    col = STYLE["CONFERENCE WARS"]["accent"]
    vals = {h: {c: f(c) for c in confs} for h, f, _, _ in cols}
    def shade(h, c, hb):
        xs = sorted(vals[h].values(), reverse=hb)
        r = xs.index(vals[h][c]) / max(1, len(xs) - 1)
        return C._rgba(col, .75 - .65 * r)
    hdr = (f'<div style="position:absolute;left:56px;right:56px;top:378px;display:flex;gap:10px;font-family:DMSans;font-weight:800;font-size:14px;letter-spacing:2px;color:#c9ccd0">'
           f'<div style="width:210px">CONFERENCE</div>' + "".join(f'<div style="flex:1;text-align:center">{h}</div>' for h, *_ in cols) + '</div>')
    rows = "".join(
        f'<div style="position:absolute;left:56px;right:56px;top:{412 + i * 94}px;display:flex;gap:10px;align-items:center">'
        f'<div style="width:210px;font-family:Anton;font-size:{30 if len(cname(c)) > 9 else 34}px;color:#fff">{C.esc(cname(c).upper())}</div>'
        + "".join(f'<div style="flex:1;height:78px;display:grid;place-items:center;background:{shade(h, c, hb)};border-radius:8px;font-family:Anton;font-size:28px;color:#fff">{fmt.format(round(vals[h][c], 1) if isinstance(vals[h][c], float) else vals[h][c])}</div>' for h, _, hb, fmt in cols)
        + '</div>' for i, c in enumerate(confs))
    top = confs[0]
    deep = max(confs, key=lambda c: vals["TOP 75"][c])
    sub = (f"The {cname(top)} has the best average team. The {cname(deep)} has the most depth: {vals['TOP 75'][deep]} teams in TAR's top 75."
           if deep != top else f"The {cname(top)} leads on both average quality and depth ({vals['TOP 75'][top]} teams in TAR's top 75).")
    html = shell("CONFERENCE WARS", "CONFERENCE WARS", sub, hdr + rows, label)
    cap = ["Conference Wars: which league is actually the best?", "", sub, ""] + \
          [f"• {cname(c)}: avg TAR {vals['AVG TAR'][c]:+.1f}, {vals['TOP 25'][c]} in the top 25, {vals['TOP 75'][c]} in the top 75" for c in confs] + \
          ["", "Settle it in the comments: which conference is the best in America?", "", "cbbquant.com"]
    return sub, html, {"conferences": confs, "debate": True, "strength": .75}, cap


def built_different(D, label, date):
    """Distribution of all 365 TAR ratings; the teams 2+ standard deviations above the mean are the outliers."""
    T = teams(D)
    xs = [t["tar0"] for t in T.values()]
    mu = sum(xs) / len(xs); sd = (sum((x - mu) ** 2 for x in xs) / len(xs)) ** .5
    out = sorted([k for k, t in T.items() if (t["tar0"] - mu) / sd >= 2], key=lambda k: -T[k]["tar0"])
    if not (2 <= len(out) <= 10):
        return None
    lo, hi = min(xs), max(xs)
    nb = 30; w = (hi - lo) / nb
    bins = [0] * nb
    for x in xs:
        bins[min(nb - 1, int((x - lo) / w))] += 1
    mx = max(bins)
    col = STYLE["BUILT DIFFERENT"]["accent"]
    thr = mu + 2 * sd
    bars = "".join(f'<div style="position:absolute;left:{56 + i * 32}px;top:{1040 - 420 * b / mx:.0f}px;width:28px;height:{420 * b / mx:.0f}px;'
                   f'background:{col if lo + (i + .5) * w >= thr else "rgba(255,255,255,.22)"};border-radius:4px 4px 0 0"></div>' for i, b in enumerate(bins))
    tx = 56 + (thr - lo) / w * 32
    body = (bars + f'<div style="position:absolute;left:{tx:.0f}px;top:560px;width:2px;height:490px;background:{col}"></div>'
            f'<div style="position:absolute;left:{tx - 300:.0f}px;width:290px;text-align:right;top:566px;font-family:DMSans;font-weight:800;font-size:15px;letter-spacing:2px;color:{col}">2 STANDARD DEVIATIONS →</div>'
            f'<div style="position:absolute;left:56px;right:56px;top:1052px;display:flex;justify-content:space-between;font-family:DMSans;font-weight:700;font-size:15px;color:#9aa0a8"><span>WORST TEAM IN D-I</span><span>AVERAGE</span><span>BEST</span></div>'
            f'<div style="position:absolute;left:56px;right:56px;top:1098px;display:flex;gap:18px;flex-wrap:wrap">'
            + "".join(f'<div style="display:flex;align-items:center;gap:10px">{logo(D, k, 54)}<div style="font-family:Anton;font-size:24px;color:#fff">{(T[k]["tar0"] - mu) / sd:.1f}σ</div></div>' for k in out[:8]) + '</div>')
    sub = f"Of 365 Division I teams, {len(out)} sit two standard deviations above average. {T[out[0]]['name']} is {(T[out[0]]['tar0'] - mu) / sd:.1f} above."
    html = shell("BUILT DIFFERENT", "BUILT DIFFERENT", sub, body, label)
    cap = ["Built Different: every Division I team by TAR rating, and the handful that live on another level.", "",
           ] + [f"• {T[k]['name']}: {(T[k]['tar0'] - mu) / sd:.1f} standard deviations above average" for k in out] + \
          ["", "Which outlier is the real deal? cbbquant.com"]
    return sub, html, {"outliers": out, "strength": .7}, cap


def one_stat(D, label, date):
    """The most extreme single four-factor stat (best in D-I, percentile >= 99) for a TAR top-40 team."""
    T = teams(D)
    stats = [("eFG", "EFFECTIVE FG%", True), ("tov", "TURNOVER RATE", False), ("orb", "OFFENSIVE REBOUND RATE", True), ("dEFG", "OPPONENT EFFECTIVE FG%", False),
             ("dTOV", "FORCED TURNOVER RATE", True), ("dORB", "OPPONENT OFF. REBOUND RATE", False), ("ftr", "FREE-THROW RATE", True), ("dFTR", "OPPONENT FREE-THROW RATE", False)]
    best = None
    for k, lab, hb in stats:
        order = sorted(T.values(), key=lambda t: -t[k] if hb else t[k])
        t = order[0]
        if (t.get("rank0") or 999) <= 40 and (best is None or t["rank0"] < best[0]["rank0"]):
            best = (t, k, lab, hb, order.index(t) + 1)
    if not best:
        return None
    t, k, lab, hb, r = best
    col = STYLE["ONE STAT THAT EXPLAINS EVERYTHING"]["accent"]
    avg = sum(x[k] for x in T.values()) / len(T)
    body = (f'<div style="position:absolute;left:0;right:0;top:420px;display:flex;justify-content:center">{logo(D, t["id"], 150)}</div>'
            f'<div style="position:absolute;left:0;right:0;top:600px;text-align:center;font-family:Anton;font-size:330px;line-height:1;color:{col}">{t[k]:.1f}</div>'
            f'<div style="position:absolute;left:0;right:0;top:948px;text-align:center;font-family:DMSans;font-weight:800;font-size:28px;letter-spacing:6px;color:#fff">{lab}</div>'
            f'<div style="position:absolute;left:0;right:0;top:1002px;text-align:center;font-family:DMSans;font-weight:700;font-size:24px;color:#c9ccd0">No. 1 of 365 · D-I average {avg:.1f}</div>')
    sub = f"{t['name']} leads all of Division I in {lab.lower()}. It's a big reason TAR has them No. {t['rank0']}."
    html = shell("ONE STAT THAT EXPLAINS EVERYTHING", f"ONE STAT THAT EXPLAINS {t['name'].upper()}", sub, body, label)
    cap = [f"One stat that explains {t['name']}: {t[k]:.1f} {lab.lower()}, best in the country (D-I average {avg:.1f}).", "",
           f"It's a big reason TAR has {t['name']} at No. {t['rank0']}.", "", "What's the one stat that defines your team?", "", "cbbquant.com"]
    return sub, html, {"team": t["id"], "stat": k, "strength": .8}, cap


POWER = {"ACC", "B10", "SEC", "B12", "BE", "Big East", "P12", "Pac-12"}


def danger_zone(D, label, date):
    """Nobody wants to play these teams: TAR top 40, unranked in the AP poll, outside the power conferences."""
    T, ap = teams(D), DL._ap()
    z = sorted([k for k, t in T.items() if t["rank0"] <= 40 and not ap.get(k) and t["conf"] not in POWER], key=lambda k: T[k]["rank0"])[:6]
    if len(z) < 3:
        return None
    col = STYLE["NOBODY WANTS TO PLAY THESE TEAMS"]["accent"]
    cards = "".join(
        f'<div style="position:absolute;left:{56 + (i % 2) * 494}px;top:{386 + (i // 2) * 262}px;width:474px;height:244px;background:rgba(8,9,12,.75);'
        f'border:1px solid {C._rgba(col, .5)};border-radius:18px;padding:22px;box-sizing:border-box">'
        f'<div style="display:flex;align-items:center;gap:18px">{logo(D, k, 96)}<div><div style="font-family:Anton;font-size:34px;color:#fff;line-height:1">{C.esc(T[k]["name"].upper())}</div>'
        f'<div style="font-family:DMSans;font-weight:700;font-size:16px;color:#c9ccd0;margin-top:6px">{C.esc(T[k]["conf"])} · {T[k]["w"]}-{T[k]["l"]}</div></div></div>'
        f'<div style="display:flex;justify-content:space-between;margin-top:22px;font-family:Anton;font-size:30px;color:{col}">'
        f'<span>TAR NO. {T[k]["rank0"]}</span><span style="color:#9aa0a8">AP: UNRANKED</span></div></div>' for i, k in enumerate(z))
    sub = f"{len(z)} teams outside the power conferences rank in TAR's top 40, and none of them is in the AP poll."
    html = shell("NOBODY WANTS TO PLAY THESE TEAMS", "NOBODY WANTS TO PLAY THESE TEAMS", sub, cards, label)
    cap = ["Nobody wants to play these teams. TAR top 40, unranked, and not from a power conference:", ""] + \
          [f"• {T[k]['name']} ({T[k]['conf']}, {T[k]['w']}-{T[k]['l']}): TAR No. {T[k]['rank0']}" for k in z] + \
          ["", "Which one would you least want to see in March? 👇", "", "cbbquant.com"]
    return sub, html, {"teams": z, "debate": True, "strength": .8}, cap


def march_today(D, label, date):
    """Debate post: if March started today, TAR's four No. 1 seeds (top 4 TAR) and the next four."""
    T = teams(D)
    top = sorted(T, key=lambda k: T[k]["rank0"])[:8]
    col = STYLE["IF MARCH STARTED TODAY"]["accent"]
    seeds = "".join(
        f'<div style="position:absolute;left:{56 + (i % 2) * 494}px;top:{390 + (i // 2) * 250}px;width:474px;height:230px;background:linear-gradient(160deg,{C._rgba(col, .22)},rgba(8,9,12,.8));'
        f'border:2px solid {col};border-radius:18px;display:flex;align-items:center;gap:20px;padding:0 24px;box-sizing:border-box">'
        f'<div style="font-family:Anton;font-size:96px;color:{col};line-height:1">1</div>{logo(D, k, 110)}'
        f'<div><div style="font-family:Anton;font-size:34px;color:#fff;line-height:1">{C.esc(T[k]["name"].upper())}</div>'
        f'<div style="font-family:DMSans;font-weight:700;font-size:16px;color:#c9ccd0;margin-top:6px">{T[k]["w"]}-{T[k]["l"]} · TAR NO. {T[k]["rank0"]}</div></div></div>' for i, k in enumerate(top[:4]))
    nxt = (f'<div style="position:absolute;left:56px;right:56px;top:910px;font-family:DMSans;font-weight:800;font-size:18px;letter-spacing:4px;color:#c9ccd0">KNOCKING ON THE DOOR</div>'
           f'<div style="position:absolute;left:56px;right:56px;top:950px;display:flex;justify-content:space-between">'
           + "".join(f'<div style="text-align:center">{logo(D, k, 90)}<div style="font-family:Anton;font-size:22px;color:#fff;margin-top:8px">{C.esc(T[k]["name"].upper())}</div></div>' for k in top[4:8]) + '</div>')
    sub = "TAR's four No. 1 seeds if Selection Sunday were today. Who's missing? Who doesn't belong?"
    html = shell("IF MARCH STARTED TODAY", "IF MARCH STARTED TODAY", sub, seeds + nxt, label)
    cap = ["If March started today, TAR's No. 1 seeds:", ""] + [f"1. {T[k]['name']} ({T[k]['w']}-{T[k]['l']})" for k in top[:4]] + \
          ["", "Knocking on the door: " + ", ".join(T[k]["name"] for k in top[4:8]) + ".", "", "Who's your fourth No. 1 seed? Wrong answers only 👇", "", "cbbquant.com"]
    return sub, html, {"seeds": top[:4], "debate": True, "strength": .6}, cap


def contender_index(D, label, date):
    """Teams ranked top 25 nationally in BOTH adjusted offense and adjusted defense, ordered by TAR."""
    T = teams(D)
    ro, rd = adj_ranks(D)
    c = sorted([k for k in T if ro[k] <= 25 and rd[k] <= 25], key=lambda k: T[k]["rank0"])
    if len(c) < 3:
        return None
    c = c[:8]
    col = STYLE["CONTENDER INDEX"]["accent"]
    def cell(v, good=25):
        a = max(.15, 1 - (v - 1) / good)
        return f'<div style="width:150px;height:66px;display:grid;place-items:center;background:{C._rgba(col, a * .55)};border-radius:8px;font-family:Anton;font-size:30px;color:#fff">{v}</div>'
    hdr = (f'<div style="position:absolute;left:56px;right:56px;top:378px;display:flex;align-items:center;gap:12px;font-family:DMSans;font-weight:800;font-size:16px;letter-spacing:3px;color:#c9ccd0">'
           f'<div style="flex:1">TEAM</div><div style="width:150px;text-align:center">TAR</div><div style="width:150px;text-align:center">OFFENSE</div><div style="width:150px;text-align:center">DEFENSE</div></div>')
    rows = "".join(
        f'<div style="position:absolute;left:56px;right:56px;top:{416 + i * 92}px;display:flex;align-items:center;gap:12px">'
        f'<div style="flex:1;display:flex;align-items:center;gap:16px">{logo(D, k, 64)}<div style="font-family:Anton;font-size:32px;color:#fff">{C.esc(T[k]["name"].upper())}</div></div>'
        f'{cell(T[k]["rank0"])}{cell(ro[k])}{cell(rd[k])}</div>' for i, k in enumerate(c))
    n = len([k for k in T if ro[k] <= 25 and rd[k] <= 25])
    sub = f"Only {n} teams rank top 25 nationally in both adjusted offense and adjusted defense."
    html = shell("CONTENDER INDEX", "THE CONTENDER INDEX", sub, hdr + rows, label)
    cap = ["The Contender Index: teams ranked top 25 nationally on BOTH ends (adjusted for opponent).", ""] + \
          [f"• {T[k]['name']}: TAR No. {T[k]['rank0']}, offense No. {ro[k]}, defense No. {rd[k]}" for k in c] + \
          ["", "Who's missing that you'd put on this list?", "", "Every team's profile: cbbquant.com"]
    return sub, html, {"teams": c}, cap


def resume_vs_reality(D, label, date):
    """Win% vs. TAR rank among teams with 6+ games. 'Record ahead of play': top-25 record by win% with TAR rank 60+;
    'Play ahead of record': TAR top 30 with a win% at or below .600."""
    T = teams(D)
    elig = [k for k, t in T.items() if t.get("w", 0) + t.get("l", 0) >= 6]
    wp = {k: T[k]["w"] / (T[k]["w"] + T[k]["l"]) for k in elig}
    ahead = sorted([k for k in elig if wp[k] >= .8 and T[k]["rank0"] >= 60], key=lambda k: -T[k]["rank0"])[:4]
    behind = sorted([k for k in elig if T[k]["rank0"] <= 30 and wp[k] <= .6], key=lambda k: T[k]["rank0"])[:4]
    if len(ahead) < 2 or len(behind) < 2:
        return None
    def card(k, x, y, good):
        t = T[k]
        c2 = "#2dd4bf" if good else "#fb7185"
        return (f'<div style="position:absolute;left:{x}px;top:{y}px;width:470px;height:180px;background:rgba(8,9,12,.72);border:1px solid {C._rgba(c2, .5)};'
                f'border-radius:16px;display:flex;align-items:center;gap:18px;padding:0 22px">{logo(D, k, 86)}'
                f'<div><div style="font-family:Anton;font-size:34px;color:#fff">{C.esc(t["name"].upper())}</div>'
                f'<div style="font-family:Anton;font-size:46px;color:{c2};margin-top:4px">{t["w"]}-{t["l"]} <span style="font-size:28px;color:#c9ccd0">· TAR {t["rank0"]}</span></div></div></div>')
    body = (f'<div style="position:absolute;left:56px;top:372px;font-family:DMSans;font-weight:800;font-size:19px;letter-spacing:4px;color:#2dd4bf">BETTER THAN THEIR RECORD</div>'
            f'<div style="position:absolute;left:554px;top:372px;font-family:DMSans;font-weight:800;font-size:19px;letter-spacing:4px;color:#fb7185">RECORD AHEAD OF THEIR PLAY</div>'
            + "".join(card(k, 56, 412 + i * 196, True) for i, k in enumerate(behind))
            + "".join(card(k, 554, 412 + i * 196, False) for i, k in enumerate(ahead)))
    b0, a0 = T[behind[0]], T[ahead[0]]
    sub = f"{b0['name']} is {b0['w']}-{b0['l']} and No. {b0['rank0']} in TAR. {a0['name']} is {a0['w']}-{a0['l']} and No. {a0['rank0']}."
    html = shell("BETTER THAN THEIR RECORD", "BETTER THAN THEIR RECORD", sub, body, label)
    cap = ["Résumé vs. Reality: records say one thing, the underlying numbers say another.", "",
           "Better than their record:"] + [f"• {T[k]['name']} ({T[k]['w']}-{T[k]['l']}, TAR No. {T[k]['rank0']})" for k in behind] + \
          ["", "Record ahead of their play:"] + [f"• {T[k]['name']} ({T[k]['w']}-{T[k]['l']}, TAR No. {T[k]['rank0']})" for k in ahead] + \
          ["", "Which résumé is lying? cbbquant.com"]
    return sub, html, {"behind": behind, "ahead": ahead}, cap


def behind_the_ranking(D, label, date, tid=None):
    """One team whose TAR and AP rank differ by 15+ (or a top-10 TAR team): offensive and defensive four factors vs. the
    D-I average, sorted by how far each is from average. The largest edges explain the rating."""
    T, ap = teams(D), DL._ap()
    if tid is None:
        cands = sorted([k for k, t in T.items() if t.get("rank0") and t["rank0"] <= 30 and ((ap.get(k) or 30) - t["rank0"]) >= 15],
                       key=lambda k: T[k]["rank0"])
        if not cands:
            return None
        tid = cands[0]
    t = T[tid]
    avg = {k: sum(x[k] for x in T.values()) / len(T) for k in ("eFG", "tov", "orb", "ftr", "dEFG", "dTOV", "dORB", "dFTR")}
    good_high = {"eFG": 1, "tov": -1, "orb": 1, "ftr": 1, "dEFG": -1, "dTOV": 1, "dORB": -1, "dFTR": -1}
    names = {"eFG": "Effective FG%", "tov": "Turnover rate", "orb": "Off. rebound rate", "ftr": "Free-throw rate",
             "dEFG": "Opp. effective FG%", "dTOV": "Forced turnover rate", "dORB": "Opp. off. rebound rate", "dFTR": "Opp. free-throw rate"}
    rows = sorted(((k, t[k], avg[k], (t[k] - avg[k]) * good_high[k]) for k in avg), key=lambda r: -r[3])
    col = STYLE["BEHIND THE RANKING"]["accent"]
    mx = max(abs(r[3]) for r in rows) or 1
    def row(r, y):
        k, v, a, d = r
        w = 300 * abs(d) / mx
        c2 = "#4ade80" if d > 0 else "#fb7185"
        return (f'<div style="position:absolute;left:56px;right:56px;top:{y}px;height:86px;display:flex;align-items:center;border-bottom:1px solid rgba(255,255,255,.07)">'
                f'<div style="width:360px;font-family:DMSans;font-weight:700;font-size:24px;color:#fff">{names[k]}'
                f'<div style="font-size:15px;color:#9aa0a8;margin-top:4px;letter-spacing:2px">{"OFFENSE" if not k.startswith("d") else "DEFENSE"} · D-I AVG {a:.1f}</div></div>'
                f'<div style="width:110px;font-family:Anton;font-size:40px;color:#fff;text-align:right;padding-right:22px">{v:.1f}</div>'
                f'<div style="position:relative;flex:1;height:40px"><div style="position:absolute;left:{150 if d > 0 else 150 - w}px;width:{w}px;top:4px;height:32px;background:{c2};border-radius:5px"></div>'
                f'<div style="position:absolute;left:149px;top:0;width:2px;height:40px;background:rgba(255,255,255,.35)"></div></div></div>')
    body = (f'<div style="position:absolute;right:56px;top:30px">{logo(D, tid, 84)}</div>'
            + "".join(row(r, 392 + i * 92) for i, r in enumerate(rows)))
    best = rows[0]
    a_ = ap.get(tid)
    sub = f"TAR No. {t['rank0']}, {'unranked' if not a_ else 'AP No. ' + str(a_)}. The biggest reason: {names[best[0]].lower()} at {best[1]:.1f} vs. a D-I average of {best[2]:.1f}."
    html = shell("BEHIND THE RANKING", f"WHY TAR LOVES {t['name'].upper()}" if best[3] > 0 else f"BEHIND {t['name'].upper()}", sub, body, label)
    cap = [f"Behind the Ranking: why TAR has {t['name']} at No. {t['rank0']}{'' if a_ else ' while the poll has them unranked'}.", ""] + \
          [f"• {names[k]}: {v:.1f} (D-I avg {a:.1f})" for k, v, a, d in rows[:4]] + \
          ["", f"Is {t['name']} for real? Make your case.", "", "Every team's four factors: cbbquant.com"]
    return sub, html, {"team": tid, "factors": [(k, round(v, 1), round(a, 1)) for k, v, a, d in rows]}, cap


BUILDERS = {   # key: (series, builder, visual format, evergreen?)
    "valuation": ("VALUATION GAP", valuation_gap, "dumbbell-list", True),
    "regression": ("THE REGRESSION REPORT", regression_report, "variance-ledger", True),
    "contender": ("CONTENDER INDEX", contender_index, "heat-table", True),
    "resume": ("BETTER THAN THEIR RECORD", resume_vs_reality, "card-pairs", True),
    "behind": ("BEHIND THE RANKING", behind_the_ranking, "factor-bars", True),
    "identity": ("THE IDENTITY REPORT", identity_report, "radar", True),
    "confwars": ("CONFERENCE WARS", conference_wars, "heatmap", True),
    "built": ("BUILT DIFFERENT", built_different, "distribution", True),
    "onestat": ("ONE STAT THAT EXPLAINS EVERYTHING", one_stat, "single-stat", True),
    "danger": ("NOBODY WANTS TO PLAY THESE TEAMS", danger_zone, "card-grid", True),
    "march": ("IF MARCH STARTED TODAY", march_today, "seed-cards", True),
    "era": ("ERA VS ERA", lambda D, label, date: __import__("era").debate(D, label, date), "matchup-split", True),
}


def render_all(date, only=None, out=None):
    D = DL.Data(date)
    label = dt.date.fromisoformat(date).strftime("%B %-d, %Y")
    out = out or f"/tmp/franchise/{date}"
    os.makedirs(out, exist_ok=True)
    res = {}
    for k, (series, fn, *_r) in BUILDERS.items():
        if only and k not in only:
            continue
        r = fn(D, label, date)
        if not r:
            res[k] = {"skipped": "no qualifying finding today"}; continue
        sub, html, facts, cap = r
        p = os.path.join(out, f"{k}.png")
        DL.shoot(html, p)
        q = DL.QA.get(p, {})
        res[k] = {"series": series, "finding": sub, "png": p, "qa": q.get("ok"), "errors": q.get("errors"), "caption": "\n".join(cap)}
    return res



# ------------------------------------------------------------------ editorial calendar
QUIET_GAMES = 15


def history(days=14):
    """(series -> days since last post, format -> days since last post, days since last debate post) from published
    posts plus anything already scheduled."""
    import glob
    now = dt.datetime.now(dt.timezone.utc)
    rows = []
    try:
        rows += [(x.get("series"), x.get("format"), x.get("debate"), x.get("published_at")) for x in
                 json.load(open(os.path.join(ROOT, "social", "posts", "published.json")))]
    except Exception:
        pass
    for mp in glob.glob(os.path.join(ROOT, "social", "posts", "*", "*", "post.json")):
        try:
            m = json.load(open(mp))
            if m.get("status") == "scheduled":
                rows.append((m.get("series"), m.get("format"), (m.get("facts") or {}).get("debate"), m.get("publish_at")))
        except Exception:
            pass
    ser, fmt, deb = {}, {}, 99
    for sr, f, d_, t in rows:
        if not t:
            continue
        try:
            age = (now - dt.datetime.fromisoformat(t.replace("+0000", "+00:00"))).total_seconds() / 86400
        except Exception:
            continue
        age = max(0, age)
        if age > days:
            continue
        ser[sr] = min(ser.get(sr, 99), age)
        if f:
            fmt[f] = min(fmt.get(f, 99), age)
        if d_:
            deb = min(deb, age)
    return ser, fmt, deb


def quiet(D, date):
    try:
        mq = json.load(open(os.path.join(ROOT, "data", "marquee", f"{date}.json")))
        tier1 = sum(1 for g in mq.get("games", []) if g.get("tier") == 1)
    except Exception:
        tier1 = 0
    return len(D.d.get("games", [])) < QUIET_GAMES or tier1 == 0


def choose(D, date, label):
    """Score every concept that has a real finding today; return them best first with their scores."""
    ser, fmt, deb = history()
    try:
        sw = (json.load(open(os.path.join(ROOT, "social", "insights.json"))).get("series") or {})
    except Exception:
        sw = {}
    out = []
    for key, (series, fn, form, _ev) in BUILDERS.items():
        if ser.get(series, 99) < 6:                     # a franchise returns at most once every 6 days
            continue
        try:
            r = fn(D, label, date)
        except Exception as e:
            print(f"{key}: {str(e)[:120]}"); continue
        if not r:
            continue
        facts = r[2]
        sc = facts.get("strength", .6)
        sc += min(ser.get(series, 14), 14) / 14 * .5          # freshness of the topic
        sc -= .6 if fmt.get(form, 99) < 3 else 0              # no repeat visual format within 3 days
        sc += .3 if facts.get("debate") and deb >= 4 else 0  # a debate post every few days
        w = sw.get(series) or {}
        if w.get("n", 0) >= 3:
            sc *= w.get("weight", 1)                          # measured engagement
        out.append((round(sc, 3), key, form, r))
    return sorted(out, key=lambda x: -x[0])


def plan(date, now=None, reveal_only=False):
    """reveal_only=True: only package a promised ERA VS ERA result (the editorial engine,
    editorial_engine.py, now chooses the day's evergreen posts and calls this for reveals).

    Package today's evergreen editorial: 1 post on game-heavy days, 2 on quiet days (different visual formats),
    none on Saturday's big slate unless it's quiet. Picks, previews and recaps always come first."""
    import editorial as ED
    from zoneinfo import ZoneInfo
    CT, UTC = ZoneInfo("America/Chicago"), dt.timezone.utc
    now = now or dt.datetime.now(UTC)
    D = DL.Data(date)
    d0 = dt.date.fromisoformat(date)
    label = d0.strftime("%B %-d, %Y")
    q = quiet(D, date)
    want = 2 if q else (0 if d0.weekday() == 5 else 1)
    import glob
    mine = {v[0] for v in BUILDERS.values()}
    have = sum(1 for mp in glob.glob(os.path.join(ROOT, "social", "posts", date, "*", "post.json"))
               if json.load(open(mp)).get("series") in mine)
    want = max(0, want - have)                          # evergreen already scheduled today counts toward the quota
    import era as ERA
    pr = ERA.pending_reveal(date)
    rev = []
    if pr:      # a promised ERA VS ERA result always goes out the next day, even on a full slate
        f = pr["facts"]
        m = _package(date, d0, now, "ERA VS ERA", "era-vs-era-result", ERA.reveal(D, label, tuple(f["a"]), tuple(f["b"])),
                     "matchup-result", .99, dt.time(18, 41))
        if m:
            rev = [m]; want = max(0, want - 1)
    if reveal_only:
        return rev
    if not want:
        return rev
        print("calendar: today's evergreen slot is already filled"); return []
    ranked = choose(D, date, label)
    print("calendar:", [(k, s_) for s_, k, _, _ in ranked], "quiet" if q else "busy", "want", want)
    made, slots, used_fmt = [], [dt.time(9, 41), dt.time(20, 11)], set()
    for sc, key, form, r in ranked:
        if len(made) >= want:
            break
        if form in used_fmt:
            continue
        series = BUILDERS[key][0]
        meta = _package(date, d0, now, series, ED.slug(series), r, form, sc, slots[len(made)])
        if not meta:
            continue
        made.append(meta); used_fmt.add(form)
    return rev + made


def _package(date, d0, now, series, name, r, form, sc, slot):
    from zoneinfo import ZoneInfo
    CT, UTC = ZoneInfo("America/Chicago"), dt.timezone.utc
    if True:
        sub, html, facts, cap = r
        out = os.path.join(ROOT, "social", "posts", date, name)
        if os.path.exists(os.path.join(out, "post.json")):
            return None
        os.makedirs(out, exist_ok=True)
        DL.shoot(html, os.path.join(out, "post-1.png"))
        sw_, sh_ = DL.SIZES["story"]; xw, xh = DL.SIZES["x"]
        DL.shoot(DL.framed(os.path.join(out, "post-1.png"), "story"), os.path.join(out, "story-1.png"), sw_, sh_)
        DL.shoot(DL.framed(os.path.join(out, "post-1.png"), "x"), os.path.join(out, "x.png"), xw, xh)
        caption = "\n".join(cap) + "\n\n#CollegeBasketball #CBB #SportsAnalytics #CBBQuant\n"
        open(os.path.join(out, "caption.txt"), "w").write(caption)
        open(os.path.join(out, "x.txt"), "w").write(x_copy(series, sub))
        qa = DL.qa_summary(out, ["post-1.png"])
        at = max(dt.datetime.combine(d0, slot, CT).astimezone(UTC), now + dt.timedelta(minutes=30))
        meta = {"id": f"{date}/{name}", "date": date, "series": series, "kind": "feature", "teams": [], "visual_qa": qa,
                "why": f"editorial calendar (score {sc}): {sub}", "score": 60, "slides": ["post-1.png"], "story": ["story-1.png"],
                "format": form, "tipoff_utc": None, "publish_at": at.isoformat(), "stale_after": (at + dt.timedelta(hours=14)).isoformat(),
                "validate": not qa["ok"], "review_reason": None if qa["ok"] else "visual QA: " + "; ".join(qa["errors"][:3]),
                "sha256": DL.slides_sha(out, ["post-1.png"]), "status": "scheduled", "facts": facts}
        import closing as CL; CL.attach(out, meta)
        json.dump(meta, open(os.path.join(out, "post.json"), "w"), indent=1, default=str)
        print(json.dumps({k: meta[k] for k in ("id", "series", "format", "publish_at", "validate")}))
        return meta


def x_copy(series, finding):
    """X is not Instagram: one sharp line, the finding, a link. <= 270 characters."""
    s = f"{finding} {'#CBB' if len(finding) < 230 else ''}\n\n{series.title()} → cbbquant.com"
    return s[:270]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["render", "plan"])
    ap.add_argument("--date", required=True)
    ap.add_argument("--only")
    ap.add_argument("--out")
    x = ap.parse_args()
    if x.cmd == "plan":
        plan(x.date); sys.exit(0)
    r = render_all(x.date, set(x.only.split(",")) if x.only else None, x.out)
    print(json.dumps({k: {kk: vv for kk, vv in v.items() if kk != "caption"} for k, v in r.items()}, indent=1))

