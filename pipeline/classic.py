"""Classic Historical Model: team ratings from game SCORES ONLY (no box scores).

Purpose: extend Era vs Era before 2008 (eventually to 1970) without inventing box-score statistics. Every method here
uses only date, teams, venue (home/away/neutral) and final score, so the same code runs on 1975 and 2025.

Methods (all fit on games BEFORE the season's first NCAA-tournament game):
  ls     regularised least-squares margin model (Massey / SRS family): margin = r_home - r_away + hca + e.
         Ridge penalty lam shrinks ratings toward the mean (helps teams with few or unbalanced games). Optional
         margin cap limits blowout influence.
  od     the same with separate offence/defence point ratings (pts = mu + o_team - d_opp +/- hca/2), so it can project
         a SCORE, not just a margin. Margin predictions equal ls when lam/cap match; it adds totals.
  elo    margin-aware Elo (FiveThirtyEight-style multiplier), within season, ratings start equal.

Validation mirrors the Advanced model: every NCAA-tournament game predicted from frozen pre-tournament ratings;
hyper-parameters are chosen leave-one-season-out (never on the season being scored).

    python3 pipeline/classic.py compare 2008 2009 ... 2025     # Classic vs Advanced on identical games
"""
import gzip, json, math, os, sys, statistics as stt, datetime as dt
import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import hist_model as HM

H = HM.H


def espn_games(season):
    """ESPN rows -> scores-only tuples (date, home, away, hs, as, neutral, ncaa). Box-score fields are deliberately dropped."""
    out = []
    for r in HM.games(season):
        hs, as_ = r[7][0], r[8][0]
        if hs is None or as_ is None:
            continue
        out.append((r[1], r[5], r[6], hs, as_, bool(r[3]), HM.is_ncaa(r), r[2]))
    return out


def trono_games(season):
    """Classic-era raw (pipeline/trono_ingest.py) -> (pre-tournament games, NCAA tournament games). NCAA and NIT games
    are identified from the archive's separate tournament files and never enter the fit."""
    o = json.load(gzip.open(os.path.join(H, "classic_raw", f"{season}.json.gz"), "rt"))
    pre = []
    for d, a, sa, b, sb, f, tag in o["games"]:
        if tag:
            continue
        home, away, hs, as_ = (b, a, sb, sa) if f == "A" else (a, b, sa, sb)
        pre.append((d or "", home, away, hs, as_, f == "N", False, 2))
    ncaa = [("9999", a, b, sa, sb, True, True, 3) for _d, a, sa, b, sb, f in o["ncaa"]]
    cnt = {}
    for g in pre:
        cnt[g[1]] = cnt.get(g[1], 0) + 1; cnt[g[2]] = cnt.get(g[2], 0) + 1
    D1 = {t for t, n in cnt.items() if n >= 8}
    return [g for g in pre if g[1] in D1 and g[2] in D1], ncaa


def load(y):
    """(pre, ncaa, source) for any supported season: ESPN 2002+ (scores only used here), Trono archive before."""
    if os.path.exists(os.path.join(H, "games", f"{y}.json.gz")):
        pre, ncaa, _ = split(espn_games(y))
        if not pre:          # no NCAA tournament games identified in this season's file (e.g. older notes)
            raise FileNotFoundError(f"{y}: no NCAA tournament games identified")
        return pre, ncaa, "espn"
    if os.path.exists(os.path.join(H, "classic_raw", f"{y}.json.gz")):
        pre, ncaa = trono_games(y)
        return pre, ncaa, "trono"
    raise FileNotFoundError(y)


def split(gs, teams_min=8):
    ncaa = [g for g in gs if g[6]]
    if not ncaa:
        return None, None, None
    cut = min(g[0] for g in ncaa)
    pre = [g for g in gs if g[0] < cut and g[7] != 3]
    cnt = {}
    for g in pre:
        cnt[g[1]] = cnt.get(g[1], 0) + 1; cnt[g[2]] = cnt.get(g[2], 0) + 1
    D1 = {t for t, n in cnt.items() if n >= teams_min}
    pre = [g for g in pre if g[1] in D1 and g[2] in D1]
    return pre, ncaa, cut


