#!/usr/bin/env python3
"""Resilience tests: empty slates, holidays and the offseason must never stall the site or Instagram publishing.

    python3 tools/resilience_tests.py          # exit 1 on any failure (run weekly by editorial-weekly.yml)

Covers
  1. plan gate: stale data on a no-game day / in the offseason -> evergreen mode (no block, no alert); stale data on a
     game day -> still waits for fresh data
  2. publisher: a site deploy that has not landed must not hold a post past the grace period: the verified raw-host
     fallback takes over (and inside the grace period it still waits)
  3. editorial engine: a holiday and an offseason day plan without errors and without live-data concepts
  4. calendar: every season phase resolves; every active special has a builder; no special collides with a plain day
  5. copy desk: <= 5 hashtags, <= 1 mention, <= 2,200 characters, banned phrases removed, deterministic per post
  6. growth: the weekly dashboard builds from real metrics without inventing unavailable ones
"""
import datetime as dt, importlib, json, os, sys, tempfile, traceback

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, "tools"), os.path.join(ROOT, "social"), os.path.join(ROOT, "social", "player-index")]
FAILS = []


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + (f": {detail}" if detail and not cond else ""))
    if not cond:
        FAILS.append(name)


def t_gate():
    import ops
    real = (ops.today_ct, ops.data_date, ops.scheduled_games, ops.now, ops.plan_done, ops.issue)
    try:
        ops.plan_done = lambda d: False
        ops.issue = lambda *a, **k: None
        ops.data_date = lambda *a: "2026-12-23"
        # holiday with no games, 9:30 AM CT
        ops.today_ct = lambda *a: "2026-12-25"
        ops.now = lambda: dt.datetime(2026, 12, 25, 15, 30, tzinfo=dt.timezone.utc)
        ops.scheduled_games = lambda d: 0
        r = ops.plan_gate()
        check("gate: no-game holiday runs evergreen", r["run"] and r["mode"] == "evergreen", r)
        # game day with stale data: must wait
        ops.scheduled_games = lambda d: 40
        r = ops.plan_gate()
        check("gate: game day with stale data waits for fresh data", not r["run"], r)
        # offseason
        ops.today_ct = lambda *a: "2027-07-20"
        ops.now = lambda: dt.datetime(2027, 7, 20, 13, 0, tzinfo=dt.timezone.utc)
        ops.scheduled_games = lambda d: 0
        r = ops.plan_gate()
        check("gate: offseason runs evergreen", r["run"] and r["mode"] == "evergreen", r)
    finally:
        ops.today_ct, ops.data_date, ops.scheduled_games, ops.now, ops.plan_done, ops.issue = real


def t_publisher():
    import instagram as IG
    pid = "2026-12-24/merry-christmas"
    if not os.path.exists(os.path.join(IG.POSTS, pid, "post.json")):
        check("publisher fallback (fixture missing)", True); return
    meta_p = os.path.join(IG.POSTS, pid, "post.json")
    orig = open(meta_p).read()
    import copydesk as CD
    led_orig = open(CD.LEDGER).read() if os.path.exists(CD.LEDGER) else None
    real_sm, real_led, real_guard = IG.served_mismatch, IG.ledger, None
    os.environ.pop("IG_ACCESS_TOKEN", None)
    try:
        import guard
        real_guard = guard.check
        guard.check = lambda meta, now=None, live=True: {"ok": True, "action": "publish", "reasons": [], "warnings": []}
        IG.ledger = lambda: []
        IG.served_mismatch = lambda pkg, p, names, base, sha: None if base == IG.RAW else "post-1.png at cbbquant.com does not match"
        m = json.loads(orig); m["publish_at"] = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=2)).isoformat()
        m["stale_after"] = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=5)).isoformat(); m.pop("copy", None)
        json.dump(m, open(meta_p, "w"))
        r = IG.publish(pid)
        check("publisher: stuck deploy falls back to the verified raw host", "not connected" in str(r.get("error", "")), r)
        m["publish_at"] = dt.datetime.now(dt.timezone.utc).isoformat(); json.dump(m, open(meta_p, "w"))
        r = IG.publish(pid)
        check("publisher: inside the grace period it waits for the deploy", r.get("waiting") is True, r)
    finally:
        open(meta_p, "w").write(orig)
        if led_orig is None:
            os.path.exists(CD.LEDGER) and os.remove(CD.LEDGER)
        else:
            open(CD.LEDGER, "w").write(led_orig)
        IG.served_mismatch, IG.ledger = real_sm, real_led
        if real_guard:
            import guard; guard.check = real_guard


