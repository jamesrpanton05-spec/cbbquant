"""Append-only prediction log, grading and the public Model Performance report.

Rules
- A prediction is recorded the first time we see it, with that timestamp, and its numbers are never changed afterwards.
  Later re-projections are appended under "revisions" (with their own timestamps); the original stays the graded one.
- A prediction counts as OUT-OF-SAMPLE only if it was recorded before tipoff. Anything else is labelled retrospective
  and kept out of the headline numbers.
- Results come only from final scores (data.json ledger/finals); nothing is graded on partial information.

Files
- data/predictions/log.json      every prediction (key = slate date|away|home)
- data/performance.json          metrics for the site

    python3 pipeline/predictions.py backfill   # rebuild from git history of data.json (first-seen = commit time)
    python3 pipeline/predictions.py capture    # record today's slate from the current data.json
    python3 pipeline/predictions.py grade      # attach results + closing lines, write performance.json
"""
import datetime as dt
import json
import math
import os
import re
import subprocess
import sys
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG = os.path.join(ROOT, "data", "predictions", "log.json")
PERF = os.path.join(ROOT, "data", "performance.json")
ET = ZoneInfo("America/New_York")
PRED_FIELDS = ("m", "wp", "tt", "vs", "vt", "neutral", "time")


def load():
    try:
        return json.load(open(LOG))
    except Exception:
        return {"note": "Append-only. Original predictions are never modified.", "games": {}}


def save(log):
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    json.dump(log, open(LOG, "w"), separators=(",", ":"), sort_keys=True)


def slate_date(asof):
    m = re.match(r"([A-Za-z]+) (\d+), (\d{4})", asof or "")
    return dt.datetime.strptime(f"{m.group(1)} {m.group(2)} {m.group(3)}", "%b %d %Y").date() if m else None


def tip_utc(day, t):
    m = re.match(r"(\d+):(\d+) ?([AP]M)", t or "")
    if not m or not day:
        return None
    h = int(m.group(1)) % 12 + (12 if m.group(3) == "PM" else 0)
    return dt.datetime(day.year, day.month, day.day, h, int(m.group(2)), tzinfo=ET).astimezone(dt.timezone.utc)


_TIPS = {}


def archive_tip(day, a, b):
    """Scheduled tip from our ESPN box-score archive (data/games/<season>/<yyyymmdd>.json.gz)."""
    if day not in _TIPS:
        import gzip
        _TIPS[day] = {}
        mp = json.load(open(os.path.join(ROOT, "data", "espn_map.json")))["map"]
        season = day.year + 1 if day.month >= 7 else day.year
        f = os.path.join(ROOT, "data", "games", str(season), day.strftime("%Y%m%d") + ".json.gz")
        if os.path.exists(f):
            for g in json.load(gzip.open(f)).get("games", []):
                side = {t["ha"]: mp.get(str(t["id"])) for t in g.get("teams", [])}
                if g.get("date") and side.get("away") and side.get("home"):
                    _TIPS[day][(side["away"], side["home"])] = dt.datetime.fromisoformat(g["date"].replace("Z", "+00:00"))
    return _TIPS[day].get((a, b))


def fill_tips(log):
    """Games recorded without a clock time: take the scheduled tip from the archive and decide pregame from it."""
    for g in log["games"].values():
        if g.get("tip"):
            continue
        t = archive_tip(dt.date.fromisoformat(g["date"]), g["a"], g["b"])
        if t:
            g["tip"] = t.isoformat()
            g["tip_source"] = "ESPN archive"
            g["pregame"] = dt.datetime.fromisoformat(g["recorded"]) < t


def record(log, data, seen_at, source):
    """Record every game in a data.json snapshot. Returns (new, revised)."""
    day = slate_date(data.get("asOf"))
    if not day:
        return 0, 0
    new = rev = 0
    conf = {t["id"]: t.get("conf") for t in data.get("teams", [])}
    for g in data.get("games", []):
        if g.get("m") is None or not g.get("a") or not g.get("b"):
            continue
        key = f"{day.isoformat()}|{g['a']}|{g['b']}"
        tip = tip_utc(day, g.get("time")) or archive_tip(day, g["a"], g["b"])
        snap = {k: g.get(k) for k in PRED_FIELDS}
        cur = log["games"].get(key)
        if cur is None:
            log["games"][key] = {"date": day.isoformat(), "a": g["a"], "b": g["b"], "conf_a": conf.get(g["a"]), "conf_b": conf.get(g["b"]),
                                 "tip": tip.isoformat() if tip else None, "recorded": seen_at.isoformat(timespec="seconds"), "source": source,
                                 "pregame": bool(tip and seen_at < tip), "pred": snap, "revisions": []}
            new += 1
        else:
            last = (cur["revisions"][-1]["pred"] if cur["revisions"] else cur["pred"])
            changed = any(isinstance(snap.get(k), (int, float)) and isinstance(last.get(k), (int, float)) and abs(snap[k] - last[k]) >= .1
                          for k in ("m", "wp", "tt")) or (snap.get("vs") != last.get("vs") and snap.get("vs") is not None)
            if changed and (not tip or seen_at < tip):
                cur["revisions"].append({"at": seen_at.isoformat(timespec="seconds"), "pred": snap})
                rev += 1
    return new, rev


