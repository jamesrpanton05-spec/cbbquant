"""Event detection: newsworthy developments from verified final scores and box scores -> breaking-content queue.

Inputs (all verified finals only): data/live/scores.json (completed games), data/live/games/<id>.json (ESPN box score,
largest leads), data.json (CBBQuant ranks/projections), data/predictions/log.json (pregame projections, timestamped),
social/data/ap_poll.json (AP ranks), and this season's box-score archive (data/games) for historical distributions.

Thresholds are set from the distribution of this season's games (percentiles), so "exceptional" means rare relative to
what has actually happened, not a fixed guess. Each event gets a significance score; only events above COVER_MIN enter
the queue, a game yields at most one team event and one player event, and nothing is ever generated per game by default.

Queue: data/events/queue.json  (status: pending_review -> approved -> rendered -> published | rejected | corrected)
Headline styles are chosen from the event type and the numbers; claims are restricted to what the data shows.

    python3 pipeline/events.py            # detect from the current snapshot
    python3 pipeline/events.py --thresholds   # print the percentile thresholds in use
"""
import datetime as dt
import glob
import gzip
import json
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QDIR = os.path.join(ROOT, "data", "events")
QUEUE = os.path.join(QDIR, "queue.json")
NOW = dt.datetime.now(dt.timezone.utc)
COVER_MIN = 60
PCOLS = ["minutes", "points", "fieldGoalsMade-fieldGoalsAttempted", "threePointFieldGoalsMade-threePointFieldGoalsAttempted",
         "freeThrowsMade-freeThrowsAttempted", "rebounds", "assists", "turnovers", "steals", "blocks"]


def j(p, default=None):
    try:
        return json.load(open(os.path.join(ROOT, p)))
    except Exception:
        return default


def season_lines():
    """Every player game line this season from our archive: (pts, reb, ast, stl, blk, 3pm, fgm, fga)."""
    out = []
    for f in glob.glob(os.path.join(ROOT, "data", "games", "*", "*.json.gz")):
        for g in json.load(gzip.open(f)).get("games", []):
            for p in g.get("players", []):
                # archive layout: aid,name,tid,starter,min,pts,fgm,fga,tpm,tpa,ftm,fta,orb,drb,ast,tov,stl,blk,pf
                v = lambda i: p[i] if i < len(p) and isinstance(p[i], (int, float)) else 0
                out.append((v(5), v(12) + v(13), v(14), v(16), v(17), v(8), v(6), v(7)))
    return out


def thresholds(lines):
    def pct(vals, q):
        s = sorted(vals)
        return s[min(len(s) - 1, int(q * len(s)))] if s else None
    pts = [x[0] for x in lines]
    tpm = [x[5] for x in lines]
    return {"n_lines": len(lines), "pts_p999": pct(pts, .999), "pts_p995": pct(pts, .995), "tpm_p999": pct(tpm, .999),
            "pts_dist": sorted(pts)}


def rarity(value, dist):
    """Share of season player-games at or above this value -> 'one in N'."""
    if not dist:
        return None
    import bisect
    k = len(dist) - bisect.bisect_left(dist, value)
    return max(1, k) / len(dist)


def parse_box(sm, mp):
    """{our_team_id: [player dicts]} from an ESPN summary box score."""
    out = {}
    for grp in (sm.get("boxscore") or {}).get("players", []):
        tid = mp.get(str((grp.get("team") or {}).get("id")))
        for st in grp.get("statistics", []):
            keys = st.get("keys") or []
            for a in st.get("athletes", []):
                if a.get("didNotPlay") or not a.get("stats"):
                    continue
                r = dict(zip(keys, a["stats"]))
                num = lambda k: float(r[k]) if r.get(k) not in (None, "", "--") and str(r[k]).replace(".", "").isdigit() else 0.0
                pair = lambda k: tuple(int(x) for x in r[k].split("-")) if r.get(k) and "-" in r[k] else (0, 0)
                fg, tp, ft = pair("fieldGoalsMade-fieldGoalsAttempted"), pair("threePointFieldGoalsMade-threePointFieldGoalsAttempted"), pair("freeThrowsMade-freeThrowsAttempted")
                out.setdefault(tid, []).append({"pid": f"espn:{a['athlete']['id']}", "name": a["athlete"].get("displayName"), "min": num("minutes"),
                                                "tov": num("turnovers"), "orb": num("offensiveRebounds"), "pf": num("fouls"),
                                                "pts": num("points"), "reb": num("rebounds"), "ast": num("assists"), "stl": num("steals"), "blk": num("blocks"),
                                                "fgm": fg[0], "fga": fg[1], "tpm": tp[0], "tpa": tp[1], "ftm": ft[0], "fta": ft[1]})
    return out


