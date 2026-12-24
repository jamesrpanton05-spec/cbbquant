"""Rendered-page tests for cbbquant.com (desktop + mobile). Used before every deploy (against a local staging copy
of dist/) and after it (against production), and by the availability monitor.

    python3 tools/site_tests.py --base http://localhost:8765 [--expect-build SHA] [--smoke] [--isolation] [--shots qa]

Checks per page: no uncaught script errors, no section-error fallbacks, header + navigation rendered, the page's
own content present (selector or text), and structural size against the last known-good build (regression).
Exit code != 0 = failed.
"""
import argparse
import asyncio
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# route, must-contain text, optional selector with min count
ROUTES = [
    ("home", "DATA DESK", None), ("game", "YOUR GAME", None), ("game-tourney", "Build your tournament", None), ("game-play", "Tip it off", None), ("wire", "QuantWire", None), ("today", None, None), ("scores", None, None),
    ("markets", "Markets", "tbody tr", 1), ("availability", "Availability", None), ("slate", None, None),
    ("rankings", None, "tbody tr", 50), ("matchup", None, None), ("quantlab", "QuantLab", None),
    ("conftourney", "Conference tournament", "tbody tr", 5), ("bracket", None, None), ("record", None, None),
    ("performance", "Model Performance Center", None), ("methodology", "How CBBQuant works", None), ("history", None, None),
    ("team-illinois", "Illinois", None), ("player-5174954", "Krivas", None),
]
SMOKE = ["home", "rankings", "team-illinois", "performance"]
STATIC = [("/team/illinois/", "Illinois"), ("/player/5174954/", "Krivas"), ("/conference/b10/", "B10"), ("/sitemap.xml", "<urlset")]
# Instagram downloads post images from the public site: every scheduled post's slides must be reachable
def _slate_size():
    """Number of games on today's slate in the data.json being shipped (None if unreadable)."""
    try:
        return len(json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data.json"))).get("games") or [])
    except Exception:
        return None


def post_images():
    import glob
    out = []
    for f in glob.glob(os.path.join(ROOT, "social", "posts", "*", "*", "post.json")):
        try:
            m = json.load(open(f))
        except Exception:
            continue
        if m.get("status") in ("scheduled", "held") and m.get("slides"):
            out.append("/" + os.path.relpath(os.path.join(os.path.dirname(f), m["slides"][0]), ROOT))
    return out[:20]
IGNORE = ("CORS", "ERR_FAILED", "Failed to load resource", "net::", "espn.com")
VIEWPORTS = {"desktop": dict(viewport={"width": 1300, "height": 900}),
             "mobile": dict(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, device_scale_factor=2)}


async def run(a):
    from playwright.async_api import async_playwright
    fails, metrics = [], {}
    routes = [r for r in ROUTES if not a.smoke or r[0] in SMOKE]
    bust = f"?t={int(time.time())}"
    async with async_playwright() as p:
        kw = {"executable_path": a.chrome} if a.chrome else {}
        br = await p.chromium.launch(**kw)
        for vp, opts in VIEWPORTS.items():
            ctx = await br.new_context(**opts)
            page = await ctx.new_page()
            errs = []
            page.on("pageerror", lambda e: errs.append(str(e)))
            secerr = []
            page.on("console", lambda m: secerr.append(m.text) if "[cbbq-section-error]" in m.text else None)
            if a.expect_build:
                ok = False
                for i in range(a.build_wait // 15 + 1):
                    await page.goto(a.base + "/" + bust + str(i), wait_until="domcontentloaded")
                    b = await page.get_attribute('meta[name="cbbq-build"]', "content")
                    if b == a.expect_build:
                        ok = True
                        break
                    await asyncio.sleep(15)
                if not ok:
                    fails.append(f"[{vp}] production still serving build {b}, expected {a.expect_build}")
                    break
            for route, text, *sel in routes:
                errs.clear(); secerr.clear()
                url = f"{a.base}/{bust}#{route}"
                try:
                    await page.goto(url, wait_until="domcontentloaded", timeout=45000)
                    await page.wait_for_selector("header, nav", timeout=20000)
                    await page.wait_for_timeout(3500 if route in ("conftourney", "markets", "performance") else 2500)
                except Exception as e:
                    fails.append(f"[{vp}] #{route}: did not render ({str(e)[:120]})")
                    continue
                body = await page.inner_text("body")
                se = await page.query_selector_all("[data-section-error]")
                real = [e for e in errs if not any(x in e for x in IGNORE)]
                if real:
                    fails.append(f"[{vp}] #{route}: script error: {real[0][:200]}")
                if se:
                    fails.append(f"[{vp}] #{route}: section fell back to 'unavailable' {secerr[:2]}")
                if text and text.lower() not in body.lower():
                    fails.append(f"[{vp}] #{route}: expected text '{text}' not found")
                n = None
                if sel and sel[0]:
                    n = len(await page.query_selector_all(sel[0]))
                    need = sel[1]
                    # A day with no D-I games (Christmas Eve, Dec 24 2026) leaves Markets legitimately empty: accept
                    # that only when today's slate really is empty AND the page says so explicitly.
                    if route == "markets" and _slate_size() == 0:
                        need = 0
                        if "0 of 0 games" not in body:
                            fails.append(f"[{vp}] #markets: empty slate but the page does not show its empty state")
                    if n < need:
                        fails.append(f"[{vp}] #{route}: {sel[0]} count {n} < {need}")
                metrics[f"{vp}:{route}"] = {"chars": len(body), "rows": n}
                if a.shots:
                    os.makedirs(a.shots, exist_ok=True)
                    await page.screenshot(path=os.path.join(a.shots, f"{vp}-{route}.png"))
            if a.isolation and vp == "desktop":
                # a broken feature module must not take anything else down
                await page.route("**/assets/features/quantlab.js*", lambda r: r.fulfill(status=200, content_type="application/javascript", body="this is { not valid js"))
                errs.clear()
                await page.goto(f"{a.base}/{bust}x#quantlab", wait_until="domcontentloaded")
                await page.wait_for_timeout(2500)
                if not await page.query_selector("[data-section-error]"):
                    fails.append("[isolation] broken QuantLab module did not show the contained fallback")
                if not await page.query_selector("header, nav"):
                    fails.append("[isolation] broken QuantLab module took down the page shell")
                await page.goto(f"{a.base}/{bust}y#rankings", wait_until="domcontentloaded")
                await page.wait_for_timeout(2500)
                if len(await page.query_selector_all("tbody tr")) < 50:
                    fails.append("[isolation] rankings did not render after a feature failure")
                await page.unroute("**/assets/features/quantlab.js*")
            await ctx.close()
        if not a.smoke:
            ctx = await br.new_context()
            pg = await ctx.new_page()
            for path in post_images():
                r = await pg.request.get(a.base + path)
                if r.status != 200:
                    fails.append(f"[instagram] scheduled post image not served: {path} ({r.status})")
            for path, text in STATIC:
                r = await pg.goto(a.base + path, wait_until="domcontentloaded")
                c = await pg.content()
                if not r or r.status != 200 or text not in c:
                    fails.append(f"[static] {path}: status {r.status if r else '—'}, text {'ok' if text in c else 'missing'}")
            await ctx.close()
        await br.close()
    # regression against last known-good metrics
    try:                                                   # slate size: a light Sunday is not a regression
        slate = len(json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data.json")))["games"])
    except Exception:
        slate = None
    if slate is not None:
        metrics["_slate"] = {"games": slate}
    if a.baseline and os.path.exists(a.baseline):
        base = json.load(open(a.baseline))
        bslate = (base.get("_slate") or {}).get("games") or (base.get("desktop:markets") or {}).get("rows")
        f = min(1.0, max(slate, 1) / bslate) if slate is not None and bslate else 1.0
        for k, m in metrics.items():
            b = base.get(k)
            if not b or k == "_slate" or "chars" not in m:
                continue
            empty_markets = k.endswith(":markets") and slate == 0      # no games today: empty state is checked above
            if b.get("rows") and m.get("rows") is not None and m["rows"] < .6 * b["rows"] * f and not empty_markets:
                fails.append(f"[regression] {k}: {m['rows']} rows vs {b['rows']} in the last good build (slate {slate} vs {bslate})")
            if b.get("chars") and m["chars"] < .5 * b["chars"] * max(f, .35):
                fails.append(f"[regression] {k}: page text shrank to {m['chars']} chars from {b['chars']}")
    if a.metrics_out:
        json.dump(metrics, open(a.metrics_out, "w"))
    return fails


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--expect-build")
    ap.add_argument("--build-wait", type=int, default=420)
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--isolation", action="store_true")
    ap.add_argument("--shots")
    ap.add_argument("--baseline")
    ap.add_argument("--metrics-out")
    ap.add_argument("--chrome")
    a = ap.parse_args()
    f = asyncio.run(run(a))
    for x in f:
        print("FAIL", x)
    print("PASS" if not f else f"{len(f)} failure(s)")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        open(os.environ["GITHUB_STEP_SUMMARY"], "a").write(("### Site tests: PASS\n" if not f else "### Site tests: FAIL\n" + "\n".join(f"- {x}" for x in f)) + "\n")
    sys.exit(1 if f else 0)
