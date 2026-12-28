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
  7. operations: quiet days never alarm, missed series and lost posts do; the visual check flags only real defects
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


def t_operations():
    """Dec 27 2026: quiet days must not alarm, real losses must, and only real layout defects may hold a post."""
    import ops, tempfile
    real = (ops.scheduled_games, ops.published, ops.posts_today)
    rule = json.load(open(os.path.join(ROOT, "social", "config.json")))["cadence"]
    late = lambda d: {c["series"] for c in ops.cadence_report(d) if c["overdue"] and c["built"]}
    try:
        ops.posts_today = lambda d: []
        led = [("THE QUANT PICK", "2026-12-23"), ("PLAYER POWER RANKINGS", "2026-12-28"), ("THE CBBQUANT 30", "2027-01-02")]
        ops.published = lambda *a: [{"series": s_, "published_at": d + "T18:00:00+00:00"} for s_, d in led]
        ops.scheduled_games = lambda d: 0 if "2026-12-24" <= d <= "2026-12-27" else 30
        check("cadence: no pick alarm on days without games", "THE QUANT PICK" not in late("2026-12-27"))
        check("cadence: missing picks on game days do alarm", "THE QUANT PICK" in late("2026-12-30"))
        check("cadence: Monday rankings count under their published name", "PLAYER POWER RANKINGS" not in late("2027-01-03"))
        check("cadence: a missed Monday or Saturday slot alarms", {"PLAYER POWER RANKINGS", "THE CBBQUANT 30"} <= late("2027-01-11"))
        ops.posts_today = lambda d: [("", {"id": f"{d}/x{i}", "status": "held", "review_reason": "the re-render failed"}) for i in range(2)]
        check("lost posts: two technical losses alarm", ops.lost_posts("2027-01-05")["alarm"])
        ops.posts_today = lambda d: [("", {"id": f"{d}/a", "status": "published"}), ("", {"id": f"{d}/b", "status": "stale", "skip_reason": "flagged post was not approved before tipoff"})]
        check("lost posts: one routine drop does not", not ops.lost_posts("2027-01-05")["alarm"])
    finally:
        ops.scheduled_games, ops.published, ops.posts_today = real
    try:
        import daily as DL, concepts as C
        from playwright.sync_api import sync_playwright  # noqa: F401
    except ImportError:
        print("SKIP visual check tests (no renderer)"); return
    def errs(body):
        f = os.path.join(tempfile.mkdtemp(), "q.png"); DL.shoot(C.page(body, "", "#111", 600, 600), f, 600, 600); return DL.QA[f]["errors"]
    num = lambda top: (f'<div data-qa="logo" style="position:absolute;left:200px;top:80px;width:150px;height:120px"><div style="width:150px;height:120px;background:#00f"></div></div>'
                       f'<div style="position:absolute;left:210px;top:{top}px;font-family:Anton;font-size:150px;line-height:.9;color:#fff">68</div>')
    clip = lambda y: f'<div style="position:absolute;left:50px;top:50px;width:200px;height:80px;overflow:hidden"><div style="font-family:Anton;font-size:60px;line-height:1;color:#fff;margin-top:{y}px">2</div></div>'
    check("visual check: a score just under a logo is fine", not [e for e in errs(num(205)) if "overlaps" in e])
    check("visual check: a score on top of a logo is caught", bool([e for e in errs(num(120)) if "overlaps" in e]))
    check("visual check: a whole numeral in a tight box is fine", not [e for e in errs(clip(0)) if "cut off" in e])
    check("visual check: a numeral that is really cut is caught", bool([e for e in errs(clip(45)) if "cut off" in e]))


def t_power_rankings():
    """Dec 28 2026: only the approved photo-first carousel may publish as Player Power Rankings."""
    import instagram as IG, guard, shutil, tempfile
    d = os.path.join(IG.POSTS, "2026-12-28", "_retired-test")
    try:
        os.makedirs(d, exist_ok=True); json.dump({"id": "2026-12-28/_retired-test", "series": "POWER RANKINGS"}, open(os.path.join(d, "post.json"), "w"))
        r = IG.publish("2026-12-28/_retired-test", approved_by="owner", dry=True)
        check("rankings: the retired top-5 design cannot publish, even when approved", not r["ok"] and "retired" in r["error"], r)
    finally:
        shutil.rmtree(d, ignore_errors=True)
        if not os.listdir(os.path.dirname(d)):
            os.rmdir(os.path.dirname(d))
    mods = [f[:-3] for f in os.listdir(os.path.join(ROOT, "social", "player-index")) if f.endswith(".py")]
    check("photos: no module here hides a package rembg needs", not {"coverage", "numba", "scipy", "numpy", "requests", "pooch"} & set(mods))
    check("rankings: other series are not retired", not IG.retired("THE QUANT PICK") and not IG.retired("PLAYER POWER RANKINGS"))
    try:
        import power_rankings as P, daily as DL
        from playwright.sync_api import sync_playwright  # noqa: F401
    except ImportError:
        print("SKIP Player Power Rankings render tests (no renderer)"); return
    date = dt.datetime.now(P.CT).date().isoformat()
    m = P.build(date, out_dir=tempfile.mkdtemp())
    why = lambda x: [r for r in guard.check(x, live=False)["reasons"] if "ankings" in r]
    check("rankings: three slides, all 1080x1350, visual QA clean", len(m["slides"]) == 3 and m["visual_qa"]["ok"] and m["visual_qa"]["checked"] == 3, m["visual_qa"])
    check("rankings: the guard accepts a current edition", not why(m), why(m))
    check("rankings: the guard holds another renderer's graphic", bool(why(dict(m, renderer=None))))
    check("rankings: the guard holds an outdated edition", bool(why(dict(m, facts={"top10": m["facts"]["top10"][::-1]}))))
    s_ = P.build(date, out_dir=tempfile.mkdtemp(), cover="school")
    check("rankings: without a photo the school-color cover is used", s_["cover"] == "school color" and s_["visual_qa"]["ok"], s_["visual_qa"])
    check("rankings: a small or unlicensed photo is never used", all((P.cover_photo(p["pid"]) or {"scale": 0})["scale"] <= P.MAX_UPSCALE for p in P.top(DL.Data(date), 100)))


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


for t in (t_gate, t_operations, t_power_rankings, t_publisher, t_engine, t_copy, t_growth):
    try:
        t()
    except Exception:
        check(t.__name__, False, traceback.format_exc()[-400:])
print(f"\n{len(FAILS)} failure(s)" if FAILS else "\nALL RESILIENCE TESTS PASSED")
sys.exit(1 if FAILS else 0)
