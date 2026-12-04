"""Player season stats built from ESPN box scores, in BartTorvik's column format so tools/players.js (pTAR) runs unchanged.

Rate stats use the standard Basketball-Reference / Oliver formulas over the games each player appeared in.
BPM (the base of pTAR) comes from a box plus-minus model calibrated against BartTorvik's own BPM for this season
(pipeline/bpm_model.json, fitted by fit() below whenever a BartTorvik file is available), so pTAR stays on Torvik's scale."""
import csv, json, math, os
from collections import defaultdict

from espn import PI, poss_est
from lib import clean, log, norm

MODEL = os.path.join(os.path.dirname(__file__), "bpm_model.json")
FEATS = ["usg", "efg", "ts", "ast", "tov", "orb", "drb", "blk", "stl", "ftr", "tpar", "p40", "minp", "net", "usg_ts", "pf40"]
ROLE = {"G": "Combo G", "PG": "Pure PG", "SG": "Wing G", "F": "Wing F", "SF": "Wing F", "PF": "Stretch 4", "C": "C", "G/F": "Wing G", "F/C": "PF/C", "F-C": "PF/C", "G-F": "Wing G"}


def aggregate(games, mapping):
    """Per-player season totals plus the team/opponent totals of the games he played (for rate stats)."""
    P = defaultdict(lambda: defaultdict(float))
    team_min = defaultdict(float)
    for g in games:
        if len(g["teams"]) != 2:
            continue
        T = {t["id"]: t for t in g["teams"]}
        gm = 200 + 25 * max(0, g.get("period", 2) - 2)
        ids = list(T)
        for tid in ids:
            team_min[tid] += gm
        for r in g["players"]:
            tid = r[PI["tid"]]
            if tid not in mapping or tid not in T:
                continue
            mn = r[PI["min"]] or 0
            if mn <= 0:
                continue
            t, o = T[tid], T[[x for x in ids if x != tid][0]]
            p = P[(r[PI["aid"]], tid)]
            p["name"] = r[PI["name"]]; p["tid"] = tid
            p["gp"] += 1; p["gs"] += r[PI["starter"]] or 0
            for k in ("min", "pts", "fgm", "fga", "tpm", "tpa", "ftm", "fta", "orb", "drb", "ast", "tov", "stl", "blk", "pf"):
                p[k] += r[PI[k]] or 0
            p["tm_min"] += gm; p["tm_fgm"] += t.get("fgm", 0); p["tm_fga"] += t.get("fga", 0); p["tm_fta"] += t.get("fta", 0)
            p["tm_tov"] += t.get("ttov", t.get("tov", 0)); p["tm_orb"] += t.get("orb", 0); p["tm_drb"] += t.get("drb", 0)
            p["op_orb"] += o.get("orb", 0); p["op_drb"] += o.get("drb", 0); p["op_fga"] += o.get("fga", 0); p["op_tpa"] += o.get("tpa", 0)
            p["poss"] += poss_est(t, o)
    return P, team_min


def rates(p, team_min_total):
    mn = p["min"]
    if mn <= 0:
        return None
    share = mn / (p["tm_min"] / 5)            # fraction of available minutes in games he played
    tsa = p["fga"] + .44 * p["fta"]
    sd = lambda a, b: a / b if b else 0.0
    r = {
        "minp": 100 * mn / (team_min_total / 5) if team_min_total else 0,
        "usg": 100 * sd((p["fga"] + .44 * p["fta"] + p["tov"]) * (p["tm_min"] / 5), mn * (p["tm_fga"] + .44 * p["tm_fta"] + p["tm_tov"])),
        "efg": 100 * sd(p["fgm"] + .5 * p["tpm"], p["fga"]),
        "ts": 100 * sd(p["pts"], 2 * tsa),
        "ast": 100 * sd(p["ast"], share * p["tm_fgm"] - p["fgm"]),
        "tov": 100 * sd(p["tov"], tsa + p["tov"]),
        "orb": 100 * sd(p["orb"], share * (p["tm_orb"] + p["op_drb"])),
        "drb": 100 * sd(p["drb"], share * (p["tm_drb"] + p["op_orb"])),
        "blk": 100 * sd(p["blk"], share * (p["op_fga"] - p["op_tpa"])),
        "stl": 100 * sd(p["stl"], share * p["poss"]),
        "ftr": 100 * sd(p["fta"], p["fga"]),
        "tpar": 100 * sd(p["tpa"], p["fga"]),
        "p40": 40 * sd(p["pts"], mn),
        "pf40": 40 * sd(p["pf"], mn),
        "ortg": 100 * sd(p["pts"] + .5 * p["ast"] * 2.2, tsa + p["tov"] + .5 * p["ast"]),  # scoring + creation per individual possession
    }
    r["ast"] = min(r["ast"], 80)
    r["usg_ts"] = r["usg"] * r["ts"] / 100
    return r


def predict(model, r, net):
    x = dict(r, net=net)
    z = model["intercept"] + sum(model["coef"][f] * ((x[f] - model["mu"][f]) / model["sd"][f]) for f in FEATS)
    return max(-15.0, min(20.0, z))


