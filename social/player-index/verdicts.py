#!/usr/bin/env python3
"""Postgame verdicts: grade every pregame sleeper / fraud call against what actually happened.

  python3 social/player-index/verdicts.py ledger                 rebuild data/verdicts/ledger.json (every call, hits AND misses)
  python3 social/player-index/verdicts.py today --date D         headline candidates for D's finals

Evidence rules (nothing here is ever written after the fact):
  * flags come only from data/signals/<date>.json, frozen before the day's first tip (or rebuilt from data that was
    committed and public before tip, and labelled as such);
  * projections and market lines come only from data/predictions/log.json entries verified as pregame;
  * the ledger is rebuilt from those two immutable sources every time, so a miss cannot be removed.
A call is graded against the market line we logged: a sleeper call hits when the team beats the market's expectation
(covers), a fraud / poll-overrated call hits when the team falls short of it.

Headlines (first rule that applies wins; none is used unless its condition holds):
  AHEAD OF THE MARKET             our published pick won, covered, AND the market moved 1.5+ pts toward our number by close
  WE TOLD YOU                     we published a pregame post on this game, before tip, backing the winner, and it hit
  THE MODEL SAW IT COMING         our model made the winner a real favourite (55%+) while the market had them a clear underdog (42% or less)
  EVERYONE SLEPT ON THEM          a flagged sleeper / quiet contender, unranked and a market underdog, beat a ranked or TAR top-30 team
  IT'S TIME TO TAKE THEM SERIOUSLY  a flagged sleeper / quiet contender beat a ranked or TAR top-25 team by 10+
  FRAUD WATCH                     a flagged fraud / poll-overrated team lost as the market favourite
  THE NUMBERS DON'T LIE           our model's side (2+ pt edge vs. the market) won the game and covered by 6+
"""
import argparse, datetime as dt, glob, json, math, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import signals as SG

SIGMA = 11.2
OUT = os.path.join(ROOT, "data", "verdicts")
CALLS = {"sleeper": "Undervalued", "quiet_contender": "Quiet contender", "fraud": "Overvalued", "poll_overrated": "Poll-overrated"}


def phi(z):
    return .5 * (1 + math.erf(z / math.sqrt(2)))


def log_games():
    return json.load(open(os.path.join(ROOT, "data", "predictions", "log.json")))["games"]


def side(e, tid):
    """Everything about one team in a logged game, from that team's side."""
    p, r = e["pred"], e.get("result") or {}
    home = tid == e["b"]
    o = {"model_m": (p["m"] if home else -p["m"]) if p.get("m") is not None else None,
         "model_wp": (p["wp"] if home else 1 - p["wp"]) if p.get("wp") is not None else None,
         "line": None, "mkt_m": None, "mkt_wp": None}
    if p.get("vs") is not None:
        o["mkt_m"] = -p["vs"] if home else p["vs"]
        o["line"] = -o["mkt_m"]                      # the team's spread as written (+5.5 = getting 5.5)
        o["mkt_wp"] = phi(o["mkt_m"] / SIGMA)
    if r:
        o["pts"], o["opp_pts"] = (r["bs"], r["as"]) if home else (r["as"], r["bs"])
        o["margin"] = o["pts"] - o["opp_pts"]
        o["won"] = o["margin"] > 0
        o["cover"] = o["margin"] - o["mkt_m"] if o["mkt_m"] is not None else None
        o["vs_model"] = o["margin"] - o["model_m"] if o["model_m"] is not None else None
    return o


def pregame_ok(e, snap):
    """Both the projection and the flags must predate the tip."""
    if not e.get("pregame") or not e.get("tip") or not snap:
        return False
    tip = dt.datetime.fromisoformat(e["tip"])
    t = snap.get("data_time") or snap.get("logged_at")
    try:
        return dt.datetime.fromisoformat(t) < tip and dt.datetime.fromisoformat(e["recorded"]) < tip
    except Exception:
        return False


def strong(t):
    return t.get("ap") is not None or t["rank"] <= 30


