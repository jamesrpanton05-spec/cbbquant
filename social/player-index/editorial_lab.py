#!/usr/bin/env python3
"""CBBQuant Editorial Lab: discovers new content opportunities in our own data and turns them into new concept families.

    python3 social/player-index/editorial_lab.py discover --date D [--min-new 5]   # weekly: invent >= 5 new families
    python3 social/player-index/editorial_lab.py findings --date D                  # every finding the miners see today
    python3 social/player-index/editorial_lab.py preview  --date D --out DIR        # render one story per lab family

A finding is a measured fact about today's data: a statistical relationship and the teams that break it, a rare
combination of strengths, a sustained rating climb, a team that towers over its league, one player carrying a good
team, a current profile that matches a past Final Four team, schedule or close-game extremes. Each miner works over
every metric "lens", so the space of possible concepts is large (hundreds of lens combinations) and changes with the data.

discover() groups today's findings into concept candidates (miner + lens), skips anything already in the library or
the lab, and registers the strongest new ones in social/editorial/lab/families.json as TRIAL families. From then on
the daily editorial engine re-evaluates them with fresh data every day (builder "lab:<family id>"), learns from their
Instagram results, and retires the ones that do not land. Nothing here is invented: every number comes from
data.json, players.json or history.json at render time; historical comparisons say "resemblance", never "prediction".

Experimental layouts (each a different graphic grammar, all on the shared quiet frame):
  scatter   every D-I team as a dot on two axes, the story teams highlighted with logos
  ladder    a vertical rank ladder with the story team climbing it
  lines     rank trajectories over time (sparklines)
  duo       two-axis cards: the two strengths side by side for each team
  island    one team against its conference distribution
  echo      today's team beside its historical comparable
"""
import argparse, datetime as dt, hashlib, json, math, os, statistics, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import concepts as C
import daily as DL
import engine_concepts as EC

ROOT = DL.ROOT
LAB = os.path.join(ROOT, "social", "editorial", "lab")
FAMS = os.path.join(LAB, "families.json")
W, H = 1080, 1350

# lens: key, label, higher-is-better (None = style, not strength), short word for titles, unit
LENS = {
    "adjO": ("offense", True, "OFFENSE", "adj. points per 100"), "adjD": ("defense", False, "DEFENSE", "adj. points allowed per 100"),
    "adjT": ("tempo", None, "PACE", "adj. possessions per 40"), "eFG": ("shooting (eFG%)", True, "SHOOTING", "eFG%"),
    "dEFG": ("shooting defense", False, "SHOT DEFENSE", "opp. eFG%"), "tov": ("ball security", False, "BALL SECURITY", "TO per 100"),
    "dTOV": ("forcing turnovers", True, "PRESSURE", "opp. TO per 100"), "orb": ("offensive rebounding", True, "OFFENSIVE GLASS", "OREB%"),
    "dORB": ("defensive rebounding", False, "DEFENSIVE GLASS", "opp. OREB%"), "ftr": ("getting to the line", True, "FREE THROWS", "FTA per 100 FGA"),
    "opp3P": ("3-point defense", False, "3PT DEFENSE", "opp. 3P%"), "sos": ("schedule strength", True, "SCHEDULE", "SOS"),
}
GROUP = {"adjO": "o", "eFG": "o", "tov": "o", "orb": "o", "ftr": "o", "adjD": "d", "dEFG": "d", "dTOV": "d", "dORB": "d", "opp3P": "d",
         "adjT": "pace", "sos": "sched"}
# names for strength pairings (miner "rare"); unnamed pairs fall back to "{A} + {B}"
PAIR_NAMES = {
    frozenset(("adjT", "adjD")): "FAST AND FEROCIOUS", frozenset(("orb", "dORB")): "GLASS EATERS", frozenset(("dTOV", "dEFG")): "NOWHERE TO HIDE",
    frozenset(("eFG", "tov")): "CLEAN AND CLINICAL", frozenset(("ftr", "orb")): "BULLY BALL", frozenset(("opp3P", "dEFG")): "NO CLEAN LOOKS",
    frozenset(("adjO", "sos")): "BATTLE-TESTED BUCKETS", frozenset(("adjD", "sos")): "DEFENSE THAT TRAVELS", frozenset(("eFG", "orb")): "SECOND CHANCES, FIRST-CLASS SHOTS",
    frozenset(("dTOV", "adjT")): "CHAOS MERCHANTS", frozenset(("tov", "dTOV")): "WINNING THE POSSESSION GAME", frozenset(("ftr", "dEFG")): "PHYSICAL ON BOTH ENDS",
    frozenset(("adjO", "adjD")): "BUILT ON BOTH ENDS", frozenset(("adjO", "opp3P")): "SCORE IT, RUN THEM OFF THE LINE",
    frozenset(("eFG", "dEFG")): "THE SHOT-MAKING GAP", frozenset(("orb", "dEFG")): "OWN THE PAINT", frozenset(("tov", "dORB")): "NO FREE POSSESSIONS",
    frozenset(("adjO", "dORB")): "ONE SHOT AND DONE", frozenset(("eFG", "dTOV")): "STEALS INTO BUCKETS", frozenset(("adjT", "adjO")): "FAST AND LETHAL",
    frozenset(("adjT", "dEFG")): "TEMPO WITH TEETH", frozenset(("adjT", "opp3P")): "RUN AND GUN, CLOSE OUT",
}
KIND_TITLES = {
    "outlier": "OFF THE TRENDLINE", "rare": None, "climb": "THE CLIMB", "island": "LEAGUE OF THEIR OWN", "carry": "CARRYING THE LOAD",
    "echo": "HISTORY RHYMES", "untested": "UNTESTED", "dangerous": "LIVING DANGEROUSLY", "slide": "THE SLIDE",
}
STYLE = {"bg": "#0a0c10", "ink": "#ffffff", "accent": "#8ef0ff"}
ACCENTS = ["#8ef0ff", "#ffd166", "#b9a4ff", "#7dffb0", "#ff9e7a", "#f7a8ff", "#9fd3ff"]


