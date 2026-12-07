"""Content Studio batch: render a day's series graphics + captions from the internal build (never public).

    python3 tools/studio_batch.py --base http://localhost:8766 --date 2026-12-05 [--series top25,preview] [--formats portrait,x]
Writes social/studio/<date>/<series>-<format>.png and captions.json. Series with nothing to show (e.g. no upsets
today) are skipped and listed with the reason.
"""
import argparse, asyncio, base64, datetime as dt, json, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DAILY = ["top25", "leaders", "topgames", "upsetchart", "tarmovers", "scores", "preview", "upsets", "mvm"]
WEEKLY = {0: ["confpower", "ptarmovers", "perfweek", "improve", "landscape", "rankrows"], 3: ["statgrid"], 2: ["historical"], 4: ["weekend"], 5: ["weekend"]}
NAMES = {"top25": "Top 25 rankings", "tarmovers": "Stock Up / Stock Down", "scores": "The Daily Report", "ptarmovers": "Player Stock Watch",
         "preview": "Game of the Day", "historical": "What If? Historical Matchups", "confpower": "Conference Power Index", "upsets": "Upset Watch",
         "ncaa": "March Madness Monitor", "mvm": "Model vs. Market", "weekend": "Weekend Preview", "perfweek": "Weekly Model Report",
         "improve": "Stock Up: Most Improved", "power40": "The CBBQuant 40", "landscape": "The Efficiency Landscape", "topgames": "Top Games Today", "leaders": "Daily Leaders", "upsetchart": "Upset Watch", "rankrows": "Top 25 rankings", "statgrid": "Stat Leaders"}


def schedule(date, series, files, caption):
    """Owner-enabled series only (social/config.json studio.auto_publish): hand to the Instagram publisher."""
    import hashlib, shutil
    from zoneinfo import ZoneInfo
    cfg = json.load(open(os.path.join(ROOT, "social", "config.json"))).get("studio") or {}
    rot = (cfg.get("rotation") or {}).get(str(dt.date.fromisoformat(date).weekday()))
    if not ((cfg.get("auto_publish") or {}).get(series) or series == rot):
        return None
    hh, mm = ((cfg.get("rotation_time_ct") if series == rot else None) or (cfg.get("publish_time_ct") or {}).get(series, "10:00")).split(":")
    at = dt.datetime.fromisoformat(date).replace(hour=int(hh), minute=int(mm), tzinfo=ZoneInfo("America/Chicago"))
    pid = f"{date}/studio-{series}"
    pd = os.path.join(ROOT, "social", "posts", pid)
    if os.path.exists(os.path.join(pd, "post.json")):
        return pid                                            # duplicate prevention: one per series per day
    os.makedirs(pd, exist_ok=True)
    shutil.copy(files["portrait"], os.path.join(pd, "post-1.png"))
    try:                                                      # data-driven copy for the daily graphics
        sys.path.insert(0, os.path.join(ROOT, "social"))
        import chart_captions
        caption = chart_captions.caption_for(series, date) or caption
    except Exception as e:
        print(f"caption fallback for {series}: {e}")
    open(os.path.join(pd, "caption.txt"), "w").write(caption)
    meta = {"id": pid, "date": date, "series": NAMES.get(series, series).upper(), "kind": "ranking", "teams": [], "why": "daily series",
            "score": 50, "slides": ["post-1.png"], "story": [], "tipoff_utc": None, "publish_at": at.astimezone(dt.timezone.utc).isoformat(),
            "stale_after": (at + dt.timedelta(hours=8)).astimezone(dt.timezone.utc).isoformat(), "validate": False,
            "sha256": hashlib.sha256(open(os.path.join(pd, "post-1.png"), "rb").read()).hexdigest(), "status": "scheduled", "facts": {}, "closing": None}
    try:                                                      # branded closing slide (follow CTA)
        sys.path.insert(0, os.path.join(ROOT, "social", "player-index")); import closing as CL; CL.attach(pd, meta)
    except Exception as e:
        print(f"closing slide skipped for {series}: {e}")
    json.dump(meta, open(os.path.join(pd, "post.json"), "w"), indent=1)
    return pid