def fit(P, team_min, mapping, net_by_name, torvik_csv):
    """Ridge regression of BartTorvik BPM on ESPN-derived box features (players matched by name + team), minutes-weighted."""
    import numpy as np
    with open(torvik_csv) as f:
        rows = list(csv.reader(f))
    hdr = rows[0] if rows and "player_name" in rows[0] else None
    ix = {h: i for i, h in enumerate(hdr)} if hdr else {"player_name": 0, "team": 1, "bpm": 50, "Min_per": 4}
    body = rows[1:] if hdr else rows
    from teams_cbbd import name_keys
    tv = {}
    for r in body:
        try:
            tv[(norm(r[ix["player_name"]]), norm(r[ix["team"]]))] = float(r[ix["bpm"]])
        except (ValueError, IndexError):
            continue
    tkeys = {}
    for tid, name in mapping.items():
        tkeys[tid] = name_keys(name)
    import players_alias
    X, y, w = [], [], []
    for (aid, tid), p in P.items():
        r = rates(p, team_min[tid])
        if not r or p["min"] < 60:
            continue
        b = None
        for k in tkeys[tid] | {players_alias.torvik_key(mapping[tid])}:
            b = tv.get((norm(p["name"]), k))
            if b is not None:
                break
        if b is None:
            continue
        X.append([r[f] if f != "net" else net_by_name.get(mapping[tid], 0.0) for f in FEATS]); y.append(b); w.append(math.sqrt(p["min"]))
    if len(X) < 800:
        raise ValueError(f"only {len(X)} players matched between ESPN and BartTorvik; not enough to calibrate")
    X, y, w = np.array(X, float), np.array(y, float), np.array(w, float)
    mu, sd = X.mean(0), X.std(0) + 1e-9
    Z = (X - mu) / sd
    W = np.sqrt(w)[:, None]
    A = np.hstack([np.ones((len(Z), 1)), Z]) * W
    lam = 2.0 * np.eye(A.shape[1]); lam[0, 0] = 0
    beta = np.linalg.solve(A.T @ A + lam, A.T @ (y * W[:, 0]))
    pred = np.hstack([np.ones((len(Z), 1)), Z]) @ beta
    r = float(np.corrcoef(pred, y)[0, 1]); mae = float(np.average(np.abs(pred - y), weights=w))
    model = {"intercept": float(beta[0]), "coef": {f: float(b) for f, b in zip(FEATS, beta[1:])}, "mu": {f: float(m) for f, m in zip(FEATS, mu)},
             "sd": {f: float(s) for f, s in zip(FEATS, sd)}, "n": len(X), "r": round(r, 3), "mae": round(mae, 2)}
    with open(MODEL, "w") as f:
        json.dump(model, f, indent=1)
    log(f"BPM model calibrated on {len(X)} players: r={r:.3f}, MAE={mae:.2f}")
    return model


def write_csv(P, team_min, mapping, rosters, net_by_name, conf_by_name, model, season, path):
    hdr = ["player_name", "team", "conf", "GP", "Min_per", "ORtg", "usg", "eFG", "TS_per", "ORB_per", "DRB_per", "AST_per", "TO_per", "FTM", "FTA", "FT_per",
           "twoPM", "twoPA", "twoP_per", "TPM", "TPA", "TP_per", "blk_per", "stl_per", "ftr", "yr", "ht", "num", "year", "pid", "bpm", "mp", "treb", "ast", "pts", "role"]
    n = 0
    with open(path, "w", newline="") as f:
        w = csv.writer(f); w.writerow(hdr)
        for (aid, tid), p in P.items():
            r = rates(p, team_min[tid])
            if not r:
                continue
            name = mapping[tid]; ro = rosters.get(aid, {})
            gp = p["gp"]; f2m, f2a = p["fgm"] - p["tpm"], p["fga"] - p["tpa"]
            bpm = predict(model, r, net_by_name.get(name, 0.0))
            w.writerow([clean(p["name"]), name, conf_by_name.get(name, ""), int(gp), round(r["minp"], 1), round(r["ortg"], 1), round(r["usg"], 1), round(r["efg"], 1),
                        round(r["ts"], 1), round(r["orb"], 1), round(r["drb"], 1), round(r["ast"], 1), round(r["tov"], 1), int(p["ftm"]), int(p["fta"]),
                        round(p["ftm"] / p["fta"], 3) if p["fta"] else "", int(f2m), int(f2a), round(f2m / f2a, 3) if f2a else "", int(p["tpm"]), int(p["tpa"]),
                        round(p["tpm"] / p["tpa"], 3) if p["tpa"] else "", round(r["blk"], 1), round(r["stl"], 1), round(r["ftr"], 1), ro.get("cl", ""), ro.get("ht", ""),
                        ro.get("num", ""), season, "espn:" + str(aid), round(bpm, 2), round(p["min"] / gp, 1), round((p["orb"] + p["drb"]) / gp, 1),
                        round(p["ast"] / gp, 1), round(p["pts"] / gp, 1), ROLE.get(ro.get("pos", ""), "")])
            n += 1
    return n
