#!/usr/bin/env python3
"""Current AP Top 25 (from ESPN's rankings feed), mapped to our team ids -> social/data/ap_poll.json.

  python3 social/ap_poll.py          (needs network: runs in GitHub Actions)
Only what the feed says: rank, previous rank, first-place votes, points, record. Nothing is estimated.
"""
import datetime as dt, json, os, sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
OUT = os.path.join(ROOT, "social", "data", "ap_poll.json")


def build():
    import espn, run
    names = run.master_names()
    mapping, _, _ = espn.match_teams(names, espn.espn_teams())
    by_name = {t["name"]: t["id"] for t in json.load(open(os.path.join(ROOT, "data.json")))["teams"]}
    d = espn.get(espn.B + "/rankings", {}, label="espn rankings")
    polls = d.get("rankings", [])
    ap = next((p for p in polls if (p.get("type") or "").lower() == "ap" or "AP" in (p.get("name") or "")), None)
    if not ap:
        raise SystemExit(f"no AP poll in feed: {[p.get('name') for p in polls]}")
    rows = []
    for r in ap.get("ranks", []):
        t = r.get("team") or {}
        n = mapping.get(str(t.get("id")))
        rows.append({"rank": r.get("current"), "previous": r.get("previous"), "points": r.get("points"),
                     "first_place": r.get("firstPlaceVotes"), "record": r.get("recordSummary"),
                     "espn": f'{t.get("location")} {t.get("name")}', "id": by_name.get(n) if n else None})
    out = {"poll": ap.get("name"), "headline": ap.get("headline"), "week": (ap.get("occurrence") or {}).get("displayValue"),
           "date": ap.get("date"), "fetched": dt.datetime.now(dt.timezone.utc).isoformat(), "teams": rows,
           "others": [{"espn": f'{(o.get("team") or {}).get("location")}', "points": o.get("points"),
                       "id": by_name.get(mapping.get(str((o.get("team") or {}).get("id"))))} for o in ap.get("others", [])]}
    unmatched = [r["espn"] for r in rows if not r["id"]]
    if unmatched:
        print(f"warning: unmatched {unmatched}", file=sys.stderr)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(out, open(OUT, "w"), indent=1)
    return out


if __name__ == "__main__":
    o = build()
    print(o["poll"], o["week"], [(r["rank"], r["id"]) for r in o["teams"]])
