"""Injury & availability engine.

Sources (in order of authority)
  1. ESPN's injury report (team-reported statuses)                         -> status, timestamped
  2. Manual entries in tools/injuries.csv (owner-confirmed)                -> status, timestamped
  3. QuantWire injury headlines that name a player (CBS/Yahoo/ESPN/...)    -> a news signal only; never sets a status
  4. Box scores after the game                                             -> confirms whether the player actually played

Rules
- Nothing is inferred: a player not on any report is "no report", never "healthy".
- Every status change is appended to data/availability/log.json with its source and time; nothing is overwritten.
- Impact of an absence = the player's spread impact (pTAR value over a replacement-level player x his share of minutes,
  from players.json "imp") x the probability he sits. The sit probabilities by status start as planning assumptions and
  are replaced by observed rates once each status has 20+ confirmed outcomes.
- The adjusted projection is shown next to the original, never instead of it; graded projections stay the originals.
  The adjustment is labelled "provisional" until validation shows it reduces error over 50+ games.

    python3 pipeline/availability.py update     # pull reports, confirm outcomes, write today's adjustments
"""
import csv
import datetime as dt
import json
import os
import re
import sys
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIR = os.path.join(ROOT, "data", "availability")
LOG = os.path.join(DIR, "log.json")
NOW = dt.datetime.now(dt.timezone.utc)
ASSUMED_SIT = {"OUT": .95, "DOUBTFUL": .75, "QUESTIONABLE": .4, "GTD": .4, "PROBABLE": .1}   # planning assumptions until observed
# Categories shown to readers. Verified = from an official or team-reported source. Statistical = our inference, kept apart.
CATEGORY = {"OUT": "Confirmed out", "DOUBTFUL": "Doubtful", "QUESTIONABLE": "Questionable", "GTD": "Questionable (game-time decision)",
            "PROBABLE": "Probable", "AVAILABLE": "Confirmed available", "MISSED LAST GAME": "Recent absence, cause unknown",
            "NOT LISTED": "No reliable information"}
VERIFIED = {"OUT", "DOUBTFUL", "QUESTIONABLE", "GTD", "PROBABLE", "AVAILABLE"}
ROT_MIN = 20       # "rotation player": averages 20+ minutes in the games he has played (3+ appearances)


def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\b(jr|sr|ii|iii|iv)\b\.?", "", s)
    return re.sub(r"[^a-z]", "", s)


def load():
    try:
        return json.load(open(LOG))
    except Exception:
        return {"note": "Append-only availability log.", "players": {}}


def players():
    P = json.load(open(os.path.join(ROOT, "players.json")))
    rows = [dict(zip(P["keys"], r)) for r in P["rows"]]
    return {(r["t"], norm(r["n"])): r for r in rows}


def report_entries():
    """(team, name, status, note, reported date, source)"""
    out = []
    try:
        import espn
        mp = json.load(open(os.path.join(ROOT, "data", "espn_map.json")))["map"]
        for tid, name, st, note, d in espn.injuries():
            if tid in mp:
                out.append((mp[tid], name, st, note, d, "ESPN injury report"))
    except Exception as e:
        print("ESPN injury feed unavailable:", e)
        return None, out
    try:
        names = {t["name"].lower(): t["id"] for t in json.load(open(os.path.join(ROOT, "data.json")))["teams"]}
        for r in csv.reader(open(os.path.join(ROOT, "tools", "injuries.csv"))):
            if len(r) >= 3 and not r[0].startswith("#") and r[0] != "team":
                tid = names.get(r[0].strip().lower())
                if tid:
                    out.append((tid, r[1].strip(), r[2].strip().upper(), (r[3] if len(r) > 3 else "").strip(), (r[4] if len(r) > 4 else "").strip(), "Owner-confirmed (tools/injuries.csv)"))
    except Exception:
        pass
    return True, out


