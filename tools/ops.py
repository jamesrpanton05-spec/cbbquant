"""CBBQuant operations: freshness gate, watchdog (auto-recovery), morning health check, daily audit.

    python3 tools/ops.py plan-gate            # should daily content be planned now? (fresh slate + not done yet)
    python3 tools/ops.py watchdog             # retry failed jobs, revive stalled schedulers, escalate what can't recover
    python3 tools/ops.py health [--recover]   # morning check: site, rankings, projections, graphics, social queue, cadence
    python3 tools/ops.py audit [--date D]     # end-of-day report: published / failed / recovered / still scheduled

Everything that cannot be fixed automatically becomes ONE GitHub issue labelled needs-attention (deduplicated by
title, auto-closed when the condition clears). GitHub emails the repo owner on every new issue.
"""
import argparse, datetime as dt, glob, json, os, subprocess, sys, urllib.request
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CT, UTC = ZoneInfo("America/Chicago"), dt.timezone.utc
REPO = os.environ.get("GITHUB_REPOSITORY", "jamesrpanton05-spec/cbbquant")
SITE = "https://cbbquant.com"
WATCH = ["daily.yml", "daily-content.yml", "publish-scheduler.yml", "deploy.yml", "postgame.yml", "live-data.yml",
         "ratings-live.yml", "studio.yml", "events.yml", "player-rankings-graphic.yml", "weekly-series.yml"]
MAX_ATTEMPTS = 3


def now():
    return dt.datetime.now(UTC)


def today_ct(t=None):
    return (t or now()).astimezone(CT).date().isoformat()


def gh(*args, data=None):
    """gh api wrapper; returns parsed JSON or None."""
    cmd = ["gh", "api", *args]
    r = subprocess.run(cmd, capture_output=True, text=True, input=data)
    if r.returncode != 0:
        print(f"gh {' '.join(args)[:120]} failed: {r.stderr.strip()[:200]}")
        return None
    try:
        return json.loads(r.stdout) if r.stdout.strip() else {}
    except ValueError:
        return r.stdout


def issue(title, body, label="needs-attention", close=False):
    """Open (or update) one issue per title; close=True closes it when the condition has cleared."""
    found = gh(f"repos/{REPO}/issues?state=open&labels={label}&per_page=100") or []
    cur = next((i for i in found if i.get("title") == title), None)
    if close:
        if cur:
            gh("-X", "PATCH", f"repos/{REPO}/issues/{cur['number']}", "-f", "state=closed")
            gh("-X", "POST", f"repos/{REPO}/issues/{cur['number']}/comments", "-f", "body=Resolved automatically.")
        return
    if cur:
        gh("-X", "POST", f"repos/{REPO}/issues/{cur['number']}/comments", "-f", f"body={body}")
    else:
        gh("-X", "POST", f"repos/{REPO}/issues", "-f", f"title={title}", "-f", f"body={body}", "-f", f"labels[]={label}")


def oplog(event):
    os.makedirs(os.path.join(ROOT, "reports", "ops"), exist_ok=True)
    event = {"at": now().isoformat(timespec="seconds"), **event}
    with open(os.path.join(ROOT, "reports", "ops", f"{today_ct()}.jsonl"), "a") as f:
        f.write(json.dumps(event) + "\n")
    print(json.dumps(event))


# ------------------------------------------------------------------ freshness
def data_date(d=None):
    d = d or json.load(open(os.path.join(ROOT, "data.json")))
    try:
        return dt.datetime.strptime(str(d.get("asOf", "")).strip(), "%b %d, %Y").date().isoformat()
    except ValueError:
        return None


def plan_done(date):
    return os.path.exists(os.path.join(ROOT, "data", "plan_done", f"{date}.json"))


def scheduled_games(date):
    """D-I vs D-I games on the schedule for a CT date (data/schedules.json), or None if the schedule can't be read.
    Games against non-D-I opponents are left out: the model has no rating for those teams, so they are never projected."""
    try:
        sch = json.load(open(os.path.join(ROOT, "data", "schedules.json")))["teams"]
    except Exception:
        return None
    ids = set()
    for lst in sch.values():
        for g in lst:
            try:
                if g.get("opp") and dt.datetime.fromisoformat(g["date"].replace("Z", "+00:00")).astimezone(CT).date().isoformat() == date:
                    ids.add(g["eid"])
            except Exception:
                pass
    return len(ids)


