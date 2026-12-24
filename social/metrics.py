#!/usr/bin/env python3
"""Instagram health, performance tracking and the weekly report for CBBQuant.

  python3 social/metrics.py health            token validity/expiry; prints an alert (exit 3) at 14 / 7 / 1 days left
  python3 social/metrics.py collect           snapshot likes/comments (+ reach/views/saves/shares when Meta allows) for
                                              every published post, plus the follower count
  python3 social/metrics.py audit [--days 7]  did every scheduled post go out on time? (published / skipped / held / missed)
  python3 social/metrics.py report [--end D]  weekly markdown report -> social/reports/<week>.md, and refreshes
                                              social/insights.json (series weights + best posting hours) used by the planner

Only numbers Meta returns are reported. Metrics the token isn't allowed to read are listed as unavailable, never guessed.
"""
import argparse, datetime as dt, glob, json, os, statistics, sys, time
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import instagram as IG

CT, UTC = ZoneInfo("America/Chicago"), dt.timezone.utc
MDIR = os.path.join(HERE, "metrics")
STATE = os.path.join(HERE, "state.json")
INSIGHTS = os.path.join(HERE, "insights.json")
REPORTS = os.path.join(HERE, "reports")
THRESHOLDS = (14, 7, 1)
MEDIA_METRICS = ("reach", "views", "saved", "shares", "total_interactions", "follows", "profile_visits")


def jload(p, default):
    try:
        return json.load(open(p))
    except Exception:
        return default


def jsave(p, obj):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    json.dump(obj, open(p, "w"), indent=1, sort_keys=True)


def now():
    return dt.datetime.now(UTC)


# ------------------------------------------------------------------ token health
def health():
    st = jload(STATE, {})
    t = IG.token_status()
    out = {"token": t, "alert": None}
    if not t.get("ok"):
        out["alert"] = ("Instagram token problem",
                        f"Publishing can't authenticate with Instagram: **{t.get('error')}**\n\n"
                        "Generate a new token (Meta app → Instagram API → API setup → Generate token) and replace the "
                        "`IG_ACCESS_TOKEN` secret: https://github.com/jamesrpanton05-spec/cbbquant/settings/secrets/actions\n\n"
                        "Posts stay scheduled; stale pregame posts are skipped, not posted late.")
        return out
    days = t.get("expires_in_days")
    tk = st.setdefault("token", {})
    if days is None:
        tk.update({"never_expires": True, "checked": now().isoformat()})
        jsave(STATE, st)
        return out
    exp_date = (now() + dt.timedelta(days=days)).date().isoformat()
    if tk.get("expires_on") != exp_date:          # new token or new expiry: reset which reminders were sent
        tk.update({"expires_on": exp_date, "alerted": []})
    due = [th for th in THRESHOLDS if days <= th and th not in tk.get("alerted", [])]
    if due:
        th = min(due)
        tk["alerted"] = sorted(set(tk.get("alerted", []) + [x for x in THRESHOLDS if x >= th]))
        which = "data access" if t.get("data_access_expires_in_days") == days and t.get("token_expires_in_days") != days else "access token"
        out["alert"] = (f"Instagram token expires in {max(days, 0):.0f} day{'s' if round(days) != 1 else ''}",
                        f"The Instagram {which} for @cbbquant expires on **{exp_date}** ({days:.1f} days).\n\n"
                        "To keep auto-publishing running, generate a fresh token (Meta app → Instagram API → API setup with "
                        "Unified login → Generate token) and replace the `IG_ACCESS_TOKEN` secret here: "
                        "https://github.com/jamesrpanton05-spec/cbbquant/settings/secrets/actions\n\n"
                        f"Reminders go out at {', '.join(str(x) for x in THRESHOLDS)} days before expiry.")
    tk["checked"] = now().isoformat(); tk["days_left"] = days
    jsave(STATE, st)
    return out


