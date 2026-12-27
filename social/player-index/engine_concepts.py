#!/usr/bin/env python3
"""Concept builders for the CBBQuant Dynamic Editorial Engine (social/player-index/editorial_engine.py).

Every builder takes the day's context S and returns a list of Story candidates (possibly empty). A builder only
returns a story when the data supports a real finding: no finding, no story. Every number on a slide is read from the
repo's own data at render time and frozen into Story.facts, so the publish-time fact check can verify it.

Data used: data.json (live team ratings, records, rating history, yesterday's finals), players.json, history.json
(BartTorvik end-of-season profiles 2008+, labelled as such), data/history/games (ESPN box scores 2002+),
social/data/ap_poll.json. Nothing is estimated, imputed or invented.

Visual direction: each concept family has its own identity (palette, motif, typography mix). No orange frame and no
big CBBQuant headline: one small wordmark per slide. Slide 1 is the hook; the following slides carry the evidence.
"""
import datetime as dt, gzip, hashlib, json, math, os, random, sys
from dataclasses import dataclass, field

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import concepts as C
import daily as DL

ROOT = DL.ROOT
W, H = 1080, 1350


@dataclass
class Story:
    concept: str                 # library id, e.g. "nobody_talking"
    series: str                  # the on-graphic / ledger name, e.g. "NOBODY'S TALKING ABOUT THIS"
    slides: list                 # html per slide (1080x1350); slide 1 is the hook
    facts: dict
    caption: list
    x: str
    teams: list = field(default_factory=list)
    stat: float = .5             # 0..1 statistical strength of the finding (how remarkable it is)
    key: str = ""                # repetition key: concept + subject (+ lens)
    form: str = "carousel"       # visual format family, used to avoid two lookalike posts in a day
    hook: str = ""
    timely: float = 1.0          # >1 when the story is tied to today's news (a result, a date)


# ------------------------------------------------------------------ identities (one per concept family)
STYLES = {
    "nobody_talking":  {"bg": "#0b0d12", "ink": "#ffffff", "accent": "#7cf2c5", "motif": "scan", "kick": "NOBODY'S TALKING ABOUT THIS"},
    "numbers":         {"bg": "#0a0a0a", "ink": "#ffffff", "accent": "#ffd23f", "motif": "bignum", "kick": "THE NUMBERS DON'T LIE"},
    "blind":           {"bg": "#101418", "ink": "#ffffff", "accent": "#9db4ff", "motif": "redact", "kick": "BLIND RANKINGS"},
    "sbc":             {"bg": "#14100c", "ink": "#fff6ea", "accent": "#ff8a5b", "motif": "stripes", "kick": "START ONE · BENCH ONE · CUT ONE"},
    "statement":       {"bg": "#0c0c0f", "ink": "#ffffff", "accent": "#ff3b5c", "motif": "flash", "kick": "STATEMENT MADE"},
    "stock":           {"bg": "#071018", "ink": "#ffffff", "accent": "#3ee08f", "motif": "ticker", "kick": "STOCK WATCH"},
    "dna":             {"bg": "#0d0a14", "ink": "#ffffff", "accent": "#c79bff", "motif": "helix", "kick": "MARCH DNA"},
    "debate":          {"bg": "#111111", "ink": "#ffffff", "accent": "#ffb000", "motif": "quote", "kick": "THE DEBATE"},
    "onthisday":       {"bg": "#f1e9da", "ink": "#1b1712", "accent": "#a4372b", "motif": "paper", "kick": "ON THIS DAY"},
    "weekend":         {"bg": "#0b1020", "ink": "#ffffff", "accent": "#5ec8ff", "motif": "grid", "kick": "THE WEEKEND AGENDA"},
    "resume":          {"bg": "#0e1210", "ink": "#ffffff", "accent": "#e9d38c", "motif": "rule", "kick": "THE RESUMÉ TEST"},
}


def _rgba(h, a):
    h = h.lstrip("#")
    return f"rgba({int(h[0:2], 16)},{int(h[2:4], 16)},{int(h[4:6], 16)},{a})"


def motif(st):
    a, k = st["accent"], st["motif"]
    if k == "scan":
        return (f'<div style="position:absolute;inset:0;background:repeating-linear-gradient(0deg,{_rgba(a, .045)} 0 1px,transparent 1px 7px)"></div>'
                f'<div style="position:absolute;inset:0;background:radial-gradient(70% 45% at 80% 10%,{_rgba(a, .16)},transparent 70%)"></div>')
    if k == "bignum":
        return f'<div style="position:absolute;inset:0;background:radial-gradient(90% 60% at 50% 40%,{_rgba(a, .10)},transparent 70%)"></div>'
    if k == "redact":
        return (f'<div style="position:absolute;inset:0;background:linear-gradient(160deg,#17202a,#0c1014 70%)"></div>'
                f'<div style="position:absolute;inset:0;background-image:radial-gradient({_rgba(a, .10)} 1px,transparent 1.2px);background-size:22px 22px"></div>')
    if k == "stripes":
        return f'<div style="position:absolute;inset:0;background:repeating-linear-gradient(135deg,{_rgba(a, .06)} 0 22px,transparent 22px 64px)"></div>'
    if k == "flash":
        return (f'<div style="position:absolute;inset:0;background:conic-gradient(from 200deg at 85% 0%,{_rgba(a, .22)},transparent 18%,transparent)"></div>'
                f'<div style="position:absolute;left:0;right:0;bottom:0;height:42%;background:linear-gradient(0deg,{_rgba(a, .10)},transparent)"></div>')
    if k == "ticker":
        return (f'<div style="position:absolute;inset:0;background-image:linear-gradient({_rgba(a, .07)} 1px,transparent 1px);background-size:100% 64px"></div>'
                f'<div style="position:absolute;inset:0;background:radial-gradient(60% 40% at 15% 0%,{_rgba(a, .15)},transparent 70%)"></div>')
    if k == "helix":
        return (f'<div style="position:absolute;inset:0;background:radial-gradient(50% 35% at 50% 0%,{_rgba(a, .22)},transparent 70%),'
                f'radial-gradient(40% 30% at 100% 100%,{_rgba("#5ad1ff", .12)},transparent 70%)"></div>')
    if k == "quote":
        q = (f'<svg width="520" height="420" viewBox="0 0 52 42" style="position:absolute;right:40px;top:60px">'
             f'<path fill="{_rgba(a, .08)}" d="M0 42V24C0 10 8 2 20 0l2 5C14 8 11 13 11 20h10v22zM30 42V24C30 10 38 2 50 0l2 5c-8 3-11 8-11 15h10v22z"/></svg>')
        return q
    if k == "paper":
        return ('<div style="position:absolute;inset:0;background:radial-gradient(120% 90% at 50% 0%,#faf5ea,#efe5d2 60%,#e2d5bc)"></div>'
                '<div style="position:absolute;inset:34px;border:2px solid rgba(27,23,18,.25)"></div>')
    if k == "grid":
        return (f'<div style="position:absolute;inset:0;background-image:linear-gradient({_rgba(a, .07)} 1px,transparent 1px),linear-gradient(90deg,{_rgba(a, .07)} 1px,transparent 1px);background-size:60px 60px"></div>'
                f'<div style="position:absolute;inset:0;background:radial-gradient(70% 50% at 50% 0%,{_rgba(a, .18)},transparent 70%)"></div>')
    if k == "rule":
        return f'<div style="position:absolute;left:64px;right:64px;top:64px;height:3px;background:{a}"></div>'
    return ""


