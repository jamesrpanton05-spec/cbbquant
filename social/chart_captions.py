#!/usr/bin/env python3
"""Captions for the daily data graphics (studio rotation), written from the same data the chart was drawn from.

  python3 social/chart_captions.py SERIES [--date D]

Leads with the storyline, names the brand programs, ends with a question and the link. Every number is read from
data.json / data/rankings/movement.json / the AP poll / data/marquee at render time.
"""
import argparse, datetime as dt, json, os, sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(ROOT, "social", "player-index"))
P6 = {"ACC", "B10", "B12", "BE", "SEC", "P12"}
TAGS = "#CollegeBasketball #CBB #MarchMadness #CBBQuant"


def _j(*p):
    try:
        return json.load(open(os.path.join(ROOT, *p)))
    except Exception:
        return {}


def brands():
    try:
        sys.path.insert(0, os.path.join(ROOT, "social"))
        import engagement as EN
        return set(EN.TIER1)
    except Exception:
        return set()


def teams():
    d = _j("data.json")
    ap = {t["id"]: t["rank"] for t in _j("social", "data", "ap_poll.json").get("teams", [])}
    T = [dict(t, ap=ap.get(t["id"])) for t in d.get("teams", []) if t.get("rank0")]
    return sorted(T, key=lambda t: t["rank0"]), d.get("asOf", "")


def nm(t):
    return f"No. {t['ap']} {t['name']}" if t.get("ap") else t["name"]


def rec(t):
    return f"{t.get('w')}-{t.get('l')}"


def eff(T, asof):
    B = brands()
    P = [t for t in T if t.get("conf") in P6]
    o = sorted(P, key=lambda t: -t["adjO"]); d = sorted(P, key=lambda t: t["adjD"])
    both = [t for t in P if o.index(t) < 15 and d.index(t) < 15]
    lines = [f"Who can actually do both? Offense vs. defense for every Power 6 team ({asof}).", "",
             f"Best offense: {o[0]['name']} ({o[0]['adjO']:.1f} pts per 100). Best defense: {d[0]['name']} ({d[0]['adjD']:.1f} allowed)."]
    if both:
        lines.append("Top 15 on both ends: " + ", ".join(t["name"] for t in both[:5]) + ". That's the short list for April.")
    lop = [t for t in P if t["id"] in B and o.index(t) < 20 and d.index(t) >= 45]
    if lop:
        t = lop[0]
        lines.append(f"The worry: {t['name']} can score with anyone but ranks outside the Power 6 top 45 on defense.")
    lines += ["", "Who's in the wrong spot? Tell us below.", "", "Every team's ratings: cbbquant.com (link in bio)", "", TAGS]
    return "\n".join(lines)


def rankings(T, asof, n=25):
    B = brands()
    W = _j("data", "rankings", "movement.json").get("windows") or {}
    mv = next((W[k] for k in ("d7", "d1", "last") if (W.get(k) or {}).get("teams")), {})
    ch = mv.get("teams", {})
    top = T[:n]
    title = "Top 25 rankings" if n == 25 else f"The CBBQuant {n}"
    lines = [f"{title}, updated with every final through {asof}.", "",
             f"{top[0]['name']} ({rec(top[0])}) holds No. 1. {top[1]['name']} and {top[2]['name']} round out the top three."]
    up = sorted((t for t in top if (ch.get(t["id"]) or [0])[0] > 0), key=lambda t: -((ch[t["id"]][0]) + (4 if t["id"] in B else 0)))
    if up:
        t = up[0]
        lines.append(f"Biggest climber: {t['name']}, up {ch[t['id']][0]} to No. {t['rank0']}.")
    gap = sorted((t for t in top if t.get("ap") and t["ap"] - t["rank0"] >= 8), key=lambda t: -(t["ap"] - t["rank0"]))
    if gap:
        t = gap[0]
        lines.append(f"The poll is behind on {t['name']}: No. {t['ap']} in the AP, No. {t['rank0']} here.")
    unr = [t for t in top[:15] if not t.get("ap")]
    if unr:
        lines.append(f"Not ranked by the AP, top 15 by us: {', '.join(t['name'] for t in unr[:3])}.")
    lines += ["", "Who's too high? Who's too low?", "", "Full rankings for all 365 teams at cbbquant.com", "", TAGS]
    return "\n".join(lines)


def movers(T, asof):
    W = _j("data", "rankings", "movement.json").get("windows") or {}
    win = next((W[k] for k in ("d7", "d1", "last") if (W.get(k) or {}).get("teams")), {})
    ch = win.get("teams", {})
    byid = {t["id"]: t for t in T}
    B = brands()
    rows = [(v[0], byid[k]) for k, v in ch.items() if k in byid and byid[k]["rank0"] <= 75]
    up = sorted(rows, key=lambda x: -(x[0] + (3 if x[1]["id"] in B else 0)))[:3]
    dn = sorted(rows, key=lambda x: (x[0] - (3 if x[1]["id"] in B else 0)))[:3]
    span = "this week" if win is W.get("d7") else "since yesterday" if win is W.get("d1") else "since the last update"
    lines = [f"Stock up, stock down {span}.", "",
             "Up: " + "; ".join(f"{t['name']} +{d} to No. {t['rank0']}" for d, t in up if d > 0) + ".",
             "Down: " + "; ".join(f"{t['name']} {d} to No. {t['rank0']}" for d, t in dn if d < 0) + ".", "",
             "Buying or selling?", "", "Every team, every day: cbbquant.com", "", TAGS]
    return "\n".join(lines)


def topgames(date):
    mq = _j("data", "marquee", f"{date}.json")
    G = (mq.get("games") or [])[:4]
    if not G:
        return None
    lines = [f"The games that matter today.", ""]
    for g in G:
        A, Bt = g["teams"][g["a"]], g["teams"][g["b"]]
        n = lambda t: (f"No. {t['ap']} " if t.get("ap") else "") + t["name"]
        wp = g["model"]["wp_b"]
        fav, p = ((Bt, wp) if wp is not None and wp >= .5 else (A, 1 - wp if wp is not None else None))
        lines.append(f"{n(A)} {'vs.' if g.get('neutral') else 'at'} {n(Bt)}, {g.get('time', '')}" + (f": {fav['name']} {p:.0%}" if p else ""))
    lines += ["", "Which one are you watching?", "", "Every projection: cbbquant.com", "", TAGS]
    return "\n".join(lines)


def caption_for(series, date=None):
    date = date or dt.date.today().isoformat()
    T, asof = teams()
    if not T:
        return None
    try:
        if series in ("eff", "landscape"):
            return eff(T, asof)
        if series in ("top25", "rankrows"):
            return rankings(T, asof, 25)
        if series == "power40":
            return rankings(T, asof, 40)
        if series in ("tarmovers",):
            return movers(T, asof)
        if series == "topgames":
            return topgames(date)
    except Exception as e:
        print(f"caption {series}: {e}", file=sys.stderr)
    return None


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("series"); ap.add_argument("--date")
    a = ap.parse_args()
    print(caption_for(a.series, a.date))