def fit_ls(pre, lam=1.0, cap=None):
    """Ridge least squares on margins with a joint home-court term. Returns ratings, hca, residual SD, team index,
    and the rating covariance diagonal (for uncertainty)."""
    teams = sorted({g[1] for g in pre} | {g[2] for g in pre})
    ix = {t: i for i, t in enumerate(teams)}
    n, m = len(teams), len(pre)
    X = np.zeros((m, n + 1)); y = np.zeros(m)
    for k, g in enumerate(pre):
        X[k, ix[g[1]]] = 1; X[k, ix[g[2]]] = -1; X[k, n] = 0 if g[5] else 1
        d = g[3] - g[4]
        y[k] = max(-cap, min(cap, d)) if cap else d
    P = lam * np.eye(n + 1); P[n, n] = 1e-6
    A = X.T @ X + P
    b = np.linalg.solve(A, X.T @ y)
    r = b[:n] - b[:n].mean()
    raw = np.array([g[3] - g[4] for g in pre])
    res = raw - (X @ np.concatenate([r, [b[n]]]))
    sd = float(res.std())
    cov = np.linalg.inv(A) * sd ** 2
    return {t: float(r[ix[t]]) for t in teams}, float(b[n]), sd, {t: float(math.sqrt(cov[ix[t], ix[t]])) for t in teams}


def fit_od(pre, lam=1.0):
    """Offence/defence point ratings: pts_for(t vs o) = mu + O_t - D_o + side*hca/2."""
    teams = sorted({g[1] for g in pre} | {g[2] for g in pre})
    ix = {t: i for i, t in enumerate(teams)}
    n = len(teams); rows = []; y = []
    for g in pre:
        s = 0 if g[5] else 1
        for me, op, pts, side in ((g[1], g[2], g[3], s), (g[2], g[1], g[4], -s)):
            x = np.zeros(2 * n + 2); x[ix[me]] = 1; x[n + ix[op]] = -1; x[2 * n] = 1; x[2 * n + 1] = side / 2
            rows.append(x); y.append(pts)
    X = np.array(rows); y = np.array(y)
    P = lam * np.eye(2 * n + 2); P[2 * n, 2 * n] = 1e-6; P[2 * n + 1, 2 * n + 1] = 1e-6
    b = np.linalg.solve(X.T @ X + P, X.T @ y)
    O, D = b[:n] - b[:n].mean(), b[n:2 * n] - b[n:2 * n].mean()
    return ({t: (float(O[ix[t]]), float(D[ix[t]])) for t in teams}, float(b[2 * n]), float(b[2 * n + 1]))


def fit_elo(pre, K=30, hca=70, scale=1.0):
    R = {}
    for g in sorted(pre, key=lambda g: g[0]):
        a, b = g[1], g[2]
        ra, rb = R.get(a, 1500.0), R.get(b, 1500.0)
        adv = 0 if g[5] else hca
        e = 1 / (1 + 10 ** (-(ra + adv - rb) / 400))
        d = g[3] - g[4]
        w = 1.0 if d > 0 else 0.0
        mult = math.log(abs(d) + 1) * (2.2 / ((ra + adv - rb if d > 0 else rb - ra - adv) * .001 + 2.2)) * scale
        R[a] = ra + K * mult * (w - e); R[b] = rb - K * mult * (w - e)
    return R


def preds(method, pre, ncaa, prm):
    """List of (prob home-listed team wins, won?, predicted margin or None, actual margin) for tournament games."""
    out = []
    if method in ("ls", "ls_cap"):
        R, hca, sd, _ = fit_ls(pre, prm["lam"], prm.get("cap"))
        for g in ncaa:
            if g[1] in R and g[2] in R:
                mgn = R[g[1]] - R[g[2]]
                out.append((mgn, g[3] > g[4], g[3] - g[4], sd))
    elif method == "od":
        R, mu, hca = fit_od(pre, prm["lam"])
        _, _, sd, _ = fit_ls(pre, prm["lam"])
        for g in ncaa:
            if g[1] in R and g[2] in R:
                (oa, da), (ob, db) = R[g[1]], R[g[2]]
                pa, pb = mu + oa - db, mu + ob - da
                out.append((pa - pb, g[3] > g[4], g[3] - g[4], sd, pa + pb, g[3] + g[4]))
    elif method == "elo":
        R = fit_elo(pre, prm["K"], prm["hca"])
        for g in ncaa:
            if g[1] in R and g[2] in R:
                out.append(((R[g[1]] - R[g[2]]), g[3] > g[4], g[3] - g[4], None))
    return out


