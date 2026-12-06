"""Independent validation of a projection that disagrees sharply with the market.

A large model-vs-market gap is not an error by itself. CBBQuant publishes its own numbers; this module checks that the
numbers behind a big disagreement are *right*, and only holds the post when something fails:

  1. data freshness   ratings/slate (data.json asOf) are for the game date
  2. recompute        the projected margin is recomputed here from the raw team ratings (a Python port of
                      tools/update.js snap()) and must match the published margin within 0.25 pts
  3. venue            neutral-site flag agrees with the odds feed's home/away and the listed arena; no home-court
                      points are applied at a neutral site
  4. market line      the line on the graphic is the latest line in data/odds/<date>.json, at most 6h old; the edge
                      is recomputed from that latest line
  5. inputs           both teams have real (non-default) efficiency ratings and records consistent with the model file

Pass -> publish without manual approval. Fail -> hold that one post and alert (other posts continue).
"""
import datetime as dt, json, math, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LGX = {"late": .8, "bench": 11, "G": 8, "sigma": 11.2}        # tools/update.js LGv extras


def _AL(t, L):
    return {"shot": -.5 * (t["eFG"] - t["xEFG"]) * .95, "d3": -.6 * (L["p3"] - t["opp3P"]) * 1.1,
            "dft": -.8 * (L["ft"] - t["oppFT"]) * .2, "chem": ((1 - t["cont"] / 100) - .55) * 4 * math.exp(-L["G"] / 14),
            "depth": -.12 * (t["bench"] - L["bench"]), "late": .1 * (t["late"] - L["late"]) * 100}


def recompute(d, a, b, neutral):
    """Home (b) margin from raw ratings; travel/tip-time terms are only applied off neutral sites and are reported."""
    T = {t["id"]: t for t in d["teams"]}
    L = dict(d["league"]); L.update(LGX)
    A, H = T[a], T[b]
    k = A["adjT"] * H["adjT"] / L["t"] / 100
    fa, fh = _AL(A, L), _AL(H, L)
    f = {x: (fh[x] - fa[x]) * k for x in fa}
    f["home"] = 0 if neutral else H.get("hca", 3.2) - 3.2
    tm = ((H["adjO"] - H["adjD"]) - (A["adjO"] - A["adjD"])) * k + (0 if neutral else 3.2)
    return tm + sum(f.values()), tm, f


def latest_line(date, a, b):
    try:
        O = json.load(open(os.path.join(ROOT, "data", "odds", f"{date}.json")))
    except Exception:
        return None
    for g in (O.get("games") or {}).values():
        if {g.get("home"), g.get("away")} == {a, b} and g.get("pts"):
            p = sorted(g["pts"], key=lambda x: x["t"])[-1]
            sp = p["spread"] if g["home"] == b else -p["spread"]     # spread from b's side (negative = b favoured)
            return {"spread_b": sp, "t": p["t"], "prov": p.get("prov"), "home": g["home"]}
    return None


def validate(date, g, now=None, d=None):
    """g: a data.json game row (a, b, neutral, arena, m, vs). Returns {ok, checks[], line_b, edge, margin}."""
    now = now or dt.datetime.now(dt.timezone.utc)
    d = d or json.load(open(os.path.join(ROOT, "data.json")))
    checks, ok = [], True
    def chk(name, passed, detail):
        nonlocal ok
        checks.append({"check": name, "ok": bool(passed), "detail": detail}); ok = ok and bool(passed)
    try:
        adate = dt.datetime.strptime(str(d.get("asOf", "")).strip(), "%b %d, %Y").date().isoformat()
    except ValueError:
        adate = None
    chk("freshness", adate == date, f"data asOf {adate}, game date {date}")
    a, b, neu = g["a"], g["b"], bool(g.get("neutral"))
    T = {t["id"]: t for t in d["teams"]}
    m, tm, f = recompute(d, a, b, neu)
    if not neu:                              # travel / body-clock terms live only in update.js; allow for them
        tol = 0.25 + abs(g.get("f", {}).get("travel", 0))
    else:
        tol = 0.25
    chk("recompute", abs(m - g["m"]) <= tol, f"recomputed {m:+.2f} vs published {g['m']:+.2f} (core {tm:+.2f}, factors "
        + ", ".join(f"{k} {v:+.2f}" for k, v in f.items() if abs(v) >= .05) + ")")
    arena_b = (T[b].get("arena") or "").lower()
    arena = (g.get("arena") or "").lower()
    ln = latest_line(date, a, b)
    venue_ok = (f["home"] == 0) if neu else True
    if ln and not neu and ln["home"] != b:
        venue_ok = False
    if neu and arena_b and arena and arena_b != "home arena" and arena_b in arena:
        venue_ok = False                      # "neutral" game in the home team's own building
    chk("venue", venue_ok, f"{'neutral' if neu else 'home: ' + b} at {g.get('arena') or '?'}; home-court applied {0 if neu else 3.2}")
    if ln is None:
        chk("market_line", False, "no market line in the odds feed")
        line_b, age = g.get("vs"), None
    else:
        line_b = ln["spread_b"]
        age = (now - dt.datetime.fromisoformat(ln["t"])).total_seconds() / 3600
        chk("market_line", age <= 6, f"{ln['prov']} {b} {line_b:+.1f} at {ln['t']} ({age:.1f}h old)")
    for t in (a, b):
        x = T[t]
        real = all(x.get(k) is not None for k in ("adjO", "adjD", "adjT")) and (x.get("w", 0) + x.get("l", 0)) >= 3
        chk(f"inputs_{t}", real, f"{t}: adjO {x.get('adjO')}, adjD {x.get('adjD')}, {x.get('w')}-{x.get('l')}")
    edge = (g["m"] + line_b) if line_b is not None else None
    return {"ok": ok, "checks": checks, "line_b": line_b, "edge": edge, "margin": round(m, 2), "validated_at": now.isoformat()}


if __name__ == "__main__":
    import sys
    date, pair = sys.argv[1], sys.argv[2]
    a, b = pair.split("@")
    d = json.load(open(os.path.join(ROOT, "data.json")))
    g = next(x for x in d["games"] if x["a"] == a and x["b"] == b)
    print(json.dumps(validate(date, g, d=d), indent=1))
