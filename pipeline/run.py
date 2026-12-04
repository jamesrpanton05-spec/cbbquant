#!/usr/bin/env python3
"""CBBQuant daily pipeline: acquire -> validate -> compute (tools/update.js, tools/players.js) -> validate -> write.

Usage (from the repository root):
  python3 pipeline/run.py                     # scheduled run (only proceeds at 5 AM Central unless --force)
  python3 pipeline/run.py --force             # run now
  python3 pipeline/run.py --scope players     # players only (after an upload or an injury edit)
  python3 pipeline/run.py --scope teams --teams-raw DIR --teams-source "TeamRankings (fallback)"   # secondary team source

Never overwrites data.json or players.json unless the new file passes every check. Writes status.json every run so the
site and the alerts can tell a fresh refresh from a rebuild on stale data."""
import argparse, csv, gzip, json, os, shutil, subprocess, sys, tempfile, traceback
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(__file__))
from lib import FetchError, ct_label, log, now_ct, read_json, season_for, write_json

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
P = lambda *a: os.path.join(ROOT, *a)
STALE_HOURS = 36


def iso(d=None):
    return (d or datetime.now(timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ")


def node(*args):
    r = subprocess.run(["node", *args], cwd=ROOT, capture_output=True, text=True, timeout=600)
    return r.returncode, (r.stdout + r.stderr).strip()


# ---------------- validation ----------------
def check(checks, name, ok, detail=""):
    checks.append({"name": name, "ok": bool(ok), "detail": detail})
    (log if ok else log)(f"{'PASS' if ok else 'FAIL'} {name}{': ' + detail if detail else ''}")
    return bool(ok)


def validate_team_raw(raw, checks):
    def rows(n):
        f = os.path.join(raw, n + ".csv")
        if not os.path.exists(f):
            return []
        with open(f) as fh:
            return list(csv.reader(fh))[1:]
    off, de, poss, sos = rows("off"), rows("def"), rows("poss"), rows("sos")
    names = [r[0] for r in off]
    ok = check(checks, "raw: teams with offense/defense/pace/schedule", min(len(off), len(de), len(poss), len(sos)) >= 340, f"{len(off)}/{len(de)}/{len(poss)}/{len(sos)}")
    ok &= check(checks, "raw: no duplicate teams", len(names) == len(set(names)), f"{len(names) - len(set(names))} duplicates")
    bad = [r[0] for r in off if not r[1] or not (0.6 < float(r[1]) < 1.6)]
    ok &= check(checks, "raw: efficiencies in a sane range", len(bad) <= 3, f"{len(bad)} out of range {bad[:5]}")
    return ok


def validate_team_out(new, prev, checks):
    t = new.get("teams", [])
    ok = check(checks, "teams: at least 340 rated", len(t) >= 340, str(len(t)))
    ids = [x["id"] for x in t]
    ok &= check(checks, "teams: unique ids", len(ids) == len(set(ids)))
    nums = all(isinstance(x.get(k), (int, float)) and x.get(k) == x.get(k) for x in t for k in ("adjO", "adjD", "adjT", "tar0"))
    ok &= check(checks, "teams: no missing or non-numeric ratings", nums)
    if prev and prev.get("teams"):
        pid = {x["id"]: x for x in prev["teams"]}
        common = [x for x in t if x["id"] in pid]
        ok &= check(checks, "teams: ids match yesterday's (no renamed teams)", len(common) >= 0.97 * min(len(t), len(pid)), f"{len(common)} of {len(pid)}")
        jumps = [x["name"] for x in common if abs(x["tar0"] - pid[x["id"]].get("tar0", x["tar0"])) > 20]
        ok &= check(checks, "teams: no implausible one-day rating swings", len(jumps) <= 8, f"{len(jumps)} teams moved >20 pts/100 {jumps[:5]}")
        gp = [x["name"] for x in common if (x["w"] + x["l"]) < (pid[x["id"]]["w"] + pid[x["id"]]["l"]) - 1]
        ok &= check(checks, "teams: games played never goes backwards", len(gp) <= 5, f"{len(gp)} {gp[:5]}")
    return ok


def validate_players(new, prev, checks):
    rows = [dict(zip(new["keys"], r)) for r in new["rows"]]
    ok = check(checks, "players: enough eligible players", new.get("eligible", 0) >= 1200, str(new.get("eligible")))
    pids = [r["pid"] for r in rows]
    ok &= check(checks, "players: no duplicate players", len(pids) == len(set(pids)), f"{len(pids) - len(set(pids))} duplicates")
    teams = {r["t"] for r in rows}
    ok &= check(checks, "players: rosters for nearly every team", len(teams) >= 340, f"{len(teams)} teams")
    if prev and prev.get("rows"):
        prow = {r[0]: dict(zip(prev["keys"], r)) for r in prev["rows"]}
        common = [r for r in rows if r["pid"] in prow]
        moved = [r["n"] for r in common if r["t"] != prow[r["pid"]]["t"]]
        ok &= check(checks, "players: team assignments stable", len(moved) <= max(15, .02 * len(common)), f"{len(moved)} changed {moved[:5]}")
        back = [r["n"] for r in common if (r.get("gp") or 0) < (prow[r["pid"]].get("gp") or 0) - 1]
        ok &= check(checks, "players: games played never goes backwards", len(back) <= 10, f"{len(back)} {back[:5]}")
        lost = len(prow) - len(common)
        ok &= check(checks, "players: no mass disappearance", lost <= .15 * len(prow), f"{lost} of {len(prow)} missing")
    return ok


# ---------------- snapshots ----------------
def snapshot_teams(data, day):
    d = P("snapshots", "teams"); os.makedirs(d, exist_ok=True)
    with gzip.open(os.path.join(d, f"{day}.csv.gz"), "wt", newline="") as f:
        w = csv.writer(f); w.writerow(["id", "rank", "tar", "adjO", "adjD", "adjT", "w", "l", "sos"])
        for t in sorted(data["teams"], key=lambda x: x["rank0"]):
            w.writerow([t["id"], t["rank0"], t["tar0"], t["adjO"], t["adjD"], t["adjT"], t["w"], t["l"], t["sos"]])


def snapshot_players(pj, day):
    d = P("snapshots", "players"); os.makedirs(d, exist_ok=True)
    K = pj["keys"]; keep = ["pid", "n", "t", "rk", "ptar", "bpm", "min", "usg", "ortg", "efg", "gp", "ppg"]
    with gzip.open(os.path.join(d, f"{day}.csv.gz"), "wt", newline="") as f:
        w = csv.writer(f); w.writerow(keep)
        for r in pj["rows"]:
            x = dict(zip(K, r))
            if x.get("rk"):
                w.writerow([x.get(k) for k in keep])


# ---------------- stages ----------------
def stage_teams(args, today, status, work):
    checks = []; st = {"status": "failed", "checks": checks}
    prev = read_json(P("data.json"))
    names = [t["name"] for t in (prev or {}).get("teams", [])]
    raw = os.path.join(work, "raw")
    try:
        if args.teams_raw:
            raw, st["source"] = args.teams_raw, args.teams_source or "manual raw tables"
        else:
            key = os.environ.get("CBBD_API_KEY", "")
            if not key:
                raise FetchError("CBBD_API_KEY secret is not set", auth=True)
            import teams_cbbd
            st["source"] = "CollegeBasketballData.com API"
            st["fetch"] = teams_cbbd.run(key, raw, names, today)
        if not validate_team_raw(raw, checks):
            raise FetchError("incoming team data failed validation")
        out = os.path.join(work, "data.json")
        prev_path = P("data.json") if prev else ""
        code, msg = node("tools/update.js", raw, "tools/profiles.json", out, ct_label(today), *( [prev_path] if prev_path else []))
        st["compute"] = msg[-600:]
        if code != 0:
            raise FetchError(f"update.js failed: {msg[-300:]}")
        new = read_json(out)
        if not validate_team_out(new, prev, checks):
            raise FetchError("computed team ratings failed validation")
        shutil.copy(out, P("data.json"))
        snapshot_teams(new, today.strftime("%Y-%m-%d"))
        st.update(status="fresh", lastSuccess=iso(), dataAsOf=new["asOf"], teams=len(new["teams"]), gamesToday=len(new.get("games", [])),
                  linesToday=sum(1 for g in new.get("games", []) if g.get("vs") is not None))
    except Exception as e:
        st["error"] = str(e) if isinstance(e, FetchError) else f"{type(e).__name__}: {e}"
        st["auth"] = bool(getattr(e, "auth", False))
        if not isinstance(e, FetchError):
            traceback.print_exc()
        old = (status.get("teams") or {})
        st.update(status="stale", lastSuccess=old.get("lastSuccess"), dataAsOf=(prev or {}).get("asOf"))
        log(f"TEAMS: kept the last valid data.json ({st['error']})")
    return st


def stage_players(args, today, status, work):
    checks = []; st = {"status": "failed", "checks": checks}
    prevj = read_json(P("players.json"))
    csvp, prevcsv = os.path.join(work, "players.csv"), os.path.join(work, "players-prev.csv")
    try:
        got = False
        if os.environ.get("CBD_USERNAME"):
            try:
                import players_cbbdata
                st["fetch"] = players_cbbdata.run(work, season_for(today))
                st["source"] = "cbbdata API (BartTorvik)"; got = True
            except FetchError as e:
                st["primaryError"] = str(e); st["auth"] = e.auth
                log(f"PLAYERS: primary source failed ({e})")
        else:
            st["primaryError"] = "CBD_USERNAME / CBD_PASSWORD secrets are not set"
        if not got and os.path.exists(P("raw", "players.csv")):
            shutil.copy(P("raw", "players.csv"), csvp)
            if os.path.exists(P("raw", "players-prev.csv")):
                shutil.copy(P("raw", "players-prev.csv"), prevcsv)
            st["source"] = "uploaded file raw/players.csv (secondary)"
            st["uploadedAt"] = subprocess.run(["git", "log", "-1", "--format=%cI", "--", "raw/players.csv"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
            got = True
        if not got:
            raise FetchError("no player source available")
        out = os.path.join(work, "players.json")
        code, msg = node("tools/players.js", csvp, "data.json", out, "tools/injuries.csv", *([prevcsv] if os.path.exists(prevcsv) else []))
        st["compute"] = msg[-400:]
        if code != 0:
            raise FetchError(f"players.js refused the data: {msg[-300:]}")
        new = read_json(out)
        if not validate_players(new, prevj, checks):
            raise FetchError("computed player rankings failed validation")
        shutil.copy(out, P("players.json"))
        fresh = st["source"].startswith("cbbdata")
        if fresh:
            snapshot_players(new, today.strftime("%Y-%m-%d"))
        old = status.get("players") or {}
        st.update(status="fresh" if fresh else "stale", eligible=new.get("eligible"), written=len(new["rows"]),
                  lastSuccess=iso() if fresh else old.get("lastSuccess"), rebuiltAt=iso())
        if not fresh:
            st["note"] = "Rebuilt from the last uploaded file; stats are as of that upload."
    except Exception as e:
        st["error"] = str(e) if isinstance(e, FetchError) else f"{type(e).__name__}: {e}"
        if not isinstance(e, FetchError):
            traceback.print_exc()
        old = status.get("players") or {}
        st.update(status="stale" if prevj else "failed", lastSuccess=old.get("lastSuccess"))
        log(f"PLAYERS: kept the last valid players.json ({st['error']})")
    return st


def report(status):
    L = [f"# CBBQuant data health — {status['generatedCT']}", "", f"**Overall: {status['overall'].upper()}**", ""]
    for k in ("teams", "players"):
        s = status.get(k) or {}
        L += [f"## {k.title()}: {s.get('status', 'not run')}", f"- Source: {s.get('source', '—')}", f"- Last successful fresh refresh: {s.get('lastSuccess') or 'never'}"]
        for x in ("dataAsOf", "teams", "gamesToday", "linesToday", "eligible", "written", "error", "primaryError", "note"):
            if s.get(x) not in (None, ""):
                L.append(f"- {x}: {s[x]}")
        if s.get("fetch"):
            L.append(f"- Fetch details: `{json.dumps(s['fetch'])[:900]}`")
        for c in s.get("checks", []):
            L.append(f"  - {'✅' if c['ok'] else '❌'} {c['name']} {('— ' + c['detail']) if c['detail'] else ''}")
        L.append("")
    if status.get("alerts"):
        L += ["## Alerts"] + [f"- {a}" for a in status["alerts"]]
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--scope", choices=["all", "teams", "players"], default="all")
    ap.add_argument("--teams-raw"); ap.add_argument("--teams-source")
    args = ap.parse_args()
    today = now_ct()
    status = read_json(P("status.json"), {}) or {}
    if not args.force:
        # Two UTC triggers (10:07 and 11:07) cover Central standard and daylight time. Run once, between 5 and 9 AM CT.
        done = (status.get("teams") or {}).get("status") == "fresh" and (status.get("teams") or {}).get("dataAsOf") == ct_label(today)
        if not (5 <= today.hour <= 8) or done:
            log(f"Scheduled trigger at {today:%H:%M} CT: {'already refreshed today' if done else 'outside the 5-9 AM window'}; nothing to do.")
            return 10
    new = {"generated": iso(), "generatedCT": today.strftime("%b %-d, %Y %-I:%M %p CT"), "pipeline": "github-actions" if os.environ.get("GITHUB_ACTIONS") else "local",
           "teams": status.get("teams"), "players": status.get("players")}
    with tempfile.TemporaryDirectory() as work:
        if args.scope in ("all", "teams"):
            new["teams"] = stage_teams(args, today, status, work)
        if args.scope in ("all", "players"):
            new["players"] = stage_players(args, today, status, work)
    alerts = []
    for k in ("teams", "players"):
        s = new.get(k) or {}
        if s.get("auth"):
            alerts.append(f"{k}: credentials rejected or missing — {s.get('error') or s.get('primaryError')}")
        if s.get("status") != "fresh":
            alerts.append(f"{k}: {s.get('status', 'not run')} — {s.get('error') or s.get('primaryError') or s.get('note') or ''}".strip())
        ls = s.get("lastSuccess")
        if ls and datetime.now(timezone.utc) - datetime.fromisoformat(ls.replace("Z", "+00:00")) > timedelta(hours=STALE_HOURS):
            alerts.append(f"{k}: data is more than {STALE_HOURS} hours old (last fresh refresh {ls})")
        elif not ls:
            alerts.append(f"{k}: no successful fresh refresh yet")
    new["alerts"] = sorted(set(alerts))
    new["overall"] = "ok" if all((new.get(k) or {}).get("status") == "fresh" for k in ("teams", "players")) else ("degraded" if any((new.get(k) or {}).get("status") in ("fresh", "stale") for k in ("teams", "players")) else "failed")
    write_json(P("status.json"), new, compact=False)
    md = report(new)
    os.makedirs(P("reports"), exist_ok=True)
    with open(P("reports", "health.md"), "w") as f:
        f.write(md + "\n")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
            f.write(md + "\n")
    log(f"OVERALL {new['overall']}; alerts: {new['alerts']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
