"""Historical Intelligence Platform: season ratings (TAR-AT v0), Monte Carlo matchups and out-of-sample validation.

    python3 pipeline/hist_model.py season 2025        # pre-tournament ratings -> data/history/ratings/2025.json
    python3 pipeline/hist_model.py validate 2023 2024 2025   # NCAA tournament games predicted from frozen pre-tournament ratings
    python3 pipeline/hist_model.py sim 2025:<espn id> 2024:<espn id> [--env neutral|modern]

Method (documented in docs/historical/README.md):
  possessions   FGA - OREB + TOV + 0.475*FTA, averaged over both teams (standard box-score estimate)
  adjustment    iterative opponent + site adjustment of points per 100 possessions (offense and defense separately),
                home-court advantage estimated from that season's own non-neutral games, D-I vs D-I games only
  cutoff        ratings use only games BEFORE the season's first NCAA tournament game (no leakage)
  TAR-AT v0     season z-score of adjusted efficiency margin: dominance relative to contemporaries. It is NOT an
                absolute cross-era strength claim.
  variance      the game-margin standard deviation is estimated from that season's residuals, not assumed
"""
import argparse, datetime as dt, gzip, json, math, os, random, statistics as stt, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
H = os.path.join(ROOT, "data", "history")
I = {k: i for i, k in enumerate(("pts", "fgm", "fga", "tpm", "tpa", "ftm", "fta", "orb", "drb", "tov"))}


def games(season):
    return json.load(gzip.open(os.path.join(H, "games", f"{season}.json.gz")))["rows"]


def is_ncaa(r):
    """NCAA tournament game. ESPN labels them "Men's Basketball Championship - <Region> - <Round>" from 2009; earlier
    seasons use "<X> REGION(AL)...", "FINAL FOUR", "NATIONAL CHAMPIONSHIP" or play-in labels, and a few late-March
    games carry no note. NIT / CBI / CIT and other events are excluded by name."""
    if r[2] != 3:
        return False
    n = (r[4] or "").lower()
    import re as _re
    if _re.search(r"\b(nit|cbi|cit|vegas 16|basketball classic|invitational|collegeinsider)\b", n):
        return False
    if n.startswith("men's basketball championship") or "region" in n or "final four" in n or "national championship" in n \
            or "play-in" in n or "opening round" in n or "first four" in n:
        return True
    return False   # unlabeled postseason games are left out rather than guessed


def poss(t, o):
    f = lambda x, y: x[I["fga"]] - x[I["orb"]] + x[I["tov"]] + .475 * x[I["fta"]]
    return (f(t, o) + f(o, t)) / 2


def usable(r):
    return all(v is not None for v in r[7][:10] + r[8][:10]) and r[7][I["fga"]] and r[8][I["fga"]]


def ratings(rows, teams_min=8):
    """rows: pre-cutoff games. Returns {team: {O, D, EM, T, n, ...}}, league avg efficiency, home advantage."""
    gs = []
    for r in rows:
        if not usable(r):
            continue
        h, a = r[7], r[8]
        p = poss(h, a)
        if p < 40:
            continue
        gs.append((r[5], r[6], r[3], 100 * h[0] / p, 100 * a[0] / p, p))
    cnt = {}
    for hh, aa, *_ in gs:
        cnt[hh] = cnt.get(hh, 0) + 1; cnt[aa] = cnt.get(aa, 0) + 1
    D1 = {t for t, n in cnt.items() if n >= teams_min}
    gs = [g for g in gs if g[0] in D1 and g[1] in D1]
    avg = stt.mean([g[3] for g in gs] + [g[4] for g in gs])
    nn = [g for g in gs if not g[2]]
    hca = 0.0                                                     # estimated jointly with the ratings (below)
    O = {t: avg for t in D1}; Dd = {t: avg for t in D1}
    for _ in range(60):
        so, sd, n = {t: 0.0 for t in D1}, {t: 0.0 for t in D1}, {t: 0 for t in D1}
        for hh, aa, neu, eh, ea, p in gs:
            adj = 0 if neu else hca
            so[hh] += (eh - adj) * avg / Dd[aa]; sd[aa] += (eh - adj) * avg / O[hh]
            so[aa] += (ea + adj) * avg / Dd[hh]; sd[hh] += (ea + adj) * avg / O[aa]
            n[hh] += 1; n[aa] += 1
        O = {t: so[t] / n[t] for t in D1}; Dd = {t: sd[t] / n[t] for t in D1}
        if nn:   # home advantage = mean home-minus-away residual against opponent-adjusted expectations, per side
            hca = stt.mean(((eh - O[hh] * Dd[aa] / avg) - (ea - O[aa] * Dd[hh] / avg)) / 2 for hh, aa, _, eh, ea, _ in nn)
    T = {t: [] for t in D1}
    for hh, aa, _, _, _, p in gs:
        T[hh].append(p); T[aa].append(p)
    out = {t: {"O": O[t], "D": Dd[t], "EM": O[t] - Dd[t], "T": stt.mean(T[t]), "n": len(T[t])} for t in D1}
    ems = [v["EM"] for v in out.values()]
    mu, sd_ = stt.mean(ems), stt.pstdev(ems)
    for t, v in out.items():
        v["z"] = (v["EM"] - mu) / sd_
    return out, avg, hca, stt.mean(v["T"] for v in out.values())


