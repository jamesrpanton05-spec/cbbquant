#!/usr/bin/env python3
"""Pick a specific Commons logo file for one team (e.g. a primary athletic mark instead of a wordmark).

  python3 pipeline/logo_override.py search --query "Louisville Cardinals logo"
  python3 pipeline/logo_override.py apply --team louisville --file "Louisville Cardinals logo.svg"
Same licence gate as the logo pipeline (public domain / CC only). The choice is remembered in assets/logos/overrides.json.
"""
import argparse, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import logos as LG
from lib import http


def search(q):
    d = http("GET", "https://commons.wikimedia.org/w/api.php", headers=LG.WUA,
             params={"action": "query", "list": "search", "srnamespace": 6, "srsearch": q, "srlimit": 20, "format": "json"}, label="commons search")
    for r in d.get("query", {}).get("search", []):
        f = r["title"].replace("File:", "")
        info = LG.commons_info(f) or {}
        print(f"{f} | {info.get('license')} | ok={bool(LG.OK_LIC.search(info.get('license') or ''))}")


def apply(team, fname):
    info = LG.commons_info(fname)
    if not info or not LG.OK_LIC.search(info["license"] or ""):
        sys.exit(f"refused: {fname} licence {info and info.get('license')}")
    blob = http("GET", info["url"], headers=LG.WUA, expect="bytes", label="commons file")
    dims = LG.rasterize(blob, info["mime"], team)
    mp = os.path.join(LG.OUT, "manifest.json")
    man = json.load(open(mp))
    e = man.get(team, {})
    e.update({"status": "ok", "file": fname, "source": info["page"], "license": info["license"], "licenseUrl": info["licenseUrl"],
              "artist": info["artist"], "attributionRequired": info["attributionRequired"], "aspect": round(dims[256][0] / dims[256][1], 3)})
    e["contrast"] = LG.contrast_on_dark(team); e["dark"] = e["contrast"] < 3.0
    man[team] = e
    json.dump(man, open(mp, "w"), indent=1)
    op = os.path.join(LG.OUT, "overrides.json")
    ov = json.load(open(op)) if os.path.exists(op) else {}
    ov[team] = fname
    json.dump(ov, open(op, "w"), indent=1)
    print(f"{team}: {fname} ({info['license']}) aspect {e['aspect']}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("search"); s.add_argument("--query", required=True)
    a = sp.add_parser("apply"); a.add_argument("--team", required=True); a.add_argument("--file", required=True)
    x = ap.parse_args()
    search(x.query) if x.cmd == "search" else apply(x.team, x.file)