def update():
    os.makedirs(DIR, exist_ok=True)
    log = load()
    pl = players()
    ok, entries = report_entries()
    now = NOW.isoformat(timespec="minutes")
    seen = set()
    if ok:
        for tid, name, st, note, d, src in entries:
            p = pl.get((tid, norm(name)))
            key = p["pid"] if p else f"{tid}|{norm(name)}"
            seen.add(key)
            e = log["players"].setdefault(key, {"pid": p["pid"] if p else None, "name": name, "team": tid, "history": []})
            last = e["history"][-1] if e["history"] else None
            if not last or last["status"] != st or last.get("note") != note or last.get("source") != src:
                e["history"].append({"at": now, "status": st, "note": note, "reported": d, "source": src})
            e["last_seen"] = now
        # players who dropped off every report: record that fact, without calling them healthy
        for key, e in log["players"].items():
            last = e["history"][-1] if e["history"] else None
            if last and last["status"] != "NOT LISTED" and key not in seen:
                e["history"].append({"at": now, "status": "NOT LISTED", "note": "No longer on the injury report (not a confirmation of health)", "source": "ESPN injury report"})
    news_signals(log, pl)
    confirm(log)
    json.dump(log, open(LOG, "w"), separators=(",", ":"))
    today(log, pl)
    return len(entries)


def box_absences():
    """Rotation players missing from their team's most recent box score (fact: did not appear), and the observed rate
    at which a rotation player who missed one game also missed the next (from the whole archive)."""
    import glob
    out, miss_next, n_obs = [], 0, 0
    for f in glob.glob(os.path.join(ROOT, "data", "teams", "*.json")):
        t = json.load(open(f))
        games = [r["date"][:10] for r in t.get("results", [])]
        if not games:
            continue
        for aid, p in t.get("players", {}).items():
            dates = [g[0] for g in p["g"]]
            mins = [g[4] or 0 for g in p["g"]]
            if len(dates) < 3 or sum(mins) / len(mins) < ROT_MIN:
                continue
            first = dates[0]
            seq = [d in dates for d in games if d >= first]          # True = played
            for i in range(len(seq) - 1):
                if not seq[i]:
                    n_obs += 1
                    miss_next += 0 if seq[i + 1] else 1
            if seq and not seq[-1]:
                streak = 0
                for x in reversed(seq):
                    if x:
                        break
                    streak += 1
                out.append({"team": t["id"], "pid": f"espn:{aid}", "name": p["name"], "missed": streak, "last_game": games[-1],
                            "mpg": round(sum(mins) / len(mins), 1)})
    rate = {"n": n_obs, "observed": round(miss_next / n_obs, 3) if n_obs else None}
    return out, rate


def news_signals(log, pl):
    try:
        w = json.load(open(os.path.join(ROOT, "data", "news", "wire.json")))
    except Exception:
        return
    for i in w.get("items", []):
        if i.get("cat") != "injury":
            continue
        for pid in i.get("players", []):
            e = log["players"].setdefault(pid, {"pid": pid, "name": None, "team": None, "history": []})
            sig = e.setdefault("news", [])
            if not any(x["url"] == i["url"] for x in sig):
                sig.append({"at": i["ts"], "title": i["title"], "pub": i["pub"], "url": i["url"]})
                e["news"] = sig[-5:]


def confirm(log):
    """After each final, record whether listed players actually played (from our box-score archive)."""
    import glob, gzip
    played = {}
    mp = json.load(open(os.path.join(ROOT, "data", "espn_map.json")))["map"]
    for f in sorted(glob.glob(os.path.join(ROOT, "data", "games", "*", "*.json.gz")))[-10:]:
        for g in json.load(gzip.open(f)).get("games", []):
            day = g["date"][:10]
            tids = {str(t["id"]): mp.get(str(t["id"])) for t in g.get("teams", [])}
            for tid in tids.values():
                played.setdefault((tid, day), set())
            for p in g.get("players", []):
                played.setdefault((tids.get(str(p[2])), day), set()).add(f"espn:{p[0]}")
    for e in log["players"].values():
        if not e.get("pid") or not e["history"]:
            continue
        outs = e.setdefault("outcomes", [])
        done = {o["date"] for o in outs}
        for (tid, day), who in played.items():
            if tid != e["team"] or day in done:
                continue
            st = status_at(e, day + "T23:59")
            if st in ASSUMED_SIT:
                outs.append({"date": day, "status": st, "played": e["pid"] in who})


def status_at(e, iso):
    st = None
    for h in e["history"]:
        if h["at"] <= iso:
            st = h["status"]
    return st