def offseason(date):
    """Apr 9 - Oct 31: no live slate is expected; content runs in evergreen mode."""
    d = dt.date.fromisoformat(date)
    return (d.month == 4 and d.day >= 9) or 5 <= d.month <= 10


def plan_gate(event="schedule"):
    """run=true only when today's slate is fresh and today's plan has not been made. Stale past 10:30 CT -> alert.
    Safeguard (Dec 24 2026): on days with no scheduled games (holidays, offseason) a stale data file is expected, so
    the plan runs in evergreen mode (editorial only, no picks) instead of blocking and alerting."""
    date = today_ct()
    if event == "workflow_dispatch":
        return {"run": True, "date": date, "why": "manual", "mode": "full"}
    if plan_done(date):
        return {"run": False, "date": date, "why": "already planned", "mode": "none"}
    dd = data_date()
    if dd != date:
        t = now().astimezone(CT)
        n = scheduled_games(date)
        if offseason(date) or (n == 0 and t.hour * 60 + t.minute >= 9 * 60):
            issue(f"Daily content blocked: stale data ({date})", "", close=True)
            return {"run": True, "date": date, "mode": "evergreen",
                    "why": f"evergreen mode: {'offseason' if offseason(date) else 'no games scheduled today'}; data.json is for {dd}"}
        why = f"stale slate: data.json is for {dd}, today is {date}; retrying every 15 minutes"
        if t.hour * 60 + t.minute >= 10 * 60 + 30:
            issue(f"Daily content blocked: stale data ({date})",
                  f"{why}.\nThe morning data update has not produced today's slate by {t.strftime('%-I:%M %p')} CT. "
                  "Check the 'Daily data pipeline' workflow. Planning resumes automatically as soon as fresh data lands.")
        return {"run": False, "date": date, "why": why, "mode": "none"}
    issue(f"Daily content blocked: stale data ({date})", "", close=True)
    return {"run": True, "date": date, "why": "fresh slate", "mode": "full"}


def mark_planned(date, summary):
    os.makedirs(os.path.join(ROOT, "data", "plan_done"), exist_ok=True)
    json.dump({"date": date, "at": now().isoformat(timespec="seconds"), **summary},
              open(os.path.join(ROOT, "data", "plan_done", f"{date}.json"), "w"), indent=1)


# ------------------------------------------------------------------ watchdog
def failed_steps(run_id):
    jobs = (gh(f"repos/{REPO}/actions/runs/{run_id}/jobs") or {}).get("jobs", [])
    out = []
    for j in jobs:
        if j.get("conclusion") != "failure":
            continue
        steps = [s["name"] for s in j.get("steps", []) if s.get("conclusion") == "failure"]
        log = gh(f"repos/{REPO}/actions/jobs/{j['id']}/logs")
        ll = [l[29:] for l in (log or "").splitlines() if l.strip()]
        hit = [i for i, l in enumerate(ll) if any(k in l for k in ("##[error]", "FAIL", "Traceback", "Error:", "error:"))]
        ctx = ll[max(0, hit[0] - 6):hit[0] + 6] if hit else ll[-10:]      # the lines around the first failure
        out.append({"job": j["name"], "steps": steps, "evidence": ctx[-12:]})
    return out


def escalated(run_id):
    """True if this failed run was already reported (today's or yesterday's ops log)."""
    for k in (0, 1):
        try:
            for line in open(os.path.join(ROOT, "reports", "ops", f"{today_ct(now() - dt.timedelta(days=k))}.jsonl")):
                e = json.loads(line)
                if e.get("action") == "escalate" and e.get("run") == run_id:
                    return True
        except (OSError, ValueError):
            pass
    return False


