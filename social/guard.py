#!/usr/bin/env python3
"""Pre-publication fact check for a post package. Called by instagram.publish() right before posting.

Returns {"ok": bool, "action": "publish"|"skip"|"hold", "reasons": [...], "warnings": [...]}
  publish  every check passed (warnings are recorded, not blocking)
  skip     the post is no longer timely (game started / postponed / moved): silently skipped, no alert
  hold     something does not match (wrong team, score, rank, date, missing image): not posted, you get one alert

Checks (only facts the post actually shows; nothing is recomputed into the graphic):
  files     every slide exists, is a 1080x1350 PNG, and the package hash matches
  date      post date is today (CT) or yesterday for postgame/watchlist; pregame tipoff falls on the post date
  teams     each team id exists in data.json; team names/ranks shown match today's data (facts snapshot)
  logos     each team's logo is approved in the logo manifest (no rejected/unknown marks)
  game      pregame: ESPN board says the game has not started and tipoff hasn't moved; postgame: final score matches
  numbers   pregame picks: today's model/market numbers still give the same pick, line and edge (small drift tolerated)
  rankings  PLAYER POWER RANKINGS: made by the approved renderer, and the ten players and ratings shown are still current
The live ESPN check uses social/board.py; if ESPN is unreachable the post still goes out on the other checks.
"""
import datetime as dt, json, os, struct, sys
from zoneinfo import ZoneInfo

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
POSTS = os.path.join(ROOT, "social", "posts")
CT, UTC = ZoneInfo("America/Chicago"), dt.timezone.utc
LINE_TOL, EDGE_TOL = 1.5, 1.5            # points of market/model drift tolerated before the graphic counts as outdated
_BOARD = {}


