"""Team and player profile data.

data/teams/<id>.json   schedule (ESPN, refreshed weekly) + every result with team box score + each player's game log
data/players/history.json   {pid: [[date, rank, pTAR], ...]} from the daily rankings archive (real snapshots only)
data/players/comps.json     statistical comparables for ranked players (nearest season profiles, same position group)

Game logs come only from our ESPN box-score archive (data/games); a game missing from the archive is simply absent.
"""
import datetime as dt
import glob
import gzip
import json
import math
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TDIR = os.path.join(ROOT, "data", "teams")
PDIR = os.path.join(ROOT, "data", "players")
SCHED = os.path.join(ROOT, "data", "schedules.json")
PI = ["aid", "name", "tid", "starter", "min", "pts", "fgm", "fga", "tpm", "tpa", "ftm", "fta", "orb", "drb", "ast", "tov", "stl", "blk", "pf"]


def season_now():
    d = dt.date.today()
    return d.year + 1 if d.month >= 7 else d.year


def schedules(force=False):
    """Every team's full season schedule from ESPN (weekly)."""
    try:
        old = json.load(open(SCHED))
        if not force and dt.date.fromisoformat(old["built"]) > dt.date.today() - dt.timedelta(days=7):
            return old
    except Exception:
        old = None
    import espn
    mp = json.load(open(os.path.join(ROOT, "data", "espn_map.json")))["map"]
    out = {}
    fails = 0
    for eid, tid in mp.items():
        try:
            d = espn.get(f"{espn.B}/teams/{eid}/schedule", label=f"schedule {tid}")
        except Exception:
            fails += 1
            continue
        games = []
        for ev in d.get("events", []):
            c = ev["competitions"][0]
            side = {x["homeAway"]: x for x in c["competitors"]}
            me = next((x for x in c["competitors"] if x["team"]["id"] == eid), None)
            if not me:
                continue
            opp = next(x for x in c["competitors"] if x is not me)
            games.append({"eid": ev["id"], "date": ev["date"], "ha": "N" if c.get("neutralSite") else ("H" if me["homeAway"] == "home" else "A"),
                          "opp": mp.get(opp["team"]["id"]), "opp_name": opp["team"].get("displayName"),
                          "done": bool((c.get("status") or ev.get("status") or {}).get("type", {}).get("completed")),
                          "tv": ", ".join(n for b in c.get("broadcasts") or [] for n in (b.get("media", {}).get("shortName"),) if n) or None,
                          "conf": bool(c.get("conferenceCompetition"))})
        out[tid] = games
        time.sleep(float(os.environ.get("ESPN_PAUSE", ".15")))
    if fails > 50 and old:
        print(f"schedules: {fails} failures, keeping previous file")
        return old
    res = {"built": dt.date.today().isoformat(), "teams": out}
    json.dump(res, open(SCHED, "w"), separators=(",", ":"))
    return res


def archive_games(season):
    for f in sorted(glob.glob(os.path.join(ROOT, "data", "games", str(season), "*.json.gz"))):
        for g in json.load(gzip.open(f)).get("games", []):
            yield g