def accent_for(fid):
    return ACCENTS[int(hashlib.sha256(fid.encode()).hexdigest()[:6], 16) % len(ACCENTS)]


def lens_val(S, tid, k):
    return S.T[tid][k]


def lens_rank(S, k):
    if k not in S.rank:
        hib = LENS[k][1] is not False
        S.rank[k] = {t: i + 1 for i, t in enumerate(sorted(S.ids, key=lambda x: -S.T[x][k] if hib else S.T[x][k]))}
    return S.rank[k]


def pearson(xs, ys):
    mx, my = statistics.mean(xs), statistics.mean(ys)
    sx = math.sqrt(sum((x - mx) ** 2 for x in xs)); sy = math.sqrt(sum((y - my) ** 2 for y in ys))
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / (sx * sy) if sx and sy else 0


# ------------------------------------------------------------------ miners (each returns findings)
def m_outlier(S):
    """Strong league-wide relationship between two lenses, and the good teams furthest off the line."""
    out = []
    keys = [k for k in LENS if k != "sos"]
    for i, a in enumerate(keys):
        for b in keys[i + 1:]:
            xs = [S.T[t][a] for t in S.ids]; ys = [S.T[t][b] for t in S.ids]
            r = pearson(xs, ys)
            if abs(r) < .45:
                continue
            mx, my = statistics.mean(xs), statistics.mean(ys)
            slope = r * (statistics.pstdev(ys) / statistics.pstdev(xs))
            sd_res = statistics.pstdev([y - (my + slope * (x - mx)) for x, y in zip(xs, ys)]) or 1
            for t in S.ids:
                if S.r(t) > 60:
                    continue
                res = (S.T[t][b] - (my + slope * (S.T[t][a] - mx))) / sd_res
                if abs(res) >= 2.2 and abs(lens_rank(S, a)[t] - lens_rank(S, b)[t]) >= 80:   # the ranks must tell the story too
                    out.append({"kind": "outlier", "lens": [a, b], "teams": [t], "r": round(r, 2), "z": round(res, 2),
                                "strength": min(1, .45 + (abs(res) - 2.2) / 4 + (60 - S.r(t)) / 200)})
    return out


def m_rare(S):
    """Teams that are top-25 nationally in two strengths at once, when only a handful are."""
    out = []
    keys = [k for k in LENS if LENS[k][1] is not None or k == "adjT"]
    for i, a in enumerate(keys):
        for b in keys[i + 1:]:
            if GROUP[a] == GROUP[b]:                   # offense+shooting is not a rare combination
                continue
            ra, rb = lens_rank(S, a), lens_rank(S, b)
            top = [t for t in S.ids if ra[t] <= 25 and rb[t] <= 25]
            if 1 <= len(top) <= 4:
                out.append({"kind": "rare", "lens": [a, b], "teams": sorted(top, key=S.r),
                            "strength": min(1, .5 + (4 - len(top)) * .08 + (60 - min(S.r(t) for t in top)) / 200)})
    return out


def m_climb(S):
    """Sustained rating climbs (or slides) over the archived history, among teams now in the top 50."""
    out = []
    for t in S.ids:
        h = S.T[t].get("hist") or []
        if len(h) < 14 or S.r(t) > 50:
            continue
        old = h[-14]
        d = old[1] - S.r(t)
        if d >= 20:
            out.append({"kind": "climb", "lens": ["rank"], "teams": [t], "from": old[1], "since": old[0], "strength": min(1, .5 + d / 80)})
        elif d <= -15 and S.r(t) <= 30:
            out.append({"kind": "slide", "lens": ["rank"], "teams": [t], "from": old[1], "since": old[0], "strength": min(1, .45 + -d / 80)})
    return out