# ------------------------------------------------------------------ collection
def media_metrics(tok, mid, st):
    r = IG.call("GET", mid, {"fields": "like_count,comments_count,timestamp,media_type", "access_token": tok})
    row = {"likes": r.get("like_count"), "comments": r.get("comments_count")}
    unsupported = set(st.setdefault("unsupported_metrics", []))
    for m in MEDIA_METRICS:
        if m in unsupported:
            continue
        try:
            d = IG.call("GET", f"{mid}/insights", {"metric": m, "access_token": tok}, tries=1).get("data", [])
            if d:
                row[m] = (d[0].get("values") or [{}])[0].get("value", d[0].get("total_value", {}).get("value"))
        except Exception as e:
            msg = str(e)
            if "permission" in msg.lower() or "(#10)" in msg or "(#200)" in msg or "does not support" in msg or "invalid" in msg.lower():
                unsupported.add(m)
    if row.get("reach") is not None and "reach_non_follower" not in unsupported:
        # non-follower reach (growth): Meta's follow_type breakdown, recorded only when Meta returns it
        try:
            d = IG.call("GET", f"{mid}/insights", {"metric": "reach", "breakdown": "follow_type", "metric_type": "total_value", "access_token": tok}, tries=1).get("data", [])
            for b in ((d[0].get("total_value") or {}).get("breakdowns") or [{}])[0].get("results", []) if d else []:
                if "NON_FOLLOWER" in (b.get("dimension_values") or []):
                    row["reach_non_follower"] = b.get("value")
        except Exception:
            unsupported.add("reach_non_follower")
    st["unsupported_metrics"] = sorted(unsupported)
    return row


def collect():
    tok = os.environ.get("IG_ACCESS_TOKEN")
    if not tok:
        return {"ok": False, "error": "IG_ACCESS_TOKEN not set"}
    st = jload(STATE, {})
    uid = IG.ig_user_id(tok)
    today = now().astimezone(CT).date().isoformat()
    fol = jload(os.path.join(MDIR, "followers.json"), {})
    try:
        u = IG.call("GET", uid, {"fields": "followers_count,media_count", "access_token": tok})
        fol[today] = {"followers": u.get("followers_count"), "media": u.get("media_count")}
    except Exception as e:
        print(f"followers: {e}", file=sys.stderr)
    jsave(os.path.join(MDIR, "followers.json"), fol)
    med = jload(os.path.join(MDIR, "media.json"), {})
    n = 0
    for rec in IG.ledger():
        mid = rec.get("ig_media_id")
        if not mid:
            continue
        pub = dt.datetime.fromisoformat(rec["published_at"].replace("Z", "+00:00").replace("+0000", "+00:00"))
        age = (now() - pub).days
        e = med.setdefault(mid, {"id": rec["id"], "series": rec.get("series"), "kind": rec.get("kind"), "published_at": pub.isoformat(),
                                 "permalink": rec.get("permalink"), "snapshots": {}})
        if rec.get("music") and "music" not in e:   # which licensed track a Reel used (music engagement learning)
            e["music"] = (rec["music"] or {}).get("title")
        if "teams" not in e:                  # which programs the post featured (for per-team engagement learning)
            pm0 = jload(os.path.join(IG.POSTS, rec["id"], "post.json"), {})
            e["teams"] = [t for t in (pm0.get("teams") or []) + ([pm0.get("focus")] if pm0.get("focus") else []) if t]
        if "hook" not in e:                   # headline + format, for headline / format learning
            pm1 = jload(os.path.join(IG.POSTS, rec["id"], "post.json"), {})
            e["hook"] = pm1.get("hook")
            n_ = len(pm1.get("slides") or [])
            e["format"] = "reel" if rec.get("music") else ("single" if n_ <= 1 else f"carousel-{min(n_, 5)}")
        if "closing" not in e:
            pm = jload(os.path.join(IG.POSTS, rec["id"], "post.json"), {})
            e["closing"] = (pm.get("closing") or {}).get("cta") if pm.get("closing") else None
        if age > 30 and e["snapshots"]:
            continue                       # engagement has settled; stop polling old posts
        try:
            e["snapshots"][today] = media_metrics(tok, mid, st); n += 1
        except Exception as ex:
            print(f"{mid}: {ex}", file=sys.stderr)
    jsave(os.path.join(MDIR, "media.json"), med)
    jsave(STATE, st)
    return {"ok": True, "posts_measured": n, "followers": fol.get(today), "unavailable_metrics": st.get("unsupported_metrics", [])}