def sit_rates(log):
    obs = {}
    for e in log["players"].values():
        for o in e.get("outcomes", []):
            obs.setdefault(o["status"], []).append(0 if o["played"] else 1)
    rates = {}
    for s, a in ASSUMED_SIT.items():
        v = obs.get(s, [])
        rates[s] = {"assumed": a, "observed": round(sum(v) / len(v), 3) if v else None, "n": len(v),
                    "used": round(sum(v) / len(v), 3) if len(v) >= 20 else a, "basis": "observed" if len(v) >= 20 else "assumption"}
    return rates


def today(log, pl):
    data = json.load(open(os.path.join(ROOT, "data.json")))
    byid = {r["pid"]: r for r in pl.values()}
    rates = sit_rates(log)
    cur = {}
    for key, e in log["players"].items():
        h = e["history"][-1] if e["history"] else None
        if h and h["status"] in ASSUMED_SIT:
            cur.setdefault(e["team"], []).append((e, h))
    sources_live = {"ESPN injury report": sum(1 for e in log["players"].values() if e["history"] and e["history"][-1]["source"] == "ESPN injury report" and e["history"][-1]["status"] in ASSUMED_SIT)}
    absent, prate = box_absences()
    rates["MISSED LAST GAME"] = {"assumed": None, "observed": prate["observed"], "n": prate["n"],
                                 "used": prate["observed"] if prate["n"] >= 20 else None, "basis": "observed" if prate["n"] >= 20 else "insufficient data"}
    listed = {e.get("pid") for L in cur.values() for e, _ in L}
    for a in absent:
        if a["pid"] in listed:
            continue
        e = {"pid": a["pid"], "name": a["name"], "team": a["team"]}
        h = {"status": "MISSED LAST GAME", "source": "Box score", "at": a["last_game"] + "T12:00+00:00",
             "note": f"Did not appear in {a['team'] and ('the last ' + str(a['missed']) + ' game' + ('s' if a['missed'] > 1 else ''))} (averages {a['mpg']} min). Reason not reported."}
        cur.setdefault(a["team"], []).append((e, h))
    games = []
    for g in data.get("games", []):
        if g.get("m") is None:
            continue
        adj, why = {"v": 0.0, "s": 0.0}, []
        for side, sign in ((g["a"], 1), (g["b"], -1)):           # m is the home (b) margin; an away absence helps b
            for e, h in cur.get(side, []):
                p = byid.get(e.get("pid"))
                if not p or not p.get("imp"):
                    why.append({"team": side, "player": e["name"], "status": h["status"], "source": h["source"], "at": h["at"], "note": h.get("note"),
                                "impact": None, "why": "No rating for this player; not included in the adjustment"})
                    continue
                ps = rates[h["status"]]["used"]
                if ps is None or ps == 0:
                    why.append({"team": side, "player": p["n"], "pid": p["pid"], "status": h["status"], "source": h["source"], "at": h["at"], "note": h.get("note"),
                                "impact": None, "why": "Not enough data yet to estimate the chance he sits; not included"})
                    continue
                d = p["imp"] * ps
                kind = "v" if h["status"] in VERIFIED else "s"
                adj[kind] += sign * d
                why.append({"team": side, "player": p["n"], "pid": p["pid"], "status": h["status"], "category": CATEGORY.get(h["status"]),
                            "kind": "verified report" if kind == "v" else "statistical signal", "source": h["source"], "at": h["at"], "note": h.get("note"),
                            "sit_prob": ps, "impact": round(d, 1), "full_impact": p["imp"]})
        if why:
            games.append({"a": g["a"], "b": g["b"], "m": g["m"], "m_verified": round(g["m"] + adj["v"], 1), "delta_verified": round(adj["v"], 1),
                          "m_adj": round(g["m"] + adj["v"] + adj["s"], 1), "delta_signal": round(adj["s"], 1), "delta": round(adj["v"] + adj["s"], 1), "players": why})
    import predictions as PR
    day = PR.slate_date(data.get("asOf"))
    hp = os.path.join(DIR, "adjust_history.json")
    try:
        hist = json.load(open(hp))
    except Exception:
        hist = {}
    for g in games:                      # first adjustment published for each game is the one we validate
        tip = PR.tip_utc(day, next((x.get("time") for x in data["games"] if x["a"] == g["a"] and x["b"] == g["b"]), None)) if day else None
        if day and (not tip or NOW < tip):
            hist.setdefault(f"{day.isoformat()}|{g['a']}|{g['b']}", {"v": g["delta_verified"], "s": g["delta_signal"]})
    json.dump(hist, open(hp, "w"), separators=(",", ":"))
    comp = lambda k: {key: (x.get(k, 0) if isinstance(x, dict) else (x if k == "s" else 0)) for key, x in hist.items()}
    val = {"verified": validate(comp("v")), "statistical": validate(comp("s"))}
    val["validated"] = val["verified"]["validated"]
    json.dump({"updated": NOW.isoformat(timespec="minutes"), "asOf": data.get("asOf"), "rates": rates, "validation": val,
               "status": {"verified": "validated" if val["verified"]["validated"] else "provisional",
                                                  "statistical": "validated" if val["statistical"]["validated"] else "provisional"},
               "categories": CATEGORY, "games": games,
               "sources_live": sources_live,
               "reported": [{"team": e["team"], "name": e["name"], "pid": e.get("pid"), "status": h["status"], "category": CATEGORY.get(h["status"]),
                             "kind": "verified" if h["status"] in VERIFIED else "statistical", "note": h.get("note"), "source": h["source"],
                             "since": (next((x["at"] for x in reversed(e.get("history", [])) if x["status"] != h["status"]), e["history"][0]["at"]) if e.get("history") else h["at"]),
                             "news": (log["players"].get(e.get("pid") or "", {}) or {}).get("news", [])}
                            for t, L in cur.items() for e, h in L],
               "news_only": [{"pid": k, "news": e["news"]} for k, e in log["players"].items() if e.get("news") and not (e["history"] and e["history"][-1]["status"] in ASSUMED_SIT)]},
              open(os.path.join(DIR, "today.json"), "w"), separators=(",", ":"))