def m_island(S):
    """Teams that tower over their own league: rating far above the conference's next-best and median."""
    out = []
    confs = {}
    for t in S.ids:
        confs.setdefault(S.T[t]["conf"], []).append(t)
    for c, ts in confs.items():
        if len(ts) < 6:
            continue
        ts = sorted(ts, key=lambda t: -S.T[t]["tar0"])
        gap = S.T[ts[0]]["tar0"] - S.T[ts[1]]["tar0"]
        if gap >= 7 and S.r(ts[0]) <= 60:
            out.append({"kind": "island", "lens": ["conf"], "teams": [ts[0]], "conf": c, "gap": round(gap, 1),
                        "strength": min(1, .45 + gap / 30)})
    return out


def m_carry(S):
    """A good team leaning on one player more than anyone: highest usage + player rating share among top-50 teams."""
    out = []
    by = {}
    for p in S.D.players:
        if p.get("t") in S.T and (p.get("gp") or 0) >= 8 and p.get("usg") and p.get("ptar") is not None and (p.get("mpg") or 0) >= 24:
            by.setdefault(p["t"], []).append(p)
    for t, ps in by.items():
        if S.r(t) > 50 or len(ps) < 5:
            continue
        ps.sort(key=lambda p: -p["usg"])
        top = ps[0]
        if top["usg"] >= 30 and top["ppg"] >= 17:
            out.append({"kind": "carry", "lens": ["usg"], "teams": [t], "player": {k: top.get(k) for k in ("pid", "n", "usg", "ppg", "ts", "ptar", "y")},
                        "strength": min(1, .45 + (top["usg"] - 30) / 25 + (50 - S.r(t)) / 250)})
    return out


def m_echo(S):
    """Today's top teams vs every past Final Four team (history.json, end-of-season): nearest offense/defense/tempo
    percentile profile."""
    try:
        h = json.load(open(os.path.join(ROOT, "history.json")))
    except Exception:
        return []
    cols = h["cols"]; rows = [dict(zip(cols, r)) for r in h["rows"]]
    ff = [r for r in rows if r["rd"] >= 4]
    by_y = {}
    for r in rows:
        by_y.setdefault(r["y"], []).append(r)

    def pct(r):
        n = len(by_y[r["y"]])
        return (1 - (r["rkO"] - 1) / n, 1 - (r["rkD"] - 1) / n, sum(1 for x in by_y[r["y"]] if x["T"] < r["T"]) / n)
    rO, rD, rT = lens_rank(S, "adjO"), lens_rank(S, "adjD"), lens_rank(S, "adjT")
    out = []
    for t in sorted(S.ids, key=S.r)[:12]:
        cur = (1 - (rO[t] - 1) / S.N, 1 - (rD[t] - 1) / S.N, 1 - (rT[t] - 1) / S.N)
        best = min(ff, key=lambda r: sum((a - b) ** 2 * w for a, b, w in zip(pct(r), cur, (1, 1, .35))))
        d = math.sqrt(sum((a - b) ** 2 for a, b in zip(pct(best), cur)))
        if d <= .05:
            out.append({"kind": "echo", "lens": ["profile"], "teams": [t], "comp": {k: best[k] for k in ("y", "team", "rd", "rkO", "rkD", "seed")},
                        "strength": min(1, .55 + (.05 - d) * 6 + (12 - S.r(t)) / 60)})
    return out


def m_untested(S):
    """Top-30 teams with the softest schedules, and their opposites (top-30 with the hardest)."""
    out = []
    rs = lens_rank(S, "sos")
    good = [t for t in S.ids if S.r(t) <= 30]
    soft = sorted(good, key=lambda t: -rs[t])[:3]
    if soft and rs[soft[0]] >= 150:
        out.append({"kind": "untested", "lens": ["sos"], "teams": soft, "strength": min(1, .45 + rs[soft[0]] / 700)})
    return out


def m_dangerous(S):
    """Good teams whose record leans most on close-game luck (data.json luck = win% minus Pythagorean expectation)."""
    good = [t for t in S.ids if S.r(t) <= 60]
    lucky = sorted(good, key=lambda t: -S.T[t]["luck"])[:3]
    if lucky and S.T[lucky[0]]["luck"] >= .08:
        return [{"kind": "dangerous", "lens": ["luck"], "teams": lucky, "strength": min(1, .45 + S.T[lucky[0]]["luck"] * 3)}]
    return []


MINERS = [m_outlier, m_rare, m_climb, m_island, m_carry, m_echo, m_untested, m_dangerous]


def findings(S):
    out = []
    for m in MINERS:
        try:
            out += m(S)
        except Exception as e:
            print(f"miner {m.__name__}: {str(e)[:140]}")
    return out


# ------------------------------------------------------------------ concept identity
def family_id(f):
    return "lab_" + f["kind"] + ("_" + "_".join(f["lens"]) if f["lens"] and f["lens"][0] not in ("rank", "conf", "usg", "profile", "sos", "luck") else "")


