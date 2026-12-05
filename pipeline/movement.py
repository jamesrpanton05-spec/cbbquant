"""Ranking movement after every ratings refresh -> data/rankings/movement.json

Windows: since the previous update, since yesterday (end-of-day snapshot), 7 days and 30 days (nearest snapshot
within a day; marked unavailable when the archive does not reach back that far). Also refreshes today's
end-of-day snapshots (data/rankings/teams|players/<date>.json) and keeps an append-only update log.

    python3 pipeline/movement.py
"""
import datetime as dt
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rank_archive as RA

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RD = os.path.join(ROOT, "data", "rankings")
LAST_T, LAST_P = os.path.join(RD, "_last_teams.json"), os.path.join(RD, "_last_players.json")
NOW = dt.datetime.now(dt.timezone.utc)


def j(p, d=None):
    try:
        return json.load(open(p))
    except Exception:
        return d


def team_now():
    d = json.load(open(os.path.join(ROOT, "data.json")))
    return {t["id"]: [t["rank0"], t["tar0"]] for t in d["teams"]}, d.get("asOf")


def players_now():
    P = json.load(open(os.path.join(ROOT, "players.json")))
    k = P["keys"]
    out = {}
    for r in P["rows"]:
        x = dict(zip(k, r))
        if x.get("rk"):
            out[x["pid"]] = [x["rk"], x["ptar"]]
    return out


def snap(kind, date):
    f = os.path.join(RD, kind, f"{date}.json")
    s = j(f)
    if not s:
        return None
    if kind == "teams":
        return {r[0]: [r[3], r[4]] for r in s["rows"]}
    ki = s["keys"]
    return {r[ki.index("pid")]: [r[ki.index("rank")], r[ki.index("ptar")]] for r in s["rows"]}


def back(kind, today, days, tol=1):
    for off in sorted(range(-tol, tol + 1), key=abs):
        d = (today - dt.timedelta(days=days + off)).isoformat()
        s = snap(kind, d)
        if s:
            return d, s
    return None, None


def diff(cur, base):
    if not base:
        return None
    out = {}
    for i, (r, v) in cur.items():
        if i in base and base[i][0]:
            out[i] = [base[i][0] - r, round((v or 0) - (base[i][1] or 0), 2)]     # +rank = moved up
    return out


def main():
    today = dt.date.fromisoformat(RA.ct_today())
    tnow, asof = team_now()
    pnow = players_now()
    lt, lp = j(LAST_T, {}), j(LAST_P, {})
    windows = {}
    for key, days in (("d1", 1), ("d7", 7), ("d30", 30)):
        dtm, ts = back("teams", today, days, tol=0 if days == 1 else 1)
        dpl, ps = back("players", today, days, tol=0 if days == 1 else 1)
        windows[key] = {"teams_vs": dtm, "players_vs": dpl, "teams": diff(tnow, ts), "players": diff(pnow, ps)}
    windows["last"] = {"teams_vs": lt.get("at"), "players_vs": lp.get("at"), "teams": diff(tnow, lt.get("ranks")), "players": diff(pnow, lp.get("ranks"))}
    log = j(os.path.join(RD, "updates.json"), {"updates": []})
    finals = sum(1 for f in os.listdir(os.path.join(ROOT, "data", "live", "games")) if f.endswith(".json")
                 and (j(os.path.join(ROOT, "data", "live", "games", f), {}) or {}).get("state") == "post") if os.path.isdir(os.path.join(ROOT, "data", "live", "games")) else None
    entry = {"at": NOW.isoformat(timespec="seconds"), "asOf": asof, "kind": os.environ.get("UPDATE_KIND", "scheduled"), "finals_in_feed": finals}
    log["updates"] = (log["updates"] + [entry])[-500:]
    out = {"updated": entry["at"], "asOf": asof, "previous_update": lt.get("at"), "windows": {
        k: {"vs": {"teams": v["teams_vs"], "players": v["players_vs"]}, "teams": v["teams"], "players": {pid: m for pid, m in (v["players"] or {}).items() if pnow[pid][0] <= 500} if v["players"] is not None else None}
        for k, v in windows.items()}}
    json.dump(out, open(os.path.join(RD, "movement.json"), "w"), separators=(",", ":"))
    json.dump(log, open(os.path.join(RD, "updates.json"), "w"), indent=0)
    # today's end-of-day snapshots (overwritten by each refresh; the last one of the day stands) and the "previous update" state
    RA.archive_teams(today.isoformat())
    try:
        RA.archive(today.isoformat())
    except Exception as e:
        print("player archive:", e)
    json.dump({"at": entry["at"], "ranks": tnow}, open(LAST_T, "w"), separators=(",", ":"))
    json.dump({"at": entry["at"], "ranks": pnow}, open(LAST_P, "w"), separators=(",", ":"))
    print("movement:", {k: (len(v["teams"]) if v["teams"] else None) for k, v in windows.items()})


if __name__ == "__main__":
    main()