def git_versions():
    out = subprocess.run(["git", "log", "--reverse", "--format=%H %cI", "--", "data.json"], cwd=ROOT, capture_output=True, text=True).stdout.split("\n")
    for line in filter(None, out):
        h, t = line.split()
        try:
            yield h, dt.datetime.fromisoformat(t), json.loads(subprocess.run(["git", "show", f"{h}:data.json"], cwd=ROOT, capture_output=True, text=True).stdout)
        except Exception:
            continue


def backfill():
    log = load()
    n = r = 0
    results = {}
    for h, t, d in git_versions():
        a, b = record(log, d, t, f"git:{h[:7]}")
        n += a; r += b
        collect_results(d, results)
    attach(log, results)
    fill_tips(log)
    save(log)
    return n, r


def capture():
    log = load()
    d = json.load(open(os.path.join(ROOT, "data.json")))
    a, b = record(log, d, dt.datetime.now(dt.timezone.utc), "pipeline")
    res = {}
    collect_results(d, res)
    try:                                   # finals from the live scoreboard snapshot (completed games only)
        sc = json.load(open(os.path.join(ROOT, "data", "live", "scores.json")))
        for g in sc.get("games", []):
            if g.get("completed") and g["home"].get("id") and g["away"].get("id"):
                res.setdefault(f"{sc['date']}|{g['away']['id']}|{g['home']['id']}", (int(g["away"]["score"]), int(g["home"]["score"])))
    except Exception as e:
        print("live finals skipped:", e)
    attach(log, res)
    fill_tips(log)
    save(log)
    return a, b


def collect_results(d, results):
    for L in d.get("ledger") or []:
        day = slate_date(L.get("d"))
        if day and L.get("as") is not None and L.get("bs") is not None:
            results[f"{day.isoformat()}|{L['a']}|{L['b']}"] = (L["as"], L["bs"])
    for f in d.get("finals") or []:
        day = slate_date(f.get("d"))
        if day and f.get("as") is not None and f.get("a") and f.get("b"):
            results.setdefault(f"{day.isoformat()}|{f['a']}|{f['b']}", (f["as"], f["bs"]))
    return results


def attach(log, results):
    for k, (sa, sb) in results.items():
        if k in log["games"] and "result" not in log["games"][k]:
            log["games"][k]["result"] = {"as": sa, "bs": sb}
    # closing market line = last line recorded before tip in data/odds
    for k, g in log["games"].items():
        if "close" in g or not g.get("tip"):
            continue
        p = os.path.join(ROOT, "data", "odds", f"{g['date']}.json")
        if not os.path.exists(p):
            continue
        for x in json.load(open(p)).get("games", {}).values():
            if x.get("away") == g["a"] and x.get("home") == g["b"]:
                pts = [q for q in x.get("pts", []) if q.get("spread") is not None and q["t"] <= g["tip"]]
                if pts:
                    g["close"] = {"spread": pts[-1]["spread"], "total": pts[-1].get("total"), "at": pts[-1]["t"], "prov": pts[-1].get("prov")}


# ---------------- metrics ----------------
def metrics(rows):
    n = len(rows)
    if not n:
        return {"n": 0}
    su = ats_w = ats_l = ats_p = 0
    me = mm = te = tm = 0.0
    nm = nt = ntm = 0
    brier = 0.0
    nb = 0
    for g in rows:
        p, r = g["pred"], g["result"]
        marg = r["bs"] - r["as"]
        if p["m"] != 0 and (p["m"] > 0) == (marg > 0):
            su += 1
        me += abs(p["m"] - marg)
        if p.get("vs") is not None:
            nm += 1
            mm += abs(-p["vs"] - marg)
            edge = p["m"] + p["vs"]
            cov = marg + p["vs"]
            if abs(edge) >= .5:
                if cov == 0:
                    ats_p += 1
                elif (cov > 0) == (edge > 0):
                    ats_w += 1
                else:
                    ats_l += 1
        tot = r["as"] + r["bs"]
        if p.get("tt") is not None:
            nt += 1; te += abs(p["tt"] - tot)
        if p.get("vt") is not None:
            ntm += 1; tm += abs(p["vt"] - tot)
        if p.get("wp") is not None:
            nb += 1; brier += (p["wp"] - (1 if marg > 0 else 0)) ** 2
    out = {"n": n, "su": su, "su_pct": round(su / n * 100, 1), "mae_margin": round(me / n, 2),
           "ats": [ats_w, ats_l, ats_p], "ats_pct": round(ats_w / (ats_w + ats_l) * 100, 1) if ats_w + ats_l else None,
           "market_mae_margin": round(mm / nm, 2) if nm else None, "n_market": nm,
           "mae_total": round(te / nt, 2) if nt else None, "market_mae_total": round(tm / ntm, 2) if ntm else None,
           "brier": round(brier / nb, 4) if nb else None, "n_wp": nb}
    return out