def family_title(f):
    if f["kind"] == "rare":
        a, b = f["lens"]
        return PAIR_NAMES.get(frozenset((a, b))) or f"{LENS[a][2]} + {LENS[b][2]}"
    if f["kind"] == "outlier":
        a, b = f["lens"]
        return f"OFF THE TRENDLINE: {LENS[a][2]} VS {LENS[b][2]}"
    return KIND_TITLES[f["kind"]]


LAYOUT_FOR = {"outlier": "scatter", "rare": "duo", "climb": "lines", "slide": "lines", "island": "island", "carry": "ladder",
              "echo": "echo", "untested": "ladder", "dangerous": "ladder"}


def load_lab():
    try:
        return json.load(open(FAMS))
    except Exception:
        return {"families": {}, "weeks": {}}


def discover(date, min_new=5, write=True):
    """Weekly: register at least min_new new concept families (when the data supports them)."""
    S = EC.Ctx(date)
    lab = load_lab()
    lib = json.load(open(os.path.join(ROOT, "social", "editorial", "library.json")))
    known = set(lab["families"]) | set(lib["families"])
    groups = {}
    for f in findings(S):
        groups.setdefault(family_id(f), []).append(f)
    cands = sorted(((max(x["strength"] for x in fs), fid, fs[0]) for fid, fs in groups.items() if fid not in known), key=lambda c: -c[0])
    # diversity first: at most two new families per miner and one per lead team in one week
    picked, per_kind, lead = [], {}, set()
    for sc, fid, f in cands:
        if per_kind.get(f["kind"], 0) >= 2 or f["teams"][0] in lead:
            continue
        picked.append((sc, fid, f)); per_kind[f["kind"]] = per_kind.get(f["kind"], 0) + 1; lead.add(f["teams"][0])
    for sc, fid, f in cands:                       # top up to the weekly minimum if diversity left us short
        if len(picked) >= max(min_new, 5) + 2:
            break
        if (sc, fid, f) not in picked:
            picked.append((sc, fid, f))
    picked = picked[:max(min_new, 5) + 2]
    week = dt.date.fromisoformat(date).isocalendar()
    wk = f"{week[0]}-W{week[1]:02d}"
    added = []
    for sc, fid, f in picked:
        lab["families"][fid] = {"title": family_title(f).title() if f["kind"] != "rare" else family_title(f).title(), "series": family_title(f),
                                "builders": [f"lab:{fid}"], "kind": f["kind"], "lens": f["lens"], "layout": LAYOUT_FOR[f["kind"]],
                                "status": "trial", "cooldown_days": 5, "base": 1.0, "phases": ["nonconference", "conference", "championship_week", "tournament"],
                                "created": date, "week": wk, "first_finding": {k: v for k, v in f.items() if k not in ("strength",)}, "strength": round(sc, 3)}
        added.append(fid)
    lab["weeks"][wk] = {"date": date, "added": added, "candidates": len(cands), "findings": sum(len(v) for v in groups.values())}
    # retire lab families that have produced nothing for 6 weeks (the engine also retires on engagement)
    for fid, fam in lab["families"].items():
        try:
            age = (dt.date.fromisoformat(date) - dt.date.fromisoformat(fam["created"])).days
        except Exception:
            continue
        if fam["status"] == "trial" and age > 42 and not fam.get("posts"):
            fam["status"] = "retired"; fam["why"] = "no post in 6 weeks"
    if write:
        os.makedirs(LAB, exist_ok=True)
        json.dump(lab, open(FAMS, "w"), indent=1, default=str)
    return added, lab, len(cands)


# ------------------------------------------------------------------ layouts (experimental graphic grammars)
CSS = EC.CSS + """
.ax{font-family:DMSans;font-weight:800;font-size:17px;letter-spacing:3px;fill:#8a94a1}
.axn{font-family:Anton;font-size:30px;fill:#ffffff}
"""


def frame(acc, inner, idx=None, n=None):
    bg = (f'<div style="position:absolute;inset:0;background:radial-gradient(80% 50% at 0% 0%,{EC._rgba(acc, .14)},transparent 70%),'
          f'radial-gradient(60% 40% at 100% 100%,{EC._rgba(acc, .08)},transparent 70%)"></div>')
    pg = f'<div class="pg" style="color:#fff">{idx}/{n}</div>' if idx and n else ""
    return C.page(bg + inner + '<div class="wm" style="color:#fff">CBBQUANT</div>' + pg, CSS, STYLE["bg"], W, H)


def head(acc, kick, title, sub, top=96):
    return (f'<div style="position:absolute;left:64px;right:64px;top:{top}px"><div class="k" style="color:{acc}">{C.esc(kick)}</div>'
            f'<div class="h" style="color:#fff;font-size:{min(104, max(EC.fs(title, 950, 104), EC.fs(title, 1850, 74)))}px;margin-top:14px">{C.esc(title)}</div>'
            + (f'<div class="b" style="color:#aab2bd;font-size:26px;margin-top:14px">{C.esc(sub)}</div>' if sub else "") + '</div>')


