#!/usr/bin/env python3
"""Live data snapshots for the site (scores fallback + market line history), from ESPN's public scoreboard (no key).

  python3 pipeline/live_snapshot.py            today's slate (Central time)

Writes
  data/espn_map.json            ESPN team id -> our team id (rebuilt daily; used by the browser to show our logos/ranks)
  data/live/scores.json         compact scoreboard: the site's fallback when it can't reach ESPN directly (marked delayed)
  data/odds/<YYYY-MM-DD>.json   market line history: one point per snapshot per game, only when a line changed
                                (spread, total, moneylines, provider, time). Never interpolated or back-filled.
The browser polls ESPN directly for live scores (every 30 s during games); these files are the durable record.
"""
import datetime as dt, json, os, sys
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import espn

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
CT = ZoneInfo("America/Chicago")


def max_leads(plays):
    """Largest lead each side held, from every scoring play (for comeback detection)."""
    h = a = 0
    for p in plays:
        if p.get("homeScore") is None or p.get("awayScore") is None:
            continue
        d = int(p["homeScore"]) - int(p["awayScore"])
        h, a = max(h, d), max(a, -d)
    return {"home": h, "away": a, "n_plays": len(plays)}


def team_map():
    p = os.path.join(ROOT, "data", "espn_map.json")
    try:
        cur = json.load(open(p))
        if cur.get("built") == dt.date.today().isoformat():
            return cur["map"]
    except Exception:
        pass
    teams = json.load(open(os.path.join(ROOT, "data.json")))["teams"]
    by_name = {t["name"]: t["id"] for t in teams}
    m, un, dup = espn.match_teams(list(by_name), espn.espn_teams())
    out = {eid: by_name[n] for eid, n in m.items() if n in by_name}
    os.makedirs(os.path.dirname(p), exist_ok=True)
    json.dump({"built": dt.date.today().isoformat(), "map": out, "unmatched": un[:400]}, open(p, "w"), separators=(",", ":"))
    return out


def odds_of(comp):
    o = (comp.get("odds") or [None])[0]
    if not o:
        return None
    home = next((c for c in comp["competitors"] if c.get("homeAway") == "home"), {})
    def ml(side):
        v = (o.get(f"{side}TeamOdds") or {}).get("moneyLine")
        return v if isinstance(v, (int, float)) else None
    return {"prov": (o.get("provider") or {}).get("name"), "details": o.get("details"), "spread": o.get("spread"),
            "total": o.get("overUnder"), "ml_h": ml("home"), "ml_a": ml("away"), "home": home.get("team", {}).get("id")}


def main():
    now = dt.datetime.now(dt.timezone.utc)
    day = now.astimezone(CT).date()
    mp = team_map()
    ev = espn.scoreboard(day)
    games = []
    for e in ev:
        c = e["competitions"][0]
        st = c.get("status", {}).get("type", {})
        side = {x["homeAway"]: x for x in c["competitors"]}
        def tm(x):
            t = x.get("team", {})
            return {"eid": t.get("id"), "id": mp.get(t.get("id")), "abbr": t.get("abbreviation"), "name": t.get("location") or t.get("displayName"),
                    "score": x.get("score"), "rank": r if (r := (x.get("curatedRank") or {}).get("current")) and r <= 25 else None,
                    "rec": ((x.get("records") or [{}])[0]).get("summary"), "winner": x.get("winner")}
        games.append({"id": e["id"], "date": e.get("date"), "state": st.get("state"), "detail": st.get("shortDetail"), "completed": st.get("completed"),
                      "clock": c.get("status", {}).get("displayClock"), "period": c.get("status", {}).get("period"),
                      "home": tm(side.get("home", {})), "away": tm(side.get("away", {})), "neutral": c.get("neutralSite"),
                      "venue": (c.get("venue") or {}).get("fullName"), "tv": ", ".join(b for x in c.get("broadcasts") or [] for b in x.get("names", [])),
                      "conf": c.get("conferenceCompetition"), "odds": odds_of(c)})
    os.makedirs(os.path.join(ROOT, "data", "live", "games"), exist_ok=True)
    # game summaries (box score, linescore, latest plays, market) for games underway or just finished
    for g in games:
        f = os.path.join(ROOT, "data", "live", "games", f"{g['id']}.json")
        done = os.path.exists(f) and g["state"] == "post" and json.load(open(f)).get("state") == "post"
        if g["state"] == "pre" or done:
            continue
        try:
            sm = espn.get(espn.B + "/summary", {"event": g["id"]}, label=f"summary {g['id']}")
        except Exception:
            continue
        keep = {"state": g["state"], "fetched": now.isoformat(timespec="seconds"),
                "boxscore": {"players": (sm.get("boxscore") or {}).get("players", [])},
                "header": {"competitions": [{"competitors": [{"id": c.get("id"), "homeAway": c.get("homeAway"), "score": c.get("score"),
                           "team": {"abbreviation": (c.get("team") or {}).get("abbreviation")}, "linescores": c.get("linescores")}
                          for c in ((sm.get("header") or {}).get("competitions") or [{}])[0].get("competitors", [])]}]},
                "plays": (sm.get("plays") or [])[-40:], "pickcenter": sm.get("pickcenter") or [],
                "leads": max_leads(sm.get("plays") or [])}
        if g["state"] == "post":
            prev = json.load(open(f)) if os.path.exists(f) else {}
            keep["final_seen"] = (prev.get("final_seen") if prev.get("state") == "post" else None) or now.isoformat(timespec="seconds")
        json.dump(keep, open(f, "w"), separators=(",", ":"))
    json.dump({"date": day.isoformat(), "fetched": now.isoformat(timespec="seconds"), "source": "ESPN scoreboard (public)", "games": games},
              open(os.path.join(ROOT, "data", "live", "scores.json"), "w"), separators=(",", ":"))
    # line history: append a point only when the line changed (pregame games only; in-game lines are not tracked)
    op = os.path.join(ROOT, "data", "odds", f"{day.isoformat()}.json")
    os.makedirs(os.path.dirname(op), exist_ok=True)
    hist = json.load(open(op)) if os.path.exists(op) else {"date": day.isoformat(), "source": "ESPN scoreboard odds (public)", "games": {}}
    changed = 0
    for g in games:
        o = g["odds"]
        if not o or g["state"] != "pre":
            continue
        pt = {"t": now.isoformat(timespec="minutes"), "spread": o["spread"], "total": o["total"], "ml_h": o["ml_h"], "ml_a": o["ml_a"], "prov": o["prov"]}
        h = hist["games"].setdefault(g["id"], {"home": g["home"]["id"], "away": g["away"]["id"], "pts": []})
        last = h["pts"][-1] if h["pts"] else None
        if not last or any(last.get(k) != pt[k] for k in ("spread", "total", "ml_h", "ml_a")):
            h["pts"].append(pt); changed += 1
    json.dump(hist, open(op, "w"), separators=(",", ":"))
    print(json.dumps({"games": len(games), "mapped": sum(1 for g in games if g["home"]["id"] and g["away"]["id"]), "line_changes": changed}))


if __name__ == "__main__":
    main()
