"""Render detected events (data/events/queue.json) into post / story / X graphics + captions, run publication checks,
and either queue them for editorial review or (only for categories the owner enabled) schedule them for publishing.

    python3 tools/events_render.py --base http://localhost:8766
Writes social/events/<date>/<slug>/{post-1.png,story-1.png,x.png,caption.txt,x.txt,checks.json}.
Records render latency against the moment our feed first saw the final (target: 2 minutes from verified final data;
the feed itself is a snapshot taken every ~15 minutes, so end-to-end delay from the final buzzer is longer).
"""
import argparse, asyncio, base64, datetime as dt, hashlib, json, os, re, sys, unicodedata

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
Q = os.path.join(ROOT, "data", "events", "queue.json")
NOW = lambda: dt.datetime.now(dt.timezone.utc)
FMTS = {"post-1.png": ("portrait", (1080, 1350)), "story-1.png": ("story", (1080, 1920)), "x.png": ("x", (1600, 900))}


def norm(s):
    return re.sub(r"[^a-z]", "", unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower())


def checks(e, files, cfg):
    """Publication checks. Any failure keeps the event in review."""
    out = {}
    out["final_confirmed"] = bool(e.get("final_seen")) and e.get("score") and len(e["score"]) == 2
    out["fresh"] = (NOW() - dt.datetime.fromisoformat(e["final_seen"])).total_seconds() < 6 * 3600 if e.get("final_seen") else False
    p = e.get("player")
    if p:
        P = json.load(open(os.path.join(ROOT, "players.json")))
        rows = {r[0]: dict(zip(P["keys"], r)) for r in P["rows"]}
        known = rows.get(p["pid"])
        out["player_identity"] = (known is None) or (norm(known["n"]) == norm(p["name"]) and known["t"] == p["team"])
    else:
        out["player_identity"] = True
    from PIL import Image, ImageStat
    ok = True
    for f, (_, size) in FMTS.items():
        try:
            im = Image.open(files[f])
            st = ImageStat.Stat(im.convert("L"))
            ok = ok and im.size == size and st.stddev[0] > 12          # right size and not blank
        except Exception:
            ok = False
    out["render_ok"] = ok
    photos = json.load(open(os.path.join(ROOT, "social", "player-index", "photos", "approved.json"))) if p else {}
    n = p["pid"].split(":")[1] if p else None
    out["image_rights"] = "owner-approved photo" if p and n in photos and p["team"] == e["winner"] else "logos and statistics only (no photography)"
    pub = json.load(open(os.path.join(ROOT, "social", "posts", "published.json"))) if os.path.exists(os.path.join(ROOT, "social", "posts", "published.json")) else {}
    out["not_duplicate"] = not any(e["id"] in json.dumps(v) for v in (pub.values() if isinstance(pub, dict) else pub))
    today = [x for x in json.load(open(Q))["events"].values() if x.get("status") in ("scheduled", "published") and x.get("date") == e.get("date")]
    out["under_daily_limit"] = len(today) < cfg.get("max_per_day", 4)
    out["passed"] = all(v for k, v in out.items() if k != "image_rights")
    return out