def lay_scatter(S, acc, a, b, hi, title, sub):
    """Every D-I team as a dot; highlighted teams carry their logos."""
    x0, y0, w, h = 110, 400, 860, 760
    sa = -1 if LENS[a][1] is False else 1; sb = -1 if LENS[b][1] is False else 1      # "better" is always up / right
    xs = [sa * S.T[t][a] for t in S.ids]; ys = [sb * S.T[t][b] for t in S.ids]
    lo_x, hi_x, lo_y, hi_y = min(xs), max(xs), min(ys), max(ys)
    fx = lambda v: x0 + (sa * v - lo_x) / (hi_x - lo_x or 1) * w
    fy = lambda v: y0 + h - (sb * v - lo_y) / (hi_y - lo_y or 1) * h
    dots = "".join(f'<circle cx="{fx(S.T[t][a]):.1f}" cy="{fy(S.T[t][b]):.1f}" r="5" fill="rgba(255,255,255,.22)"/>' for t in S.ids if t not in hi)
    svg = (f'<svg width="1080" height="1350" style="position:absolute;left:0;top:0">{dots}'
           f'<line x1="{x0}" y1="{y0 + h}" x2="{x0 + w}" y2="{y0 + h}" stroke="#2c3440" stroke-width="2"/>'
           f'<line x1="{x0}" y1="{y0}" x2="{x0}" y2="{y0 + h}" stroke="#2c3440" stroke-width="2"/>'
           f'<text x="{x0 + w}" y="{y0 + h + 44}" text-anchor="end" class="ax">BETTER {C.esc(LENS[a][2])} →</text>'
           f'<text x="{x0}" y="{y0 - 22}" class="ax">↑ BETTER {C.esc(LENS[b][2])}</text>'
           + "".join(f'<circle cx="{fx(S.T[t][a]):.1f}" cy="{fy(S.T[t][b]):.1f}" r="13" fill="{acc}"/>' for t in hi) + '</svg>')
    logos = "".join(f'<div style="position:absolute;left:{min(900, max(70, fx(S.T[t][a]) - 46)):.0f}px;top:{min(1080, max(380, fy(S.T[t][b]) + (24 if fy(S.T[t][b]) < 520 else -112))):.0f}px">{EC.logo(S, t, 92, 80, STYLE["bg"])}</div>' for t in hi)
    return head(acc, "OFF THE TRENDLINE", title, sub) + svg + logos


def lay_duo(S, acc, a, b, teams, title, sub):
    ra, rb = lens_rank(S, a), lens_rank(S, b)
    cards = ""
    for t in teams[:4]:
        cards += (f'<div class="row" style="gap:28px;padding:26px 30px;margin-top:22px;border:1px solid {EC._rgba(acc, .35)};border-radius:22px;background:rgba(255,255,255,.03)">'
                  f'{EC.logo(S, t, 130, 116, STYLE["bg"])}<div style="flex:1"><div class="h" style="color:#fff;font-size:{EC.fs(EC.name(S, t), 380, 56)}px">{C.esc(EC.name(S, t))}</div>'
                  f'<div class="b" style="color:#9aa4ae;font-size:22px;margin-top:6px">No. {S.r(t)} overall · {S.T[t]["w"]}-{S.T[t]["l"]}</div></div>'
                  f'<div style="text-align:center;width:150px"><div class="h" style="color:{acc};font-size:62px">{EC.ordn(ra[t])}</div><div class="k" style="color:#9aa4ae;font-size:13px;letter-spacing:3px">{C.esc(LENS[a][2])}</div></div>'
                  f'<div style="text-align:center;width:150px"><div class="h" style="color:{acc};font-size:62px">{EC.ordn(rb[t])}</div><div class="k" style="color:#9aa4ae;font-size:13px;letter-spacing:3px">{C.esc(LENS[b][2])}</div></div></div>')
    top = 420 + (4 - min(4, len(teams))) * 90
    return head(acc, "RARE BREED", title, sub) + f'<div style="position:absolute;left:64px;right:64px;top:{top}px">{cards}</div>'


