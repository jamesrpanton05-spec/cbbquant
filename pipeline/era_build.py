"""Build the Era vs Era data files the website reads.

One consistent backbone for every season: the Classic scores-only rating (ridge least squares on capped margins,
lam=1, cap=25 — the setting chosen leave-one-season-out in every tested season), so a 1976 team and a 2024 team are
rated by the identical method. Where complete box scores exist (2005+), the Advanced (TAR-AT) profile is attached for
style and four-factor comparisons; it does not change the backbone rating.

Cross-era translation (documented in docs/historical/README.md, section 6):
  dominance z  = (rating - mean of that season's top-100) / SD of that season's top-100
  offence/defence z likewise from the scores-only O/D model
  reference environment = pooled 2016-2025 (30-second shot clock) top-100 distribution, league scoring and game SD
A team's dominance over its contemporaries is assumed to translate to the same dominance in the reference era.
That assumption cannot be validated (the teams never played); the site says so beside every cross-era result.

    python3 pipeline/era_build.py [--fetch-names]
"""
import gzip, json, math, os, statistics as stt, sys, time, urllib.request
import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import hist_model as HM
import classic as CL

ROOT = HM.ROOT; H = HM.H
OUT = os.path.join(ROOT, "data", "history", "era")
LAM, CAP, TOP = 1.0, 25, 100
REF_SEASONS = range(2016, 2026)


def names():
    m = json.load(open(os.path.join(ROOT, "data", "espn_map.json")))["map"]
    nm = json.load(open(os.path.join(ROOT, "data", "espn_names.json")))
    cache_p = os.path.join(H, "team_names.json")
    cache = json.load(open(cache_p)) if os.path.exists(cache_p) else {}
    def f(i):
        if i in m:
            s = m[i]; return nm.get(s, [s])[0], s
        c = cache.get(i)
        return (c["name"], c.get("slug")) if c else (None, None)
    return f, cache, cache_p


def fetch_names(ids, cache, cache_p):
    for i in ids:
        if i in cache:
            continue
        try:
            u = f"https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/teams/{i}"
            t = json.load(urllib.request.urlopen(u, timeout=20))["team"]
            cache[i] = {"name": t.get("location") or t.get("displayName"), "full": t.get("displayName"), "slug": None}
        except Exception as e:
            cache[i] = {"name": None, "error": str(e)[:80]}
        time.sleep(.15)
    json.dump(cache, open(cache_p, "w"), indent=0, sort_keys=True)


try:
    CODES = json.load(open(os.path.join(H, "classic_team_codes.json")))
except Exception:
    CODES = {}
NAMES = json.load(open(os.path.join(ROOT, "data", "espn_names.json")))
POLICY = json.load(open(os.path.join(H, "era_policy.json"))) if os.path.exists(os.path.join(H, "era_policy.json")) else {}


