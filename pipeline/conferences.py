"""Conference membership for every D-I team (ESPN standings, grouped by conference) -> data/conferences.json.

update.js only labels the power conferences, so ~275 teams had no conference. This fills the label (display,
news feeds, conference pages); it never changes ratings. Refreshed weekly in the daily job; on failure the last good
file is kept.
"""
import datetime as dt, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import http

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "conferences.json")
URL = "https://site.web.api.espn.com/apis/v2/sports/basketball/mens-college-basketball/standings"
KEEP = {"atlantic coast conference": "ACC", "acc": "ACC", "big ten conference": "B10", "big ten": "B10", "big 12 conference": "B12",
        "big 12": "B12", "big east conference": "BE", "big east": "BE", "southeastern conference": "SEC", "sec": "SEC",
        "pac-12 conference": "P12", "pac-12": "P12", "atlantic 10 conference": "A10", "atlantic 10": "A10", "west coast conference": "WCC"}


def build(force=False):
    try:
        old = json.load(open(OUT))
        if not force and dt.date.fromisoformat(old["built"]) > dt.date.today() - dt.timedelta(days=7):
            return old
    except Exception:
        pass
    mp = json.load(open(os.path.join(ROOT, "data", "espn_map.json")))["map"]
    d = http("GET", URL, params={"group": 50}, label="espn standings", timeout=45)
    conf, names = {}, {}
    for c in d.get("children", []):
        nm = c.get("name") or ""
        code = KEEP.get(nm.lower()) or KEEP.get((c.get("abbreviation") or "").lower()) or c.get("abbreviation") or nm
        names[code] = nm
        for e in (c.get("standings") or {}).get("entries", []):
            our = mp.get(str(e["team"]["id"]))
            if our:
                conf[our] = code
    if len(conf) < 300:
        raise RuntimeError(f"only {len(conf)} teams mapped")
    out = {"built": dt.date.today().isoformat(), "names": names, "conf": conf}
    json.dump(out, open(OUT, "w"), indent=0, sort_keys=True)
    return out


def apply(data_path=os.path.join(ROOT, "data.json")):
    try:
        c = json.load(open(OUT))["conf"]
    except Exception:
        return 0
    d = json.load(open(data_path))
    n = 0
    for t in d["teams"]:
        if not t.get("conf") and c.get(t["id"]):
            t["conf"] = c[t["id"]]; n += 1
    if n:
        json.dump(d, open(data_path, "w"), separators=(",", ":"))
    return n


if __name__ == "__main__":
    try:
        b = build("--force" in sys.argv); print(len(b["conf"]), "teams,", len(b["names"]), "conferences")
    except Exception as e:
        print("conferences: kept previous file:", e)
    print("labels filled:", apply())
