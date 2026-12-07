"""Screenshot + layout audit of a locally served build at several viewport sizes (used by the Preview workflow).

    python3 tools/preview_shots.py --base http://localhost:8765 --out shots [--routes home,rankings,...]

For every route x viewport: a JPEG screenshot (full page, height-capped), plus a report entry with horizontal
overflow (document wider than the viewport), visible native scrollbars on elements, broken images, logo placeholders,
uncaught script errors, and any projected-score ties found in text ("64-64", "64–64").
"""
import argparse, asyncio, json, os, re

VIEWS = {"phone": (390, 844, True), "tablet": (820, 1180, True), "laptop": (1280, 860, False), "wide": (1680, 1000, False)}
DEFAULT = ["radar", "?chart=offdef#radar", "?chart=sched#radar", "?chart=three#radar", "game-play", "?play=illinois~duke~A~demo1#game-play", "?play=kansas~missouri~A~demo3&pt=%7B%22mode%22%3A%22simcast%22%2C%22idx%22%3A220%7D#game-play", "?play=kansas~missouri~A~demo3&pt=%7B%22mode%22%3A%22quick%22%7D#game-play", "?play=illinois~duke~A~demo1&pt=%7B%22idx%22%3A140%7D#game-play", "?play=illinois~duke~A~demo1&pt=%7B%22idx%22%3A9999%7D#game-play", "?play=houston~kansas~N~demo2&pt=%7B%22coach%22%3A%22A%22%2C%22at%22%3A%22half%22%2C%22tl%22%3A%7B%22A%22%3A%5B%5D%2C%22B%22%3A%5B%5D%7D%2C%22to%22%3A%7B%22A%22%3A%5B%5D%2C%22B%22%3A%5B%5D%7D%7D#game-play", "game-legends", "?lg=builder#game-legends", "?lg=challenge#game-legends", "game", "game-myteam", "?myteam=illinois#game-myteam", "game-season", "game-tourney", "home", "today", "scores", "rankings", "slate", "matchup", "wire", "team-illinois", "team-northwestern-st",
           "performance", "record", "history", "methodology", "markets", "quantlab", "bracket", "/era/", "/team/illinois/", "/conference/"]

AUDIT_JS = r"""() => {
  const W = document.documentElement.clientWidth;
  const over = document.documentElement.scrollWidth - W;
  const bars = [];
  for (const el of document.querySelectorAll('body *')) {
    const cs = getComputedStyle(el);
    if (el.scrollWidth > el.clientWidth + 1 && /(auto|scroll)/.test(cs.overflowX) && el.clientHeight > 0) {
      const sb = el.offsetHeight - el.clientHeight;   // native horizontal scrollbar height, 0 when hidden
      if (sb > 0) bars.push((el.tagName + '.' + (el.className || '').toString().slice(0, 60)).trim());
    }
  }
  const broken = [...document.images].filter(i => i.complete && i.naturalWidth === 0 && i.getAttribute('src')).map(i => i.getAttribute('src')).slice(0, 20);
  const wide = [...document.querySelectorAll('body *')].filter(e => { const r = e.getBoundingClientRect(); return r.right > W + 2 && r.width > 0 && getComputedStyle(e).position !== 'fixed'; })
     .slice(0, 8).map(e => e.tagName + '.' + (e.className || '').toString().slice(0, 50));
  const txt = document.body.innerText;
  const ties = [...txt.matchAll(/\b(\d{2,3})\s?[-–]\s?(\d{2,3})\b/g)].filter(m => m[1] === m[2] && +m[1] > 40).map(m => m[0]).slice(0, 10);
  const ph = document.querySelectorAll('[data-qa~="placeholder"],.logo-fallback').length;
  return {overflow_px: over, native_scrollbars: bars.slice(0, 10), broken_images: broken, offscreen: wide, ties, placeholders: ph};
}"""


async def run(a):
    from playwright.async_api import async_playwright
    os.makedirs(a.out, exist_ok=True)
    routes = a.routes.split(",") if a.routes else DEFAULT
    rep = {}
    async with async_playwright() as p:
        br = await p.chromium.launch()
        for vn, (w, h, mob) in VIEWS.items():
            ctx = await br.new_context(viewport={"width": w, "height": h}, is_mobile=mob, has_touch=mob, device_scale_factor=1)
            for r in routes:
                page = await ctx.new_page()
                errs = []
                page.on("pageerror", lambda e: errs.append(str(e)[:200]))
                url = a.base + (r if r.startswith("/") else ("/" + r if r.startswith("?") else "/#" + r))
                try:
                    await page.goto(url, wait_until="networkidle", timeout=45000)
                except Exception as e:
                    errs.append("goto: " + str(e)[:120])
                await page.wait_for_timeout(1800)
                try:   # errors caught by the app's section boundaries never reach pageerror
                    errs += [f"section {x.get('s')}: {x.get('m')}"[:200] for x in (await page.evaluate("window.__cbbqErrors||[]"))]
                except Exception:
                    pass
                try:
                    au = await page.evaluate(AUDIT_JS)
                except Exception as e:
                    au = {"error": str(e)[:200]}
                name = ("p-" if r.startswith("/") else "q-" if r.startswith("?") else "") + (re.sub(r"[^a-z0-9]+", "-", r.lower()).strip("-") or "root")
                fn = f"{name}__{vn}.jpg"
                try:
                    hh = await page.evaluate("document.documentElement.scrollHeight")
                    await page.set_viewport_size({"width": w, "height": min(hh, 4200)})
                    await page.screenshot(path=os.path.join(a.out, fn), type="jpeg", quality=62, full_page=False)
                    await page.set_viewport_size({"width": w, "height": h})
                except Exception as e:
                    errs.append("shot: " + str(e)[:120])
                rep.setdefault(r, {})[vn] = {**au, "errors": errs[:5], "shot": fn}
                await page.close()
            await ctx.close()
        await br.close()
    json.dump(rep, open(os.path.join(a.out, "report.json"), "w"), indent=1)
    bad = {r: {v: {k: x for k, x in d.items() if k != "shot" and x} for v, d in vs.items()} for r, vs in rep.items()}
    print(json.dumps(bad, indent=1)[:6000])


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True); ap.add_argument("--out", default="shots"); ap.add_argument("--routes")
    asyncio.run(run(ap.parse_args()))
