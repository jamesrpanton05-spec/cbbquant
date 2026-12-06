"""Championship DNA research (pre-tournament profiles only).

For every season with complete box scores: each NCAA-tournament team's profile is built from games played BEFORE
that season's first tournament game (same cutoff as TAR-AT ratings), expressed as within-season percentiles among
all Division I teams so eras are comparable. Outcomes (tournament wins, champion) come from tournament games and are
never used to build a profile.

DNA score = share of "champion benchmarks" a team meets. A benchmark is a feature on which every champion in the
TRAINING seasons sat at or above a percentile floor (the lowest champion, minus nothing: no fitting to the held-out
season). Validation is leave-one-season-out: benchmarks are learned without the held-out season, then scored on it.

The DNA score describes resemblance to past champions. It is NOT a championship probability, and the report says
whether it adds anything beyond the team's overall rating (it may not).

usage: python3 pipeline/dna.py run 2008 2009 ... ; python3 pipeline/dna.py run --window 2016
"""
import json, os, sys, math, statistics as stt, datetime as dt

sys.path.insert(0, os.path.dirname(__file__))
import hist_model as HM

H = HM.H
FEATS = {  # name: (description, higher_is_better)
    "em": ("adjusted efficiency margin", True), "off": ("adjusted offense", True), "def": ("adjusted defense (pts allowed/100)", False),
    "efg": ("effective FG%", True), "opp_efg": ("opponent effective FG%", False), "tov": ("turnover rate", False),
    "opp_tov": ("forced turnover rate", True), "orb": ("offensive rebound rate", True), "drb": ("defensive rebound rate", True),
    "ftr": ("free-throw rate", True), "opp_ftr": ("opponent free-throw rate", False), "tpar": ("3-point attempt rate", None),
    "tp": ("3-point %", True), "ft": ("free-throw %", True), "tempo": ("tempo", None), "win": ("win %", True),
}


def profiles(year):
    S = json.load(open(os.path.join(H, "ratings", f"{year}.json")))
    R, cut = S["ratings"], S["cutoff"]
    rows = HM.games(year)
    acc = {}
    for r in rows:
        if r[1] >= cut or r[2] == 3 or not HM.usable(r):
            continue
        for me, op, s, o in ((r[5], r[6], r[7], r[8]), (r[6], r[5], r[8], r[7])):
            if me not in R:
                continue
            a = acc.setdefault(me, [0.0] * 20 + [0, 0])
            for i in range(10):
                a[i] += s[i]; a[10 + i] += o[i]
            a[20] += 1; a[21] += s[0] > o[0]
    P = {}
    for t, a in acc.items():
        s, o, g = a[:10], a[10:20], a[20]
        pts, fgm, fga, tpm, tpa, ftm, fta, orb, drb, tov = s
        opts, ofgm, ofga, otpm, otpa, oftm, ofta, oorb, odrb, otov = o
        ps, po = fga - orb + tov + .475 * fta, ofga - oorb + otov + .475 * ofta
        if g < 8 or fga == 0 or ofga == 0 or ps <= 0:
            continue
        P[t] = {"em": R[t]["EM"], "off": R[t]["O"], "def": R[t]["D"], "tempo": R[t]["T"],
                "efg": (fgm + .5 * tpm) / fga, "opp_efg": (ofgm + .5 * otpm) / ofga, "tov": tov / ps, "opp_tov": otov / po,
                "orb": orb / max(1, orb + odrb), "drb": drb / max(1, drb + oorb), "ftr": fta / fga, "opp_ftr": ofta / ofga,
                "tpar": tpa / fga, "tp": tpm / max(1, tpa), "ft": ftm / max(1, fta), "win": a[21] / g}
    # within-season percentiles (1.0 = best in D-I on that feature in the "good" direction; raw percentile if neutral)
    pct = {t: {} for t in P}
    for f, (_, hib) in FEATS.items():
        vals = sorted(P[t][f] for t in P)
        n = len(vals)
        for t in P:
            q = sum(v < P[t][f] for v in vals) / (n - 1)
            pct[t][f] = round(q if hib in (True, None) else 1 - q, 4)
    # tournament outcomes
    tg = sorted([r for r in rows if HM.is_ncaa(r) and HM.usable(r)], key=lambda r: r[1])
    field, wins = set(), {}
    for r in tg:
        field |= {r[5], r[6]}
        w = r[5] if r[7][0] > r[8][0] else r[6]
        wins[w] = wins.get(w, 0) + 1
    champ = None
    if tg:
        f_ = tg[-1]
        champ = f_[5] if f_[7][0] > f_[8][0] else f_[6]
    return {"season": year, "cutoff": cut, "champion": champ, "field": sorted(t for t in field if t in pct),
            "raw": {t: P[t] for t in field if t in P}, "pct": {t: pct[t] for t in field if t in pct}, "wins": wins}


