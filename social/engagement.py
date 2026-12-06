#!/usr/bin/env python3
"""Engagement-aware editorial weighting, shared by every automated content decision.

  python3 social/engagement.py team duke            appeal breakdown for one team
  python3 social/engagement.py game duke@north-carolina
  python3 social/engagement.py top [--n 25]          the most engaging programs right now

The rule everywhere: statistics decide WHAT QUALIFIES, engagement decides THE ORDER.
  * Nothing here touches a rating, a projection, a flag or a threshold. A story must clear its own statistical bar
    (marquee tiers, sleeper/fraud thresholds, event significance) before engagement is even consulted.
  * Among qualifying stories, engagement re-orders: a brand program's story beats a similar story about a smaller one.
  * Exceptional numbers still win: rank() keeps any story whose statistical score is far ahead of the field
    (EXCEPTIONAL x the median) in front of brand bonuses, so a mid-major doing something remarkable is covered.

Team appeal (0..1) blends
  brand        national brand / fan base (tiers below, editorial judgement, reviewed each season)
  form         recent wins: a win over a ranked team, a statement margin, a win streak
  trending     how much the news wire is talking about them right now
  perception   gap between the AP poll and TAR (debate fuel: "they're overrated / underrated")
  learned      our own Instagram engagement on posts featuring the team (social/insights.json), once a team has
               enough settled posts; it gradually replaces the brand prior with measured evidence
Matchup appeal adds rivalries and two-brand games.
"""
import argparse, datetime as dt, json, math, os, sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

# National brand / fan base. Tier 1: the programs that move college basketball social media on any given day.
TIER1 = {"duke", "kentucky", "north-carolina", "kansas", "illinois", "michigan", "michigan-state", "uconn", "indiana",
         "purdue", "arizona", "ucla", "tennessee", "louisville", "arkansas", "florida", "houston", "gonzaga", "villanova",
         "syracuse", "auburn", "alabama", "baylor", "texas"}
TIER2 = {"st-john-s", "marquette", "creighton", "iowa", "wisconsin", "ohio-state", "maryland", "virginia", "texas-tech",
         "byu", "georgetown", "memphis", "usc", "oregon", "lsu", "iowa-state", "st-mary-s", "saint-mary-s", "xavier",
         "cincinnati", "miami", "missouri", "oklahoma", "texas-am", "ole-miss", "mississippi-st", "florida-st", "nc-state",
         "virginia-tech", "west-virginia", "kansas-st", "oklahoma-st", "arizona-st", "san-diego-st", "dayton", "vcu",
         "providence", "butler", "seton-hall", "nebraska", "rutgers", "penn-st", "minnesota", "northwestern",
         "pittsburgh", "notre-dame", "wake-forest", "clemson", "georgia", "south-carolina", "colorado", "utah",
         "washington", "stanford", "cal", "wichita-st", "utah-state", "boise-st", "unlv"}
RIVALS = {frozenset(p) for p in [
    ("duke", "north-carolina"), ("kentucky", "louisville"), ("indiana", "purdue"), ("michigan", "michigan-state"),
    ("kansas", "missouri"), ("kansas", "kansas-st"), ("illinois", "missouri"), ("illinois", "indiana"), ("ucla", "usc"),
    ("arizona", "arizona-st"), ("florida", "florida-st"), ("kentucky", "tennessee"), ("uconn", "syracuse"),
    ("uconn", "villanova"), ("villanova", "st-john-s"), ("georgetown", "syracuse"), ("texas", "texas-am"),
    ("arkansas", "missouri"), ("auburn", "alabama"), ("north-carolina", "nc-state"), ("duke", "nc-state"),
    ("michigan", "ohio-state"), ("iowa", "iowa-state"), ("byu", "utah"), ("gonzaga", "st-mary-s"),
    ("gonzaga", "saint-mary-s"), ("houston", "memphis"), ("cincinnati", "xavier"), ("louisville", "indiana"),
    ("kentucky", "kansas"), ("duke", "kentucky"), ("north-carolina", "kentucky"), ("marquette", "wisconsin"),
    ("purdue", "illinois"), ("baylor", "texas"), ("tennessee", "vanderbilt"), ("oklahoma", "oklahoma-st"),
    ("oregon", "oregon-st"), ("washington", "washington-st"), ("ole-miss", "mississippi-st"), ("virginia", "virginia-tech")]}
EXCEPTIONAL = 1.6          # a statistical score this many times the field's median outranks any brand bonus
LEARN_MIN_N = 4            # settled Instagram posts on a team before its measured engagement counts


def _j(*p, default=None):
    try:
        return json.load(open(os.path.join(ROOT, *p)))
    except Exception:
        return default if default is not None else {}


class Context:
    """Everything appeal needs, loaded once per run."""
    def __init__(self):
        d = _j("data.json")
        self.teams = {t["id"]: t for t in d.get("teams", [])}
        self.ap = {t["id"]: t["rank"] for t in _j("social", "data", "ap_poll.json").get("teams", []) if t.get("id")}
        self.wire = _j("data", "news", "wire.json").get("items", [])
        self.learned = (_j("social", "insights.json").get("teams") or {})
        self.now = dt.datetime.now(dt.timezone.utc)
        self._cache = {}

    def results(self, tid):
        return (_j("data", "teams", f"{tid}.json").get("results") or [])


_CTX = None


def ctx():
    global _CTX
    if _CTX is None:
        _CTX = Context()
    return _CTX


def brand(tid):
    return 1.0 if tid in TIER1 else .55 if tid in TIER2 else 0.0