def predict(R, avg, hca, tav, a, b, neutral=True, home=None):
    """(margin for a, possessions). Multiplicative efficiency model."""
    p = R[a]["T"] * R[b]["T"] / tav
    ea = R[a]["O"] * R[b]["D"] / avg
    eb = R[b]["O"] * R[a]["D"] / avg
    adj = 0 if neutral else (hca if home == a else -hca)
    return (ea - eb + 2 * adj) * p / 100, p, ea * p / 100, eb * p / 100


def sigma(rows, R, avg, hca, tav):
    """Empirical SD of actual minus predicted margin on the season's own pre-cutoff games (in-sample; used only as
    the variance of the margin distribution, never to score validation)."""
    res = []
    for r in rows:
        if not usable(r) or r[5] not in R or r[6] not in R:
            continue
        m, *_ = predict(R, avg, hca, tav, r[5], r[6], r[3], home=r[5])
        res.append((r[7][0] - r[8][0]) - m)
    return stt.pstdev(res) if res else 11.0


def season(year):
    rows = games(year)
    t_dates = sorted(r[1] for r in rows if is_ncaa(r))
    if not t_dates:
        raise SystemExit(f"{year}: no NCAA tournament games found in the file")
    cut = t_dates[0]
    pre = [r for r in rows if r[1] < cut and r[2] != 3]
    R, avg, hca, tav = ratings(pre)
    sg = sigma(pre, R, avg, hca, tav)
    obj = {"season": year, "cutoff": cut, "games_used": len(pre), "teams": len(R), "league_eff": round(avg, 2),
           "home_adv_per100": round(hca, 2), "tempo": round(tav, 2), "margin_sd": round(sg, 2),
           "method": "pre-NCAA-tournament opponent/site-adjusted efficiency (pipeline/hist_model.py)",
           "ratings": {t: {k: round(v[k], 3) for k in v} for t, v in R.items()}}
    os.makedirs(os.path.join(H, "ratings"), exist_ok=True)
    json.dump(obj, open(os.path.join(H, "ratings", f"{year}.json"), "w"), separators=(",", ":"))
    return obj


def validate(years, write=True):
    """Every NCAA tournament game (First Four excluded where flagged) predicted from that season's frozen
    pre-tournament ratings. Reports accuracy, Brier score, log loss, margin MAE and calibration."""
    rows_out, by_year = [], {}
    for y in years:
        S = season(y)
        R = {t: v for t, v in S["ratings"].items()}
        avg, tav, sg = S["league_eff"], S["tempo"], S["margin_sd"]
        tg = [r for r in games(y) if is_ncaa(r) and usable(r)]
        yr = []
        for r in tg:
            a, b = r[5], r[6]
            if a not in R or b not in R:
                continue
            m, p, *_ = predict(R, avg, 0, tav, a, b, True)
            pw = .5 * (1 + math.erf(m / sg / math.sqrt(2)))
            actual = r[7][0] - r[8][0]
            yr.append({"y": y, "p": pw, "win": actual > 0, "m": m, "act": actual, "sg": sg})
        by_year[y] = yr; rows_out += yr
    def summ(xs):
        if not xs:
            return {}
        acc = sum((x["p"] > .5) == x["win"] for x in xs) / len(xs)
        br = sum((x["p"] - x["win"]) ** 2 for x in xs) / len(xs)
        ll = -sum(math.log(max(1e-6, x["p"] if x["win"] else 1 - x["p"])) for x in xs) / len(xs)
        mae = sum(abs(x["m"] - x["act"]) for x in xs) / len(xs)
        return {"games": len(xs), "accuracy": round(acc, 3), "brier": round(br, 4), "logloss": round(ll, 4), "margin_mae": round(mae, 2)}
    def calib(xs):
        cal = []
        for lo, hi in ((.5, .6), (.6, .7), (.7, .8), (.8, .9), (.9, 1.01)):
            b = [x for x in xs if lo <= max(x["p"], 1 - x["p"]) < hi]
            if b:
                cal.append({"bin": f"{lo:.1f}-{min(hi, 1):.1f}", "n": len(b), "predicted": round(stt.mean(max(x["p"], 1 - x["p"]) for x in b), 3),
                            "actual": round(stt.mean((x["win"] if x["p"] >= .5 else not x["win"]) for x in b), 3)})
        return cal
    # Leave-one-season-out calibration: one scale factor k on (margin / sigma), fit by log loss on the OTHER seasons'
    # tournament games only, then applied to the held-out season. k < 1 means raw probabilities were overconfident.
    def ll_k(xs, k):
        return -sum(math.log(max(1e-6, (lambda q: q if x["win"] else 1 - q)(.5 * (1 + math.erf(k * x["z"] / math.sqrt(2)))))) for x in xs)
    for x in rows_out:
        x["z"] = x["m"] / x["sg"]
    ks, cal_rows = {}, []
    for y in years:
        train = [x for x in rows_out if x["y"] != y]
        k = min((i / 100 for i in range(50, 151)), key=lambda k: ll_k(train, k)) if train else 1.0
        ks[y] = k
        cal_rows += [{**x, "p": .5 * (1 + math.erf(k * x["z"] / math.sqrt(2)))} for x in rows_out if x["y"] == y]
    k_all = min((i / 100 for i in range(50, 151)), key=lambda k: ll_k(rows_out, k))
    cal = calib(rows_out)
    rep = {"built": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "seasons": years,
           "overall": summ(rows_out), "by_season": {y: summ(v) for y, v in by_year.items()}, "calibration": cal,
           "loso_calibrated": {"overall": summ(cal_rows), "calibration": calib(cal_rows),
                               "by_season": {y: summ([x for x in cal_rows if x["y"] == y]) for y in years},
                               "k_by_heldout_season": ks, "k_all_seasons": k_all,
                               "note": "k fit on the other seasons only; k_all_seasons is for production after the gate passes"},
           "baseline_coinflip": {"brier": .25, "logloss": round(math.log(2), 4)},
           "note": "Out-of-sample: ratings frozen at each season's first NCAA tournament game; tournament games never enter the fit."}
    if write:
        os.makedirs(os.path.join(H, "validation"), exist_ok=True)
        json.dump(rep, open(os.path.join(H, "validation", "tournament.json"), "w"), indent=1)
    return rep