def lay_lines(S, acc, teams, title, sub):
    x0, y0, w, h = 120, 420, 860, 660
    hs = {t: [x for x in (S.T[t].get("hist") or [])][-21:] for t in teams[:4]}
    mx = max(max(r for _, r, _ in v) for v in hs.values() if v) or 1
    fy = lambda r: y0 + (r - 1) / (mx - 1 or 1) * h                       # rank 1 at the top
    paths, labels = "", ""
    for i, (t, v) in enumerate(hs.items()):
        if not v:
            continue
        col = acc if i == 0 else EC._rgba("#ffffff", .5 - i * .1)
        pts = " ".join(f"{x0 + j / max(1, len(v) - 1) * w:.0f},{fy(r):.0f}" for j, (_, r, _) in enumerate(v))
        paths += f'<polyline points="{pts}" fill="none" stroke="{col}" stroke-width="{7 if i == 0 else 4}" stroke-linejoin="round"/>'
        labels += f'<div style="position:absolute;left:{x0 + w - 40}px;top:{fy(v[-1][1]) - 40:.0f}px">{EC.logo(S, t, 80, 70, STYLE["bg"])}</div>'
    first, last = hs[teams[0]][0][0], hs[teams[0]][-1][0]
    v0 = hs[teams[0]]
    labels += (f'<div class="h" style="position:absolute;left:{x0 - 10}px;top:{fy(v0[0][1]) + 18:.0f}px;color:#fff;font-size:44px">No. {v0[0][1]}</div>'
               f'<div class="h" style="position:absolute;left:{x0 + w - 230}px;top:{fy(v0[-1][1]) - 70:.0f}px;color:{acc};font-size:56px">No. {v0[-1][1]}</div>')
    svg = (f'<svg width="1080" height="1350" style="position:absolute;left:0;top:0">'
           f'<text x="{x0}" y="{y0 - 24}" class="ax">RANK IN OUR RATINGS (TOP = NO. 1)</text>'
           f'<text x="{x0}" y="{y0 + h + 50}" class="ax">{C.esc(first.upper())}</text><text x="{x0 + w}" y="{y0 + h + 50}" text-anchor="end" class="ax">{C.esc(last.upper())}</text>'
           f'{paths}</svg>')
    return head(acc, "THE TRAJECTORY", title, sub) + svg + labels


def lay_ladder(S, acc, rows, title, sub, kick):
    s = ""
    for lab, tid, big, small in rows[:6]:
        s += (f'<div class="row" style="gap:24px;height:128px;border-bottom:1px solid rgba(255,255,255,.08)">{EC.logo(S, tid, 96, 86, STYLE["bg"])}'
              f'<div style="flex:1"><div class="h" style="color:#fff;font-size:{EC.fs(lab, 520, 52)}px">{C.esc(lab)}</div><div class="b" style="color:#9aa4ae;font-size:22px;margin-top:6px">{C.esc(small)}</div></div>'
              f'<div class="h" style="color:{acc};font-size:64px">{C.esc(big)}</div></div>')
    return head(acc, kick, title, sub) + f'<div style="position:absolute;left:64px;right:64px;top:400px">{s}</div>'


def lay_island(S, acc, tid, conf, title, sub):
    ts = sorted([t for t in S.ids if S.T[t]["conf"] == conf], key=lambda t: -S.T[t]["tar0"])
    lo, hi = min(S.T[t]["tar0"] for t in ts), max(S.T[t]["tar0"] for t in ts)
    fx = lambda v: 140 + (v - lo) / (hi - lo or 1) * 760
    y = 930
    dots = "".join(f'<div style="position:absolute;left:{fx(S.T[t]["tar0"]) - 30:.0f}px;top:{y + 30 + (i % 3) * 70}px">{EC.logo(S, t, 60, 54, STYLE["bg"])}</div>' for i, t in enumerate(ts[1:]))
    hx = fx(S.T[tid]["tar0"])
    hero = f'<div style="position:absolute;left:{min(820, hx - 110):.0f}px;top:{y - 330}px">{EC.logo(S, tid, 220, 200, STYLE["bg"])}</div>'
    x2 = fx(S.T[ts[1]]["tar0"])
    gap = S.T[tid]["tar0"] - S.T[ts[1]]["tar0"]
    br = (f'<div style="position:absolute;left:{x2:.0f}px;width:{hx - x2:.0f}px;top:{y - 90}px;height:30px;border:3px solid {acc};border-bottom:none"></div>'
          f'<div class="h" style="position:absolute;left:{x2:.0f}px;width:{hx - x2:.0f}px;top:{y - 160}px;text-align:center;color:{acc};font-size:50px">+{gap:.1f}</div>')
    axis = (f'<div style="position:absolute;left:120px;right:120px;top:{y}px;height:3px;background:{EC._rgba(acc, .5)}"></div>'
            f'<div class="k" style="position:absolute;left:120px;top:{y + 260}px;color:#8a94a1;font-size:15px">{C.esc(conf.upper())} TEAMS BY RATING (POINTS PER 100 VS. AN AVERAGE TEAM) →</div>')
    return head(acc, "LEAGUE OF THEIR OWN", title, sub) + axis + br + hero + dots