def plan(date):
    d = dt.date.fromisoformat(date)
    s = DAILY + WEEKLY.get(d.weekday(), [])
    try:                                          # the day's rotation graphic is always rendered
        rot = (json.load(open(os.path.join(ROOT, "social", "config.json"))).get("studio") or {}).get("rotation", {}).get(str(d.weekday()))
        if rot and rot not in s:
            s = s + [rot]
    except Exception:
        pass
    if d.month in (2, 3):
        s.append("ncaa")
    return s


async def run(a):
    from playwright.async_api import async_playwright
    out = os.path.join(ROOT, "social", "studio", a.date)
    os.makedirs(out, exist_ok=True)
    series = a.series.split(",") if a.series else plan(a.date)
    fmts = a.formats.split(",")
    caps, skipped, rendered, qa_log = {}, {}, {}, {}
    async with async_playwright() as p:
        br = await p.chromium.launch()
        pg = await br.new_page(viewport={"width": 1400, "height": 1000})
        logs = []
        pg.on("console", lambda m: logs.append(m.text[:200]))
        pg.on("pageerror", lambda e: logs.append("pageerror: " + str(e)[:200]))
        for s in series:
            for f in fmts:
                await pg.goto(f"{a.base}/?r={s}{f}#studio?tpl={s}&fmt={f}{('&' + a.params) if a.params else ''}", wait_until="domcontentloaded")
                st = None
                for _ in range(60):
                    await pg.wait_for_timeout(500)
                    st = await pg.evaluate("window.__studio||null")
                    if st and (st.get("ready") or st.get("err")):
                        break
                if not st or not st.get("ready"):
                    body = (await pg.inner_text("body"))[:300].replace("\n", " ")
                    skipped[s] = (st or {}).get("err") or f"did not render | page: {body} | log: {logs[-4:]}"
                    logs.clear()
                    break
                qa = st.get("qa")
                if qa:
                    qa_log.setdefault(s, {})[f] = qa
                    if not qa.get("ok"):                  # automated pre-publish check failed: keep the file for review, never schedule
                        open(os.path.join(out, f"{s}{('-' + a.tag) if a.tag else ''}-{f}-QAFAIL.png"), "wb").write(base64.b64decode(st["png"].split(",", 1)[1]))
                        skipped[f"{s}-{f}"] = "QA failed: " + "; ".join(qa.get("issues", [])[:6])
                        if f == "portrait":               # the Instagram slide failed: the whole series is held
                            rendered.pop(s, None); caps.pop(s, None)
                            break
                        continue
                open(os.path.join(out, f"{s}{('-' + a.tag) if a.tag else ''}-{f}.png"), "wb").write(base64.b64decode(st["png"].split(",", 1)[1]))
                rendered.setdefault(s, {})[f] = os.path.join(out, f"{s}{('-' + a.tag) if a.tag else ''}-{f}.png")
                caps.setdefault(s, {"series": NAMES.get(s, s), "title": st["title"], **st["captions"], "files": []})["files"].append(f"{s}{('-' + a.tag) if a.tag else ''}-{f}.png")
        await br.close()
    return out, caps, rendered, skipped, qa_log


def finish(a, out, caps, rendered, skipped, qa_log):
    """Schedule + closing slide run outside the asyncio loop: the closing slide renderer uses Playwright's sync API."""
    sched = {s: schedule(a.date, s, rendered[s], caps[s]["instagram"]) for s in caps if "portrait" in rendered.get(s, {})}
    json.dump({"date": a.date, "posts": caps, "skipped": skipped, "qa": qa_log, "scheduled": {k: v for k, v in sched.items() if v}}, open(os.path.join(out, f"captions{('-' + a.tag) if a.tag else ''}.json"), "w"), indent=1)
    print(f"{len(caps)} series rendered, skipped: {skipped}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--date", default=dt.date.today().isoformat())
    ap.add_argument("--series", default="")
    ap.add_argument("--formats", default="portrait,x")
    ap.add_argument("--tag", default="", help="file-name tag so runs for different teams/players don't overwrite each other")
    ap.add_argument("--params", default="", help="extra selection, e.g. pa=espn:5455089&stat=adjD")
    args = ap.parse_args()
    finish(args, *asyncio.run(run(args)))