# ------------------------------------------------------------------ audit
def audit(days=7, end=None):
    end = end or now().astimezone(CT).date()
    start = end - dt.timedelta(days=days - 1)
    rows = []
    for mp in glob.glob(os.path.join(IG.POSTS, "*", "*", "post.json")):
        m = jload(mp, {})
        d = dt.date.fromisoformat(m.get("date", "1900-01-01"))
        if not (start <= d <= end):
            continue
        late = None
        if m.get("status") == "published" and m.get("tipoff_utc") and m.get("kind") == "pregame":
            rec = next((x for x in IG.ledger() if x.get("id") == m["id"]), {})
            if rec.get("published_at"):
                p = dt.datetime.fromisoformat(rec["published_at"].replace("Z", "+00:00").replace("+0000", "+00:00"))
                late = p >= dt.datetime.fromisoformat(m["tipoff_utc"])
        rows.append({"id": m["id"], "series": m.get("series"), "status": m.get("status"), "verified": m.get("verified"),
                     "permalink": m.get("permalink"), "late": late,
                     "note": m.get("skip_reason") or m.get("hold_reason") or m.get("last_error") or ("waiting for approval" if m.get("validate") and m.get("status") == "scheduled" else "")})
    cnt = {}
    for r in rows:
        cnt[r["status"]] = cnt.get(r["status"], 0) + 1
    problems = [r for r in rows if r["status"] in ("failed", "missed", "held") or r["late"] or (r["status"] == "published" and r["verified"] is False)]
    return {"start": start.isoformat(), "end": end.isoformat(), "counts": cnt, "posts": sorted(rows, key=lambda r: r["id"]), "problems": problems}


# ------------------------------------------------------------------ analysis + report
def latest(e):
    if not e.get("snapshots"):
        return None
    return e["snapshots"][max(e["snapshots"])]


def score(e, followers):
    s = latest(e)
    if not s:
        return None
    inter = sum(s.get(k) or 0 for k in ("likes", "comments", "shares", "saved"))
    if s.get("reach"):
        return inter / s["reach"], inter, "reach"
    if followers:
        return inter / followers, inter, "followers"
    return None


def followers_on(fol, date):
    ks = [k for k in sorted(fol) if k <= date and (fol[k] or {}).get("followers")]
    return fol[ks[-1]]["followers"] if ks else None


def closing_rates(med, fol):
    """Adjust how often the closing slide runs once there's meaningful evidence: at least 10 settled posts on each
    side. Compares follows per post when Meta provides them, otherwise engagement rate. Moves at most 5 points a week
    and stays within bounds so both arms keep getting data."""
    try:
        cur = json.load(open(os.path.join(ROOT, "social", "config.json"))).get("closing_slide", {})
    except Exception:
        cur = {}
    prev = jload(INSIGHTS, {}).get("closing_rates") or {}
    pr, ot = prev.get("priority_rate", cur.get("priority_rate", .85)), prev.get("other_rate", cur.get("other_rate", .40))
    arms = {True: [], False: []}
    for e in med.values():
        pub = dt.datetime.fromisoformat(e["published_at"])
        if (now() - pub).days < 2 or "closing" not in e:
            continue
        s = latest(e) or {}
        sc = score(e, followers_on(fol, pub.date().isoformat()))
        arms[bool(e["closing"])].append((s.get("follows"), sc[0] if sc else None))
    res = {"priority_rate": pr, "other_rate": ot, "n_with": len(arms[True]), "n_without": len(arms[False]), "decision": "collecting data"}
    if min(len(v) for v in arms.values()) < 10:
        return res
    use = 0 if all(x[0] is not None for v in arms.values() for x in v) else 1
    w, wo = (statistics.mean([x[use] for x in arms[k] if x[use] is not None] or [0]) for k in (True, False))
    if wo <= 0:
        return res
    lift = w / wo - 1
    step = .05 if lift > .10 else -.05 if lift < -.10 else 0
    res.update({"priority_rate": round(min(.95, max(.60, pr + step)), 2), "other_rate": round(min(.65, max(.20, ot + step)), 2),
                "lift": round(lift, 3), "metric": "follows per post" if use == 0 else "engagement rate",
                "decision": "more closing slides" if step > 0 else "fewer closing slides" if step < 0 else "no clear difference: unchanged"})
    return res


