#!/usr/bin/env python3
"""Daily archive of the complete CBBQuant player rankings, and ranking movement computed only from archived days.

  python3 pipeline/rank_archive.py archive [--date D]     snapshot players.json -> data/rankings/players/D.json
  python3 pipeline/rank_archive.py move --pid espn:123 [--date D] [--days 7]

Snapshot: {"date", "archived_at", "source_asof", "keys": [...], "rows": [[pid, name, team, pos, rank, ptar], ...]}
(every ranked player, not just the top 10, so a player entering the top 10 has a real previous rank).
Movement is reported only when a snapshot exists for the comparison day (+/- tol days). Nothing is estimated:
no snapshot, no indicator. The same files can feed risers/fallers, rating trends and charts on the site.
"""
import argparse, datetime as dt, glob, json, os

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
DIR = os.path.join(ROOT, "data", "rankings", "players")
KEYS = ["pid", "name", "team", "pos", "rank", "ptar"]


def ct_today():
    from zoneinfo import ZoneInfo
    return dt.datetime.now(ZoneInfo("America/Chicago")).date().isoformat()


def archive(date=None):
    date = date or ct_today()
    P = json.load(open(os.path.join(ROOT, "players.json")))
    rows = [dict(zip(P["keys"], r)) for r in P["rows"]]
    ranked = sorted((r for r in rows if r.get("rk")), key=lambda r: r["rk"])
    snap = {"date": date, "archived_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "source_asof": P.get("asOf") or P.get("updated"), "keys": KEYS,
            "rows": [[str(r["pid"]), r.get("n"), r.get("t"), r.get("ps"), r["rk"], r.get("ptar")] for r in ranked]}
    os.makedirs(DIR, exist_ok=True)
    json.dump(snap, open(os.path.join(DIR, f"{date}.json"), "w"), separators=(",", ":"))
    idx = sorted(os.path.basename(f)[:-5] for f in glob.glob(os.path.join(DIR, "20*.json")))
    json.dump({"dates": idx, "keys": KEYS}, open(os.path.join(DIR, "index.json"), "w"))
    return {"date": date, "players": len(snap["rows"])}


def snapshot(date):
    f = os.path.join(DIR, f"{date}.json")
    if not os.path.exists(f):
        return None
    s = json.load(open(f))
    return {r[0]: dict(zip(s["keys"], r)) for r in s["rows"]}


def baseline(date, days=7, tol=1):
    """The archived snapshot `days` before `date` (closest within +/- tol days), or None."""
    d = dt.date.fromisoformat(date)
    for off in sorted(range(-tol, tol + 1), key=abs):
        b = (d - dt.timedelta(days=days + off)).isoformat()
        s = snapshot(b)
        if s:
            return b, s
    return None, None


def movement(pid, date, days=7, top=10):
    """{'dir': 'up'|'down'|'same'|'new', 'n': int, 'vs': date} or None when no valid comparison exists."""
    cur = snapshot(date)
    bdate, base = baseline(date, days)
    if not cur or not base or str(pid) not in cur:
        return None
    now = cur[str(pid)]["rank"]
    prev = base.get(str(pid), {}).get("rank")
    if prev is None or prev > top >= now:
        return {"dir": "new", "n": 0, "vs": bdate, "prev": prev}
    d = prev - now
    return {"dir": "up" if d > 0 else "down" if d < 0 else "same", "n": abs(d), "vs": bdate, "prev": prev}


def movers(date, days=7, n=5, limit=100):
    """Biggest risers/fallers among the current top `limit` (for future series and the site)."""
    cur = snapshot(date); _, base = baseline(date, days)
    if not cur or not base:
        return None
    ch = [(base[p]["rank"] - r["rank"], r) for p, r in cur.items() if r["rank"] <= limit and p in base]
    ch.sort(key=lambda x: -x[0])
    return {"risers": ch[:n], "fallers": ch[::-1][:n]}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest="cmd", required=True)
    a = sp.add_parser("archive"); a.add_argument("--date")
    m = sp.add_parser("move"); m.add_argument("--pid", required=True); m.add_argument("--date", default=None); m.add_argument("--days", type=int, default=7)
    x = ap.parse_args()
    print(json.dumps(archive(x.date) if x.cmd == "archive" else movement(x.pid, x.date or ct_today(), x.days)))