def calls_for(e, snap):
    """Every sleeper / fraud call that applies to this game (the ledger's unit)."""
    S = snap["teams"]
    out = []
    for tid, oid in ((e["a"], e["b"]), (e["b"], e["a"])):
        t, o = S.get(tid), S.get(oid)
        if not t or not o:
            continue
        groups = {"sleeper": [x for x in t["labels"] if x in ("sleeper", "quiet_contender")],
                  "fraud": [x for x in t["labels"] if x in ("fraud", "poll_overrated") and not (x == "fraud" and t["score"] < 4 and not t.get("ap"))]}
        for kind, labs in groups.items():
            if not labs or (kind == "sleeper" and not strong(o)) or (kind == "fraud" and o["rank"] > 80):
                continue
            lab = labs[0]
            s = side(e, tid)
            if s.get("cover") is None:
                continue
            hit = s["cover"] > 0 if kind == "sleeper" else s["cover"] < 0
            out.append({"key": f"{e['date']}|{e['a']}|{e['b']}|{tid}|{kind}", "date": e["date"], "call": lab, "labels": labs, "team": tid,
                        "opp": oid, "team_name": t["name"], "opp_name": o["name"], "rank": t["rank"], "ap": t["ap"],
                        "opp_rank": o["rank"], "opp_ap": o["ap"], "score": t["score"], "line": s["line"],
                        "model_m": s["model_m"], "model_wp": round(s["model_wp"], 3) if s["model_wp"] is not None else None,
                        "mkt_wp": round(s["mkt_wp"], 3) if s["mkt_wp"] is not None else None,
                        "final": f"{s['pts']}-{s['opp_pts']}", "won": s["won"], "cover": round(s["cover"], 1),
                        "hit": hit, "flag_logged": snap.get("data_time") or snap["logged_at"], "pred_logged": e["recorded"],
                        "tip": e["tip"], "flag_source": snap.get("source")})
    return out


def ledger(write=True):
    L = log_games()
    calls = []
    for e in L.values():
        if not e.get("result"):
            continue
        snap = SG.load(e["date"])
        if not pregame_ok(e, snap):
            continue
        calls += calls_for(e, snap)
    calls.sort(key=lambda c: (c["date"], c["key"]))
    rec = {}
    for c in calls:
        k = "sleeper" if c["call"] in ("sleeper", "quiet_contender") else "fraud"
        r = rec.setdefault(k, {"hit": 0, "miss": 0, "su_w": 0, "su_l": 0})
        r["hit" if c["hit"] else "miss"] += 1
        r["su_w" if c["won"] else "su_l"] += 1
    out = {"updated": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
           "rule": "Undervalued calls hit when the team beats the logged market line; overvalued calls hit when it falls short. Every graded call is listed.",
           "record": rec, "calls": calls}
    if write:
        os.makedirs(OUT, exist_ok=True)
        json.dump(out, open(os.path.join(OUT, "ledger.json"), "w"), indent=0)
    return out


def _ledger_times():
    """Actual publication times from the Instagram publish ledger (Instagram's own timestamp)."""
    try:
        L = json.load(open(os.path.join(ROOT, "social", "posts", "published.json")))
        return {x["id"]: x.get("published_at") for x in L if x.get("id")}
    except Exception:
        return {}


def published_pregame(date, a, b, tip):
    """Our own pregame posts on this game that verifiably went out before tip (time from the publish ledger)."""
    out, when = [], _ledger_times()
    for f in glob.glob(os.path.join(ROOT, "social", "posts", date, "*", "post.json")):
        try:
            m = json.load(open(f))
        except Exception:
            continue
        if m.get("status") != "published" or set(m.get("teams") or []) != {a, b} or m.get("kind") not in ("pregame",):
            continue
        at = when.get(m["id"]) or m.get("published_at")       # never the scheduled time: only proof it went out
        if at and tip and dt.datetime.fromisoformat(at) < dt.datetime.fromisoformat(tip):
            out.append(dict(m, published_at=dt.datetime.fromisoformat(at).isoformat()))
    return out