def watchdog(dry=False):
    acts = []
    for wf in WATCH:
        runs = (gh(f"repos/{REPO}/actions/workflows/{wf}/runs?per_page=6") or {}).get("workflow_runs", [])
        done = [r for r in runs if r.get("status") == "completed" and r.get("conclusion") not in ("skipped", "cancelled")]
        if not done:
            continue
        last = done[0]
        title = f"Workflow failing: {wf}"
        if last["conclusion"] == "success":
            if not dry:
                issue(title, "", close=True)
            continue
        age = (now() - dt.datetime.fromisoformat(last["created_at"].replace("Z", "+00:00"))).total_seconds() / 3600
        if age > 8:
            continue
        diag = failed_steps(last["id"])
        if last.get("run_attempt", 1) < MAX_ATTEMPTS:
            acts.append({"action": "rerun", "workflow": wf, "run": last["id"], "attempt": last.get("run_attempt", 1) + 1, "diagnosis": diag})
            if not dry:
                gh("-X", "POST", f"repos/{REPO}/actions/runs/{last['id']}/rerun-failed-jobs")
        else:
            body = (f"{wf} failed {last.get('run_attempt')} times; automatic retries are exhausted.\n\nRun: {last['html_url']}\n\n"
                    + "\n".join(f"- **{d['job']}** failed at {', '.join(d['steps'])}\n```\n" + "\n".join(d["evidence"]) + "\n```" for d in diag))
            if escalated(last["id"]):                  # one message per failed run, not one every pass
                continue
            acts.append({"action": "escalate", "workflow": wf, "run": last["id"], "diagnosis": diag})
            if not dry:
                issue(title, body)
    # liveness: the publisher must run every 20 minutes while we publish (13:00-07:00 UTC)
    h = now().hour
    if h >= 13 or h < 7:
        runs = (gh(f"repos/{REPO}/actions/workflows/publish-scheduler.yml/runs?per_page=3") or {}).get("workflow_runs", [])
        live = any(r["status"] in ("in_progress", "queued", "pending", "waiting") for r in runs)
        if runs and not live:
            # each run loops ~50 min, so nothing running or queued means the loop died or cron starts were dropped
            age = (now() - dt.datetime.fromisoformat(runs[0]["updated_at"].replace("Z", "+00:00"))).total_seconds() / 60
            if age > 6:
                acts.append({"action": "dispatch", "workflow": "publish-scheduler.yml", "why": f"no run for {age:.0f} min"})
                if not dry:
                    gh("-X", "POST", f"repos/{REPO}/actions/workflows/publish-scheduler.yml/dispatches", "-f", "ref=main")
    # liveness: today's plan must exist by 9:30 CT
    t = now().astimezone(CT)
    if t.hour * 60 + t.minute >= 9 * 60 + 30 and not plan_done(today_ct()):
        acts.append({"action": "dispatch", "workflow": "daily-content.yml", "why": "no plan by 9:30 CT"})
        if not dry:
            gh("-X", "POST", f"repos/{REPO}/actions/workflows/daily-content.yml/dispatches", "-f", "ref=main")
        if t.hour >= 11 and not dry:
            issue(f"No daily content plan ({today_ct()})", f"Today's posts were not planned by {t.strftime('%-I:%M %p')} CT "
                  "despite automatic retries. Check the Daily content workflow.")
    for a in acts:
        if not dry:
            oplog(a)
    return acts