CSS = """
.k{font-family:DMSans;font-weight:800;letter-spacing:7px;font-size:20px}
.h{font-family:Anton;line-height:.92;text-transform:uppercase}
.b{font-family:DMSans;font-weight:600;line-height:1.35}
.s{font-family:Cardo;font-style:italic}
.wm{position:absolute;right:56px;bottom:44px;font-family:DMSans;font-weight:800;letter-spacing:5px;font-size:15px;opacity:.55}
.pg{position:absolute;left:56px;bottom:44px;font-family:DMSans;font-weight:800;letter-spacing:4px;font-size:15px;opacity:.55}
.row{display:flex;align-items:center}
.cell{font-family:Anton;text-align:right}
"""


def page(st, inner, idx=None, n=None):
    ink = st["ink"]
    pg = f'<div class="pg" style="color:{ink}">{idx}/{n}</div>' if idx and n else ""
    body = motif(st) + inner + f'<div class="wm" style="color:{ink}">CBBQUANT</div>' + pg
    return C.page(body, CSS, st["bg"], W, H)


def logo(S, tid, w, h=None, bg=None, fill=.85):
    return DL.logo_box(tid, S.D, w, h or w, bg=bg or "#0b0d12", fill=fill)


def name(S, tid):
    return S.D.team(tid)["name"]