def calibration(rows, bins=((.5, .6), (.6, .7), (.7, .8), (.8, .9), (.9, 1.01))):
    out = []
    for lo, hi in bins:
        g = [x for x in rows if x["pred"].get("wp") is not None and lo <= max(x["pred"]["wp"], 1 - x["pred"]["wp"]) < hi]
        if not g:
            out.append({"bin": [lo, min(hi, 1)], "n": 0}); continue
        exp = sum(max(x["pred"]["wp"], 1 - x["pred"]["wp"]) for x in g) / len(g)
        won = sum(1 for x in g if ((x["pred"]["wp"] >= .5) == (x["result"]["bs"] > x["result"]["as"]))) / len(g)
        lo95, hi95 = wilson(won, len(g))
        out.append({"bin": [lo, min(hi, 1)], "n": len(g), "expected": round(exp, 3), "observed": round(won, 3), "ci": [round(lo95, 3), round(hi95, 3)]})
    return out


def wilson(p, n, z=1.96):
    if not n:
        return 0, 1
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0, c - h), min(1, c + h)


def clv(rows):
    """Did the line move toward CBBQuant between our prediction and the close?"""
    toward = away = same = 0
    for g in rows:
        p, c = g["pred"], g.get("close")
        if not c or p.get("vs") is None:
            continue
        edge = p["m"] + p["vs"]
        if abs(edge) < .5:
            continue
        move = p["vs"] - c["spread"]        # >0: line moved toward team B
        if move == 0:
            same += 1
        elif (move > 0) == (edge > 0):
            toward += 1
        else:
            away += 1
    return {"toward": toward, "away": away, "unchanged": same}


def report():
    log = load()
    graded = [g for g in log["games"].values() if g.get("result")]
    oos = [g for g in graded if g.get("pregame")]
    retro = [g for g in graded if not g.get("pregame")]

    def group(rows, keyf):
        out = {}
        for g in rows:
            for k in keyf(g):
                out.setdefault(k, []).append(g)
        return {k: metrics(v) for k, v in sorted(out.items())}

    def bucket(g):
        m = abs(g["pred"]["m"])
        return ["0–3" if m < 3 else "3–7" if m < 7 else "7–12" if m < 12 else "12+"]
    perf = {
        "updated": dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes"),
        "tracking_since": min((g["date"] for g in log["games"].values()), default=None),
        "predictions_logged": len(log["games"]),
        "pending": sum(1 for g in log["games"].values() if not g.get("result") and g["date"] >= (dt.date.today() - dt.timedelta(days=2)).isoformat()),
        "no_final": sum(1 for g in log["games"].values() if not g.get("result") and g["date"] < (dt.date.today() - dt.timedelta(days=2)).isoformat()),
        "out_of_sample": {"all": metrics(oos), "calibration": calibration(oos), "clv": clv(oos),
                          "by_conference": group(oos, lambda g: sorted({c for c in (g.get("conf_a"), g.get("conf_b")) if c})),
                          "by_margin": {k: v for k, v in sorted(group(oos, bucket).items(), key=lambda kv: ["0–3", "3–7", "7–12", "12+"].index(kv[0]))}, "by_month": group(oos, lambda g: [g["date"][:7]]),
                          "by_season": group(oos, lambda g: [season(g["date"])])},
        "retrospective": {"all": metrics(retro), "note": "Recorded after tipoff (e.g. games already underway when a data update ran). Shown for completeness; excluded from headline numbers."},
        "games": sorted([{"date": g["date"], "a": g["a"], "b": g["b"], "tip": g.get("tip"), "recorded": g["recorded"], "pregame": g["pregame"],
                          "m": g["pred"]["m"], "wp": g["pred"].get("wp"), "tt": g["pred"].get("tt"), "vs": g["pred"].get("vs"), "vt": g["pred"].get("vt"),
                          "close": (g.get("close") or {}).get("spread"), "as": (g.get("result") or {}).get("as"), "bs": (g.get("result") or {}).get("bs"),
                          "rev": len(g.get("revisions", []))} for g in log["games"].values()], key=lambda x: (x["date"], x["tip"] or ""), reverse=True)[:1500],
    }
    json.dump(perf, open(PERF, "w"), separators=(",", ":"))
    return perf


def season(date):
    y, m = int(date[:4]), int(date[5:7])
    return f"{y}-{str(y + 1)[2:]}" if m >= 7 else f"{y - 1}-{str(y)[2:]}"


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "grade"
    if cmd == "backfill":
        print("backfill", backfill())
    if cmd in ("capture", "all"):
        print("capture", capture())
    if cmd in ("grade", "all", "backfill"):
        p = report()
        print(json.dumps(p["out_of_sample"]["all"]), "| retro", p["retrospective"]["all"].get("n"), "| pending", p["pending"])