def detect():
    sc = j("data/live/scores.json", {})
    data = j("data.json", {})
    teams = {t["id"]: t for t in data.get("teams", [])}
    mp = j("data/espn_map.json", {}).get("map", {})
    ap = {t["id"]: t["rank"] for t in (j("social/data/ap_poll.json", {}) or {}).get("teams", []) if t.get("id")}
    preds = j("data/predictions/log.json", {"games": {}})["games"]
    P = j("players.json", {"keys": [], "rows": []})
    players = {r[0]: dict(zip(P["keys"], r)) for r in P["rows"]}
    lines = season_lines()
    th = thresholds(lines)
    q = j("data/events/queue.json", {"events": {}, "log": []})
    found = []
    day = sc.get("date")
    for g in sc.get("games", []):
        if not g.get("completed"):
            continue
        hid, aid = g["home"].get("id"), g["away"].get("id")
        if hid not in teams or aid not in teams:
            continue
        hs, as_ = int(g["home"]["score"]), int(g["away"]["score"])
        win, lose = (hid, aid) if hs > as_ else (aid, hid)
        ws, ls = max(hs, as_), min(hs, as_)
        sm = j(f"data/live/games/{g['id']}.json", {}) or {}
        final_seen = sm.get("final_seen")
        pr = preds.get(f"{day}|{aid}|{hid}")
        wp_win = None
        if pr and pr.get("pregame") and pr["pred"].get("wp") is not None:
            wp_win = pr["pred"]["wp"] if win == hid else 1 - pr["pred"]["wp"]
        proj_m = pr["pred"]["m"] if pr and pr.get("pregame") else None          # home margin
        line = pr["pred"].get("vs") if pr and pr.get("pregame") else None       # home spread
        W, Lt = teams[win], teams[lose]
        base = {"game": g["id"], "date": day, "winner": win, "loser": lose, "score": {win: ws, lose: ls}, "final_seen": final_seen,
                "ranks": {win: {"tar": W["rank0"], "ap": ap.get(win)}, lose: {"tar": Lt["rank0"], "ap": ap.get(lose)}},
                "pregame": {"wp_winner": wp_win, "proj_home_margin": proj_m, "line_home": line, "logged": pr and pr.get("recorded")}}
        team_ev = []
        lose_ap = ap.get(lose)
        if lose_ap and lose_ap <= 10:
            sig = 70 + (11 - lose_ap) * 3 + (10 if wp_win is not None and wp_win < .3 else 0)
            hl = "DOWN GOES NO. 1." if lose_ap == 1 else ("NOBODY SAW THIS COMING." if wp_win is not None and wp_win <= .15 else "STATEMENT WIN.")
            team_ev.append(("ranked_loss", sig, hl, f"No. {lose_ap} {Lt['name']} lost to {W['name']}"))
        if wp_win is not None and wp_win <= .25 and min(W["rank0"], Lt["rank0"]) <= 75:
            sig = 55 + (0.25 - wp_win) * 120 + (10 if Lt["rank0"] <= 25 else 0)
            hl = "NOBODY SAW THIS COMING." if wp_win <= .1 else f"{W['name'].upper()} DID WHAT?!"
            team_ev.append(("upset", sig, hl, f"CBBQuant gave {W['name']} a {wp_win * 100:.0f}% chance before tipoff"))
        if line is not None and proj_m is not None:
            mkt_fav_home = line < 0
            model_fav_home = proj_m > 0
            dog_pts = abs(line)
            if mkt_fav_home != model_fav_home and dog_pts >= 5 and ((win == hid) == model_fav_home):
                team_ev.append(("called_upset", 62 + min(20, dog_pts), "THE NUMBERS DON'T LIE.",
                                f"The market had {W['name']} as a {dog_pts:.1f}-point underdog; CBBQuant had them winning"))
        leads = sm.get("leads") or {}
        trail = leads.get("away" if win == hid else "home")
        if trail and trail >= 15 and leads.get("n_plays", 0) > 50:
            team_ev.append(("comeback", 58 + trail, "WHAT A NIGHT.", f"{W['name']} came back from {trail} down"))
        margin = ws - ls
        exp = None if proj_m is None else (proj_m if win == hid else -proj_m)
        if margin >= 30 and W["rank0"] <= 40 and Lt["rank0"] <= 120 and (exp is None or margin - exp >= 15):
            team_ev.append(("blowout", 50 + margin / 2 + (10 if Lt["rank0"] <= 50 else 0), "THIS TEAM IS FOR REAL." if W["rank0"] <= 25 else "STATEMENT WIN.",
                            f"{W['name']} won by {margin}" + (f", {margin - exp:.0f} more than projected" if exp is not None else "")))
        box = parse_box(sm, mp)
        pl_ev = []
        for tid, L in box.items():
            for p in L:
                if p["min"] <= 0:
                    continue
                r = rarity(p["pts"], th["pts_dist"])
                cats = sum(1 for k in ("pts", "reb", "ast", "stl", "blk") if p[k] >= 10)
                info = players.get(p["pid"], {})
                ppg = info.get("ppg")
                if cats >= 3:
                    pl_ev.append(("triple_double", 75, "WHAT A NIGHT.", p, tid, f"{p['name']}: triple-double"))
                if r is not None and r <= .002 and p["pts"] >= 30:
                    pl_ev.append(("scoring", 60 + min(30, -10 * math.log10(r) - 20), "ABSOLUTELY RIDICULOUS." if p["pts"] >= 40 else "HE'S ON ANOTHER LEVEL.",
                                  p, tid, f"{p['name']} scored {int(p['pts'])} (about 1 in {round(1 / r):,} player games this season)"))
                if p["tpm"] >= max(8, th["tpm_p999"] or 8):
                    pl_ev.append(("shooting", 64 + p["tpm"], "ABSOLUTELY RIDICULOUS.", p, tid, f"{p['name']}: {p['tpm']}-of-{p['tpa']} from three"))
                elif p["fgm"] >= 10 and p["fga"] and p["fgm"] / p["fga"] >= .85:
                    pl_ev.append(("shooting", 62, "HE'S ON ANOTHER LEVEL.", p, tid, f"{p['name']}: {p['fgm']}-of-{p['fga']} from the field"))
                if ppg and info.get("gp", 0) >= 4 and p["pts"] >= 25 and p["pts"] >= 2.5 * ppg:
                    pl_ev.append(("breakout", 60 + min(20, p["pts"] - 2.5 * ppg), "REMEMBER THE NAME.", p, tid,
                                  f"{p['name']} scored {int(p['pts'])}, averaging {ppg:.1f} coming in"))
        out = []
        if team_ev:
            t = max(team_ev, key=lambda x: x[1])
            out.append({**base, "type": t[0], "significance": round(t[1], 1), "headline": t[2], "why": t[3], "also": [x[0] for x in team_ev if x is not t]})
        if pl_ev:
            t = max(pl_ev, key=lambda x: x[1])
            p = t[3]
            out.append({**base, "type": t[0], "significance": round(t[1], 1), "headline": t[2], "why": t[5], "player": {**p, "team": t[4]},
                        "also": [x[0] for x in pl_ev if x is not t]})
        for e in out:
            if e["significance"] < COVER_MIN:
                continue
            key = f"{e['game']}|{e['type']}|{(e.get('player') or {}).get('pid', '')}"
            e["id"] = key
            found.append(e)
    # daily leaders: best individual games among verified finals from the last 30 hours (Hollinger game score)
    leaders, nfinal = [], 0
    for f in glob.glob(os.path.join(ROOT, "data", "live", "games", "*.json")):
        sm = json.load(open(f))
        if sm.get("state") != "post":
            continue
        try:
            age = (NOW - dt.datetime.fromisoformat(sm.get("final_seen") or sm["fetched"])).total_seconds() / 3600
        except Exception:
            continue
        if age > 30:
            continue
        comp = {mp.get(str(c.get("id"))): c for c in sm["header"]["competitions"][0]["competitors"]}
        if len(comp) != 2 or None in comp:
            continue
        nfinal += 1
        ids = list(comp)
        line = " · ".join(f"{(c.get('team') or {}).get('abbreviation', '')} {c.get('score')}" for c in sorted(comp.values(), key=lambda c: c.get("homeAway") != "away"))
        for tid, L in parse_box(sm, mp).items():
            if tid not in teams:
                continue
            opp = ids[1] if ids[0] == tid else ids[0]
            won = int(comp[tid]["score"]) > int(comp[opp]["score"])
            for p in L:
                gs = (p["pts"] + .4 * p["fgm"] - .7 * p["fga"] - .4 * (p["fta"] - p["ftm"]) + .7 * p["orb"] + .3 * (p["reb"] - p["orb"])
                      + p["stl"] + .7 * p["ast"] + .7 * p["blk"] - .4 * p["pf"] - p["tov"])
                leaders.append({**p, "team": tid, "opp": opp, "game_score": round(gs, 1), "won": won, "final": line})
    if leaders:
        leaders.sort(key=lambda x: -x["game_score"])
        os.makedirs(QDIR, exist_ok=True)
        json.dump({"updated": NOW.isoformat(timespec="seconds"), "games_final": nfinal, "leaders": leaders[:15]}, open(os.path.join(QDIR, "leaders.json"), "w"), indent=0)
    new = 0
    for e in found:
        if e["id"] in q["events"]:
            continue
        e["status"] = "pending_review"
        e["detected"] = NOW.isoformat(timespec="seconds")
        q["events"][e["id"]] = e
        q["log"].append({"at": e["detected"], "id": e["id"], "action": "detected"})
        new += 1
    q["updated"] = NOW.isoformat(timespec="seconds")
    q["thresholds"] = {k: v for k, v in th.items() if k != "pts_dist"}
    os.makedirs(QDIR, exist_ok=True)
    # keep 14 days
    cut = (NOW - dt.timedelta(days=14)).date().isoformat()
    q["events"] = {k: v for k, v in q["events"].items() if (v.get("date") or "") >= cut}
    q["log"] = q["log"][-2000:]
    json.dump(q, open(QUEUE, "w"), indent=0)
    return new, len(found)


if __name__ == "__main__":
    if "--thresholds" in sys.argv:
        t = thresholds(season_lines())
        print({k: v for k, v in t.items() if k != "pts_dist"})
    else:
        print("new events:", detect())
        q = json.load(open(QUEUE))
        for e in sorted(q["events"].values(), key=lambda e: -e["significance"])[:10]:
            print(f"{e['significance']:5.1f} {e['status']:15} {e['headline']:28} {e['why']}")