def ordn(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def fs(text, width, cap):
    return min(cap, C.fit(str(text).upper(), width, k=.45))


def team_facts(S, tids):
    return {t: {"name": name(S, t), "rank0": S.D.teams[t]["rank0"]} for t in tids}


# ------------------------------------------------------------------ metric lenses (Numbers Don't Lie generator)
# key, label, higher_is_better, unit, format
LENSES = [
    ("adjO", "adjusted offense", True, "points per 100 possessions", "{:.1f}"),
    ("adjD", "adjusted defense", False, "points allowed per 100 possessions", "{:.1f}"),
    ("adjT", "tempo", True, "adjusted possessions per 40 minutes", "{:.1f}"),
    ("eFG", "effective field-goal %", True, "eFG%", "{:.1f}%"),
    ("dEFG", "opponent effective field-goal %", False, "opponents' eFG%", "{:.1f}%"),
    ("tov", "turnover rate", False, "turnovers per 100 possessions", "{:.1f}"),
    ("dTOV", "forced turnover rate", True, "opponent turnovers per 100 possessions", "{:.1f}"),
    ("orb", "offensive rebound rate", True, "offensive rebound %", "{:.1f}%"),
    ("dORB", "defensive rebounding", False, "opponent offensive rebound %", "{:.1f}%"),
    ("ftr", "free-throw rate", True, "FTA per 100 FGA", "{:.1f}"),
    ("opp3P", "3-point defense", False, "opponent 3P%", "{:.1f}%"),
]


NEUTRAL = {"adjT"}


class Ctx:
    """Everything a builder may read, computed once per run."""

    def __init__(self, date, now=None):
        self.date = date
        self.d0 = dt.date.fromisoformat(date)
        self.label = self.d0.strftime("%B %-d, %Y")
        self.now = now or dt.datetime.now(dt.timezone.utc)
        self.D = DL.Data(date)
        self.T = self.D.teams
        self.ids = list(self.T)
        self.N = len(self.ids)
        self.rank = {}
        for key, _, hib, *_ in LENSES:
            self.rank[key] = {t: i + 1 for i, t in enumerate(sorted(self.ids, key=lambda k: -self.T[k][key] if hib else self.T[k][key]))}
        try:
            ap = json.load(open(os.path.join(ROOT, "social", "data", "ap_poll.json")))
            self.ap = {r["id"]: r["rank"] for r in ap["teams"] if r.get("id")}
            self.ap_votes = {r["id"]: r.get("points", 0) for r in ap.get("others", []) if r.get("id")}
            self.ap_week = ap.get("week")
        except Exception:
            self.ap, self.ap_votes, self.ap_week = {}, {}, None
        sys.path.insert(0, os.path.join(ROOT, "social"))
        try:
            import engagement as EG
            self.EG, self.EGC = EG, EG.ctx()
        except Exception:
            self.EG = self.EGC = None
        m = self.d0.month
        self.offseason = (m == 4 and self.d0.day >= 9) or 5 <= m <= 10          # ratings describe last season
        self.rng = random.Random(int(hashlib.sha256(("engine:" + date).encode()).hexdigest()[:12], 16))

    def appeal(self, tids):
        if not self.EG or not tids:
            return .5
        try:
            return float(self.EG.story_appeal(tids, self.EGC))
        except Exception:
            return .5

    def tier1(self, tid):
        return bool(self.EG) and tid in getattr(self.EG, "TIER1", set())

    def r(self, tid):
        return self.T[tid]["rank0"]


def kpis(S, tid, st, top):
    t = S.T[tid]
    items = [("OUR RANK", f"No. {t['rank0']}"), ("RECORD", f"{t['w']}-{t['l']}"), ("OFFENSE", ordn(S.rank["adjO"][tid])), ("DEFENSE", ordn(S.rank["adjD"][tid]))]
    cells = "".join(f'<div style="flex:1;padding:22px 0;border-left:1px solid {_rgba(st["accent"], .35)};text-align:center">'
                    f'<div class="k" style="color:{st["accent"]};font-size:15px;letter-spacing:4px">{k}</div>'
                    f'<div class="h" style="color:{st["ink"]};font-size:58px;margin-top:10px">{v}</div></div>' for k, v in items)
    return (f'<div class="row" style="position:absolute;left:64px;right:64px;top:{top}px;border-top:1px solid {_rgba(st["accent"], .35)};'
            f'border-bottom:1px solid {_rgba(st["accent"], .35)}">{cells}</div>')


# ------------------------------------------------------------------ 1. NOBODY'S TALKING ABOUT THIS
def nobody_talking(S):
    st = STYLES["nobody_talking"]
    pool = [t for t in S.ids if t not in S.ap and S.ap_votes.get(t, 0) <= 15 and S.r(t) <= 30]
    out = []
    for tid in sorted(pool, key=S.r)[:3]:
        t = S.T[tid]
        below = sorted([a for a, rk in S.ap.items() if a in S.T and S.r(a) > S.r(tid)], key=lambda a: S.ap[a])
        if len(below) < 3:
            continue
        nm = name(S, tid)
        votes = S.ap_votes.get(tid, 0)
        vtxt = "zero AP votes" if not votes else f"{int(votes)} AP poll point{'s' if votes != 1 else ''}"
        hook = f"No. {t['rank0']} in our ratings. {vtxt[0].upper() + vtxt[1:]}."
        cover = (f'<div style="position:absolute;left:64px;right:64px;top:110px"><div class="k" style="color:{st["accent"]}">{st["kick"]}</div></div>'
                 f'<div style="position:absolute;left:0;right:0;top:250px;display:flex;justify-content:center">{logo(S, tid, 460, 420, st["bg"])}</div>'
                 f'<div style="position:absolute;left:64px;right:64px;top:760px">'
                 f'<div class="h" style="color:#fff;font-size:{fs(nm, 950, 150)}px">{C.esc(nm)}</div>'
                 f'<div class="h" style="color:{st["accent"]};font-size:84px;margin-top:18px">No. {t["rank0"]} in America.</div>'
                 f'<div class="b" style="color:#c9d1d9;font-size:32px;margin-top:22px">{C.esc(vtxt[0].upper() + vtxt[1:])} in this week\'s poll. '
                 f'{len(below)} ranked teams sit below them in our ratings.</div>'
                 f'<div class="row" style="gap:18px;margin-top:36px">' + "".join(logo(S, a, 92, 80, st["bg"]) for a in below[:7]) + '</div></div>')
        rows = ""
        for key, lab, *_ in LENSES[:8]:
            rk = S.rank[key][tid]
            bar = max(4, int(560 * (1 - (rk - 1) / S.N)))
            hot = rk <= 25
            rows += (f'<div class="row" style="height:74px;border-bottom:1px solid rgba(255,255,255,.08)">'
                     f'<div class="b" style="width:330px;color:#c9d1d9;font-size:25px">{C.esc(lab.capitalize())}</div>'
                     f'<div style="flex:1;height:18px;background:rgba(255,255,255,.06);border-radius:9px;overflow:hidden">'
                     f'<div style="width:{bar}px;height:100%;background:{st["accent"] if hot else "rgba(255,255,255,.35)"}"></div></div>'
                     f'<div class="cell" style="width:130px;color:{st["accent"] if hot else "#fff"};font-size:44px">{ordn(rk)}</div></div>')
        ev = (f'<div style="position:absolute;left:64px;right:64px;top:100px"><div class="k" style="color:{st["accent"]}">THE PROFILE</div>'
              f'<div class="h" style="color:#fff;font-size:96px;margin-top:14px">How {C.esc(nm)} gets it done</div>'
              f'<div class="b" style="color:#9aa4ae;font-size:24px;margin-top:12px">National rank out of {S.N} Division I teams. Schedule-adjusted where noted.</div>'
              f'<div style="margin-top:30px">{rows}</div></div>')
        cmp_rows = ""
        for a in below[:5]:
            cmp_rows += (f'<div class="row" style="gap:22px;height:96px;border-bottom:1px solid rgba(255,255,255,.08)">'
                         f'<div class="h" style="width:120px;color:#9aa4ae;font-size:40px">AP {S.ap[a]}</div>{logo(S, a, 72, 64, st["bg"])}'
                         f'<div class="h" style="flex:1;color:#fff;font-size:44px">{C.esc(name(S, a))}</div>'
                         f'<div class="b" style="color:#9aa4ae;font-size:24px">our No.</div><div class="cell" style="width:110px;color:#fff;font-size:52px">{S.r(a)}</div></div>')
        comp = (f'<div style="position:absolute;left:64px;right:64px;top:100px"><div class="k" style="color:{st["accent"]}">RANKED, BUT BEHIND THEM</div>'
                f'<div class="h" style="color:#fff;font-size:92px;margin-top:14px">They are No. {t["rank0"]}. These teams are not.</div>'
                f'<div style="margin-top:34px">{cmp_rows}</div>'
                f'<div class="b" style="color:#9aa4ae;font-size:23px;margin-top:26px">AP poll: {C.esc(S.ap_week or "latest")}. Our ratings through {C.esc(S.D.d.get("asOf") or "")}.</div></div>')
        slides = [page(st, cover), page(st, ev, 2, 3), page(st, comp, 3, 3)]
        facts = {"team": tid, "rank0": t["rank0"], "ap_points": votes, "ranked_below": {a: {"ap": S.ap[a], "rank0": S.r(a)} for a in below[:5]},
                 "ranks": {k: S.rank[k][tid] for k, *_ in LENSES[:8]}, "teams": team_facts(S, [tid] + below[:5])}
        cap = [f"Nobody's talking about {nm}. 👀", "",
               f"• No. {t['rank0']} in our ratings ({t['w']}-{t['l']})",
               f"• {vtxt[0].upper() + vtxt[1:]} in the AP poll ({S.ap_week or 'latest'})",
               f"• Rated ahead of {len(below)} AP-ranked teams", "",
               "Should they be ranked? Make the case below. 👇"]
        x = f"Nobody's talking about {nm}: No. {t['rank0']} in our ratings, {vtxt} in the AP poll, and rated ahead of {len(below)} ranked teams."
        stat = min(1, .45 + len(below) / 30 + (30 - t["rank0"]) / 60)
        out.append(Story("nobody_talking", "NOBODY'S TALKING ABOUT THIS", slides, facts, cap, x, [tid] + below[:2], stat,
                         f"nobody_talking|{tid}", "spotlight", hook))
    return out


# ------------------------------------------------------------------ 2. THE NUMBERS DON'T LIE (lens generator)
def numbers(S):
    """Generates findings from every metric lens and keeps the most surprising: (a) the national leader in a metric
    who is far from the top of the ratings, (b) a top-15 team with a glaring weakness (bottom third nationally)."""
    st = STYLES["numbers"]
    cands = []
    for key, lab, hib, unit, f in LENSES:
        if key in NEUTRAL:                       # tempo is a style, not a strength or a weakness
            continue
        rk = S.rank[key]
        leader = min(S.ids, key=lambda t: rk[t])
        if S.r(leader) >= 60:
            cands.append(("leader", key, leader, (S.r(leader) - 60) / 200 + .5))
        for t in S.ids:
            if S.r(t) <= 15 and rk[t] >= S.N * 2 // 3:
                cands.append(("weakness", key, t, (rk[t] / S.N - .66) * 1.5 + .55 + (15 - S.r(t)) / 60))
    out = []
    seen = set()
    for kind, key, tid, sc in sorted(cands, key=lambda c: -c[3]):
        if (key, tid) in seen or len(out) >= 4:
            continue
        seen.add((key, tid))
        _, lab, hib, unit, f = next(l for l in LENSES if l[0] == key)
        t = S.T[tid]; nm = name(S, tid); val = f.format(t[key]); rk = S.rank[key][tid]
        if kind == "leader":
            head = f"The best {lab} in America belongs to No. {t['rank0']}."
            big, kick2 = val, f"{ordn(rk)} IN {lab.upper()}"
            punch = f"{nm} lead the nation in {lab}. They are No. {t['rank0']} overall in our ratings."
        else:
            head = f"A top-{15 if t['rank0'] > 10 else 10} team with a {ordn(rk)}-ranked {lab}."
            big, kick2 = ordn(rk), f"{lab.upper()} · OUT OF {S.N}"
            punch = f"{nm} are No. {t['rank0']} in our ratings, but {ordn(rk)} in {lab} ({val})."
        cover = (f'<div style="position:absolute;left:64px;right:64px;top:110px"><div class="k" style="color:{st["accent"]}">{st["kick"]}</div></div>'
                 f'<div style="position:absolute;left:40px;right:40px;top:230px;text-align:center">'
                 f'<div class="h" style="color:{st["accent"]};font-size:{fs(big, 1000, 340)}px;line-height:.9">{C.esc(big)}</div>'
                 f'<div class="k" style="color:#fff;margin-top:18px">{C.esc(kick2)}</div></div>'
                 f'<div style="position:absolute;left:64px;right:64px;top:720px" class="row">'
                 f'{logo(S, tid, 200, 180, st["bg"])}<div style="margin-left:34px;flex:1">'
                 f'<div class="h" style="color:#fff;font-size:{fs(nm, 640, 110)}px">{C.esc(nm)}</div>'
                 f'<div class="b" style="color:#d0d0d0;font-size:30px;margin-top:14px">{C.esc(head)}</div></div></div>'
                 + kpis(S, tid, st, 1010))
        top = sorted(S.ids, key=lambda k: S.rank[key][k])[:6]
        if tid not in top:
            top = top[:5] + [tid]
        rows = ""
        for k2 in top:
            me = k2 == tid
            rows += (f'<div class="row" style="gap:22px;height:100px;border-bottom:1px solid rgba(255,255,255,.08);{"background:" + _rgba(st["accent"], .10) if me else ""}">'
                     f'<div class="h" style="width:110px;text-align:right;color:{st["accent"] if me else "#888"};font-size:46px">{S.rank[key][k2]}</div>'
                     f'{logo(S, k2, 74, 66, st["bg"])}<div class="h" style="flex:1;color:#fff;font-size:44px">{C.esc(name(S, k2))}</div>'
                     f'<div class="b" style="color:#888;font-size:22px;width:150px;text-align:right">our No. {S.r(k2)}</div>'
                     f'<div class="cell" style="width:170px;color:#fff;font-size:50px">{f.format(S.T[k2][key])}</div></div>')
        ev = (f'<div style="position:absolute;left:64px;right:64px;top:100px"><div class="k" style="color:{st["accent"]}">{C.esc(lab.upper())}</div>'
              f'<div class="h" style="color:#fff;font-size:96px;margin-top:14px">{"The national leaders" if kind == "leader" else "Where they rank"}</div>'
              f'<div class="b" style="color:#9a9a9a;font-size:24px;margin-top:12px">{C.esc(unit[0].upper() + unit[1:])}. Rank out of {S.N}.</div>'
              f'<div style="margin-top:30px">{rows}</div></div>')
        slides = [page(st, cover), page(st, ev, 2, 2)]
        facts = {"kind": kind, "lens": key, "team": tid, "value": t[key], "lens_rank": rk, "rank0": t["rank0"],
                 "table": {k2: {"rank": S.rank[key][k2], "value": S.T[k2][key]} for k2 in top}, "teams": team_facts(S, top)}
        cap = ["The numbers don't lie. 📊", "", punch, "",
               "Real strength or a warning sign? Tell us below. 👇"]
        x = punch
        out.append(Story("numbers", "THE NUMBERS DON'T LIE", slides, facts, cap, x, [tid], min(1, sc),
                         f"numbers|{key}|{tid}", "bignum", head))
    return out


# ------------------------------------------------------------------ 3. BLIND RANKINGS
def blind(S):
    """Two teams with near-identical ratings, one a national brand and one that isn't: anonymous profiles first,
    reveal on the last slide."""
    st = STYLES["blind"]
    out = []
    brands = [t for t in S.ids if S.tier1(t) and S.r(t) <= 60]
    for b in sorted(brands, key=S.r):
        mates = [t for t in S.ids if t != b and not S.tier1(t) and abs(S.r(t) - S.r(b)) <= 6 and S.r(t) <= 70]
        if not mates:
            continue
        o = min(mates, key=lambda t: abs(S.T[t]["tar0"] - S.T[b]["tar0"]))
        pair = [b, o]
        S.rng.shuffle(pair)                       # which side is "A" is random, reproducible per day
        A, B = pair
        mets = [("Record", lambda t: f'{S.T[t]["w"]}-{S.T[t]["l"]}'), ("Offense rank", lambda t: ordn(S.rank["adjO"][t])),
                ("Defense rank", lambda t: ordn(S.rank["adjD"][t])), ("Tempo rank", lambda t: ordn(S.rank["adjT"][t])),
                ("eFG%", lambda t: f'{S.T[t]["eFG"]:.1f}%'), ("Turnover rate", lambda t: f'{S.T[t]["tov"]:.1f}'),
                ("Off. rebound %", lambda t: f'{S.T[t]["orb"]:.1f}%'), ("Opp. 3P%", lambda t: f'{S.T[t]["opp3P"]:.1f}%'),
                ("Schedule strength", lambda t: f'{S.T[t]["sos"]:+.1f}')]

        def grid(reveal):
            hdr = (f'<div class="row" style="height:150px;border-bottom:2px solid rgba(255,255,255,.2)"><div style="width:330px"></div>')
            for t, lab in ((A, "TEAM A"), (B, "TEAM B")):
                inner = logo(S, t, 110, 100, st["bg"]) if reveal else f'<div class="h" style="font-size:64px;color:{st["accent"]}">{lab}</div>'
                hdr += f'<div style="flex:1;display:flex;justify-content:center">{inner}</div>'
            hdr += '</div>'
            rows = ""
            for lab, fn in mets:
                rows += (f'<div class="row" style="height:78px;border-bottom:1px solid rgba(255,255,255,.08)"><div class="b" style="width:330px;color:#b6c0cc;font-size:26px">{lab}</div>'
                         f'<div class="h" style="flex:1;text-align:center;color:#fff;font-size:46px">{fn(A)}</div>'
                         f'<div class="h" style="flex:1;text-align:center;color:#fff;font-size:46px">{fn(B)}</div></div>')
            return hdr + rows
        redbar = lambda w: f'<span style="display:inline-block;width:{w}px;height:64px;background:#000;vertical-align:middle;margin:0 8px"></span>'
        cover = (f'<div style="position:absolute;left:64px;right:64px;top:110px"><div class="k" style="color:{st["accent"]}">{st["kick"]}</div>'
                 f'<div class="h" style="color:#fff;font-size:150px;margin-top:40px">Which team<br>would you<br>rather have?</div>'
                 f'<div class="b" style="color:#b6c0cc;font-size:34px;margin-top:40px">Two teams our ratings separate by {abs(S.T[A]["tar0"] - S.T[B]["tar0"]):.1f} points per 100 possessions. '
                 f'One is a blue blood. One is not.</div>'
                 f'<div class="b" style="color:#fff;font-size:30px;margin-top:50px">Team A {redbar(300)}</div>'
                 f'<div class="b" style="color:#fff;font-size:30px;margin-top:24px">Team B {redbar(300)}</div>'
                 f'<div class="k" style="color:{st["accent"]};margin-top:60px">PICK ONE, THEN SWIPE →</div></div>')
        prof = (f'<div style="position:absolute;left:64px;right:64px;top:100px"><div class="k" style="color:{st["accent"]}">THE PROFILES</div>'
                f'<div class="h" style="color:#fff;font-size:96px;margin-top:14px">No names. Just numbers.</div>'
                f'<div style="margin-top:28px">{grid(False)}</div>'
                f'<div class="b" style="color:#8994a1;font-size:22px;margin-top:22px">National ranks out of {S.N}. Lock in your answer before the reveal.</div></div>')
        rev = (f'<div style="position:absolute;left:64px;right:64px;top:100px"><div class="k" style="color:{st["accent"]}">THE REVEAL</div>'
               f'<div class="h" style="color:#fff;font-size:{fs(name(S, A) + " vs " + name(S, B), 950, 104)}px;margin-top:14px">{C.esc(name(S, A))} <span style="color:{st["accent"]}">vs.</span> {C.esc(name(S, B))}</div>'
               f'<div style="margin-top:28px">{grid(True)}</div>'
               f'<div class="b" style="color:#b6c0cc;font-size:26px;margin-top:24px">Our ratings: {C.esc(name(S, A))} No. {S.r(A)} · {C.esc(name(S, B))} No. {S.r(B)}. Did you pick the name or the numbers?</div></div>')
        slides = [page(st, cover), page(st, prof, 2, 3), page(st, rev, 3, 3)]
        facts = {"a": A, "b": B, "brand": b, "profiles": {t: {lab: fn(t) for lab, fn in mets} for t in (A, B)}, "teams": team_facts(S, [A, B])}
        cap = ["Blind rankings. 🙈 Two résumés, no names.", "",
               "Pick Team A or Team B before you swipe to the reveal.", "",
               "Comment your pick first, then tell us if you changed your mind. 👇"]
        x = f"Blind rankings: two teams, near-identical numbers. One is {name(S, b)}. Could you tell which?"
        out.append(Story("blind", "BLIND RANKINGS", slides, facts, cap, x, [A, B], .62 + (6 - abs(S.r(A) - S.r(B))) / 40,
                         f"blind|{min(A, B)}|{max(A, B)}", "reveal", "Which team would you rather have?"))
        if len(out) >= 3:
            break
    return out


# ------------------------------------------------------------------ 4. START ONE · BENCH ONE · CUT ONE
def sbc(S):
    st = STYLES["sbc"]
    out = []
    pool = sorted([t for t in S.ids if S.tier1(t) and S.r(t) <= 45], key=S.r)
    for i in range(0, max(0, len(pool) - 2)):
        trio = pool[i:i + 3]
        if S.r(trio[-1]) - S.r(trio[0]) > 14:
            continue
        cols = ""
        for t in trio:
            T = S.T[t]
            cols += (f'<div style="flex:1;display:flex;flex-direction:column;align-items:center;text-align:center;padding:30px 12px;'
                     f'background:rgba(255,255,255,.04);border:1px solid {_rgba(st["accent"], .35)};border-radius:24px">'
                     f'{logo(S, t, 200, 180, st["bg"])}<div class="h" style="color:{st["ink"]};font-size:{fs(name(S, t), 280, 54)}px;margin-top:18px">{C.esc(name(S, t))}</div>'
                     f'<div class="h" style="color:{st["accent"]};font-size:66px;margin-top:16px">{T["w"]}-{T["l"]}</div>'
                     f'<div class="b" style="color:#d9cbb8;font-size:23px;margin-top:16px">No. {T["rank0"]} in our ratings<br>{ordn(S.rank["adjO"][t])} offense<br>{ordn(S.rank["adjD"][t])} defense</div></div>')
        cover = (f'<div style="position:absolute;left:56px;right:56px;top:100px"><div class="k" style="color:{st["accent"]}">{st["kick"]}</div>'
                 f'<div class="h" style="color:{st["ink"]};font-size:128px;margin-top:22px">Start one.<br>Bench one.<br>Cut one.</div></div>'
                 f'<div class="row" style="position:absolute;left:56px;right:56px;top:640px;gap:22px;align-items:stretch">{cols}</div>')
        rows = ""
        mets = [("Offense (adj.)", "adjO", "{:.1f}"), ("Defense (adj.)", "adjD", "{:.1f}"), ("Tempo", "adjT", "{:.1f}"), ("eFG%", "eFG", "{:.1f}%"),
                ("Turnover rate", "tov", "{:.1f}"), ("Off. rebound %", "orb", "{:.1f}%"), ("Opp. 3P%", "opp3P", "{:.1f}%"), ("Last 3 form", "form", "{:+.1f}")]
        for lab, k, f in mets:
            rows += (f'<div class="row" style="height:82px;border-bottom:1px solid rgba(255,255,255,.08)"><div class="b" style="width:300px;color:#d9cbb8;font-size:25px">{lab}</div>' +
                     "".join(f'<div class="h" style="flex:1;text-align:center;color:{st["ink"]};font-size:46px">{f.format(S.T[t][k])}</div>' for t in trio) + '</div>')
        hdr = '<div class="row" style="height:130px"><div style="width:300px"></div>' + "".join(f'<div style="flex:1;display:flex;justify-content:center">{logo(S, t, 100, 90, st["bg"])}</div>' for t in trio) + '</div>'
        ev = (f'<div style="position:absolute;left:56px;right:56px;top:100px"><div class="k" style="color:{st["accent"]}">THE TALE OF THE TAPE</div>'
              f'<div class="h" style="color:{st["ink"]};font-size:92px;margin-top:14px">Make the call</div>{hdr}{rows}'
              f'<div class="b" style="color:#a99a86;font-size:22px;margin-top:20px">Form = change in rating over the last three games. Ratings through {C.esc(S.D.d.get("asOf") or "")}.</div></div>')
        slides = [page(st, cover), page(st, ev, 2, 2)]
        nm = [name(S, t) for t in trio]
        facts = {"trio": trio, "teams": team_facts(S, trio), "table": {t: {k: S.T[t][k] for _, k, _ in mets} for t in trio}}
        cap = [f"Start one, bench one, cut one: {nm[0]}, {nm[1]}, {nm[2]}. 🏀", "",
               "Three national brands, a few spots apart in our ratings. The full tale of the tape is on slide 2.", "",
               "Drop your answer below: Start ___, Bench ___, Cut ___ 👇"]
        x = f"Start one, bench one, cut one: {nm[0]}, {nm[1]}, {nm[2]}. Go."
        out.append(Story("sbc", "START ONE, BENCH ONE, CUT ONE", slides, facts, cap, x, trio, .6,
                         "sbc|" + "|".join(sorted(trio)), "debate", "Start one. Bench one. Cut one."))
        if len(out) >= 2:
            break
    return out


# ------------------------------------------------------------------ 5. STATEMENT MADE (yesterday's finals)
def statement(S):
    st = STYLES["statement"]
    last = S.D.d.get("last") or {}
    out = []
    for g in last.get("games", []):
        a, b = g.get("a"), g.get("b")
        if a not in S.T or b not in S.T or g.get("as") is None:
            continue
        w, l = (a, b) if g["as"] > g["bs"] else (b, a)
        ws, ls = max(g["as"], g["bs"]), min(g["as"], g["bs"])
        margin = ws - ls
        quality = S.r(l) <= 40 or l in S.ap
        if not quality or margin < 8:
            continue
        upset = S.r(w) > S.r(l)
        sc = min(1, .45 + margin / 60 + (.2 if upset else 0) + (.1 if l in S.ap else 0))
        nmw, nml = name(S, w), name(S, l)
        cover = (f'<div style="position:absolute;left:64px;right:64px;top:110px"><div class="k" style="color:{st["accent"]}">{st["kick"]} · {C.esc(last.get("d", "").upper())}</div></div>'
                 f'<div style="position:absolute;left:0;right:0;top:220px;display:flex;justify-content:center">{logo(S, w, 420, 380, st["bg"])}</div>'
                 f'<div style="position:absolute;left:64px;right:64px;top:660px;text-align:center">'
                 f'<div class="h" style="color:#fff;font-size:{fs(nmw, 950, 140)}px">{C.esc(nmw)}</div>'
                 f'<div class="h" style="color:{st["accent"]};font-size:210px;margin-top:6px">{ws}-{ls}</div>'
                 f'<div class="b" style="color:#d6d6dc;font-size:34px;margin-top:10px">over {("No. " + str(S.ap[l]) + " ") if l in S.ap else ""}{C.esc(nml)}</div></div>')
        ctx = [f"{nml} came in No. {S.r(l)} in our ratings" + (f" and No. {S.ap[l]} in the AP poll." if l in S.ap else "."),
               f"{nmw}: No. {S.r(w)} in our ratings, now {S.T[w]['w']}-{S.T[w]['l']}."]
        if g.get("wp") is not None:
            pw = g["wp"] if w == b else 1 - g["wp"]
            ctx.append(f"Our pregame win probability for {nmw}: {pw * 100:.0f}%.")
        items = "".join(f'<div class="b" style="color:#fff;font-size:34px;padding:26px 0;border-bottom:1px solid rgba(255,255,255,.1)">{C.esc(c)}</div>' for c in ctx)
        ev = (f'<div style="position:absolute;left:64px;right:64px;top:110px"><div class="k" style="color:{st["accent"]}">WHY IT MATTERS</div>'
              f'<div class="h" style="color:#fff;font-size:110px;margin-top:16px">A {margin}-point message</div><div style="margin-top:30px">{items}</div></div>')
        slides = [page(st, cover), page(st, ev, 2, 2)]
        facts = {"final": {w: ws, l: ls}, "date": last.get("d"), "winner": w, "loser": l, "teams": team_facts(S, [w, l])}
        cap = [f"Statement made. {nmw} {ws}, {nml} {ls}. 🔥", ""] + [f"• {c}" for c in ctx] + ["", "Is this team for real? 👇"]
        x = f"Statement made: {nmw} {ws}, {nml} {ls}. " + ctx[0]
        out.append(Story("statement", "STATEMENT MADE", slides, facts, cap, x, [w, l], sc, f"statement|{last.get('d')}|{w}|{l}",
                         "score", f"{nmw} {ws}-{ls}", timely=1.35))
    return out


# ------------------------------------------------------------------ 6. STOCK WATCH (7-day rating movement)
def stock(S):
    st = STYLES["stock"]
    mv = []
    for t in S.ids:
        h = S.T[t].get("hist") or []
        if len(h) < 8 or S.r(t) > 75:
            continue
        old = h[-8]
        mv.append((old[1] - S.r(t), t, old[0], old[1]))
    if len(mv) < 10:
        return []
    up = sorted(mv, key=lambda x: -x[0])[:4]
    dn = sorted([m for m in mv if S.r(m[1]) <= 60], key=lambda x: x[0])[:4]
    if not up or up[0][0] < 10:
        return []

    def rows(lst, col, arrow):
        s = ""
        for d, t, since, was in lst:
            s += (f'<div class="row" style="gap:20px;height:104px;border-bottom:1px solid rgba(255,255,255,.08)">{logo(S, t, 76, 68, st["bg"])}'
                  f'<div class="h" style="flex:1;color:#fff;font-size:44px">{C.esc(name(S, t))}</div>'
                  f'<div class="b" style="color:#8aa0b4;font-size:24px">{was} →</div><div class="h" style="width:90px;color:#fff;font-size:50px;text-align:right">{S.r(t)}</div>'
                  f'<div class="h" style="width:150px;color:{col};font-size:50px;text-align:right">{arrow}{abs(d)}</div></div>')
        return s
    since = up[0][2]
    t0 = up[0][1]
    cover = (f'<div style="position:absolute;left:64px;right:64px;top:110px"><div class="k" style="color:{st["accent"]}">{st["kick"]}</div>'
             f'<div class="h" style="color:#fff;font-size:150px;margin-top:30px">Buy.<br><span style="color:#ff5d6c">Sell.</span></div>'
             f'<div class="b" style="color:#b9c8d6;font-size:32px;margin-top:30px">The biggest moves in our ratings since {C.esc(since)}.</div></div>'
             f'<div class="row" style="position:absolute;left:64px;right:64px;top:820px;gap:30px">{logo(S, t0, 220, 200, st["bg"])}'
             f'<div><div class="k" style="color:{st["accent"]}">BIGGEST RISER</div><div class="h" style="color:#fff;font-size:{fs(name(S, t0), 600, 100)}px;margin-top:10px">{C.esc(name(S, t0))}</div>'
             f'<div class="h" style="color:{st["accent"]};font-size:80px;margin-top:8px">▲{up[0][0]} spots</div></div></div>')
    ev = (f'<div style="position:absolute;left:64px;right:64px;top:90px"><div class="k" style="color:{st["accent"]}">STOCK UP</div>{rows(up, st["accent"], "▲")}'
          f'<div class="k" style="color:#ff5d6c;margin-top:44px">STOCK DOWN</div>{rows(dn, "#ff5d6c", "▼")}'
          f'<div class="b" style="color:#8aa0b4;font-size:22px;margin-top:22px">Rank in our ratings, {C.esc(since)} → {C.esc(S.D.d.get("asOf") or "")}. Stock down: current top 60 only.</div></div>')
    slides = [page(st, cover), page(st, ev, 2, 2)]
    facts = {"since": since, "up": {t: {"from": w, "to": S.r(t)} for d, t, _, w in up}, "down": {t: {"from": w, "to": S.r(t)} for d, t, _, w in dn},
             "teams": team_facts(S, [m[1] for m in up + dn])}
    cap = ["Stock watch. 📈📉", "", "Rising: " + ", ".join(f"{name(S, t)} (▲{d})" for d, t, *_ in up),
           "Falling: " + ", ".join(f"{name(S, t)} (▼{abs(d)})" for d, t, *_ in dn if d < 0), "",
           "Who are you buying right now? 👇"]
    x = f"Stock watch: {name(S, t0)} up {up[0][0]} spots in our ratings since {since}."
    return [Story("stock", "STOCK WATCH", slides, facts, cap, x, [m[1] for m in up[:2] + dn[:1]], min(1, .45 + up[0][0] / 60),
                  f"stock|{S.date}", "movers", "Buy. Sell.")]


# ------------------------------------------------------------------ 7. MARCH DNA (champion comparables, history.json)
def dna(S):
    st = STYLES["dna"]
    try:
        h = json.load(open(os.path.join(ROOT, "history.json")))
    except Exception:
        return []
    Cc = h["cols"]
    rows = [dict(zip(Cc, r)) for r in h["rows"]]
    champs = [r for r in rows if r["rd"] == 6]
    if len(champs) < 8:
        return []
    by_year = {}
    for r in rows:
        by_year.setdefault(r["y"], []).append(r)
    # percentile profile within each season (end-of-season values: comparable across eras, labelled as such)
    def pct(r):
        yr = by_year[r["y"]]; n = len(yr)
        return (1 - (r["rkO"] - 1) / n, 1 - (r["rkD"] - 1) / n, sum(1 for x in yr if x["T"] < r["T"]) / n)
    cur = {t: (1 - (S.rank["adjO"][t] - 1) / S.N, 1 - (S.rank["adjD"][t] - 1) / S.N, 1 - (S.rank["adjT"][t] - 1) / S.N) for t in S.ids}
    maxO = max(c["rkO"] for c in champs); maxD = max(c["rkD"] for c in champs)
    fits = [t for t in S.ids if S.rank["adjO"][t] <= maxO and S.rank["adjD"][t] <= maxD]
    out = []
    for tid in sorted(fits, key=S.r)[:10]:                # deep enough that schools can rotate
        best = min(champs, key=lambda c: sum((a - b) ** 2 * w for a, b, w in zip(pct(c), cur[tid], (1, 1, .35))))
        nm = name(S, tid)
        comp = f"{best['y']} {best['team'].replace('.', '')}"
        cover = (f'<div style="position:absolute;left:64px;right:64px;top:110px"><div class="k" style="color:{st["accent"]}">{st["kick"]}</div>'
                 f'<div class="s" style="color:#d9c6ff;font-size:58px;margin-top:40px">Their closest championship match:</div>'
                 f'<div class="h" style="color:#fff;font-size:{fs(comp, 950, 170)}px;margin-top:20px">{C.esc(comp)}</div></div>'
                 f'<div class="row" style="position:absolute;left:64px;right:64px;top:740px;gap:34px">{logo(S, tid, 260, 240, st["bg"])}'
                 f'<div><div class="h" style="color:#fff;font-size:{fs(nm, 580, 110)}px">{C.esc(nm)}</div>'
                 f'<div class="b" style="color:#cbbcf0;font-size:30px;margin-top:16px">{ordn(S.rank["adjO"][tid])} in offense · {ordn(S.rank["adjD"][tid])} in defense · '
                 f'{ordn(S.rank["adjT"][tid])} in tempo</div></div></div>')
        crow = ""
        for c in sorted(champs, key=lambda c: -c["y"])[:12]:
            hl = c is best
            crow += (f'<div class="row" style="height:58px;border-bottom:1px solid rgba(255,255,255,.07);{"background:" + _rgba(st["accent"], .16) if hl else ""}">'
                     f'<div class="h" style="width:120px;color:{st["accent"] if hl else "#9d8fc2"};font-size:34px">{c["y"]}</div>'
                     f'<div class="h" style="flex:1;color:#fff;font-size:34px">{C.esc(c["team"].replace(".", ""))}</div>'
                     f'<div class="cell" style="width:160px;color:#fff;font-size:34px">{ordn(c["rkO"])}</div><div class="cell" style="width:160px;color:#fff;font-size:34px">{ordn(c["rkD"])}</div></div>')
        ev = (f'<div style="position:absolute;left:64px;right:64px;top:90px"><div class="k" style="color:{st["accent"]}">THE CHAMPIONS\' BAR</div>'
              f'<div class="h" style="color:#fff;font-size:80px;margin-top:12px">Every champion since {min(c["y"] for c in champs)} finished top {maxO} in offense and top {maxD} in defense</div>'
              f'<div class="row" style="height:50px;margin-top:20px"><div style="width:120px"></div><div style="flex:1"></div><div class="k" style="width:160px;text-align:right;color:#9d8fc2;font-size:16px">OFFENSE</div><div class="k" style="width:160px;text-align:right;color:#9d8fc2;font-size:16px">DEFENSE</div></div>'
              f'{crow}<div class="b" style="color:#8f84ad;font-size:21px;margin-top:18px">Final-season adjusted ranks (BartTorvik, 2008 onward; no 2020 tournament). Most recent 12 shown. '
              f'Closest match = nearest offense, defense and tempo percentiles. A resemblance, not a prediction.</div></div>')
        slides = [page(st, cover), page(st, ev, 2, 2)]
        facts = {"team": tid, "comp": {"y": best["y"], "team": best["team"], "rkO": best["rkO"], "rkD": best["rkD"]},
                 "ranks": {"adjO": S.rank["adjO"][tid], "adjD": S.rank["adjD"][tid], "adjT": S.rank["adjT"][tid]},
                 "bar": {"maxO": maxO, "maxD": maxD, "since": min(c["y"] for c in champs)}, "teams": team_facts(S, [tid])}
        cap = [f"March DNA: {nm}'s profile looks most like {comp}. 🧬", "",
               f"Offense {ordn(S.rank['adjO'][tid])}, defense {ordn(S.rank['adjD'][tid])}. Every champion since {facts['bar']['since']} finished top {maxO} in offense and top {maxD} in defense (final-season BartTorvik ranks).", "",
               "A resemblance, not a prediction. Which current team scares you most in March? 👇"]
        x = f"March DNA: {nm}'s offense/defense/tempo profile is closest to {comp}."
        out.append(Story("dna", "MARCH DNA", slides, facts, cap, x, [tid], .55 + (40 - S.r(tid)) / 120, f"dna|{tid}", "archive",
                         f"Their closest championship match: {comp}"))
    return out


# ------------------------------------------------------------------ 8. THE DEBATE: best point guard in America
def debate_pg(S):
    st = STYLES["debate"]
    P = S.D.players
    gs = [p for p in P if p.get("ps") == "G" and (p.get("apg") or 0) >= 4 and (p.get("gp") or 0) >= 8 and p.get("t") in S.T and p.get("ptar") is not None]
    if len(gs) < 4:
        return []
    top, seen_t = [], set()
    for p in sorted(gs, key=lambda p: -p["ptar"]):          # one candidate per team keeps it a debate
        if p["t"] not in seen_t:
            top.append(p); seen_t.add(p["t"])
        if len(top) == 5:
            break
    cards = ""
    for p in top:
        cards += (f'<div class="row" style="gap:26px;padding:30px 0;border-bottom:1px solid rgba(255,255,255,.1)">{logo(S, p["t"], 120, 108, st["bg"])}'
                  f'<div style="flex:1;min-width:0"><div class="h" style="color:#fff;font-size:{fs(p["n"], 560, 60)}px">{C.esc(p["n"])}</div>'
                  f'<div class="b" style="color:#b3b3b3;font-size:23px;margin-top:6px">{C.esc(name(S, p["t"]))} · {C.esc(p.get("y") or "")}</div></div>'
                  f'<div style="text-align:right"><div class="h" style="color:{st["accent"]};font-size:46px">{p["ppg"]:.1f} / {p["apg"]:.1f}</div>'
                  f'<div class="b" style="color:#b3b3b3;font-size:19px;margin-top:4px">PPG / APG · TS {p.get("ts") or 0:.1f}%</div></div></div>')
    cover = (f'<div style="position:absolute;left:64px;right:64px;top:120px"><div class="k" style="color:{st["accent"]}">{st["kick"]}</div>'
             f'<div class="h" style="color:#fff;font-size:{150 if S.offseason else 170}px;margin-top:40px">{"Who was the best lead guard in America last season?" if S.offseason else "Who is the best lead guard in America?"}</div>'
             f'<div class="b" style="color:#cfcfcf;font-size:34px;margin-top:40px">Five candidates, one per team, ranked by our player rating. You make the call.</div>'
             f'<div class="k" style="color:{st["accent"]};margin-top:50px">SWIPE FOR THE CASE →</div></div>')
    ev = (f'<div style="position:absolute;left:64px;right:64px;top:90px"><div class="k" style="color:{st["accent"]}">THE CANDIDATES</div>'
          f'<div class="h" style="color:#fff;font-size:88px;margin-top:12px">Lead guards, by the numbers</div><div style="margin-top:20px">{cards}</div>'
          f'<div class="b" style="color:#8f8f8f;font-size:21px;margin-top:18px">Guards with 4+ assists per game and 8+ games, best-rated player per team, ordered by pTAR (our player rating). Through {C.esc(S.D.d.get("asOf") or "")}.</div></div>')
    slides = [page(st, cover), page(st, ev, 2, 2)]
    facts = {"players": [{"pid": p["pid"], "n": p["n"], "t": p["t"], "ppg": p["ppg"], "apg": p["apg"], "ts": p.get("ts"), "ptar": p["ptar"]} for p in top],
             "teams": team_facts(S, list(dict.fromkeys(p["t"] for p in top)))}
    cap = ["Who's the best lead guard in America? 🎯", ""] + [f"• {p['n']} ({name(S, p['t'])}): {p['ppg']:.1f} PPG, {p['apg']:.1f} APG" for p in top] + \
          ["", "Pick one below. Wrong answers only if you must. 👇"]
    x = "Best lead guard in America? " + ", ".join(f"{p['n']} ({name(S, p['t'])})" for p in top) + ". Who you got?"
    return [Story("debate", "THE DEBATE", slides, facts, cap, x, list(dict.fromkeys(p["t"] for p in top)), .6,
                  "debate|pg|" + "|".join(str(p["pid"]) for p in top[:2]), "debate", "Who is the best lead guard in America?")]


# ------------------------------------------------------------------ 9. ON THIS DAY (ESPN box-score archive, 2002+)
def onthisday(S):
    st = STYLES["onthisday"]
    try:
        em = json.load(open(os.path.join(ROOT, "data", "espn_map.json")))
    except Exception:
        return []
    em = em.get("map", em) if isinstance(em, dict) else {}
    inv = {str(k): v for k, v in em.items()}          # ESPN team id -> CBBQuant id
    if not inv:
        return []
    md = S.d0.strftime("%m-%d")
    best = None
    import glob
    for f in sorted(glob.glob(os.path.join(ROOT, "data", "history", "games", "*.json.gz"))):
        try:
            d = json.load(gzip.open(f))
        except Exception:
            continue
        for r in d.get("rows", []):
            eid, date, stype, neutral, note, hid, aid, hs, as_ = r[:9]
            if not date or date[5:10] != md:
                continue
            h, a = inv.get(str(hid)), inv.get(str(aid))
            if not h or not a or h not in S.T or a not in S.T or not hs or not as_ or hs[0] is None or as_[0] is None:
                continue
            post = stype == 3
            both = S.tier1(h) and S.tier1(a)
            if not (post or both):
                continue
            mg = abs(hs[0] - as_[0])
            sc = (2 if post else 0) + (1 if both else 0) + (1 if mg <= 3 else 0) + (.5 if "Championship" in (note or "") else 0)
            if not best or sc > best[0]:
                best = (sc, date[:10], note, h, a, int(hs[0]), int(as_[0]), post, hs, as_, bool(neutral))
    if not best or best[0] < 2:
        return []
    sc, date, note, h, a, hp, ap_, post, hs, as_, neutral = best
    w, l, wp, lp = (h, a, hp, ap_) if hp > ap_ else (a, h, ap_, hp)
    bw, bl = (hs, as_) if w == h else (as_, hs)          # [pts, fgm, fga, tpm, tpa, ftm, fta, orb, drb, tov]

    def line(lab, f):
        try:
            return (f'<div class="row" style="height:62px;border-bottom:1px solid rgba(27,23,18,.15)"><div class="h" style="flex:1;text-align:center;color:{st["ink"]};font-size:40px">{f(bw)}</div>'
                    f'<div class="k" style="width:300px;text-align:center;color:#6b5f52;font-size:16px;letter-spacing:4px">{lab}</div>'
                    f'<div class="h" style="flex:1;text-align:center;color:{st["ink"]};font-size:40px">{f(bl)}</div></div>')
        except Exception:
            return ""
    box = "".join([line("FIELD GOALS", lambda b: f"{int(b[1])}-{int(b[2])}"), line("THREES", lambda b: f"{int(b[3])}-{int(b[4])}"),
                   line("FREE THROWS", lambda b: f"{int(b[5])}-{int(b[6])}"), line("REBOUNDS", lambda b: f"{int(b[7] + b[8])}"),
                   line("TURNOVERS", lambda b: f"{int(b[9])}")])
    site = "neutral site" if neutral else f"at {name(S, h)}"
    yr = date[:4]
    nmw, nml = name(S, w), name(S, l)
    cover = (f'<div style="position:absolute;left:90px;right:90px;top:100px;text-align:center"><div class="k" style="color:{st["accent"]}">{st["kick"]}</div>'
             f'<div class="s" style="color:{st["ink"]};font-size:64px;margin-top:26px">{C.esc(S.d0.strftime("%B %-d"))}, {yr}</div>'
             f'<div class="row" style="justify-content:center;gap:60px;margin-top:40px">{logo(S, w, 230, 210, st["bg"])}{logo(S, l, 230, 210, st["bg"])}</div>'
             f'<div class="h" style="color:{st["ink"]};font-size:150px;margin-top:34px">{wp}-{lp}</div>'
             f'<div class="b" style="color:#4a4036;font-size:34px;margin-top:16px">{C.esc(nmw)} over {C.esc(nml)} · {C.esc(site)}</div>'
             + (f'<div class="b" style="color:{st["accent"]};font-size:26px;margin-top:14px">{C.esc(note)}</div>' if note else "") +
             (f'<div style="margin:40px 40px 0;border-top:2px solid rgba(27,23,18,.35)">{box}</div>' if box else "") +
             '<div class="b" style="color:#7a6e60;font-size:19px;margin-top:18px">Box score: ESPN archive.</div></div>')
    slides = [page(st, cover)]
    facts = {"date": date, "winner": w, "loser": l, "score": {w: wp, l: lp}, "note": note, "box": {w: bw, l: bl}, "neutral": neutral, "source": "ESPN box-score archive (data/history/games)",
             "teams": team_facts(S, [w, l])}
    cap = [f"On this day in {yr}: {nmw} {wp}, {nml} {lp} ({site})." + (f" {note}." if note else ""), "",
           f"{nmw} shot {int(bw[1])}-of-{int(bw[2])} from the field; {nml} went {int(bl[1])}-of-{int(bl[2])}." if bw[1] is not None and bl[1] is not None else "",
           "", "Where were you watching? 👇"]
    cap = [c for i, c in enumerate(cap) if c or (i and cap[i - 1])]
    x = f"On this day in {yr}: {nmw} {wp}, {nml} {lp}." + (f" {note}." if note else "")
    return [Story("onthisday", "ON THIS DAY", slides, facts, cap, x, [w, l], .5 + sc / 10, f"onthisday|{date}|{w}|{l}", "archive",
                  f"On this day in {yr}", timely=1.2)]


# ------------------------------------------------------------------ 10. THE WEEKEND AGENDA (Fridays)
def weekend(S):
    if S.d0.weekday() != 4:
        return []
    st = STYLES["weekend"]
    try:
        sch = json.load(open(os.path.join(ROOT, "data", "schedules.json")))["teams"]
    except Exception:
        return []
    from zoneinfo import ZoneInfo
    CT = ZoneInfo("America/Chicago")
    days = {S.d0 + dt.timedelta(days=1), S.d0 + dt.timedelta(days=2)}
    games = {}
    for tid, lst in sch.items():
        for g in lst:
            try:
                t = dt.datetime.fromisoformat(g["date"].replace("Z", "+00:00")).astimezone(CT)
            except Exception:
                continue
            if t.date() in days and not g.get("done") and g.get("opp") in S.T and tid in S.T:
                games.setdefault(g["eid"], (t, tid, g["opp"], g.get("ha"), g.get("tv")))
    ranked = []
    for eid, (t, x, y, ha, tv) in games.items():
        q = (S.T[x]["tar0"] + S.T[y]["tar0"]) / 2
        if S.r(x) > 60 or S.r(y) > 60:
            continue
        ranked.append((q + 10 * S.appeal([x, y]), t, x, y, ha, tv))
    ranked.sort(key=lambda r: -r[0])
    top = ranked[:5]
    if len(top) < 3:
        return []
    rows = ""
    for _, t, x, y, ha, tv in top:
        home, away = (x, y) if ha == "H" else (y, x)
        rows += (f'<div class="row" style="gap:18px;height:150px;border-bottom:1px solid rgba(255,255,255,.08)">'
                 f'<div style="width:150px"><div class="k" style="color:{st["accent"]};font-size:16px">{t.strftime("%a").upper()}</div>'
                 f'<div class="h" style="color:#fff;font-size:40px">{t.strftime("%-I:%M")}<span style="font-size:24px"> {t.strftime("%p")}</span></div>'
                 f'<div class="b" style="color:#8ea3c0;font-size:18px">{C.esc(tv or "")}</div></div>'
                 f'{logo(S, away, 84, 76, st["bg"])}<div class="h" style="flex:1;color:#fff;font-size:{fs(name(S, away) + " at " + name(S, home), 520, 42)}px">'
                 f'{C.esc(name(S, away))} <span style="color:#8ea3c0">at</span> {C.esc(name(S, home))}</div>{logo(S, home, 84, 76, st["bg"])}</div>')
    cover = (f'<div style="position:absolute;left:64px;right:64px;top:120px"><div class="k" style="color:{st["accent"]}">{st["kick"]}</div>'
             f'<div class="h" style="color:#fff;font-size:180px;margin-top:40px">Your weekend, sorted.</div>'
             f'<div class="b" style="color:#c3d2e6;font-size:34px;margin-top:40px">The {len(top)} best games of the weekend by our ratings. Times Central.</div></div>')
    ev = f'<div style="position:absolute;left:64px;right:64px;top:90px"><div class="k" style="color:{st["accent"]}">THE SLATE</div><div style="margin-top:20px">{rows}</div></div>'
    slides = [page(st, cover), page(st, ev, 2, 2)]
    tids = list(dict.fromkeys([x for _, _, x, y, *_ in top] + [y for _, _, x, y, *_ in top]))
    facts = {"games": [{"t": t.isoformat(), "a": x, "b": y, "ha": ha, "tv": tv} for _, t, x, y, ha, tv in top], "teams": team_facts(S, tids)}
    cap = ["The Weekend Agenda. 📅", ""] + [f"• {t.strftime('%a %-I:%M %p')} CT: {name(S, x)} vs. {name(S, y)}" for _, t, x, y, *_ in top] + ["", "Which one are you watching? 👇"]
    return [Story("weekend", "THE WEEKEND AGENDA", slides, facts, cap, "The weekend's best college hoops, by our ratings. Times Central.", tids[:3], .6,
                  f"weekend|{S.date}", "slate", "Your weekend, sorted.", timely=1.3)]


BUILDERS = {
    "nobody_talking": nobody_talking, "numbers": numbers, "blind": blind, "sbc": sbc, "statement": statement,
    "stock": stock, "dna": dna, "debate_pg": debate_pg, "onthisday": onthisday, "weekend": weekend,
}