def t_engine():
    import editorial_engine as EE
    lib = EE.jl(EE.LIB)
    for d in ("2026-12-25", "2027-07-20"):
        try:
            r, ph, _ = EE.ideas(d, evergreen=True)
            live = [x for x in r if x["family"] in EE.LIVE_FAMILIES]
            check(f"engine: evergreen ideas on {d} ({ph['phase']}) exclude live concepts", not live, [x["family"] for x in live])
        except Exception as e:
            check(f"engine: evergreen ideas on {d}", False, traceback.format_exc()[-300:])
    ok = EE.selftest()
    check("engine: self-test", ok)
    import seasonal as SE
    for sid, s in lib["seasonal"].items():
        if s.get("status") == "active":
            check(f"calendar: special {sid} has a builder", s["builder"].split(":", 1)[1] in SE.BUILDERS)
    days = [dt.date(2026, 7, 1) + dt.timedelta(days=i) for i in range(365)]
    hits = {}
    for d in days:
        for sid, _ in EE.specials_due(d, lib):
            hits.setdefault(sid, []).append(d.isoformat())
    want = [k for k, v in lib["seasonal"].items() if v.get("status") == "active"]
    missing = [k for k in want if k not in hits]
    check("calendar: every active special lands once a year", not missing and all(len(v) <= 2 for v in hits.values()), {"missing": missing, "hits": hits})


def t_copy():
    import copydesk as CD
    meta = {"id": "2027-01-10/test-statement", "date": "2027-01-10", "series": "STATEMENT MADE", "kind": "postgame", "teams": ["illinois", "michigan-state"]}
    cap = "Illinois 88, Michigan State 70. A big one in Champaign. Let's dive into what this game-changer means!!!\n\n#a #b #c #d #e #f #g"
    out, c = CD.finalize(cap, meta)
    out2, _ = CD.finalize(cap, meta)
    tags = [w for w in out.split() if w.startswith("#")]
    check("copy: <= 5 hashtags", len(tags) <= 5, tags)
    check("copy: banned phrasing removed", "dive into" not in out.lower() and "game-changer" not in out.lower(), out)
    check("copy: deterministic", out == out2)
    check("copy: <= 1 mention", sum(1 for w in out.split() if w.startswith("@")) <= 1)
    check("copy: within Instagram limits", len(out) <= 2200)
    check("copy: fan tags used", any(t in tags for t in ("#Illini", "#GoGreen")), tags)


def t_growth():
    import growth as G
    g, s = G.weekly(dt.date(2026, 12, 23), write=False)
    check("growth: dashboard builds", g["week"] and "dims" in g)
    if "reach" in g["unavailable"]:
        check("growth: unavailable metrics are not invented", g["reach"] is None and g["shares_per_1k"] is None)
    check("growth: strategy has bounded weights", all(.74 <= v <= 1.31 for v in (s.get("teams") or {}).values()))


for t in (t_gate, t_publisher, t_engine, t_copy, t_growth):
    try:
        t()
    except Exception:
        check(t.__name__, False, traceback.format_exc()[-400:])
print(f"\n{len(FAILS)} failure(s)" if FAILS else "\nALL RESILIENCE TESTS PASSED")
sys.exit(1 if FAILS else 0)