def team_files():
    mp = json.load(open(os.path.join(ROOT, "data", "espn_map.json")))["map"]
    data = json.load(open(os.path.join(ROOT, "data.json")))
    teams = {t["id"]: t for t in data["teams"]}
    sch = {}
    try:
        sch = json.load(open(SCHED))["teams"]
    except Exception:
        pass
    res = {t: [] for t in teams}
    logs = {t: {} for t in teams}
    season = season_now()
    for g in archive_games(season):
        side = {x["ha"]: x for x in g.get("teams", [])}
        if "home" not in side or "away" not in side:
            continue
        ids = {k: mp.get(str(v["id"])) for k, v in side.items()}
        for me, op in (("home", "away"), ("away", "home")):
            tid = ids[me]
            if tid not in res:
                continue
            m, o = side[me], side[op]
            box = {k: m.get(k) for k in ("fgm", "fga", "tpm", "tpa", "ftm", "fta", "orb", "drb", "ast", "tov", "stl", "blk")}
            res[tid].append({"eid": g["id"], "date": g["date"], "ha": "N" if g.get("neutral") else ("H" if me == "home" else "A"),
                             "opp": ids[op], "pts": int(m.get("pts") or 0), "opp_pts": int(o.get("pts") or 0), "ot": max(0, (g.get("period") or 2) - 2), "box": box})
            for p in g.get("players", []):
                if str(p[2]) != str(m["id"]):
                    continue
                r = dict(zip(PI, p))
                L = logs[tid].setdefault(str(r["aid"]), {"name": r["name"], "g": []})
                L["g"].append([g["date"][:10], ids[op], "N" if g.get("neutral") else ("H" if me == "home" else "A"), r["starter"],
                               r["min"], r["pts"], (r["orb"] or 0) + (r["drb"] or 0), r["ast"], r["fgm"], r["fga"], r["tpm"], r["tpa"], r["ftm"], r["fta"],
                               r["stl"], r["blk"], r["tov"]])
    hist = {}
    for f in sorted(glob.glob(os.path.join(ROOT, "data", "rankings", "teams", "*.json"))):
        s = json.load(open(f))
        for r in s["rows"]:
            hist.setdefault(r[0], []).append([s["date"], r[3], r[4]])
    os.makedirs(TDIR, exist_ok=True)
    for tid in teams:
        r = sorted(res[tid], key=lambda x: x["date"])
        played = {x["eid"] for x in r}
        up = [dict(x, conf=bool(x.get("opp") in teams and teams[x["opp"]].get("conf") and teams[x["opp"]].get("conf") == teams[tid].get("conf")))
              for x in sch.get(tid, []) if x["eid"] not in played and not x["done"]]
        out = {"id": tid, "season": season, "results": r, "upcoming": sorted(up, key=lambda x: x["date"]),
               "schedule_built": (sch and json.load(open(SCHED)).get("built")) or None,
               "game_log_keys": ["date", "opp", "ha", "start", "min", "pts", "reb", "ast", "fgm", "fga", "tpm", "tpa", "ftm", "fta", "stl", "blk", "tov"],
               "players": logs[tid], "rating_history": hist.get(tid, [])}
        json.dump(out, open(os.path.join(TDIR, f"{tid}.json"), "w"), separators=(",", ":"))
    return len(teams)


def player_history():
    out = {}
    for f in sorted(glob.glob(os.path.join(ROOT, "data", "rankings", "players", "2*.json"))):
        s = json.load(open(f))
        k = s["keys"]
        for r in s["rows"]:
            x = dict(zip(k, r))
            out.setdefault(x["pid"], []).append([s["date"], x["rank"], x["ptar"]])
    os.makedirs(PDIR, exist_ok=True)
    json.dump(out, open(os.path.join(PDIR, "history.json"), "w"), separators=(",", ":"))
    return len(out)


COMP_KEYS = ["usg", "ts", "ast", "tov", "orb", "drb", "blk", "stl", "p3a", "ortg", "ptar"]


def comps(k=5, min_sim=.75):
    """Nearest season profiles among ranked players in the same position group (z-scored stats, cosine similarity).
    Only kept when the match is close (similarity >= min_sim); otherwise the player gets no comps."""
    P = json.load(open(os.path.join(ROOT, "players.json")))
    rows = [dict(zip(P["keys"], r)) for r in P["rows"]]
    rows = [r for r in rows if r.get("eg") and all(isinstance(r.get(c), (int, float)) for c in COMP_KEYS)]
    mu = {c: sum(r[c] for r in rows) / len(rows) for c in COMP_KEYS}
    sd = {c: math.sqrt(sum((r[c] - mu[c]) ** 2 for r in rows) / len(rows)) or 1 for c in COMP_KEYS}
    vec = {r["pid"]: [(r[c] - mu[c]) / sd[c] for c in COMP_KEYS] for r in rows}
    norm = {p: math.sqrt(sum(x * x for x in v)) or 1 for p, v in vec.items()}
    out = {}
    for r in rows:
        v = vec[r["pid"]]
        sims = []
        for o in rows:
            if o["pid"] == r["pid"] or o.get("ps") != r.get("ps"):
                continue
            w = vec[o["pid"]]
            sims.append((sum(a * b for a, b in zip(v, w)) / norm[r["pid"]] / norm[o["pid"]], o["pid"]))
        sims.sort(reverse=True)
        good = [[p, round(s, 2)] for s, p in sims[:k] if s >= min_sim]
        if good:
            out[r["pid"]] = good
    json.dump({"keys": COMP_KEYS, "method": "cosine similarity of z-scored season stats, same position group, ranked players only, similarity >= %.2f" % min_sim,
               "comps": out}, open(os.path.join(PDIR, "comps.json"), "w"), separators=(",", ":"))
    return len(out)


if __name__ == "__main__":
    if "--schedules" in sys.argv:
        try:
            s = schedules("--force" in sys.argv); print("schedules", len(s["teams"]))
        except Exception as e:
            print("schedules failed:", e)
    print("teams", team_files(), "| player history", player_history(), "| comps", comps())