def learn(med, fol):
    """Series weights and best posting hours from posts at least 2 days old (engagement mostly settled)."""
    pts = []
    for e in med.values():
        pub = dt.datetime.fromisoformat(e["published_at"])
        if (now() - pub).days < 2:
            continue
        sc = score(e, followers_on(fol, pub.date().isoformat()))
        if sc:
            pts.append((e.get("series"), pub.astimezone(CT).hour, sc[0], sorted(set(e.get("teams") or [])), e.get("music"),
                        e.get("hook") or "", e.get("format") or ""))
    out = {"updated": now().isoformat(), "posts_used": len(pts), "series": {}, "hours_ct": {}, "teams": {}, "music": {},
           "hooks": {}, "formats": {}, "best_start_hour_ct": None}
    if not pts:
        return out
    overall = statistics.mean(p[2] for p in pts) or 1e-9
    for key, idx in (("series", 0), ("hours_ct", 1), ("hooks", 5), ("formats", 6)):
        groups = {}
        for p in pts:
            if idx >= 5 and not p[idx]:
                continue
            groups.setdefault(str(p[idx]), []).append(p[2])
        for k, v in groups.items():
            n, mean = len(v), statistics.mean(v)
            w = 1 + (mean / overall - 1) * n / (n + 8)          # shrink toward neutral until there is real evidence
            out[key][k] = {"n": n, "engagement_rate": round(mean, 4), "weight": round(max(.85, min(1.2, w)), 3)}
    # per team: how posts featuring a program perform vs. the account average (social/engagement.py blends this in
    # once a team has enough settled posts, gradually replacing the brand prior with measured evidence)
    tg = {}
    for p in pts:
        for t in p[3]:
            tg.setdefault(t, []).append(p[2])
    for t, v in tg.items():
        n, mean = len(v), statistics.mean(v)
        w = 1 + (mean / overall - 1) * n / (n + 8)
        out["teams"][t] = {"n": n, "engagement_rate": round(mean, 4), "weight": round(max(.85, min(1.25, w)), 3)}
    mg = {}
    for p in pts:
        if p[4]:
            mg.setdefault(p[4], []).append(p[2])
    out["music"] = {}
    for t, v in mg.items():
        n, mean = len(v), statistics.mean(v)
        out["music"][t] = {"n": n, "engagement_rate": round(mean, 4), "weight": round(max(.85, min(1.25, 1 + (mean / overall - 1) * n / (n + 5))), 3)}
    out["closing_rates"] = closing_rates(med, fol)
    morning = {h: v for h, v in out["hours_ct"].items() if 9 <= int(h) <= 13 and v["n"] >= 3}
    if morning:
        out["best_start_hour_ct"] = int(max(morning, key=lambda h: morning[h]["weight"]))
    return out