def benchmarks(train):
    """For each 'good-direction' feature: the lowest percentile any training champion had. Only features where every
    training champion was in the top 40% of D-I are kept (otherwise the floor carries no signal)."""
    out = {}
    for f, (_, hib) in FEATS.items():
        if hib is None:
            continue
        xs = [p["pct"][p["champion"]][f] for p in train if p["champion"] in p["pct"]]
        if xs and min(xs) >= .60:
            out[f] = round(min(xs), 4)
    return out


def score(pct, B):
    return sum(pct[f] >= v for f, v in B.items()) / len(B) if B else None


def run(years):
    Ps = []
    for y in years:
        if y == 2020:
            continue
        try:
            Ps.append(profiles(y))
        except FileNotFoundError:
            print(f"{y}: no ratings file (run hist_model.py season {y} first)", file=sys.stderr)
    Ps = [p for p in Ps if p["champion"]]
    held, champ_ranks = [], []
    for p in Ps:
        train = [q for q in Ps if q["season"] != p["season"]]
        B = benchmarks(train)
        sc = {t: score(p["pct"][t], B) for t in p["field"]}
        # does DNA add anything beyond overall rating? compare champion's rank by DNA (ties broken by EM) vs by EM alone
        by_em = sorted(p["field"], key=lambda t: -p["pct"][t]["em"])
        by_dna = sorted(p["field"], key=lambda t: (-(sc[t] or 0), -p["pct"][t]["em"]))
        c = p["champion"]
        champ_ranks.append({"season": p["season"], "champion": c, "field": len(p["field"]), "benchmarks": B,
                            "champ_dna": sc.get(c), "rank_by_dna": by_dna.index(c) + 1 if c in by_dna else None,
                            "rank_by_em": by_em.index(c) + 1 if c in by_em else None,
                            "teams_meeting_all": sum(1 for t in p["field"] if sc[t] == 1)})
        for t in p["field"]:
            held.append({"season": p["season"], "team": t, "dna": sc[t], "em_pct": p["pct"][t]["em"], "wins": p["wins"].get(t, 0)})

    def corr(a, b):
        ma, mb = stt.mean(a), stt.mean(b)
        va, vb = sum((x - ma) ** 2 for x in a), sum((y - mb) ** 2 for y in b)
        return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / math.sqrt(va * vb) if va and vb else None
    # incremental signal: correlation of DNA with tournament wins after removing what EM percentile explains
    em, dna, w = [h["em_pct"] for h in held], [h["dna"] or 0 for h in held], [h["wins"] for h in held]
    def resid(y, x):
        mx, my = stt.mean(x), stt.mean(y)
        b = sum((a - mx) * (c - my) for a, c in zip(x, y)) / max(1e-9, sum((a - mx) ** 2 for a in x))
        return [c - my - b * (a - mx) for a, c in zip(x, y)]
    rep = {"built": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "seasons": [p["season"] for p in Ps],
           "method": "leave-one-season-out benchmarks; pre-tournament profiles only; 2020 excluded",
           "by_heldout_season": champ_ranks,
           "summary": {"n_seasons": len(Ps), "team_seasons": len(held),
                       "median_champ_rank_by_dna": stt.median([c["rank_by_dna"] for c in champ_ranks]) if champ_ranks else None,
                       "median_champ_rank_by_em": stt.median([c["rank_by_em"] for c in champ_ranks]) if champ_ranks else None,
                       "corr_dna_wins": corr(dna, w), "corr_em_wins": corr(em, w),
                       "partial_corr_dna_wins_given_em": corr(resid(dna, em), resid(w, em))},
           "caveat": "Descriptive research. A DNA score is resemblance to past champions, not a probability. With few "
                     "seasons the benchmarks are fragile; results are not publishable until the window has >= 10 held-out seasons."}
    return rep


if __name__ == "__main__":
    a = sys.argv[1:]
    if a and a[0] == "run":
        a = a[1:]
        if a and a[0] == "--window":
            lo = int(a[1]); have = sorted(int(f[:4]) for f in os.listdir(os.path.join(H, "ratings")) if f[:4].isdigit())
            ys = [y for y in have if y >= lo]; tag = f"{lo}plus"
        else:
            ys = [int(x) for x in a]; tag = "custom"
        rep = run(ys)
        os.makedirs(os.path.join(H, "dna"), exist_ok=True)
        json.dump(rep, open(os.path.join(H, "dna", f"window_{tag}.json"), "w"), indent=1)
        print(json.dumps(rep["summary"], indent=1))
        for c in rep["by_heldout_season"]:
            print(c["season"], c["champion"], "dna", c["champ_dna"], "rank dna/em", c["rank_by_dna"], c["rank_by_em"], "meet-all", c["teams_meeting_all"], list(c["benchmarks"]))
