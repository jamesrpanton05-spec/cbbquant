"""Content Studio batch: render a day's series graphics + captions from the internal build (never public).

    python3 tools/studio_batch.py --base http://localhost:8766 --date 2026-12-05 [--series top25,preview] [--formats portrait,x]
Writes social/studio/<date>/<series>-<format>.png and captions.json. Series with nothing to show (e.g. no upsets
today) are skipped and listed with the reason.
"""
import argparse, asyncio, base64, datetime as dt, json, os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DAILY = ["top25", "tarmovers", "scores", "preview", "upsets", "mvm", "ptarmovers"]
WEEKLY = {0: ["confpower"], 2: ["historical"], 4: ["weekend"], 5: ["weekend"]}
NAMES = {"top25": "The CBBQuant 25", "tarmovers": "Stock Up / Stock Down", "scores": "The Quant Report", "ptarmovers": "Player Stock Watch",
         "preview": "Game of the Day", "historical": "What If? Historical Matchups", "confpower": "Conference Power Index", "upsets": "Upset Watch",
         "ncaa": "March Madness Monitor", "mvm": "Model vs. Market", "weekend": "Weekend Preview"}


def plan(date):
    d = dt.date.fromisoformat(date)
    s = DAILY + WEEKLY.get(d.weekday(), [])
    if d.month in (2, 3):
        s.append("ncaa")
    return s


async def run(a):
    from playwright.async_api import async_playwright
    out = os.path.join(ROOT, "social", "studio", a.date)
    os.makedirs(out, exist_ok=True)
    series = a.series.split(",") if a.series else plan(a.date)
    fmts = a.formats.split(",")
    caps, skipped = {}, {}
    async with async_playwright() as p:
        br = await p.chromium.launch()
        pg = await br.new_page(viewport={"width": 1400, "height": 1000})
        logs = []
        pg.on("console", lambda m: logs.append(m.text[:200]))
        pg.on("pageerror", lambda e: logs.append("pageerror: " + str(e)[:200]))
        for s in series:
            for f in fmts:
                await pg.goto(f"{a.base}/?r={s}{f}#studio?tpl={s}&fmt={f}", wait_until="domcontentloaded")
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
                open(os.path.join(out, f"{s}-{f}.png"), "wb").write(base64.b64decode(st["png"].split(",", 1)[1]))
                caps.setdefault(s, {"series": NAMES.get(s, s), "title": st["title"], **st["captions"], "files": []})["files"].append(f"{s}-{f}.png")
        await br.close()
    json.dump({"date": a.date, "posts": caps, "skipped": skipped}, open(os.path.join(out, "captions.json"), "w"), indent=1)
    print(f"{len(caps)} series rendered, skipped: {skipped}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--date", default=dt.date.today().isoformat())
    ap.add_argument("--series", default="")
    ap.add_argument("--formats", default="portrait,x")
    asyncio.run(run(ap.parse_args()))
