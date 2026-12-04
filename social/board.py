#!/usr/bin/env python3
"""ESPN scoreboard snapshot keyed by our team ids (game state + scores), plus Saturday's slate on Fridays.

  python3 social/board.py --date YYYY-MM-DD [--saturday] > board.json
Runs in GitHub Actions (needs network). Uses the same ESPN client and team matching as the data pipeline.
"""
import argparse, datetime as dt, json, os, sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))


def build(date, saturday=False):
    import espn, run
    names = run.master_names()
    mapping, _, _ = espn.match_teams(names, espn.espn_teams())
    by_name = {t["name"]: t["id"] for t in json.load(open(os.path.join(ROOT, "data.json")))["teams"]}

    def ours(eid):
        n = mapping.get(eid)
        return by_name.get(n) if n else None

    def day(d):
        games = {}
        for ev in espn.scoreboard(d):
            comp = ev["competitions"][0]
            cs = {c["homeAway"]: c for c in comp["competitors"]}
            if "home" not in cs or "away" not in cs:
                continue
            a, b = ours(cs["away"]["team"]["id"]), ours(cs["home"]["team"]["id"])
            if not a or not b:
                continue
            st = (comp.get("status") or ev.get("status") or {}).get("type", {})
            tv = ", ".join(n for b_ in comp.get("broadcasts") or [] for n in b_.get("names", []))[:24]
            games[f"{a}@{b}"] = {"a": a, "b": b, "state": st.get("state"), "detail": st.get("shortDetail"),
                                 "as": cs["away"].get("score"), "bs": cs["home"].get("score"), "start": comp.get("date"),
                                 "neutral": bool(comp.get("neutralSite")), "time": espn.fmt_et(comp.get("date")), "tv": tv}
        return games

    d = dt.date.fromisoformat(date)
    out = {"date": date, "fetched": dt.datetime.now(dt.timezone.utc).isoformat(), "games": day(d)}
    if saturday:
        sat = d + dt.timedelta(days=(5 - d.weekday()) % 7 or 7)
        out["saturday"] = [g for g in day(sat).values() if g.get("state") == "pre"]
        out["saturday_date"] = sat.isoformat()
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", required=True)
    ap.add_argument("--saturday", action="store_true")
    a = ap.parse_args()
    json.dump(build(a.date, a.saturday), sys.stdout, indent=1)