# ------------------------------------------------------------------ health
def http_ok(url, timeout=20):
    try:
        req = urllib.request.Request(url, method="GET", headers={"User-Agent": "cbbquant-health"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status == 200, r.read() if url.endswith(".json") else b""
    except Exception as e:
        return False, str(e).encode()


def posts_today(date):
    out = []
    for mp in sorted(glob.glob(os.path.join(ROOT, "social", "posts", date, "*", "post.json"))):
        try:
            out.append((mp, json.load(open(mp))))
        except Exception:
            pass
    return out


def published(date=None):
    try:
        led = json.load(open(os.path.join(ROOT, "social", "posts", "published.json")))
    except Exception:
        return []
    if date is None:
        return led
    return [x for x in led if x.get("published_at") and dt.datetime.fromisoformat(x["published_at"]).astimezone(CT).date().isoformat() == date]


def cadence_report(date):
    cfg = (json.load(open(os.path.join(ROOT, "social", "config.json"))).get("cadence") or {})
    led = published()
    d0 = dt.date.fromisoformat(date)
    out = []
    for series, rule in cfg.items():
        if series.startswith("_"):
            continue
        names = {series, *rule.get("aliases", [])}
        last = max((dt.datetime.fromisoformat(x["published_at"]).astimezone(CT).date() for x in led
                    if x.get("series") in names and x.get("published_at")), default=None)
        sched = any(m.get("series") in names and m.get("status") == "scheduled" for _, m in posts_today(date))
        gap = (d0 - last).days if last else None
        due = rule.get("max_gap_days")
        if rule.get("weekday") is not None:            # fixed weekday: late only if its latest slot passed without a post
            slot = d0 - dt.timedelta(days=(d0.weekday() - rule["weekday"]) % 7)
            late = slot.isoformat() >= rule.get("since", "") and (last is None or last < slot) and not sched
        elif rule.get("game_days") and last:           # needs games: quiet days do not count towards the gap
            counts = [scheduled_games((last + dt.timedelta(days=k)).isoformat()) for k in range(1, gap + 1)]
            gap = sum(1 for n in counts if n is None or n > 0)
            late = due is not None and gap > due and counts[-1:] != [0] and not sched
        else:
            late = due is not None and (gap is None or gap > due) and not sched
        out.append({"series": series, "last": last.isoformat() if last else None, "days_since": gap, "max_gap_days": due,
                    "scheduled_today": sched, "overdue": late, "built": rule.get("built", True)})
    return out


def lost_posts(date):
    """Yesterday's posts that never went out. One dropped post is routine; a technical cause that hit two or more, or a
    day with plans and nothing published, is not (Dec 19-22 2026 published nothing and no check said so)."""
    P = [m for _, m in posts_today(date)]
    out = [m for m in P if m.get("status") not in ("published", "skipped")]
    why = lambda m: str(m.get("review_reason") or m.get("hold_reason") or m.get("skip_reason") or m.get("last_wait") or m.get("last_error") or "no reason recorded")
    tech = [m for m in out if any(k in why(m) for k in ("re-render failed", "No module", "deploy pending", "unreachable", "publisher was not running", "no reason recorded"))
            or m.get("status") in ("failed", "missed")]
    none = bool(P) and not any(m.get("status") == "published" for m in P)
    return {"alarm": none or len(tech) >= 2, "detail": f"{len(P) - len(out)}/{len(P)} of {date}'s posts went out or were skipped on purpose"
            + ("; lost: " + "; ".join(f"{m['id'].split('/')[-1]} ({why(m)[:90]})" for m in out[:6]) if out else "")}


def health(recover=False):
    date = today_ct()
    R = {"date": date, "at": now().isoformat(timespec="seconds"), "checks": []}
    def chk(name, ok, detail, fix=None):
        R["checks"].append({"check": name, "ok": bool(ok), "detail": detail, **({"recovery": fix} if fix else {})})
    ok, body = http_ok(f"{SITE}/data.json")
    live = data_date(json.loads(body)) if ok else None
    chk("website", live == date, f"cbbquant.com/data.json asOf {live or 'unreachable'}",
        "dispatch deploy.yml" if live != date else None)
    if recover and live != date:
        gh("-X", "POST", f"repos/{REPO}/actions/workflows/deploy.yml/dispatches", "-f", "ref=main")
    d = json.load(open(os.path.join(ROOT, "data.json")))
    chk("data", data_date(d) == date, f"repo data.json asOf {data_date(d)}")
    chk("rankings", os.path.exists(os.path.join(ROOT, "data", "rankings", "teams", f"{date}.json")), f"data/rankings/teams/{date}.json")
    games = d.get("games", [])
    proj = sum(1 for g in games if g.get("m") is not None and g.get("wp") is not None)
    exp = scheduled_games(date)
    if exp == 0 and not games:
        chk("projections", True, "no D-I vs D-I games today")
    else:                                              # compared with the independent schedule file, so a lost slate shows up
        chk("projections", bool(games) and proj == len(games) and (exp is None or len(games) >= .9 * exp),
            f"{proj}/{len(games)} games projected; {'?' if exp is None else exp} D-I games on the schedule")
    try:
        L = json.load(open(os.path.join(ROOT, "data", "predictions", "log.json")))["games"]
        logged = sum(1 for k, v in L.items() if k.startswith(date) and v.get("pregame"))
    except Exception:
        logged = 0
    chk("prediction_log", logged >= len(games), f"{logged}/{len(games)} recorded before tipoff (append-only)")
    P = posts_today(date)
    chk("plan", plan_done(date) and P, f"plan marker {'present' if plan_done(date) else 'missing'}; {len(P)} posts packaged",
        "dispatch daily-content.yml" if not plan_done(date) else None)
    if recover and not plan_done(date):
        gh("-X", "POST", f"repos/{REPO}/actions/workflows/daily-content.yml/dispatches", "-f", "ref=main")
    bad_img, qa_bad, served_bad = [], [], []
    for mp, m in P:
        pkg = os.path.dirname(mp)
        for n in m.get("slides", []):
            if not os.path.exists(os.path.join(pkg, n)):
                bad_img.append(f"{m['id']}/{n}")
        if not (m.get("visual_qa") or {}).get("ok", True):
            qa_bad.append(m["id"])
        if any("qa unavailable" in w for w in (m.get("visual_qa") or {}).get("warnings", [])):
            qa_bad.append(m["id"] + " (QA did not run)")
        if m.get("status") == "scheduled" and m.get("slides"):
            ok_, _ = http_ok(f"{SITE}/social/posts/{m['id']}/{m['slides'][0]}")
            if not ok_:
                served_bad.append(m["id"])
    chk("graphics", not bad_img and not qa_bad, f"missing {bad_img or 'none'}; QA problems {qa_bad or 'none'}")
    chk("graphics_served", not served_bad, f"not yet live on the site: {served_bad or 'none'}")
    states = {}
    for _, m in P:
        states.setdefault(m.get("status", "?"), []).append(m["id"].split("/")[-1])
    chk("social_queue", not any(s in states for s in ("failed", "missed")), json.dumps(states))
    cad = cadence_report(date)
    overdue = [c["series"] for c in cad if c["overdue"] and c["built"]]
    chk("series_cadence", not overdue, f"overdue: {overdue or 'none'}")
    R["cadence"] = cad
    lost = lost_posts((dt.date.fromisoformat(date) - dt.timedelta(days=1)).isoformat())
    chk("yesterday", not lost["alarm"], lost["detail"])
    R["ok"] = all(c["ok"] for c in R["checks"])
    os.makedirs(os.path.join(ROOT, "reports", "health"), exist_ok=True)
    json.dump(R, open(os.path.join(ROOT, "reports", "health", f"{date}.json"), "w"), indent=1)
    return R


# ------------------------------------------------------------------ audit
def audit(date=None):
    date = date or today_ct()
    lines = [f"# CBBQuant daily audit: {date}", ""]
    pub = published(date)
    lines += [f"## Published ({len(pub)})"] + [f"- {x.get('series')}: `{x['id'].split('/')[-1]}` at "
              f"{dt.datetime.fromisoformat(x['published_at']).astimezone(CT).strftime('%-I:%M %p')} CT {x.get('permalink', '')}" for x in pub] + [""]
    P = posts_today(date)
    pubids = {x["id"] for x in published()}
    failed = [(m["id"], m.get("status"), m.get("hold_reason") or m.get("review_reason") or m.get("last_error") or m.get("skip_reason"))
              for _, m in P if m["id"] not in pubids and m.get("status") in ("held", "failed", "missed", "stale", "skipped")]
    lines += [f"## Not published ({len(failed)})"] + [f"- `{i.split('/')[-1]}`: {s} ({(r or '')[:160]})" for i, s, r in failed] + [""]
    tmr = (dt.date.fromisoformat(date) + dt.timedelta(days=1)).isoformat()
    remaining = [(m["id"], m.get("publish_at")) for d_ in (date, tmr) for _, m in posts_today(d_)
                 if m["id"] not in pubids and m.get("status") == "scheduled" and m.get("publish_at") and dt.datetime.fromisoformat(m["publish_at"]) > now()]
    lines += [f"## Still scheduled ({len(remaining)})"] + [f"- `{i}` at {dt.datetime.fromisoformat(t).astimezone(CT).strftime('%a %-I:%M %p')} CT" for i, t in sorted(remaining, key=lambda x: x[1])] + [""]
    ops = []
    try:
        ops = [json.loads(l) for l in open(os.path.join(ROOT, "reports", "ops", f"{date}.jsonl"))]
    except Exception:
        pass
    rec = [o for o in ops if o.get("action") in ("rerun", "dispatch")]
    esc = [o for o in ops if o.get("action") == "escalate"]
    lines += [f"## Automatic recoveries ({len(rec)})"] + [f"- {o['action']} {o['workflow']} ({o.get('why') or 'failed run ' + str(o.get('run'))})" for o in rec] + [""]
    lines += [f"## Escalated to you ({len(esc)})"] + [f"- {o['workflow']} (run {o.get('run')})" for o in esc] + [""]
    runs = []
    for wf in WATCH:
        for r in (gh(f"repos/{REPO}/actions/workflows/{wf}/runs?per_page=30") or {}).get("workflow_runs", []):
            if dt.datetime.fromisoformat(r["created_at"].replace("Z", "+00:00")).astimezone(CT).date().isoformat() == date:
                runs.append((wf, r.get("conclusion")))
    fails = sorted({wf for wf, c in runs if c == "failure"})
    lines += [f"## Workflow runs: {len(runs)} ({sum(c == 'success' for _, c in runs)} ok, {sum(c == 'failure' for _, c in runs)} failed)"]
    lines += [f"- failures in: {', '.join(fails)}" if fails else "- no failures"] + [""]
    try:
        L = json.load(open(os.path.join(ROOT, "data", "predictions", "log.json")))["games"]
        day = [v for k, v in L.items() if k.startswith(date)]
        graded = [v for v in day if v.get("result")]
        lines += [f"## Projections: {len(day)} recorded, {len(graded)} graded (all kept, wins and losses)", ""]
    except Exception:
        pass
    try:
        H = json.load(open(os.path.join(ROOT, "reports", "health", f"{date}.json")))
        lines += [f"## Morning health check: {'PASS' if H['ok'] else 'FAIL'}"] + [f"- {c['check']}: {c['detail'][:140]}" for c in H["checks"] if not c["ok"]] + [""]
    except Exception:
        pass
    md = "\n".join(lines)
    os.makedirs(os.path.join(ROOT, "reports", "audit"), exist_ok=True)
    open(os.path.join(ROOT, "reports", "audit", f"{date}.md"), "w").write(md)
    return md


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    g = sp.add_parser("plan-gate"); g.add_argument("--event", default="schedule")
    m = sp.add_parser("mark-planned"); m.add_argument("--date", required=True)
    w = sp.add_parser("watchdog"); w.add_argument("--dry-run", action="store_true")
    h = sp.add_parser("health"); h.add_argument("--recover", action="store_true"); h.add_argument("--notify", action="store_true")
    a = sp.add_parser("audit"); a.add_argument("--date"); a.add_argument("--notify", action="store_true")
    x = ap.parse_args()
    if x.cmd == "plan-gate":
        r = plan_gate(x.event); print(json.dumps(r))
        if os.environ.get("GITHUB_OUTPUT"):
            open(os.environ["GITHUB_OUTPUT"], "a").write(f"run={'true' if r['run'] else 'false'}\ndate={r['date']}\nmode={r.get('mode', 'full')}\n")
    elif x.cmd == "mark-planned":
        P = posts_today(x.date)
        mark_planned(x.date, {"posts": [m["id"] for _, m in P]})
    elif x.cmd == "watchdog":
        print(json.dumps(watchdog(x.dry_run), indent=1)[:4000])
    elif x.cmd == "health":
        R = health(x.recover)
        for c in R["checks"]:
            print(("OK  " if c["ok"] else "FAIL"), c["check"], "-", c["detail"][:200])
        t = f"Morning health check failed ({R['date']})"
        if x.notify:
            if R["ok"]:
                for i in gh(f"repos/{REPO}/issues?state=open&labels=needs-attention&per_page=100") or []:
                    if i.get("title", "").startswith("Morning health check failed"):      # earlier days' alerts too
                        issue(i["title"], "", close=True)
            else:
                issue(t, "\n".join(f"- **{c['check']}**: {c['detail']}" + (f" (auto-recovery: {c['recovery']})" if c.get("recovery") else "")
                                   for c in R["checks"] if not c["ok"]))
    elif x.cmd == "audit":
        md = audit(x.date); print(md)
        if x.notify:
            prev = gh(f"repos/{REPO}/issues?state=open&labels=daily-audit&per_page=20") or []
            for i in prev:
                gh("-X", "PATCH", f"repos/{REPO}/issues/{i['number']}", "-f", "state=closed")
            gh("-X", "POST", f"repos/{REPO}/issues", "-f", f"title=Daily audit: {x.date or today_ct()}", "-f", f"body={md}", "-f", "labels[]=daily-audit")
