#!/usr/bin/env python3
"""Find Commons candidates for every team without a logo, using several query shapes (program name, athletics
wordmark, the "<ncaa-slug> logo from NCAA" series, mascot). Prints candidates with licence; applies nothing unless a
team=file list is given, in which case each is applied through logo_override.apply (same licence gate).

    python3 pipeline/logo_candidates.py search
    python3 pipeline/logo_candidates.py apply "nw-state=Northwestern-st logo from NCAA.svg;albany=Albany Great Danes logo.svg"
"""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import logos as LG
import logo_override as LO
from lib import http

ROOT = LG.ROOT
NCAA = {"nw-state": "northwestern-st", "miss-valley-st": "mississippi-val", "se-louisiana": "southeastern-la", "sf-austin": "stephen-f-austin",
        "texas-so": "texas-southern", "s-carolina-st": "south-carolina-st", "ul-monroe": "la-monroe", "hou-christian": "houston-christian",
        "iu-indy": "iu-indianapolis", "c-arkansas": "central-ark", "cs-bakersfield": "cal-st-bakersfield", "e-texas-a-m": "east-texas-am",
        "florida-intl": "fiu", "hawai-i": "hawaii", "loyola-chi": "loyola-chicago", "loyola-md": "loyola-md", "miami-oh": "miami-oh",
        "morgan-st": "morgan-st", "umass": "massachusetts", "s-indiana": "southern-ind", "st-bonaventure": "st-bonaventure",
        "southern": "southern-u", "albany": "albany-ny", "delaware": "delaware", "e-washington": "eastern-wash", "hampton": "hampton",
        "liu": "liu", "lindenwood": "lindenwood", "missouri-st": "missouri-st", "new-haven": "new-haven", "niagara": "niagara", "queens": "queens-nc"}


def commons(q):
    d = http("GET", LG.CM, headers=LG.WUA, params={"action": "query", "list": "search", "srnamespace": 6, "srsearch": q, "srlimit": 8, "format": "json"}, label="commons search")
    return [r["title"].replace("File:", "") for r in d.get("query", {}).get("search", [])]


def search():
    man = json.load(open(os.path.join(LG.OUT, "manifest.json")))
    names = json.load(open(os.path.join(ROOT, "data", "espn_names.json")))
    out = {}
    for tid, v in sorted(man.items()):
        if v.get("status") == "ok":
            continue
        nm = names.get(tid, [v.get("team") or tid])
        prog = max(nm, key=len)
        qs = [f'"{NCAA.get(tid, tid)} logo from NCAA"', f"{prog} logo", f"{prog} wordmark", f"{nm[0]} athletics logo", f"{prog} primary logo"]
        seen, rows = set(), []
        for q in qs:
            try:
                for f in commons(q):
                    if f in seen:
                        continue
                    seen.add(f)
                    info = LG.commons_info(f) or {}
                    ok = bool(LG.OK_LIC.search(info.get("license") or ""))
                    if ok:
                        rows.append(f"{f} | {info.get('license')}")
                    time.sleep(.1)
            except Exception as e:
                rows.append(f"ERR {q}: {str(e)[:80]}")
        out[tid] = rows[:14]
        print(f"=== {tid} ({prog})"); [print("   ", r) for r in rows[:14]]
    os.makedirs(os.path.join(ROOT, "reports"), exist_ok=True)
    json.dump(out, open(os.path.join(ROOT, "reports", "logo_candidates.json"), "w"), indent=1)


def apply(spec):
    for part in [p for p in spec.split(";") if "=" in p]:
        t, f = [x.strip() for x in part.split("=", 1)]
        try:
            LO.apply(t, f)
        except SystemExit as e:
            print(f"{t}: {e}")
        except Exception as e:
            print(f"{t}: failed {str(e)[:120]}")


if __name__ == "__main__":
    search() if sys.argv[1] == "search" else apply(sys.argv[2])