def lay_echo(S, acc, tid, comp, title, sub):
    rO, rD = lens_rank(S, "adjO")[tid], lens_rank(S, "adjD")[tid]
    rd = {4: "Final Four", 5: "national runner-up", 6: "national champion"}.get(comp["rd"], "Final Four")
    col = lambda big, lab: (f'<div style="flex:1;text-align:center"><div class="h" style="color:{acc};font-size:74px">{big}</div>'
                            f'<div class="k" style="color:#9aa4ae;font-size:14px;letter-spacing:3px;margin-top:6px">{lab}</div></div>')
    return (head(acc, "HISTORY RHYMES", title, sub) +
            f'<div class="row" style="position:absolute;left:64px;right:64px;top:440px;gap:40px">'
            f'<div style="flex:1;text-align:center">{EC.logo(S, tid, 220, 200, STYLE["bg"])}<div class="h" style="color:#fff;font-size:50px;margin-top:16px">{C.esc(EC.name(S, tid))}</div>'
            f'<div class="k" style="color:#9aa4ae;font-size:15px;margin-top:6px">TODAY</div></div>'
            f'<div class="s" style="color:{acc};font-size:80px">≈</div>'
            f'<div style="flex:1;text-align:center"><div class="h" style="color:#fff;font-size:120px;line-height:1.6">{comp["y"]}</div>'
            f'<div class="h" style="color:#fff;font-size:50px">{C.esc(comp["team"].replace(".", ""))}</div>'
            f'<div class="k" style="color:#9aa4ae;font-size:15px;margin-top:6px">{C.esc(rd.upper())}</div></div></div>'
            f'<div class="row" style="position:absolute;left:64px;right:64px;top:900px;border-top:1px solid {EC._rgba(acc, .3)};padding-top:30px">'
            + col(EC.ordn(rO), "OFFENSE NOW") + col(EC.ordn(comp["rkO"]), f"OFFENSE {comp['y']}") + col(EC.ordn(rD), "DEFENSE NOW") + col(EC.ordn(comp["rkD"]), f"DEFENSE {comp['y']}") +
            '</div><div class="b" style="position:absolute;left:64px;right:64px;top:1150px;color:#7d8794;font-size:20px">Then: final-season BartTorvik ranks. Now: our schedule-adjusted ranks. A resemblance, not a prediction.</div>')


# ------------------------------------------------------------------ build stories for a lab family
def build(fid, S, fam=None):
    fam = fam or load_lab()["families"].get(fid)
    if not fam:
        return []
    acc = accent_for(fid)
    fs = [f for f in findings_for(S, fam["kind"]) if family_id(f) == fid]
    out = []
    for f in sorted(fs, key=lambda f: -f["strength"])[:2]:
        t0 = f["teams"][0]; nm = EC.name(S, t0)
        k = f["kind"]; series = fam["series"]; cap, x, hook, ev = [], "", "", None
        if k == "outlier":
            a, b = f["lens"]
            ra_, rb_ = lens_rank(S, a)[t0], lens_rank(S, b)[t0]
            sgn = (-1 if LENS[a][1] is False else 1) * (-1 if LENS[b][1] is False else 1)
            f = dict(f, r=round(f["r"] * sgn, 2))                     # sign as drawn: better is up and to the right
            hook = f"{nm}: {EC.ordn(ra_)} in {LENS[a][0]}, {EC.ordn(rb_)} in {LENS[b][0]}."
            body = lay_scatter(S, acc, a, b, [t0], hook, f"Across all {S.N} teams those two usually travel together (correlation {f['r']:+.2f}). {nm} is one of the furthest from the line.")
            cap = [hook, "", f"Across Division I, {LENS[a][0]} and {LENS[b][0]} usually go hand in hand (correlation {f['r']:+.2f}). {nm} is {abs(f['z']):.1f} standard deviations off that line.",
                   f"No. {S.r(t0)} overall in our ratings."]
            x = f"{nm}: {EC.ordn(ra_)} in {LENS[a][0]}, {EC.ordn(rb_)} in {LENS[b][0]}. One of the biggest outliers in D-I."
        elif k == "rare":
            a, b = f["lens"]; ts = f["teams"]
            only = {1: f"{EC.name(S, ts[0])} is the only team", 2: "Only two teams are", 3: "Only three teams are", 4: "Only four teams are"}[len(ts)]
            hook = f"{only} top 25 in both {LENS[a][0]} and {LENS[b][0]}."
            body = lay_duo(S, acc, a, b, ts, hook, f"National ranks out of {S.N}.")
            cap = [hook, "", "  ·  ".join(f"{EC.name(S, t)} ({EC.ordn(lens_rank(S, a)[t])} / {EC.ordn(lens_rank(S, b)[t])})" for t in ts)]
            x = hook + " " + ", ".join(EC.name(S, t) for t in ts) + "."
        elif k in ("climb", "slide"):
            d = f["from"] - S.r(t0)
            hook = (f"{nm}: No. {f['from']} to No. {S.r(t0)} since {f['since']}." if k == "climb" else f"{nm}: No. {f['from']} to No. {S.r(t0)} since {f['since']}.")
            body = lay_lines(S, acc, [t0], hook, "Daily rank in our ratings over the last three weeks.")
            cap = [hook, "", ("Nobody in the top 50 has climbed further over that stretch." if k == "climb" else "One of the steepest drops among teams still in our top 30."),
                   f"Record now: {S.T[t0]['w']}-{S.T[t0]['l']}."]
            x = hook
        elif k == "island":
            hook = f"{nm} is {f['gap']:.1f} points per 100 possessions better than anyone else in the {f['conf']}."
            body = lay_island(S, acc, t0, f["conf"], f"{nm} and everyone else", hook)
            cap = [hook, "", f"No. {S.r(t0)} nationally in our ratings. The gap to the next-best {f['conf']} team is the size of the gap between a top-40 team and an average one."
                   if f["gap"] >= 12 else f"No. {S.r(t0)} nationally in our ratings."]
            x = hook
        elif k == "carry":
            p = f["player"]
            hook = f"{p['n']} uses {p['usg']:.0f}% of {nm}'s possessions while on the floor."
            rows = []
            team_ps = sorted([q for q in S.D.players if q.get("t") == t0 and (q.get("mpg") or 0) >= 15], key=lambda q: -(q.get("usg") or 0))[:5]
            rows = [(q["n"], t0, f"{q['usg']:.0f}%", f"{q['ppg']:.1f} PPG · TS {q.get('ts') or 0:.1f}%") for q in team_ps]
            body = lay_ladder(S, acc, rows, hook, f"Usage rate: share of team possessions a player finishes while on the floor. {nm} is No. {S.r(t0)} in our ratings.", "CARRYING THE LOAD")
            cap = [hook, "", f"{p['ppg']:.1f} points per game for a team ranked No. {S.r(t0)} in our ratings. Heavy lifting, or a warning sign for March?"]
            x = hook
        elif k == "echo":
            c = f["comp"]
            hook = f"{nm}'s profile looks a lot like {c['y']} {c['team'].replace('.', '')}."
            body = lay_echo(S, acc, t0, c, hook, "Closest past Final Four profile: offense, defense and tempo percentiles.")
            cap = [hook, "", f"That team reached the {'title game' if c['rd'] == 5 else 'national title' if c['rd'] == 6 else 'Final Four'}. A resemblance, not a prediction."]
            x = hook
        elif k == "untested":
            ts = f["teams"]
            rows = [(EC.name(S, t), t, EC.ordn(lens_rank(S, 'sos')[t]), f"No. {S.r(t)} in our ratings · {S.T[t]['w']}-{S.T[t]['l']}") for t in ts]
            hook = f"{nm} is No. {S.r(t0)} in our ratings with the {EC.ordn(lens_rank(S, 'sos')[t0])}-toughest schedule."
            body = lay_ladder(S, acc, rows, "Good teams, soft schedules", "Schedule-strength rank out of " + str(S.N) + " among teams in our top 30.", "UNTESTED")
            cap = [hook, "", "Who's for real once conference play hits?"]
            x = hook
        elif k == "dangerous":
            ts = f["teams"]
            rows = [(EC.name(S, t), t, f"{S.T[t]['luck']:+.3f}", f"{S.T[t]['w']}-{S.T[t]['l']} · No. {S.r(t)} in our ratings") for t in ts]
            hook = f"{nm} has won more games than its scoring margin says it should."
            body = lay_ladder(S, acc, rows, "Living on the edge", "Luck = win% minus expected win% from points scored and allowed. Positive = more wins than the margin suggests.", "LIVING DANGEROUSLY")
            cap = [hook, "", "Close games tend to even out over a season. Which of these teams is the real deal?"]
            x = hook
        else:
            continue
        slides = [frame(acc, body)]
        facts = {"lab_family": fid, "finding": {kk: vv for kk, vv in f.items() if kk != "strength"}, "teams": EC.team_facts(S, f["teams"][:6])}
        st = EC.Story(fid, series, slides, facts, cap, x, f["teams"][:4], f["strength"], f"{fid}|{'|'.join(f['teams'][:2])}",
                      fam.get("layout", "lab"), hook)
        st.layout = fam.get("layout", "lab")
        out.append(st)
    return out