def season_obj(y, nf):
    pre, ncaa, src = CL.load(y)
    R, hca, sd, se = CL.fit_ls(pre, LAM, CAP)
    OD, mu, hca2 = CL.fit_od(pre, LAM)
    top = sorted(R, key=lambda t: -R[t])[:TOP]
    def zs(vals):
        a = [vals[t] for t in top]; m_, s_ = stt.mean(a), stt.pstdev(a)
        return {t: (vals[t] - m_) / s_ for t in vals}, m_, s_
    z, rm, rs = zs(R)
    oz, om, os_ = zs({t: OD[t][0] for t in OD})
    dz, dm, ds = zs({t: OD[t][1] for t in OD})
    rec = {}
    for g in pre:
        w, l = (g[1], g[2]) if g[3] > g[4] else (g[2], g[1])
        rec.setdefault(w, [0, 0])[0] += 1; rec.setdefault(l, [0, 0])[1] += 1
    nw, alive = {}, set()
    for g in ncaa:
        w, l = (g[1], g[2]) if g[3] > g[4] else (g[2], g[1])
        nw[w] = nw.get(w, 0) + 1; alive |= {g[1], g[2]}
    final = ncaa[-1] if ncaa else None
    champ = (final[1] if final[3] > final[4] else final[2]) if final and src == "espn" else None
    if src == "trono" and ncaa:
        champ = max(nw, key=nw.get)
    adv, prof = {}, {}
    if src == "espn" and os.path.exists(os.path.join(H, "ratings", f"{y}.json")):
        S = json.load(open(os.path.join(H, "ratings", f"{y}.json")))
        if y >= 2005:
            adv = S["ratings"]
            try:
                import dna
                P = dna.profiles(y)
                prof = P["pct"]
            except Exception:
                prof = {}
    ppg = stt.mean([g[3] for g in pre] + [g[4] for g in pre])
    teams = []
    for t in R:
        if src == "espn":
            name, slug = nf(t)
        else:
            c = CODES.get(t) or {}
            name, slug = (NAMES.get(c.get("slug"), [None])[0] if c.get("slug") else None) or c.get("name") or t, c.get("slug")
        a = adv.get(t)
        teams.append({"id": t, "n": name or f"Team {t}", "s": slug, "r": round(R[t], 2), "se": round(se[t], 2),
                      "z": round(z[t], 3), "oz": round(oz[t], 3), "dz": round(dz[t], 3), "rank": None,
                      "w": rec.get(t, [0, 0])[0], "l": rec.get(t, [0, 0])[1],
                      "nc": (nw.get(t, 0) if t in alive else None), "ch": t == champ,
                      **({"adv": {"O": round(a["O"], 1), "D": round(a["D"], 1), "T": round(a["T"], 1),
                                  "pct": {k: round(v, 3) for k, v in prof.get(t, {}).items()}}} if a else {})})
    teams.sort(key=lambda x: -x["r"])
    for i, x in enumerate(teams):
        x["rank"] = i + 1
    return {"season": y, "source": src, "backbone": {"method": "ridge LS capped margins", "lam": LAM, "cap": CAP},
            "env": {"top_mean": round(rm, 3), "top_sd": round(rs, 3), "o_mean": round(om, 3), "o_sd": round(os_, 3),
                    "d_mean": round(dm, 3), "d_sd": round(ds, 3), "ppg": round(ppg, 2), "game_sd": round(sd, 2),
                    "hca": round(hca, 2), "teams": len(R), "games": len(pre)},
            "teams": teams}