def to_p(method, x, sd, k):
    if method == "elo":
        return 1 / (1 + 10 ** (-k * x / 400))
    return .5 * (1 + math.erf(k * x / sd / math.sqrt(2)))


def metrics(rows):
    if not rows:
        return {}
    acc = sum((p > .5) == w for p, w, *_ in rows) / len(rows)
    br = sum((p - w) ** 2 for p, w, *_ in rows) / len(rows)
    ll = -sum(math.log(max(1e-6, p if w else 1 - p)) for p, w, *_ in rows) / len(rows)
    mm = [abs(r[2] - r[3]) for r in rows if r[2] is not None]
    tt = [abs(r[4] - r[5]) for r in rows if len(r) > 5 and r[4] is not None]
    extra = {"total_mae": round(stt.mean(tt), 2)} if tt else {}
    cal = []
    for lo, hi in ((.5, .6), (.6, .7), (.7, .8), (.8, .9), (.9, 1.01)):
        b = [r for r in rows if lo <= max(r[0], 1 - r[0]) < hi]
        if b:
            cal.append({"bin": f"{lo:.1f}-{min(hi, 1):.1f}", "n": len(b), "predicted": round(stt.mean(max(r[0], 1 - r[0]) for r in b), 3),
                        "actual": round(stt.mean((r[1] if r[0] >= .5 else not r[1]) for r in b), 3)})
    extra["calibration"] = cal
    return {**extra, "games": len(rows), "accuracy": round(acc, 3), "brier": round(br, 4), "logloss": round(ll, 4),
            "margin_mae": round(stt.mean(mm), 2) if mm else None}


GRID = {"ls": [{"lam": l} for l in (0.1, 1, 3, 10)], "ls_cap": [{"lam": l, "cap": c} for l in (1, 3) for c in (15, 20, 25)],
        "od": [{"lam": l} for l in (1, 3, 10)],
        "elo": [{"K": K, "hca": h} for K in (20, 30, 45) for h in (60, 90)]}


def compare(years, advanced=True, tag="classic_vs_advanced"):
    data = {}
    for y in years:
        if y == 2020:
            continue
        try:
            pre, ncaa, src = load(y)
        except FileNotFoundError:
            continue
        if pre and ncaa:
            data[y] = (pre, ncaa)
    ys = sorted(data)
    # cache predictions for every method/param per season, then choose params + probability scale LOSO
    cache = {(m, i, y): preds(m, *data[y], p) for m, ps in GRID.items() for i, p in enumerate(ps) for y in ys}
    ks = [i / 100 for i in range(50, 151, 2)]

    def ll(m, i, k, yrs):
        s = 0.0
        for y in yrs:
            for x, w, a, sd, *_ in cache[(m, i, y)]:
                p = to_p(m, x, sd, k); s -= math.log(max(1e-6, p if w else 1 - p))
        return s
    out = {}
    for m, ps in GRID.items():
        rows, chosen = [], {}
        for y in ys:
            tr = [z for z in ys if z != y] or [y]
            i, k = min(((i, k) for i in range(len(ps)) for k in ks), key=lambda ik: ll(m, ik[0], ik[1], tr))
            chosen[y] = {**ps[i], "k": k}
            for x, w, a, sd, *tot in cache[(m, i, y)]:
                rows.append((to_p(m, x, sd, k), w, x if m != "elo" else None, a, *(tot or [None, None]), y))
        out[m] = {"overall": metrics([r[:6] for r in rows]),
                  "by_season": {y: metrics([r[:6] for r in rows if r[6] == y]) for y in ys}, "params_by_heldout": chosen}
    if not advanced:
        rep = {"built": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "seasons": ys,
               "protocol": "Scores-only Classic model; pre-tournament games only (NCAA/NIT excluded); params and probability "
                           "scale chosen leave-one-season-out; NCAA tournament games scored.", "results": out}
        json.dump(rep, open(os.path.join(H, "validation", f"{tag}.json"), "w"), indent=1)
        return rep
    # Advanced model on the same seasons (uses its own validation, raw probabilities, same tournament games)
    adv = HM.validate(ys, write=False)
    tm = []
    for y in ys:
        S = json.load(open(os.path.join(H, "ratings", f"{y}.json"))); R = S["ratings"]
        for g in data[y][1]:
            if g[1] in R and g[2] in R:
                _, _, pa, pb = HM.predict(R, S["league_eff"], 0, S["tempo"], g[1], g[2], True)
                tm.append(abs(pa + pb - g[3] - g[4]))
    adv["overall"]["total_mae"] = round(stt.mean(tm), 2) if tm else None
    out["advanced"] = {"overall": adv["overall"], "by_season": adv["by_season"], "loso_calibrated": adv["loso_calibrated"]["overall"]}
    rep = {"built": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "seasons": ys,
           "question": "How much accuracy is lost when box scores are removed and only scores/venue/schedule remain?",
           "protocol": "Pre-tournament games only; NCAA tournament games scored; Classic hyper-parameters and probability "
                       "scale chosen leave-one-season-out; Advanced = TAR-AT efficiency model (raw and LOSO-calibrated).",
           "results": out}
    os.makedirs(os.path.join(H, "validation"), exist_ok=True)
    json.dump(rep, open(os.path.join(H, "validation", "classic_vs_advanced.json"), "w"), indent=1)
    return rep