def closing_section(med, fol):
    """Closing-slide test: settled posts with vs without the branded follow slide (all time, like-for-like metrics)."""
    arms = {"with closing slide": [], "without": []}
    for e in med.values():
        pub = dt.datetime.fromisoformat(e["published_at"])
        if (now() - pub).days < 2 or "closing" not in e:
            continue
        s = latest(e) or {}
        sc = score(e, followers_on(fol, pub.date().isoformat()))
        arms["with closing slide" if e["closing"] else "without"].append((sc[0] if sc else None, s.get("follows"), s.get("profile_visits")))
    L = ["", "## Closing slide test", ""]
    if min(len(v) for v in arms.values()) < 3:
        n = {k: len(v) for k, v in arms.items()}
        return L + [f"_Collecting data: {n['with closing slide']} settled post(s) with the slide, {n['without']} without. "
                    "A comparison appears once each side has at least 3._"]
    def avg(xs):
        xs = [x for x in xs if x is not None]
        return statistics.mean(xs) if xs else None
    L += ["| | Posts | Engagement rate | Follows per post | Profile visits per post |", "|---|---|---|---|---|"]
    for k, v in arms.items():
        er, fo, pv = avg([x[0] for x in v]), avg([x[1] for x in v]), avg([x[2] for x in v])
        L.append(f"| {k} | {len(v)} | {'–' if er is None else f'{er * 100:.2f}%'} | {'–' if fo is None else f'{fo:.1f}'} | {'–' if pv is None else f'{pv:.1f}'} |")
    cr = jload(INSIGHTS, {}).get("closing_rates") or {}
    if cr.get("lift") is not None:
        L += ["", f"Result: {cr['decision']} ({cr['metric']}, {cr['lift'] * 100:+.0f}% with the slide). Now running on "
                  f"{cr['priority_rate'] * 100:.0f}% of priority posts and {cr['other_rate'] * 100:.0f}% of others."]
    L += ["", "_Follows and profile visits per post need Meta's insights permission; without it the comparison uses engagement rate only._"]
    return L


