"""Head-to-head history between two programs, compiled from ESPN season schedules (verified final scores only).

    python3 pipeline/h2h.py kansas missouri [--from 2003]      # writes data/h2h/<a>__<b>.json

Coverage: every meeting ESPN lists from the 2002-03 season to today, with date, site (home / away / neutral),
score and season type (regular season / postseason). The record is labelled "since 2002-03" because that is the
span this source covers; all-time series records are never inferred from it.
"""
import argparse, datetime as dt, json, os, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import espn

OUT = os.path.join(ROOT, "data", "h2h")


def key(a, b):
    return "__".join(sorted((a, b)))


def meetings(a, b, first=2003, last=None):
    mp = json.load(open(os.path.join(ROOT, "data", "espn_map.json")))["map"]
    rev = {v: k for k, v in mp.items()}
    ea, eb = rev[a], rev[b]
    last = last or (dt.date.today().year + (1 if dt.date.today().month >= 8 else 0))
    seen, out, sources = set(), [], []
    for season in range(first, last + 1):
        for stype in (2, 3):                                 # regular season, postseason
            try:
                d = espn.get(f"{espn.B}/teams/{ea}/schedule", params={"season": season, "seasontype": stype},
                             label=f"h2h {a} {season}/{stype}")
            except Exception as e:
                print(f"skip {season}/{stype}: {str(e)[:80]}")
                continue
            sources.append(f"{espn.B}/teams/{ea}/schedule?season={season}&seasontype={stype}")
            for ev in d.get("events", []):
                c = ev["competitions"][0]
                cs = c["competitors"]
                if {x["team"]["id"] for x in cs} != {ea, eb} or ev["id"] in seen:
                    continue
                st = (c.get("status") or ev.get("status") or {}).get("type", {})
                if not st.get("completed"):
                    continue
                def pts(x):
                    s = x.get("score")
                    return int(float(s["value"] if isinstance(s, dict) else s)) if s not in (None, "") else None
                A = next(x for x in cs if x["team"]["id"] == ea); B = next(x for x in cs if x["team"]["id"] == eb)
                pa, pb = pts(A), pts(B)
                if pa is None or pb is None:
                    continue
                seen.add(ev["id"])
                site = "N" if c.get("neutralSite") else ("A_home" if A.get("homeAway") == "home" else "B_home")
                out.append({"eid": ev["id"], "date": ev["date"][:10], "season": season, "post": stype == 3,
                            "a_pts": pa, "b_pts": pb, "site": site,
                            "venue": ((c.get("venue") or {}).get("fullName")), "note": (ev.get("competitions", [{}])[0].get("notes") or [{}])[0].get("headline") if c.get("notes") else None})
            time.sleep(.2)
    out.sort(key=lambda m: m["date"])
    return out, sources


def summarize(a, b, ms):
    w = sum(m["a_pts"] > m["b_pts"] for m in ms)
    def streak():
        if not ms:
            return None
        win = ms[-1]["a_pts"] > ms[-1]["b_pts"]; n = 0
        for m in reversed(ms):
            if (m["a_pts"] > m["b_pts"]) == win:
                n += 1
            else:
                break
        return {"team": a if win else b, "games": n}
    def best(team_is_a):
        g = [m for m in ms if (m["a_pts"] > m["b_pts"]) == team_is_a]
        if not g:
            return None
        m = max(g, key=lambda m: abs(m["a_pts"] - m["b_pts"]))
        return {"date": m["date"], "score": f"{max(m['a_pts'], m['b_pts'])}-{min(m['a_pts'], m['b_pts'])}", "margin": abs(m["a_pts"] - m["b_pts"])}
    sites = {s: [m for m in ms if m["site"] == s] for s in ("A_home", "B_home", "N")}
    return {"since": f"{ms[0]['season'] - 1}-{str(ms[0]['season'])[2:]}" if ms else None, "games": len(ms),
            "record": {a: w, b: len(ms) - w}, "last10": ms[-10:], "streak": streak(),
            "biggest": {a: best(True), b: best(False)},
            "by_site": {s: {a: sum(m["a_pts"] > m["b_pts"] for m in g), b: sum(m["a_pts"] < m["b_pts"] for m in g)} for s, g in sites.items()},
            "postseason": [m for m in ms if m["post"]],
            "avg_total": round(sum(m["a_pts"] + m["b_pts"] for m in ms) / len(ms), 1) if ms else None}


def build(a, b, first=2003):
    ms, src = meetings(a, b, first)
    res = {"a": a, "b": b, "built": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "source": "ESPN season schedules",
           "coverage": f"{first - 1}-{str(first)[2:]} season to date", "meetings": ms, "summary": summarize(a, b, ms), "urls": len(src)}
    os.makedirs(OUT, exist_ok=True)
    json.dump(res, open(os.path.join(OUT, f"{a}__{b}.json"), "w"), indent=1)
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("a"); ap.add_argument("b")
    ap.add_argument("--from", dest="first", type=int, default=2003)
    x = ap.parse_args()
    r = build(x.a, x.b, x.first)
    s = r["summary"]
    print(json.dumps({"games": s["games"], "record": s["record"], "streak": s["streak"], "since": s["since"],
                      "last": s["last10"][-1] if s["last10"] else None}, indent=1))
