#!/usr/bin/env python3
"""Marquee matchup detection: ranks every game on the day's slate by why people (and we) should care.

  python3 social/player-index/marquee.py --date D [--write]

Score components (all visible in the output so a pick can be explained):
  ap        AP-ranked teams, ranked-vs-ranked, top-10 involvement
  national  CBBQuant TAR relevance (the existing measure)
  flags     a sleeper / quiet contender facing a strong opponent, a fraud or poll-overrated team facing a real test
  gaps      TAR vs. AP disagreement, model vs. market disagreement
  upset     our model gives the underdog a live chance against a ranked / top-30 favorite
  draw      fan draw: high-profile programs, neutral-site showcases, national TV, a close game
Tier 1 games (must be covered when the day's post cap allows): ranked vs. ranked; a flagged team against an AP-ranked or
TAR top-30 opponent; a live upset of an AP top-10 team. Tier 1 is covered before any game chosen on statistical edge alone.
The day's list is written to data/marquee/<date>.json once (frozen, timestamped) so postgame grading cites only it.
"""
import argparse, datetime as dt, json, math, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import signals as SG
sys.path.insert(0, os.path.join(ROOT, "social"))
import engagement as EN

DIR = os.path.join(ROOT, "data", "marquee")
SIGMA = 11.2                         # the site's game-to-game margin s.d. (LG.sigma), used to turn a spread into a probability
# programs whose games reliably draw national attention (brand, fan base, TV), independent of this year's rating
DRAW = EN.TIER1 | EN.TIER2          # brand programs (single source of truth: social/engagement.py)
NATIONAL_TV = ("ESPN", "ABC", "FOX", "CBS", "TNT", "TBS", "TRUTV", "FS1", "PEACOCK", "NBC", "BTN")


def phi(z):
    return .5 * (1 + math.erf(z / math.sqrt(2)))


def national(r1, r2):
    r1, r2 = sorted([r1 or 999, r2 or 999])
    return max(0, 150 - r1) * .13 + max(0, 150 - r2) * .07


def score_game(g, S, board=None):
    """Score one slate game (data.json convention: a = away, b = home; m, wp, vs from b's side)."""
    A, B = S.get(g["a"]), S.get(g["b"])
    if not A or not B:
        return None
    reasons, comp = [], {}
    apA, apB = A["ap"], B["ap"]
    # AP relevance
    ap = sum((26 - r) * 1.1 for r in (apA, apB) if r)
    if apA and apB:
        ap += 12; reasons.append(f"Ranked vs. ranked (No. {min(apA, apB)} vs. No. {max(apA, apB)})")
    if min(apA or 99, apB or 99) <= 10:
        ap += 6
    comp["ap"] = ap
    comp["national"] = national(A["rank"], B["rank"])
    # model view of the game
    wpB = g.get("wp")
    fav, dog = ((B, A) if (wpB or .5) >= .5 else (A, B))
    dog_wp = (1 - wpB if dog is A else wpB) if wpB is not None else None
    mkt_dog_wp = None
    if g.get("vs") is not None:                        # vs = home spread (negative: home favoured)
        mkt_b = phi(-g["vs"] / SIGMA)
        mkt_dog_wp = (1 - mkt_b) if dog is A else mkt_b
    # flags vs. strong opponents
    flags, tier1 = 0, False
    strong = lambda t: (t["ap"] is not None) or t["rank"] <= 30
    for t, o in ((A, B), (B, A)):
        L = t["labels"]
        if ("sleeper" in L or "quiet_contender" in L) and strong(o):
            flags += 14 + min(6, abs(t["score"]) if "sleeper" in L else 3)
            kind = "Sleeper" if "sleeper" in L else "Quiet contender"
            reasons.append(f"{kind} {t['name']} (TAR No. {t['rank']}{', AP No. ' + str(t['ap']) if t['ap'] else ', unranked'}) faces "
                           f"{'No. ' + str(o['ap']) + ' ' if o['ap'] else ''}{o['name']}")
            tier1 = True
        if ("fraud" in L and t["score"] >= 4 or "poll_overrated" in L) and o["rank"] <= 80:
            flags += 12
            why = (f"AP No. {t['ap']} but TAR No. {t['rank']}" if "poll_overrated" in L else f"fraud score {t['score']:+.1f}")
            reasons.append(f"Fraud check: {t['name']} ({why}) vs. {o['name']}")
            if t["ap"] or "poll_overrated" in L:
                tier1 = True
    comp["flags"] = flags
    # disagreements
    gaps = 0
    for t in (A, B):
        if t["ap"]:
            gaps += min(abs(t["rank"] - t["ap"]), 25) * .35
    edge = None
    if g.get("vs") is not None and g.get("m") is not None:
        edge = g["m"] + g["vs"]
        gaps += min(abs(edge), 6) * 1.5
        if abs(edge) >= 2:
            side = B if edge > 0 else A
            reasons.append(f"Model vs. market: {abs(edge):.1f} pts more bullish on {side['name']}")
    comp["gaps"] = gaps
    # upset potential
    up = 0
    if dog_wp is not None and (fav["ap"] or fav["rank"] <= 30) and .28 <= dog_wp < .5:
        up = 10 + (dog_wp - .28) * 40
        reasons.append(f"Upset watch: model gives {dog['name']} {dog_wp:.0%}"
                       + (f" (market ~{mkt_dog_wp:.0%})" if mkt_dog_wp is not None else "")
                       + f" vs. {'No. ' + str(fav['ap']) + ' ' if fav['ap'] else ''}{fav['name']}")
        if fav["ap"] and fav["ap"] <= 10 and dog_wp >= .30:
            tier1 = True
    comp["upset"] = up
    # game quality that isn't about who's playing: a close game, a neutral-site showcase, national TV
    b = (board or {}).get("games", {}).get(f"{g['a']}@{g['b']}") or {}
    draw = (3 if g.get("neutral") and ap else 0)
    if any(n in str(b.get("tv") or "").upper() for n in NATIONAL_TV):
        draw += 3
    if wpB is not None:
        draw += (1 - abs(wpB - .5) * 2) * 6
    comp["draw"] = draw
    if apA and apB:
        tier1 = True
    stat = sum(comp.values())
    # engagement: brand, rivalry, recent wins, trending, perception gap; orders games, never qualifies them
    eng, ewhy = EN.matchup_appeal(A["id"], B["id"])
    if "rivalry" in ewhy:
        reasons.insert(0, f"Rivalry: {A['name']} vs. {B['name']}")
    # brand pull adds on its own (a famous matchup with a quiet stat line still matters to fans), and multiplies a
    # real statistical story
    total = stat * (1 + .45 * eng / 1.4) + 30 * eng
    tierA, tierB = A["id"] in EN.TIER1, B["id"] in EN.TIER1
    if (tierA or tierB) and (A["id"] in EN.TIER1 | EN.TIER2) and (B["id"] in EN.TIER1 | EN.TIER2):
        tier1 = True                                   # brand matchup: a national brand vs. another big program
        reasons.insert(0, f"Brand matchup: {A['name']} vs. {B['name']}")
    return {"game": f"{g['a']}@{g['b']}", "a": g["a"], "b": g["b"], "time": g.get("time"), "neutral": bool(g.get("neutral")),
            "score": round(total, 1), "stat_score": round(stat, 1), "engagement": eng, "engagement_why": ewhy[:4],
            "tier": 1 if tier1 else 2, "components": {k: round(v, 1) for k, v in comp.items()},
            "reasons": reasons, "model": {"m_b": g.get("m"), "wp_b": wpB, "tt": g.get("tt")},
            "market": {"vs_b": g.get("vs"), "vt": g.get("vt"), "wp_b": round(phi(-g["vs"] / SIGMA), 3) if g.get("vs") is not None else None},
            "edge_b": round(edge, 1) if edge is not None else None,
            "teams": {t["id"]: {k: t[k] for k in ("name", "rank", "ap", "score", "labels", "w", "l", "tar")} for t in (A, B)}}