async def render(a):
    from playwright.async_api import async_playwright
    q = json.load(open(Q))
    cfg = (json.load(open(os.path.join(ROOT, "social", "config.json"))).get("events") or {})
    todo = [e for e in q["events"].values() if e["status"] == "pending_review" and not e.get("rendered")]
    try:
        sys.path.insert(0, os.path.join(ROOT, "social")); import engagement as EN
        todo = EN.rank(todo, lambda e: e["significance"], lambda e: [(e.get("player") or {}).get("team")] if e.get("player") else [e.get("winner"), e.get("loser")])
    except Exception:
        todo.sort(key=lambda e: -e["significance"])
    done = []
    async with async_playwright() as p:
        br = await p.chromium.launch()
        pg = await br.new_page(viewport={"width": 1400, "height": 1000})
        for e in todo[: a.limit]:
            slug = re.sub(r"[^a-z0-9]+", "-", f"{e['type']}-{e['winner']}-{e['loser']}-{(e.get('player') or {}).get('name', '')}".lower()).strip("-")
            d = os.path.join(ROOT, "social", "events", e["date"], slug)
            os.makedirs(d, exist_ok=True)
            files, cap = {}, None
            for fname, (fmt, _) in FMTS.items():
                await pg.goto(f"{a.base}/?e={hashlib.md5((e['id'] + fmt).encode()).hexdigest()[:6]}#studio?tpl=event&fmt={fmt}&id={e['id']}", wait_until="domcontentloaded")
                st = None
                for _ in range(60):
                    await pg.wait_for_timeout(400)
                    st = await pg.evaluate("window.__studio||null")
                    if st and (st.get("ready") or st.get("err")):
                        break
                if not st or not st.get("ready"):
                    break
                open(os.path.join(d, fname), "wb").write(base64.b64decode(st["png"].split(",", 1)[1]))
                files[fname] = os.path.join(d, fname)
                cap = st["captions"]
            if len(files) < len(FMTS):
                e["render_error"] = "graphic did not render"
                continue
            open(os.path.join(d, "caption.txt"), "w").write(cap["instagram"])
            open(os.path.join(d, "x.txt"), "w").write(cap["x"])
            ck = checks(e, files, cfg)
            json.dump(ck, open(os.path.join(d, "checks.json"), "w"), indent=1)
            e["rendered"] = NOW().isoformat(timespec="seconds")
            e["dir"] = os.path.relpath(d, ROOT)
            e["checks"] = ck
            if e.get("final_seen"):
                e["latency_s"] = round((NOW() - dt.datetime.fromisoformat(e["final_seen"])).total_seconds())
            auto = (cfg.get("auto_publish") or {}).get(e["type"], False)
            if auto and ck["passed"]:
                schedule(e, d)
            q["log"].append({"at": e["rendered"], "id": e["id"], "action": "rendered", "latency_s": e.get("latency_s"), "auto": bool(auto and ck["passed"])})
            done.append(e)
        await br.close()
    json.dump(q, open(Q, "w"), indent=0)
    return done


def schedule(e, d):
    """Hand an event graphic to the existing Instagram publisher (kill switch, guard, duplicate checks, verification)."""
    pid = f"{e['date']}/event-{os.path.basename(d)}"
    pd = os.path.join(ROOT, "social", "posts", pid)
    os.makedirs(pd, exist_ok=True)
    import shutil
    for f in ("post-1.png", "story-1.png", "x.png"):
        shutil.copy(os.path.join(d, f), os.path.join(pd, f))
    open(os.path.join(pd, "caption.txt"), "w").write(open(os.path.join(d, "caption.txt")).read())
    teams = json.load(open(os.path.join(ROOT, "data.json")))["teams"]
    T = {t["id"]: t for t in teams}
    meta = {"id": pid, "date": e["date"], "series": "BREAKING", "kind": "postgame", "teams": [e["winner"], e["loser"]], "why": e["why"],
            "score": e["significance"], "slides": ["post-1.png"], "story": ["story-1.png"], "tipoff_utc": None,
            "publish_at": NOW().isoformat(), "stale_after": (NOW() + dt.timedelta(hours=10)).isoformat(), "validate": False,
            "sha256": hashlib.sha256(open(os.path.join(pd, "post-1.png"), "rb").read()).hexdigest(), "status": "scheduled",
            "facts": {"teams": {k: {"name": T[k]["name"], "rank0": T[k]["rank0"]} for k in (e["winner"], e["loser"])}, "final": e["score"]},
            "event_id": e["id"], "closing": None}
    try:                                                      # branded closing slide (follow CTA)
        import sys as _s; _s.path.insert(0, os.path.join(ROOT, "social", "player-index")); import closing as CL; CL.attach(pd, meta)
    except Exception as ex:
        print(f"closing slide skipped: {ex}")
    json.dump(meta, open(os.path.join(pd, "post.json"), "w"), indent=1)
    e["status"] = "scheduled"
    e["post"] = pid


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:8766")
    ap.add_argument("--limit", type=int, default=6)
    ap.add_argument("--schedule", help="event id to approve and schedule now")
    a = ap.parse_args()
    if a.schedule:
        q = json.load(open(Q))
        e = q["events"][a.schedule]
        if not (e.get("checks") or {}).get("passed"):
            raise SystemExit(f"checks did not pass: {e.get('checks')}")
        schedule(e, os.path.join(ROOT, e["dir"]))
        q["log"].append({"at": NOW().isoformat(timespec="seconds"), "id": e["id"], "action": "approved"})
        json.dump(q, open(Q, "w"), indent=0)
        print("scheduled", e["post"])
    else:
        r = asyncio.run(render(a))
        for e in r:
            print(e["id"], e.get("latency_s"), e["checks"]["passed"], e["status"])