def findings_for(S, kind):
    m = {"outlier": m_outlier, "rare": m_rare, "climb": m_climb, "slide": m_climb, "island": m_island, "carry": m_carry,
         "echo": m_echo, "untested": m_untested, "dangerous": m_dangerous}[kind]
    key = "_cache_" + m.__name__
    if not hasattr(S, key):
        setattr(S, key, m(S))
    return getattr(S, key)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["discover", "findings", "preview"])
    ap.add_argument("--date", default=dt.date.today().isoformat())
    ap.add_argument("--min-new", type=int, default=5)
    ap.add_argument("--out")
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    if a.cmd == "findings":
        S = EC.Ctx(a.date)
        fs = findings(S)
        print(json.dumps({"n": len(fs), "by_kind": {k: sum(1 for f in fs if f["kind"] == k) for k in KIND_TITLES},
                          "top": sorted(fs, key=lambda f: -f["strength"])[:15]}, indent=1, default=str))
    elif a.cmd == "discover":
        added, lab, n = discover(a.date, a.min_new, write=not a.dry)
        print(json.dumps({"added": [(f, lab["families"][f]["series"]) for f in added], "candidates": n}, indent=1))
    else:
        S = EC.Ctx(a.date); os.makedirs(a.out, exist_ok=True)
        for fid, fam in load_lab()["families"].items():
            st = build(fid, S, fam)
            if st:
                DL.shoot(st[0].slides[0], os.path.join(a.out, f"{fid}.png")); print(fid, "|", st[0].hook)