def rank_slate(data, S, board=None):
    out = [x for x in (score_game(g, S, board) for g in data.get("games", [])) if x]
    # a guaranteed (tier-1) slot needs a ranked team or real audience pull; otherwise the game competes normally
    for x in out:
        brands = sum(t in EN.TIER1 | EN.TIER2 for t in (x["a"], x["b"])) == 2 and (x["a"] in EN.TIER1 or x["b"] in EN.TIER1)
        if x["tier"] == 1 and x["engagement"] < .6 and not any(t["ap"] for t in x["teams"].values()) and not brands:
            x["tier"] = 2; x["reasons"].append("(not guaranteed: no ranked team, low draw)")
    # within each tier: engagement-weighted order, with statistically exceptional games protected
    t1 = EN.rank([x for x in out if x["tier"] == 1], lambda x: x["stat_score"], lambda x: [x["a"], x["b"]])
    t2 = EN.rank([x for x in out if x["tier"] == 2], lambda x: x["stat_score"], lambda x: [x["a"], x["b"]])
    return t1 + t2


def path(date):
    return os.path.join(DIR, f"{date}.json")


def load(date):
    try:
        return json.load(open(path(date)))
    except Exception:
        return None


def snapshot(date, data=None, S=None, board=None, force=False, source="pipeline", data_time=None):
    """Freeze the day's marquee list (first write of the day stands, like the signals snapshot)."""
    if os.path.exists(path(date)) and not force:
        return load(date)
    data = data or json.load(open(os.path.join(ROOT, "data.json")))
    S = S or SG.snapshot(date, data)["teams"]
    games = rank_slate(data, S, board)
    snap = {"date": date, "logged_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "source": source,
            "data_time": data_time, "data_asof": data.get("asOf"), "games": games}
    os.makedirs(DIR, exist_ok=True)
    json.dump(snap, open(path(date), "w"), indent=0)
    return snap


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", required=True)
    ap.add_argument("--write", action="store_true")
    ap.add_argument("-n", type=int, default=15)
    a = ap.parse_args()
    data = json.load(open(os.path.join(ROOT, "data.json")))
    S = (SG.load(a.date) or SG.snapshot(a.date, data))["teams"]
    games = snapshot(a.date, data, S)["games"] if a.write else rank_slate(data, S)
    for i, g in enumerate(games[:a.n], 1):
        print(f"{i:2d}. T{g['tier']} {g['score']:5.1f} {g['game']:34s} {g['components']}")
        for r in g["reasons"]:
            print(f"        - {r}")


if __name__ == "__main__":
    main()