def report(end=None):
    end = end or now().astimezone(CT).date()
    start = end - dt.timedelta(days=6)
    med = jload(os.path.join(MDIR, "media.json"), {})
    fol = jload(os.path.join(MDIR, "followers.json"), {})
    st = jload(STATE, {})
    ins = learn(med, fol)
    jsave(INSIGHTS, ins)
    week = [e for e in med.values() if start <= dt.datetime.fromisoformat(e["published_at"]).astimezone(CT).date() <= end]
    f0, f1 = followers_on(fol, (start - dt.timedelta(days=1)).isoformat()) or followers_on(fol, start.isoformat()), followers_on(fol, end.isoformat())
    unavailable = st.get("unsupported_metrics", [])
    def tot(k):
        v = [(latest(e) or {}).get(k) for e in week]
        v = [x for x in v if x is not None]
        return sum(v) if v else None
    L = [f"# CBBQuant Instagram report: {start.strftime('%b %-d')} to {end.strftime('%b %-d, %Y')}", ""]
    L.append("## Summary")
    L.append(f"- Posts published: **{len(week)}**")
    if f1 is not None:
        L.append(f"- Followers: **{f1:,}**" + (f" ({f1 - f0:+,} this week)" if f0 is not None else " (first measurement; growth starts next week)"))
    for k, lab in (("reach", "Reach"), ("views", "Views"), ("likes", "Likes"), ("comments", "Comments"), ("shares", "Shares"), ("saved", "Saves")):
        v = tot(k)
        L.append(f"- {lab}: " + (f"**{v:,}**" if v is not None else "_not available from Meta for this token_" if k in unavailable or k in MEDIA_METRICS else "_no data yet_"))
    if unavailable:
        L += ["", f"_Unavailable metrics: {', '.join(unavailable)}. Meta only returns these with the `instagram_manage_insights` "
                   "permission; adding it to the app and regenerating the token unlocks them._"]
    L += ["", "## Posts", "", "| Post | Series | Posted (CT) | Likes | Comments | Reach | Saves | Shares |", "|---|---|---|---|---|---|---|---|"]
    for e in sorted(week, key=lambda e: e["published_at"]):
        s = latest(e) or {}
        when = dt.datetime.fromisoformat(e["published_at"]).astimezone(CT).strftime("%a %-I:%M %p")
        fmt = lambda k: "–" if s.get(k) is None else f"{s[k]:,}"
        L.append(f"| [{e['id'].split('/')[-1]}]({e.get('permalink') or ''}) | {e.get('series')} | {when} | {fmt('likes')} | {fmt('comments')} | {fmt('reach')} | {fmt('saved')} | {fmt('shares')} |")
    L += ["", "## What's working (all posts to date, at least 2 days old)", ""]
    if ins["posts_used"] < 3:
        L.append(f"_Only {ins['posts_used']} settled post(s) so far: too early to rank series or posting times. The planner keeps its defaults until there's evidence._")
    else:
        basis = "interactions per reached account" if "reach" not in unavailable else "interactions per follower"
        L += [f"Engagement rate = {basis}.", "", "| Series | Posts | Engagement rate | Planner weight |", "|---|---|---|---|"]
        for k, v in sorted(ins["series"].items(), key=lambda kv: -kv[1]["engagement_rate"]):
            L.append(f"| {k} | {v['n']} | {v['engagement_rate'] * 100:.2f}% | {v['weight']:.2f} |")
        L += ["", "| Posting hour (CT) | Posts | Engagement rate |", "|---|---|---|"]
        for h, v in sorted(ins["hours_ct"].items(), key=lambda kv: int(kv[0])):
            L.append(f"| {dt.time(int(h)).strftime('%-I %p')} | {v['n']} | {v['engagement_rate'] * 100:.2f}% |")
        if ins.get("best_start_hour_ct") is not None:
            L += ["", f"First pregame post now goes out around **{dt.time(ins['best_start_hour_ct']).strftime('%-I %p')} CT**."]
    L += closing_section(med, fol)
    a = audit(7, end)
    L += ["", "## Reliability", "", "- " + ", ".join(f"{v} {k}" for k, v in sorted(a["counts"].items())) if a["counts"] else "- No posts scheduled"]
    for p in a["problems"]:
        L.append(f"- ⚠️ `{p['id']}`: {p['status']}{' (posted after tipoff)' if p['late'] else ''} {p['note'] or ''}")
    if not a["problems"]:
        L.append("- No missed, failed or late posts.")
    md = "\n".join(L) + "\n"
    os.makedirs(REPORTS, exist_ok=True)
    path = os.path.join(REPORTS, f"{end.isocalendar()[0]}-W{end.isocalendar()[1]:02d}.md")
    open(path, "w").write(md)
    st["unsupported_metrics"] = []          # re-probe next week (permissions may have been added)
    jsave(STATE, st)
    return {"ok": True, "path": os.path.relpath(path, ROOT), "posts": len(week), "insights": ins}


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("health"); sp.add_parser("collect")
    a_ = sp.add_parser("audit"); a_.add_argument("--days", type=int, default=7)
    r_ = sp.add_parser("report"); r_.add_argument("--end")
    a = ap.parse_args()
    if a.cmd == "health":
        r = health()
        if r["alert"]:
            os.makedirs("/tmp", exist_ok=True)
            open("/tmp/alert_title", "w").write(r["alert"][0]); open("/tmp/alert.md", "w").write(r["alert"][1])
        print(json.dumps({k: v for k, v in r["token"].items() if k != "scopes"} | {"alert": bool(r["alert"])}))
        sys.exit(3 if r["alert"] else 0)
    if a.cmd == "collect":
        print(json.dumps(collect()))
    elif a.cmd == "audit":
        print(json.dumps(audit(a.days), indent=1))
    else:
        print(json.dumps(report(dt.date.fromisoformat(a.end) if a.end else None), indent=1))


if __name__ == "__main__":
    main()