def sim(a_spec, b_spec, env="neutral", n=20000, seed=7):
    """Monte Carlo neutral-court matchup between two team-seasons.
    neutral: each team's season-relative efficiencies (z vs. its own season) placed in a common reference environment
             (league-average efficiency and tempo of the pooled supported seasons). Margin SD = mean of the two
             seasons' empirical SDs.
    modern:  same, with the most recent supported season as the reference environment."""
    (ya, ta), (yb, tb) = [s.split(":") for s in (a_spec, b_spec)]
    Sa, Sb = [json.load(open(os.path.join(H, "ratings", f"{y}.json"))) for y in (ya, yb)]
    ref = Sb if (env == "modern" and int(yb) >= int(ya)) else (Sa if env == "modern" else None)
    def rel(S, t):
        r = S["ratings"][t]
        return r["O"] / S["league_eff"], r["D"] / S["league_eff"], r["T"] / S["tempo"]
    oa, da, pa = rel(Sa, ta); ob, db, pb = rel(Sb, tb)
    avg = ref["league_eff"] if ref else stt.mean([Sa["league_eff"], Sb["league_eff"]])
    tav = ref["tempo"] if ref else stt.mean([Sa["tempo"], Sb["tempo"]])
    p = pa * pb * tav
    sa, sb = oa * db * avg * p / 100, ob * da * avg * p / 100
    sd = stt.mean([Sa["margin_sd"], Sb["margin_sd"]])
    rnd = random.Random(seed)
    ms = sorted(rnd.gauss(sa - sb, sd) for _ in range(n))
    q = lambda f: ms[int(f * (n - 1))]
    return {"env": env, "possessions": round(p, 1), "score": [round(sa, 1), round(sb, 1)], "margin": round(sa - sb, 1),
            "win_prob_a": round(sum(m > 0 for m in ms) / n, 3), "margin_p10_p90": [round(q(.1), 1), round(q(.9), 1)],
            "margin_sd": round(sd, 1), "assumption": "season-relative efficiencies transplanted into a common environment; "
            "does not model rule changes, roster adaptation or strategy (unobservable)"}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["season", "validate", "sim"])
    ap.add_argument("args", nargs="+")
    ap.add_argument("--env", default="neutral")
    x = ap.parse_args()
    if x.cmd == "season":
        o = season(int(x.args[0])); top = sorted(o["ratings"].items(), key=lambda kv: -kv[1]["EM"])[:8]
        print(json.dumps({k: o[k] for k in o if k != "ratings"}, indent=1)); print([(t, round(v["EM"], 1), round(v["z"], 2)) for t, v in top])
    elif x.cmd == "validate":
        print(json.dumps(validate([int(y) for y in x.args]), indent=1))
    else:
        print(json.dumps(sim(x.args[0], x.args[1], x.env), indent=1))