def headline(e, snap, posts=None):
    """(headline, winner, loser, reasons) for a final, or None when no rule's condition holds."""
    S = snap["teams"]
    r = e["result"]
    w, l = (e["b"], e["a"]) if r["bs"] > r["as"] else (e["a"], e["b"])
    W, Lz = S.get(w), S.get(l)
    if not W or not Lz:
        return None
    sw, sl = side(e, w), side(e, l)
    flagged_w = set(W["labels"]) & {"sleeper", "quiet_contender"}
    flagged_l = set(Lz["labels"]) & {"fraud", "poll_overrated"}
    posts = posts if posts is not None else published_pregame(e["date"], e["a"], e["b"], e["tip"])
    for m in posts:
        call = (m.get("facts") or {}).get("pick") or {}
        backed = call.get("side") == w or (m.get("series") == "SLEEPER WATCH" and (m.get("focus") == w))
        if backed and (call.get("side") != w or sw.get("cover", -1) > 0):
            cl = (e.get("close") or {}).get("spread")
            if call.get("side") == w and call.get("line") is not None and cl is not None:
                close_w = cl if w == e["b"] else -cl                       # the backed team's closing spread
                moved = call["line"] - close_w                              # +: the market moved toward our side
                if moved >= 1.5:
                    return ("AHEAD OF THE MARKET", w, l, [f"Our pregame post backed {W['name']} {call['line']:+.1f}; the market closed at "
                                                         f"{close_w:+.1f} ({moved:.1f} pts toward TAR), and {W['name']} won by {sw['margin']}"])
            return ("WE TOLD YOU", w, l, [f"Our pregame post ({m['series'].title()}) backed {W['name']}"])
    if sw["model_wp"] is not None and sw["mkt_wp"] is not None and sw["model_wp"] >= .55 and sw["mkt_wp"] <= .42:
        return ("THE MODEL SAW IT COMING", w, l, [f"Model {sw['model_wp']:.0%} vs. market {sw['mkt_wp']:.0%}"])
    if flagged_w and (W["ap"] is None or (Lz["ap"] and W["ap"] >= Lz["ap"] + 10)) and (sw["mkt_wp"] or 1) < .5 and strong(Lz):
        return ("EVERYONE SLEPT ON THEM", w, l, [f"{W['name']} was flagged {'/'.join(CALLS[x] for x in flagged_w).lower()} before tip"])
    if flagged_w and sw["margin"] >= 10 and (Lz["ap"] or Lz["rank"] <= 25):
        return ("IT'S TIME TO TAKE THEM SERIOUSLY", w, l, [f"{W['name']} won by {sw['margin']}"])
    if flagged_l and (sl["mkt_wp"] or 0) > .5:
        return ("OVERVALUED WATCH", w, l, [f"{Lz['name']} was flagged {'/'.join(CALLS[x] for x in flagged_l).lower()} and lost as the favourite"])
    for tid, s in ((w, sw), (l, sl)):
        if s.get("won") and s["model_m"] is not None and s["mkt_m"] is not None and s["model_m"] - s["mkt_m"] >= 2 and s.get("cover", 0) >= 6:
            return ("THE NUMBERS DON'T LIE", tid, l if tid == w else w, [f"Model side covered by {s['cover']:.1f}"])
    return None


def today(date):
    snap = SG.load(date)
    out = []
    for e in log_games().values():
        if e["date"] != date or not e.get("result") or not pregame_ok(e, snap):
            continue
        h = headline(e, snap)
        if h:
            out.append({"game": f"{e['a']}@{e['b']}", "headline": h[0], "winner": h[1], "loser": h[2], "why": h[3]})
    return out


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("ledger")
    t = sp.add_parser("today"); t.add_argument("--date", required=True)
    a = ap.parse_args()
    if a.cmd == "ledger":
        L = ledger()
        print(json.dumps(L["record"]), len(L["calls"]), "calls")
        for c in L["calls"]:
            print(f"{c['date']} {CALLS[c['call']]:16s} {c['team_name']:16s} vs {c['opp_name']:16s} line {c['line']:+5.1f} final {c['final']:7s} cover {c['cover']:+5.1f} {'HIT' if c['hit'] else 'miss'}")
    else:
        for x in today(a.date):
            print(x)


if __name__ == "__main__":
    main()