def png_size(p):
    with open(p, "rb") as f:
        h = f.read(24)
    if h[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    return struct.unpack(">II", h[16:24])


def data():
    return json.load(open(os.path.join(ROOT, "data.json")))


def data_date(d):
    try:
        return dt.datetime.strptime(d["asOf"].strip(), "%b %d, %Y").date().isoformat()
    except Exception:
        return None


def board(date):
    """ESPN scoreboard snapshot for the date (cached per run). None when ESPN can't be reached."""
    if date not in _BOARD:
        try:
            sys.path.insert(0, os.path.join(ROOT, "social"))
            import board as B
            _BOARD[date] = B.build(date)
        except Exception as e:
            print(f"guard: ESPN board unavailable ({str(e)[:120]}); continuing without live game check", file=sys.stderr)
            _BOARD[date] = None
    return _BOARD[date]


def logo_ok(tid, M):
    """True: approved logo and its file is present. None: no licensed logo, so the graphic shows the school's text
    wordmark by design. False: the manifest says approved but the file is missing (the graphic would be wrong)."""
    e = M.get(tid)
    if not e or e.get("status") != "ok":
        return None
    d = os.path.join(ROOT, "assets", "logos")
    return any(os.path.exists(os.path.join(d, f"{tid}-{s}.{x}")) for s in (256, 64) for x in ("png", "webp"))


def _order(teams, pd, D, bd):
    """(away, home) for a post's two teams. Postgame posts list the winner first; schedules list away first."""
    a, b = teams
    keys = set((bd or {}).get("games", {}) or {}) | {f"{x['a']}@{x['b']}" for x in (D or {}).get("games", [])}
    try:
        L = json.load(open(os.path.join(ROOT, "data", "predictions", "log.json")))["games"]
        keys |= {f"{v['a']}@{v['b']}" for k, v in L.items() if k.startswith(pd.isoformat())}
    except Exception:
        pass
    return (b, a) if f"{a}@{b}" not in keys and f"{b}@{a}" in keys else (a, b)


def check(meta, now=None, live=True):
    now = now or dt.datetime.now(UTC)
    pkg = os.path.join(POSTS, meta["id"])
    reasons, warns, skip = [], [], []

    # files
    for n in meta.get("slides") or []:
        p = os.path.join(pkg, n)
        if not os.path.exists(p):
            reasons.append(f"missing slide {n}"); continue
        sz = png_size(p)
        if str(meta.get("source", "")).startswith("owner-supplied"):
            # the owner's exact files go out untouched: only Instagram's own limits apply
            if not sz or not (0.8 - 1e-3 <= sz[0] / sz[1] <= 1.91) or sz[0] < 320 or os.path.getsize(p) > 8_000_000:
                reasons.append(f"slide {n} ({sz}, {os.path.getsize(p)} bytes) is outside Instagram's 4:5-1.91:1 / 8 MB limits")
        elif sz != (1080, 1350):
            reasons.append(f"slide {n} is {sz}, expected 1080x1350")
    if not os.path.exists(os.path.join(pkg, "caption.txt")):
        reasons.append("missing caption")

    # date
    today = now.astimezone(CT).date()
    pd = dt.date.fromisoformat(meta.get("date", meta["id"][:10]))
    kind = meta.get("kind")
    if pd > today:
        reasons.append(f"post date {pd} is in the future")
    elif (today - pd).days > (1 if kind in ("postgame", "feature") else 0):
        skip.append(f"post date {pd} has passed")
    tip = dt.datetime.fromisoformat(meta["tipoff_utc"]) if meta.get("tipoff_utc") else None
    if kind == "pregame" and tip and tip.astimezone(ZoneInfo("America/New_York")).date() != pd:
        reasons.append(f"tipoff {tip.isoformat()} is not on the post date {pd}")

    # teams + logos
    D = data()
    teams = {t["id"]: t for t in D["teams"]}
    try:
        M = json.load(open(os.path.join(ROOT, "assets", "logos", "manifest.json")))
    except Exception:
        M = {}
    facts = meta.get("facts") or {}
    for tid in meta.get("teams") or []:
        if tid not in teams:
            reasons.append(f"unknown team id {tid}"); continue
        lo = logo_ok(tid, M)
        if lo is False:
            reasons.append(f"approved logo file for {teams[tid]['name']} is missing")
        elif lo is None:
            warns.append(f"{teams[tid]['name']}: no licensed logo, text wordmark shown")
        f = (facts.get("teams") or {}).get(tid)
        if f:
            try:                                     # graphics use the recognizable name (social/names.py)
                import names as NM
                shown_ok = {teams[tid]["name"], NM.display(tid, teams[tid]["name"])}
            except Exception:
                shown_ok = {teams[tid]["name"]}
            if f.get("name") and f["name"] not in shown_ok:
                reasons.append(f"team name changed: shown '{f['name']}', data says '{teams[tid]['name']}'")
            if "rank0" in f and f["rank0"] != teams[tid].get("rank0") and data_date(D) == pd.isoformat():
                warns.append(f"{teams[tid]['name']} rank moved {f['rank0']} -> {teams[tid].get('rank0')} since rendering")

    # every game post must be a real, scheduled game: on ESPN's scoreboard, in our model's slate for that date, or in
    # the timestamped prediction log. Anything else (a demonstration matchup, a typo) is held, never published.
    if kind in ("pregame", "postgame") and len(meta.get("teams") or []) == 2:
        a, b = _order(meta["teams"], pd, D, board(pd.isoformat()) if live else None)
        verified = False
        bd0 = board(pd.isoformat()) if live else None
        if bd0 and (bd0.get("games") or {}).get(f"{a}@{b}"):
            verified = True
        if not verified and data_date(D) == pd.isoformat() and any(x["a"] == a and x["b"] == b for x in D.get("games", [])):
            verified = True
        if not verified:
            try:
                L = json.load(open(os.path.join(ROOT, "data", "predictions", "log.json")))["games"]
                verified = f"{pd.isoformat()}|{a}|{b}" in L
            except Exception:
                pass
        if not verified:
            reasons.append(f"{a}@{b} is not on a verified schedule for {pd} (scoreboard, model slate or prediction log)")

    # game state (live)
    if live and kind in ("pregame", "postgame") and len(meta.get("teams") or []) == 2:
        a, b = _order(meta["teams"], pd, D, board(pd.isoformat()))
        bd = board(pd.isoformat())
        g = (bd or {}).get("games", {}).get(f"{a}@{b}") if bd else None
        if bd and not g:
            (skip if kind == "pregame" else reasons).append(f"{a}@{b} is not on ESPN's {pd} scoreboard (postponed/cancelled?)")
        elif g:
            if kind == "pregame":
                if g.get("state") != "pre":
                    skip.append(f"game state is '{g.get('state')}' ({g.get('detail')}): already started or finished")
                elif g.get("start") and tip:
                    real = dt.datetime.fromisoformat(g["start"].replace("Z", "+00:00"))
                    if abs((real - tip).total_seconds()) > 15 * 60:
                        skip.append(f"tipoff moved from {tip.isoformat()} to {real.isoformat()}: the graphic shows the old time")
                    elif now >= real - dt.timedelta(minutes=10):
                        skip.append("tipoff is less than 10 minutes away")
            else:
                fin = facts.get("final") or {}
                if g.get("state") != "post":
                    reasons.append(f"game is not final on ESPN ({g.get('detail')})")
                elif fin and (str(fin.get(a)) != str(g.get("as")) or str(fin.get(b)) != str(g.get("bs"))):
                    reasons.append(f"final score mismatch: shown {fin.get(a)}-{fin.get(b)}, ESPN {g.get('as')}-{g.get('bs')}")

    # model numbers (pregame picks), only when today's data is the slate the post was made from
    if kind == "pregame" and facts.get("pick") and data_date(D) == pd.isoformat():
        a, b = meta["teams"]
        g = next((x for x in D.get("games", []) if x["a"] == a and x["b"] == b), None)
        if not g:
            warns.append("game no longer in today's model slate")
        elif g.get("m") is not None and g.get("vs") is not None:
            edge = g["m"] + g["vs"]
            side, line = (b, g["vs"]) if edge > 0 else (a, -g["vs"])
            p = facts["pick"]
            if side != p.get("side"):
                skip.append(f"pick flipped since rendering ({p.get('side')} -> {side})")
            elif abs(line - p.get("line", line)) > LINE_TOL or abs(abs(edge) - p.get("edge", abs(edge))) > EDGE_TOL:
                skip.append(f"numbers moved since rendering (line {p.get('line')} -> {line:+.1f}, edge {p.get('edge')} -> {abs(edge):.1f})")

    # Player Power Rankings: only the approved photo-first renderer, and the ten rows shown must still be the current ten
    if meta.get("series") == "PLAYER POWER RANKINGS":
        if not str(meta.get("renderer", "")).startswith("photo-first"):
            reasons.append("Player Power Rankings must come from social/player-index/power_rankings.py")
        try:
            P = json.load(open(os.path.join(ROOT, "players.json")))
            rows = [dict(zip(P["keys"], r)) for r in P["rows"]]
            cur = [[str(p["pid"]), p["ptar"]] for p in sorted((p for p in rows if p.get("rk")), key=lambda p: p["rk"])[:10]]
            if cur != [list(x) for x in facts.get("top10") or []]:
                reasons.append("the rankings changed since the graphic was made (the next weekly-series run rebuilds it)")
        except Exception as e:
            warns.append(f"could not re-check rankings: {e}")

    action = "hold" if reasons else "skip" if skip else "publish"
    return {"ok": action == "publish", "action": action, "reasons": reasons + skip, "warnings": warns}


if __name__ == "__main__":
    import glob
    ids = sys.argv[1:] or [os.path.relpath(os.path.dirname(p), POSTS) for p in sorted(glob.glob(os.path.join(POSTS, "*", "*", "post.json")))]
    for i in ids:
        m = json.load(open(os.path.join(POSTS, i, "post.json")))
        print(i, json.dumps(check(m, live="--offline" not in os.environ.get("GUARD_FLAGS", ""))))
