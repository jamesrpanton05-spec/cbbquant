"""Historical Intelligence Platform: game-level ingest from ESPN (box scores) and source-coverage audit.

    python3 pipeline/hist_ingest.py audit                       # probe ESPN coverage across eras -> data/history/coverage_audit.json
    python3 pipeline/hist_ingest.py season 2024 [--budget 19800] # one season (Nov 1 - Apr 15) -> data/history/games/2024.json.gz (resumable)

Storage (compact, no player lines): one row per game
    [eid, date, season_type, neutral, note, home_id, away_id, home_team_stats, away_team_stats]
    team stats = [pts, fgm, fga, tpm, tpa, ftm, fta, orb, drb, tov]   (None where ESPN has no value)
season_type: 2 regular season (incl. conference tournaments), 3 postseason (NCAA / NIT / CBI ...). The NCAA tournament is
identified from ESPN's event notes. Everything stored is an ESPN-reported value; nothing is imputed.
"""
import argparse, datetime as dt, gzip, json, os, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import espn

OUT = os.path.join(ROOT, "data", "history")
F = ("pts", "fgm", "fga", "tpm", "tpa", "ftm", "fta", "orb", "drb", "tov")


def path(season):
    return os.path.join(OUT, "games", f"{season}.json.gz")


def load(season):
    try:
        return json.load(gzip.open(path(season)))
    except Exception:
        return {"season": season, "source": "ESPN public scoreboard + summary API", "days_done": [], "rows": []}


def save(season, obj):
    os.makedirs(os.path.dirname(path(season)), exist_ok=True)
    with gzip.open(path(season), "wt") as f:
        json.dump(obj, f, separators=(",", ":"))


def row(ev, s):
    c = ev["competitions"][0]
    g = espn.parse_summary(s, ev)
    if len(g.get("teams", [])) != 2:
        return None
    side = {t.get("ha"): t for t in g["teams"]}
    if "home" not in side or "away" not in side:
        return None
    st = lambda t: [t.get(k) if t.get(k) is not None else None for k in F[:-1]] + [t.get("ttov", t.get("tov"))]
    note = ((c.get("notes") or [{}])[0] or {}).get("headline") if c.get("notes") else None
    return [ev["id"], (ev.get("date") or "")[:10], (ev.get("season") or {}).get("type"), bool(c.get("neutralSite")), note,
            side["home"]["id"], side["away"]["id"], st(side["home"]), st(side["away"])]


def season(year, budget=19800):
    obj = load(year)
    done = set(obj["days_done"])
    have = {r[0] for r in obj["rows"]}
    t0 = time.time()
    d, end = dt.date(year - 1, 11, 1), dt.date(year, 4, 15)
    n = 0
    while d <= end:
        if d.isoformat() in done:
            d += dt.timedelta(days=1); continue
        if time.time() - t0 > budget:
            print(f"budget reached at {d}; resumable"); break
        try:
            evs = espn.scoreboard(d)
        except Exception as e:
            print(f"scoreboard {d} failed: {str(e)[:80]}"); d += dt.timedelta(days=1); continue
        ok = True
        for ev in evs:
            if ev["id"] in have or not ((ev.get("status") or {}).get("type") or {}).get("completed"):
                continue
            try:
                r = row(ev, espn.get(espn.B + "/summary", {"event": ev["id"]}, label=f"summary {ev['id']}"))
            except Exception as e:
                print(f"summary {ev['id']} failed: {str(e)[:80]}"); ok = False; continue
            if r:
                obj["rows"].append(r); have.add(ev["id"]); n += 1
        if ok:
            obj["days_done"].append(d.isoformat())
        if n and n % 400 == 0:
            save(year, obj)
        d += dt.timedelta(days=1)
    obj["complete"] = len(obj["days_done"]) >= (end - dt.date(year - 1, 11, 1)).days + 1
    obj["built"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    save(year, obj)
    print(json.dumps({"season": year, "games": len(obj["rows"]), "new": n, "complete": obj["complete"]}))


def audit():
    """What does ESPN actually have, by era? A mid-February weekday sample per season: games listed, finals, and
    whether box-score team stats (FGA, FTA, OREB, TOV: the inputs for possessions) exist."""
    out = []
    for y in (1972, 1976, 1980, 1985, 1990, 1995, 1998, 2000, 2002, 2003, 2005, 2008, 2012, 2016):
        day = dt.date(y, 2, 12)
        rec = {"season": y, "date": day.isoformat()}
        try:
            evs = espn.scoreboard(day)
            fin = [e for e in evs if ((e.get("status") or {}).get("type") or {}).get("completed")]
            rec.update(listed=len(evs), finals=len(fin))
            box = 0
            for ev in fin[:6]:
                try:
                    r = row(ev, espn.get(espn.B + "/summary", {"event": ev["id"]}))
                    if r and all(v is not None for v in r[7][:10]) and r[7][2]:
                        box += 1
                except Exception:
                    pass
            rec["box_score_sampled"] = min(6, len(fin)); rec["box_score_complete"] = box
        except Exception as e:
            rec["error"] = str(e)[:120]
        out.append(rec); print(json.dumps(rec))
    os.makedirs(OUT, exist_ok=True)
    json.dump({"built": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "probe": out},
              open(os.path.join(OUT, "coverage_audit.json"), "w"), indent=1)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["audit", "season"])
    ap.add_argument("year", nargs="?", type=int)
    ap.add_argument("--budget", type=int, default=19800)
    x = ap.parse_args()
    audit() if x.cmd == "audit" else season(x.year, x.budget)