if __name__ == "__main__":
    if sys.argv[1] == "classic-only":
        r = compare([int(x) for x in sys.argv[2:]], advanced=False, tag="classic_era_tournaments")
        for k, v in r["results"].items():
            print(k.ljust(9), v["overall"])
    if sys.argv[1] == "compare":
        r = compare([int(x) for x in sys.argv[2:]])
        for k, v in r["results"].items():
            print(k.ljust(9), v["overall"], v.get("loso_calibrated", ""))


def bridge(years, lam=3.0, cap=20, top=100):
    """Overlap study: do scores-only ratings land where box-score ratings do? For each season, both ratings are
    expressed as points-per-game margin vs. an average D-I team (Advanced: EM x team tempo / 100), and as dominance
    z-scores within that season's top-`top` teams. Reports correlation, slope and residual SD; the residual SD is the
    extra uncertainty a Classic-only team carries when placed on the Advanced scale."""
    xs, ys_, per = [], [], {}
    for y in years:
        if y == 2020:
            continue
        try:
            S = json.load(open(os.path.join(H, "ratings", f"{y}.json")))
            pre, _, _ = split(espn_games(y))
        except FileNotFoundError:
            continue
        R, hca, sd, se = fit_ls(pre, lam, cap)
        A = {t: v["EM"] * v["T"] / 100 for t, v in S["ratings"].items()}
        common = [t for t in R if t in A]
        topset = sorted(common, key=lambda t: -A[t])[:top]
        def z(D):
            vals = [D[t] for t in topset]; mu, s = stt.mean(vals), stt.pstdev(vals)
            return {t: (D[t] - mu) / s for t in common}
        zc, za = z(R), z(A)
        c = np.corrcoef([R[t] for t in common], [A[t] for t in common])[0, 1]
        cz = np.corrcoef([zc[t] for t in topset], [za[t] for t in topset])[0, 1]
        rz = np.array([za[t] - zc[t] for t in topset])
        per[y] = {"teams": len(common), "corr_ppg_all": round(float(c), 4), "corr_dominance_top": round(float(cz), 4),
                  "resid_sd_dominance_top": round(float(rz.std()), 3), "classic_hca": round(hca, 2), "classic_resid_sd": round(sd, 2),
                  "median_rating_se": round(float(np.median(list(se.values()))), 2)}
        xs += [zc[t] for t in topset]; ys_ += [za[t] for t in topset]
    X, Y = np.array(xs), np.array(ys_)
    slope, icpt = np.polyfit(X, Y, 1)
    res = Y - (slope * X + icpt)
    rep = {"built": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "params": {"lam": lam, "cap": cap, "top": top},
           "pooled": {"n": int(len(X)), "corr": round(float(np.corrcoef(X, Y)[0, 1]), 4), "slope": round(float(slope), 4),
                      "intercept": round(float(icpt), 4), "resid_sd": round(float(res.std()), 4)},
           "by_season": per,
           "interpretation": "Advanced dominance z ~= slope x Classic dominance z + intercept, +/- resid_sd. Applied to teams "
                             "with scores only (pre-2005), resid_sd is added to their rating uncertainty."}
    json.dump(rep, open(os.path.join(H, "validation", "classic_bridge.json"), "w"), indent=1)
    return rep


if __name__ == "__main__" and sys.argv[1] == "bridge":
    r = bridge([int(x) for x in sys.argv[2:]])
    print(r["pooled"]); [print(y, v) for y, v in r["by_season"].items()]