TARGET_GAIN = 0.25     # smallest average improvement (points of margin error) worth acting on
MIN_N = 30


def validate(hist):
    """Paired test of original vs availability-adjusted margins on graded, pregame-logged games that had an adjustment.

    d_i = |adjusted error| - |original error|. The adjustment becomes official only when the one-sided 95% upper bound
    of mean(d) is below zero (it reliably reduces error) with at least MIN_N games. We also report how many games the
    observed spread of d implies we need to detect a TARGET_GAIN improvement with 80% power, which answers whether a
    fixed threshold such as 50 games is enough (usually it is not: adjustments are small relative to game noise)."""
    import math
    try:
        perf = json.load(open(os.path.join(ROOT, "data", "predictions", "log.json")))["games"]
    except Exception:
        perf = {}
    d, e0, e1 = [], [], []
    for k, delta in hist.items():
        g = perf.get(k)
        if not g or not g.get("result") or not g.get("pregame") or not delta:
            continue
        marg = g["result"]["bs"] - g["result"]["as"]
        a0, a1 = abs(g["pred"]["m"] - marg), abs(g["pred"]["m"] + delta - marg)
        e0.append(a0); e1.append(a1); d.append(a1 - a0)
    n = len(d)
    out = {"n": n, "mae_original": round(sum(e0) / n, 2) if n else None, "mae_adjusted": round(sum(e1) / n, 2) if n else None,
           "min_n": MIN_N, "target_gain": TARGET_GAIN}
    if n >= 2:
        mu = sum(d) / n
        sd = math.sqrt(sum((x - mu) ** 2 for x in d) / (n - 1)) or 1e-9
        se = sd / math.sqrt(n)
        out.update(mean_diff=round(mu, 3), sd_diff=round(sd, 3), upper95=round(mu + 1.645 * se, 3),
                   n_needed=math.ceil(((1.645 + 0.842) * sd / TARGET_GAIN) ** 2))
    out["validated"] = bool(n >= MIN_N and out.get("upper95", 1) < 0)
    out["method"] = (f"Paired one-sided test on per-game absolute error; official only when the 95% upper bound of the average "
                     f"change is below zero with at least {MIN_N} games. 'n_needed' = games required to detect a {TARGET_GAIN:.2f}-point "
                     f"gain with 80% power given the observed variability.")
    return out


if __name__ == "__main__":
    print("entries", update())
    t = json.load(open(os.path.join(DIR, "today.json")))
    print(t["status"], len(t["games"]), "games adjusted;", len(t["reported"]), "players reported", t["validation"])
