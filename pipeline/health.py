"""System health: stale data, failed sources, failing workflows -> data/health.json (internal dashboard at /health/).

Runs in the live-data job (every 15 min in game hours) and the daily job. Opens one GitHub issue (label `health`)
when something is red for 2 consecutive checks, and closes it when everything is green again.
"""
import datetime as dt
import json
import os
import subprocess
import sys
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CT = ZoneInfo("America/Chicago")
REPO = os.environ.get("GITHUB_REPOSITORY", "jamesrpanton05-spec/cbbquant")
NOW = dt.datetime.now(dt.timezone.utc)


def j(p):
    try:
        return json.load(open(os.path.join(ROOT, p)))
    except Exception:
        return None


def age_h(iso):
    try:
        t = dt.datetime.fromisoformat(iso.replace("Z", "+00:00"))
        if t.tzinfo is None:
            t = t.replace(tzinfo=dt.timezone.utc)
        return (NOW - t).total_seconds() / 3600
    except Exception:
        return None


def game_hours():
    h = NOW.astimezone(CT).hour
    return h >= 11 or h < 1


def check(rows, area, name, ok, detail, warn=False):
    rows.append({"area": area, "check": name, "status": "ok" if ok else ("warn" if warn else "fail"), "detail": detail})


def run():
    rows = []
    st = j("status.json") or {}
    for k in ("teams", "players"):
        s = st.get(k) or {}
        a = age_h(s.get("lastSuccess") or "")
        check(rows, "Data", f"{k} update", s.get("status") == "fresh" and a is not None and a < 30,
              f"{s.get('status')} · source {s.get('source')} · last success {a:.0f}h ago" if a is not None else f"{s.get('status')} · no success recorded")
        bad = [c["name"] for c in s.get("checks", []) if not c.get("ok")]
        check(rows, "Data", f"{k} validation checks", not bad, "all passed" if not bad else "; ".join(bad)[:300])
    sc = j("data/live/scores.json") or {}
    a = age_h(sc.get("fetched") or "")
    check(rows, "Live", "scoreboard snapshot", a is not None and (a < 1 or not game_hours()), f"{a:.1f}h old · {len(sc.get('games', []))} games" if a is not None else "missing",
          warn=not game_hours())
    cfg = j("data/live/config.json") or {}
    check(rows, "Live", "real-time proxy", bool(cfg.get("proxy")), cfg.get("proxy") or "not deployed (needs Cloudflare credentials); site uses delayed snapshots", warn=True)
    w = j("data/news/wire.json") or {}
    a = age_h(w.get("updated") or "")
    check(rows, "QuantWire", "headline ingest", a is not None and a < 3, f"updated {a:.1f}h ago · {len(w.get('items', []))} items" if a is not None else "missing", warn=not game_hours())
    for pub, msg in (w.get("sources") or {}).items():
        check(rows, "QuantWire", f"feed: {pub}", not str(msg).startswith("error"), msg, warn=True)
    o = j("data/news/originals.json") or {}
    a = age_h(o.get("updated") or "")
    check(rows, "QuantWire", "Data Desk", a is not None and a < 6, f"updated {a:.1f}h ago" if a is not None else "missing", warn=True)
    p = j("data/performance.json") or {}
    a = age_h(p.get("updated") or "")
    check(rows, "Model", "performance report", a is not None and a < 30, f"updated {a:.1f}h ago · {p.get('pending', '?')} pending · {p.get('no_final', 0)} without a final score" if a is not None else "missing")
    reg = j("data/sources.json") or {}
    bad = [x["name"] for x in reg.get("sources", []) if x["status"] == "prohibited" and x.get("use") not in ("Not used", "Not active (no key)")]
    check(rows, "Compliance", "no prohibited source in use", not bad, "ok" if not bad else ", ".join(bad))
    unc = [x["name"] for x in reg.get("sources", []) if x["status"] == "uncertain"]
    check(rows, "Compliance", "sources with uncertain permission", True, f"{len(unc)} listed for review before any commercial change", warn=True)
    au = j("reports/audit.json")
    if au is not None:
        for x in au:
            if x["level"] in ("fail", "warn"):
                check(rows, "Audit", x["area"], x["level"] != "fail", x["msg"][:300], warn=x["level"] == "warn")
    sm = os.path.join(ROOT, "sitemap.xml")
    if os.path.exists(sm):
        a = (NOW.timestamp() - os.path.getmtime(sm)) / 3600
        check(rows, "SEO", "sitemap", True, f"{open(sm).read().count('<url>')} URLs")
    # GitHub Actions: latest run of each workflow
    try:
        out = subprocess.run(["gh", "api", f"repos/{REPO}/actions/runs?per_page=100", "--jq",
                              '[.workflow_runs[]|{n:.name,c:.conclusion,s:.status,t:.created_at,u:.html_url}]'], capture_output=True, text=True, timeout=60)
        runs = json.loads(out.stdout or "[]")
        latest = {}
        for r in runs:
            latest.setdefault(r["n"], r)
        for n, r in sorted(latest.items()):
            if r["s"] != "completed":
                continue
            check(rows, "Workflows", n, r["c"] in ("success", "skipped"), f"{r['c']} · {r['t']} · {r['u']}", warn=r["c"] == "cancelled")
    except Exception as e:
        check(rows, "Workflows", "GitHub API", False, str(e)[:200], warn=True)
    fails = [r for r in rows if r["status"] == "fail"]
    out = {"checked": NOW.isoformat(timespec="minutes"), "overall": "fail" if fails else ("warn" if any(r["status"] == "warn" for r in rows) else "ok"),
           "rows": rows}
    prev = j("data/health.json") or {}
    out["fail_streak"] = (prev.get("fail_streak", 0) + 1) if fails else 0
    json.dump(out, open(os.path.join(ROOT, "data", "health.json"), "w"), indent=0)
    alert(out, fails)
    return out


def alert(out, fails):
    if not os.environ.get("GH_TOKEN"):
        return
    q = subprocess.run(["gh", "issue", "list", "-R", REPO, "--label", "health", "--state", "open", "--json", "number"], capture_output=True, text=True)
    open_ = json.loads(q.stdout or "[]")
    if fails and out["fail_streak"] >= 2 and not open_:
        body = "Health check failing twice in a row:\n\n" + "\n".join(f"- **{r['area']} · {r['check']}**: {r['detail']}" for r in fails) + \
               "\n\nDashboard: https://cbbquant.com/health/ (closes automatically when green)."
        subprocess.run(["gh", "label", "create", "health", "-R", REPO, "--color", "B60205", "--force"], capture_output=True)
        subprocess.run(["gh", "issue", "create", "-R", REPO, "--title", "CBBQuant health check failing", "--label", "health", "--body", body], capture_output=True)
    if not fails and open_:
        for i in open_:
            subprocess.run(["gh", "issue", "close", str(i["number"]), "-R", REPO, "--comment", "All checks green again."], capture_output=True)


if __name__ == "__main__":
    o = run()
    print(o["overall"], sum(r["status"] == "fail" for r in o["rows"]), "fail /", len(o["rows"]))
    for r in o["rows"]:
        if r["status"] != "ok":
            print(" ", r["status"], r["area"], r["check"], "-", r["detail"][:120])