def build(years, fetch=False):
    nf, cache, cache_p = names()
    if fetch:
        ids = set()
        for y in years:
            p = os.path.join(H, "games", f"{y}.json.gz")
            if os.path.exists(p):
                for r in HM.games(y):
                    ids |= {r[5], r[6]}
        m = json.load(open(os.path.join(ROOT, "data", "espn_map.json")))["map"]
        fetch_names(sorted(i for i in ids if i not in m), cache, cache_p)
        nf, cache, cache_p = names()
    os.makedirs(OUT, exist_ok=True)
    idx = {"built": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "seasons": [], "schools": {}}
    objs = {}
    for y in years:
        if y == 2020:
            pass
        try:
            o = season_obj(y, nf)
        except FileNotFoundError:
            continue
        objs[y] = o
        if o["source"] == "trono" and not POLICY.get("public_classic_seasons"):
            continue          # derived from the Trono archive: published only once POLICY allows it
        json.dump(o, open(os.path.join(OUT, f"{y}.json"), "w"), separators=(",", ":"))
        idx["seasons"].append({"season": y, "source": o["source"], "teams": len(o["teams"]), "advanced": y >= 2005 and o["source"] == "espn"})
        for t in o["teams"]:
            k = t["s"] or f"id-{t['id']}"
            e = idx["schools"].setdefault(k, {"n": t["n"], "s": t["s"], "seasons": []})
            e["seasons"].append(y)
    ref = [objs[y]["env"] for y in REF_SEASONS if y in objs]
    if ref:
        idx["reference"] = {"seasons": [y for y in REF_SEASONS if y in objs],
                            **{k: round(stt.mean(e[k] for e in ref), 3) for k in ("top_mean", "top_sd", "o_mean", "o_sd", "d_mean", "d_sd", "ppg", "game_sd")}}
    # probability scale k (pooled, from the LOSO study) and validation status for the page's display gate
    # Validation gate pools every held-out NCAA tournament the Classic backbone has been tested on:
    # modern seasons (classic_vs_advanced.json) and 1970-2000 (classic_era_tournaments.json).
    files = [f for f in ("classic_vs_advanced.json", "classic_era_tournaments.json") if os.path.exists(os.path.join(H, "validation", f))]
    pooled = {}
    ks, seasons, games, bad_bins, worst, agg = [], [], 0, [], 0, {"brier": 0, "logloss": 0, "accuracy": 0}
    for f in files:
        cv = json.load(open(os.path.join(H, "validation", f)))["results"]["ls_cap"]
        o = cv["overall"]; n = o["games"]; games += n; seasons += list(cv["by_season"])
        for m in agg:
            agg[m] += o[m] * n
        ks += [v["k"] for v in cv["params_by_heldout"].values()]
        for b in o.get("calibration", []):
            e = pooled.setdefault(b["bin"], [0, 0.0, 0.0]); e[0] += b["n"]; e[1] += b["predicted"] * b["n"]; e[2] += b["actual"] * b["n"]
        worst = max(worst, max(v["brier"] for v in cv["by_season"].values()))
    cal = [{"bin": k, "n": n, "predicted": round(p / n, 3), "actual": round(a / n, 3)} for k, (n, p, a) in sorted(pooled.items())]
    bad_bins = [c["bin"] for c in cal if c["n"] >= 30 and abs(c["predicted"] - c["actual"]) > .05]
    if games:
        agg = {m: round(v / games, 4) for m, v in agg.items()}
        idx["prob_scale"] = round(stt.median(ks), 3)
        gate = len(set(seasons)) >= 10 and agg["brier"] <= .20 and agg["logloss"] <= .60 and not bad_bins and worst < .25
        idx["validation"] = {"classic_ls_cap": {"games": games, **agg}, "seasons": sorted(set(int(y) for y in seasons)),
                             "calibration": cal, "calibration_misses": bad_bins, "worst_season_brier": worst, "gate_passed": gate}
    else:
        idx["prob_scale"] = 1.0
    json.dump(idx, open(os.path.join(OUT, "index.json"), "w"), separators=(",", ":"))
    # All-time list: the most dominant team-seasons among published seasons (dominance over each team's own era)
    pub = {s_["season"] for s_ in idx["seasons"]}
    rows = [{"y": y, "id": t["id"], "s": t["s"], "n": t["n"], "z": t["z"], "w": t["w"], "l": t["l"], "nc": t["nc"], "ch": t["ch"],
             "se": round(t["se"] / objs[y]["env"]["top_sd"], 3)}
            for y, o in objs.items() if y in pub for t in o["teams"][:40]]
    rows.sort(key=lambda r: -r["z"])
    champs = sorted([r for y, o in objs.items() if y in pub for t in o["teams"] if t["ch"]
                     for r in [{"y": y, "id": t["id"], "s": t["s"], "n": t["n"], "z": t["z"], "w": t["w"], "l": t["l"], "nc": t["nc"], "ch": True,
                                "se": round(t["se"] / objs[y]["env"]["top_sd"], 3)}]], key=lambda r: -r["z"])
    json.dump({"built": idx["built"], "top": rows[:150], "champions": champs}, open(os.path.join(OUT, "alltime.json"), "w"), separators=(",", ":"))
    return idx


if __name__ == "__main__":
    have = sorted(int(f[:4]) for f in os.listdir(os.path.join(H, "games")) if f[:4].isdigit())
    cr = os.path.join(H, "classic_raw")
    if os.path.isdir(cr):
        have = sorted(set(have) | {int(f[:4]) for f in os.listdir(cr) if f[:4].isdigit()})
    i = build(have, fetch="--fetch-names" in sys.argv)
    print(len(i["seasons"]), "seasons", len(i["schools"]), "schools", i.get("reference"), i.get("prob_scale"))
