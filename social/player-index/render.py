#!/usr/bin/env python3
"""Player data loader shared by the social generators: load(n) -> the top n players with team, logo and photo info.
(The Power Rankings graphics that used to live here were retired Dec 28 2026; see power_rankings.py.)"""
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))


def rj(p, d=None):
    try:
        return json.load(open(p))
    except Exception:
        return d


def load(n):
    P = rj(os.path.join(ROOT, "players.json"))
    D = rj(os.path.join(ROOT, "data.json"))
    S = rj(os.path.join(ROOT, "status.json"), {}) or {}
    M = rj(os.path.join(ROOT, "assets", "logos", "manifest.json"), {}) or {}
    K = P["keys"]
    rows = [dict(zip(K, r)) for r in P["rows"]]
    teams = {t["id"]: t for t in D["teams"]}
    ranked = sorted((r for r in rows if r.get("rk")), key=lambda r: r["rk"])
    if len(ranked) < n:
        sys.exit(f"only {len(ranked)} ranked players")
    out = []
    for r in ranked[:n]:
        t = teams.get(r["t"], {"name": r["t"], "color": "#888888"})
        pid = str(r["pid"]).split(":")[-1]
        lg = M.get(r["t"]) if (M.get(r["t"]) or {}).get("status") == "ok" else None
        photo = next((os.path.join(HERE, "photos", pid + e) for e in (".png", ".webp") if os.path.exists(os.path.join(HERE, "photos", pid + e))), None)
        out.append({"rk": r["rk"], "pid": r["pid"], "name": r["n"], "team": t["name"], "tid": r["t"], "conf": r.get("c") or t.get("conf"),
                    "pos": r.get("rl") or r.get("ps"), "cls": r.get("y"), "ht": r.get("ht"), "ptar": r["ptar"], "ppg": r.get("ppg"),
                    "rpg": r.get("rpg"), "apg": r.get("apg"), "gp": r.get("gp"), "color": t.get("color") or "#888888",
                    "logo": os.path.join(ROOT, "assets", "logos", f"{r['t']}-256.png") if lg else None, "dark": bool(lg and lg.get("dark")),
                    "photo": photo})
    stamp = S.get("players", {}).get("asOf") if isinstance(S.get("players"), dict) else None
    return out, P.get("asOf"), stamp or P.get("asOf"), P.get("eligible"), len(ranked)