def form(tid, C=None):
    """Recent wins that fans talk about (last 10 days): over ranked teams, by statement margins, streaks."""
    C = C or ctx()
    R = C.results(tid)[-5:]
    score, why = 0.0, []
    streak = 0
    for g in reversed(R):
        if g.get("pts") is None:
            continue
        if g["pts"] > g["opp_pts"]:
            streak += 1
        else:
            break
    for g in R:
        if g.get("pts") is None:
            continue
        try:
            age = (C.now - dt.datetime.fromisoformat(g["date"].replace("Z", "+00:00"))).days
        except Exception:
            continue
        if age > 10 or g["pts"] <= g["opp_pts"]:
            continue
        m, oap = g["pts"] - g["opp_pts"], C.ap.get(g.get("opp"))
        orank = (C.teams.get(g.get("opp")) or {}).get("rank0") or 999
        if oap:
            score += .5 + (26 - oap) / 50; why.append(f"beat No. {oap} {(C.teams.get(g['opp']) or {}).get('name', g['opp'])}")
        elif orank <= 50 and m >= 12:
            score += .3; why.append(f"won by {m} vs. TAR No. {orank}")
    if streak >= 5:
        score += .2; why.append(f"{streak} straight wins")
    return min(1.0, score), why


def trending(tid, C=None, hours=48):
    C = C or ctx()
    n = 0
    for it in C.wire:
        if tid in (it.get("teams") or []):
            try:
                if (C.now - dt.datetime.fromisoformat(it["ts"])).total_seconds() <= hours * 3600:
                    n += 1 + (1 if it.get("breaking") else 0)
            except Exception:
                pass
    return min(1.0, n / 6), n


def perception(tid, C=None):
    """|AP - TAR| gap: the debate between public perception and our numbers."""
    C = C or ctx()
    t = C.teams.get(tid) or {}
    r, a = t.get("rank0"), C.ap.get(tid)
    if not r:
        return 0.0, None
    if a:
        gap = abs(r - a)
        return min(1.0, gap / 20), (f"AP No. {a}, TAR No. {r}" if gap >= 8 else None)
    if r <= 20:
        return min(1.0, (21 - r) / 15), f"TAR No. {r}, unranked in the AP"
    return 0.0, None


def team_appeal(tid, C=None):
    """0..1 audience pull of featuring this team today, with the reasons."""
    C = C or ctx()
    if tid in C._cache:
        return C._cache[tid]
    b = brand(tid)
    f, fw = form(tid, C)
    tr, tn = trending(tid, C)
    p, pw = perception(tid, C)
    prior = .55 * b + .2 * f + .15 * tr + .1 * p
    L = C.learned.get(tid) or {}
    if L.get("n", 0) >= LEARN_MIN_N:                  # measured engagement on our own posts takes over gradually
        k = L["n"] / (L["n"] + 10)
        prior = (1 - k) * prior + k * max(0, min(1, (L["weight"] - .85) / .4))
    why = (["national brand"] if b == 1 else ["big following"] if b else []) + fw + ([f"in the news ({tn} stories)"] if tn >= 2 else []) + ([pw] if pw else [])
    C._cache[tid] = (round(min(1.0, prior), 3), why)
    return C._cache[tid]


def matchup_appeal(a, b, C=None):
    """0..1.4 audience pull of a game: both teams' appeal, two-brand matchups, rivalries."""
    C = C or ctx()
    (pa, wa), (pb, wb) = team_appeal(a, C), team_appeal(b, C)
    v = max(pa, pb) * .7 + min(pa, pb) * .5
    why = []
    if frozenset((a, b)) in RIVALS:
        v += .35; why.append("rivalry")
    if brand(a) == 1 and brand(b) == 1:
        v += .15; why.append("two national brands")
    return round(min(1.4, v), 3), why + [f"{(C.teams.get(a) or {}).get('name', a)}: {x}" for x in wa[:2]] + [f"{(C.teams.get(b) or {}).get('name', b)}: {x}" for x in wb[:2]]


def story_appeal(teams, C=None):
    teams = [t for t in (teams or []) if t]
    if not teams:
        return 0.0
    if len(teams) >= 2:
        return matchup_appeal(teams[0], teams[1], C)[0] / 1.4
    return team_appeal(teams[0], C)[0]


def rank(items, stat_key, teams_key, weight=.45, C=None):
    """Order qualifying stories: statistical score x (1 + weight * appeal), with exceptional stories protected.
    `weight` .45 means a full-brand story can pass a smaller program's story that is up to ~45% stronger on the
    numbers, but not one that is exceptional (EXCEPTIONAL x the field's median)."""
    C = C or ctx()
    if not items:
        return items
    vals = sorted(stat_key(x) for x in items)
    med = vals[len(vals) // 2] or 1e-9
    def key(x):
        s = stat_key(x)
        ap = story_appeal(teams_key(x), C)
        return (0 if s >= EXCEPTIONAL * med and s > 0 else 1, -(s * (1 + weight * ap)))
    return sorted(items, key=key)


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    t = sp.add_parser("team"); t.add_argument("id")
    g = sp.add_parser("game"); g.add_argument("game")
    p = sp.add_parser("top"); p.add_argument("--n", type=int, default=25)
    a = ap.parse_args()
    C = ctx()
    if a.cmd == "team":
        print(team_appeal(a.id, C))
    elif a.cmd == "game":
        x, y = a.game.split("@"); print(matchup_appeal(x, y, C))
    else:
        rows = sorted(((team_appeal(t, C), t) for t in C.teams), key=lambda r: -r[0][0])[:a.n]
        for (v, why), t in rows:
            print(f"{v:.2f}  {C.teams[t]['name']:18s} {'; '.join(why)}")


if __name__ == "__main__":
    main()
