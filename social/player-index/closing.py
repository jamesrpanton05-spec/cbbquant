#!/usr/bin/env python3
"""CBBQuant branded closing slide (follow conversion) for Instagram carousels.

  select(meta_like)  -> {"cta": key, "text": ...} or None     deterministic ~50% split, priority series favoured
  render(cta_key, fmt="feed"|"story") -> html
  python3 closing.py --examples OUTDIR                        render every CTA variant for review

The split is deterministic per post id, so re-rendering a post never flips its arm (clean with/without comparison).
"""
import argparse, hashlib, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import concepts as C

ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
ORANGE = C.ORANGE
SIZES = {"feed": (1080, 1350), "story": (1080, 1920)}

ICONS = {
    "follow": '<svg viewBox="0 0 48 48"><circle cx="20" cy="16" r="8" fill="none" stroke="#fff" stroke-width="3.5"/><path d="M5 40c2-8 8-12 15-12s13 4 15 12" fill="none" stroke="#fff" stroke-width="3.5" stroke-linecap="round"/><path d="M38 14v14M31 21h14" stroke="#FF6A13" stroke-width="4" stroke-linecap="round"/></svg>',
    "comment": '<svg viewBox="0 0 48 48"><path d="M8 10h32a3 3 0 0 1 3 3v18a3 3 0 0 1-3 3H22l-9 8v-8H8a3 3 0 0 1-3-3V13a3 3 0 0 1 3-3z" fill="none" stroke="#fff" stroke-width="3.5" stroke-linejoin="round"/><circle cx="16" cy="22" r="2.6" fill="#FF6A13"/><circle cx="24" cy="22" r="2.6" fill="#FF6A13"/><circle cx="32" cy="22" r="2.6" fill="#FF6A13"/></svg>',
    "save": '<svg viewBox="0 0 48 48"><path d="M13 6h22a2 2 0 0 1 2 2v34l-13-9-13 9V8a2 2 0 0 1 2-2z" fill="none" stroke="#fff" stroke-width="3.5" stroke-linejoin="round"/><path d="M18 17h12" stroke="#FF6A13" stroke-width="4" stroke-linecap="round"/></svg>',
    "share": '<svg viewBox="0 0 48 48"><path d="M43 6 5 21l15 6 6 15z" fill="none" stroke="#fff" stroke-width="3.5" stroke-linejoin="round"/><path d="M20 27 43 6" stroke="#FF6A13" stroke-width="3.5" stroke-linecap="round"/></svg>',
}
CTAS = {
    "follow_daily": ("follow", "Follow for daily college basketball analytics."),
    "follow_picks": ("follow", "Follow for tomorrow's picks."),
    "rankings_wrong": ("comment", "Think we've got it wrong? Drop your rankings below."),
    "ranked_higher": ("comment", "Who should be ranked higher?"),
    "follow_history": ("follow", "Follow for more historical matchups."),
    "save_gameday": ("save", "Save this for game day."),
    "send_fan": ("share", "Send this to a college basketball fan."),
}
# most relevant CTA(s) per content series; when there are two, the post id picks one (both get exposure)
BY_SERIES = {
    "POWER RANKINGS": ["rankings_wrong", "ranked_higher"],
    "RISERS": ["ranked_higher"], "FALLERS": ["ranked_higher"],
    "THE ARCHIVES": ["follow_history"],
    "THE QUANT PICK": ["follow_picks"],
    "WEEKEND WATCHLIST": ["save_gameday"],
    "UPSET WATCH": ["save_gameday", "send_fan"],
    "UPSET ALERT": ["send_fan"], "STATEMENT WIN": ["send_fan"],
    "PLAYER OF THE NIGHT": ["send_fan", "follow_daily"], "ON A HEATER": ["follow_daily", "send_fan"],
    "UNDER THE RADAR": ["send_fan", "follow_daily"],
    "THE FRAUD INDEX": ["rankings_wrong"], "THE MARKET IS WRONG": ["ranked_higher"], "THE CBBQUANT STOCK EXCHANGE": ["send_fan"],
    "CONTENDERS OR PRETENDERS": ["save_gameday"], "PLAYER POWER RANKINGS": ["ranked_higher"],
}
PRIORITY = {"POWER RANKINGS", "PLAYER POWER RANKINGS", "THE FRAUD INDEX", "THE MARKET IS WRONG", "THE CBBQUANT STOCK EXCHANGE", "CONTENDERS OR PRETENDERS", "THE ARCHIVES", "WEEKEND WATCHLIST", "PLAYER OF THE NIGHT", "ON A HEATER", "UNDER THE RADAR", "RISERS", "FALLERS"}
FOLLOW_LINE = "Follow @cbbquant for daily projections, player rankings and advanced analytics."


def cfg():
    """config.json closing_slide, with the rates learned by social/metrics.py (insights.json) taking over once set."""
    try:
        c = dict(json.load(open(os.path.join(ROOT, "social", "config.json"))).get("closing_slide", {}))
    except Exception:
        c = {}
    try:
        lr = json.load(open(os.path.join(ROOT, "social", "insights.json"))).get("closing_rates") or {}
        if lr.get("lift") is not None and not c.get("always"):
            c.update({k: lr[k] for k in ("priority_rate", "other_rate") if k in lr})
    except Exception:
        pass
    return c


def _u(key):
    return int(hashlib.sha256(key.encode()).hexdigest()[:8], 16) / 0xFFFFFFFF


def select(post_id, series, kind, n_slides):
    """Closing slide for this post? Priority series (rankings, history, player features, weekend previews) get it
    most of the time, other carousels less often, for roughly half overall. Single-image posts are only eligible in
    priority series (the closer turns them into a two-slide carousel)."""
    c = cfg()
    if c.get("enabled") is False:
        return None
    if not c.get("always"):                         # owner decision 2026-12-06: every auto post ends with the closer
        pri = series in PRIORITY or kind in ("player", "featured")
        if n_slides < 2 and not pri:
            return None
        rate = c.get("priority_rate", .85) if pri else c.get("other_rate", .35)
        if _u("closer:" + post_id) >= rate:
            return None
    opts = BY_SERIES.get(series) or ["follow_daily"]
    key = opts[int(_u("cta:" + post_id) * len(opts)) % len(opts)]
    return {"cta": key, "text": CTAS[key][1], "icon": CTAS[key][0]}


def attach(out, meta):
    """Append the branded closing slide (feed + story frame) to an already packaged post that has none yet, and
    update its slide list and checksum. Used by the generators that build single-image posts (studio graphics,
    rivalry files, franchise features, breaking events)."""
    if meta.get("closing") or not meta.get("slides"):
        return meta
    pid = meta.get("id") or f"{meta.get('date')}/{os.path.basename(out)}"
    close = select(pid, meta.get("series", ""), meta.get("kind", ""), len(meta["slides"]))
    if not close:
        return meta
    import daily as DL
    n = len(meta["slides"]) + 1
    DL.shoot(render(close["cta"], "feed", meta.get("series")), os.path.join(out, f"post-{n}.png"))
    meta["slides"] = meta["slides"] + [f"post-{n}.png"]
    if meta.get("story"):
        sw, sh = DL.SIZES["story"]
        DL.shoot(render(close["cta"], "story", meta.get("series")), os.path.join(out, f"story-{n}.png"), sw, sh)
        meta["story"] = meta["story"] + [f"story-{n}.png"]
    meta["sha256"] = DL.slides_sha(out, meta["slides"])
    if meta.get("format") == "image":
        meta["format"] = "carousel"
    meta["closing"] = close
    return meta


def _chart(w, h, story):
    """Subtle statistical texture: grid, a rising line series with nodes, and faint bars."""
    top, bot = (300, 980) if story else (190, 660)
    grid = "".join(f'<line x1="0" x2="{w}" y1="{y}" y2="{y}" stroke="rgba(255,255,255,.045)" stroke-width="1.5"/>' for y in range(top, bot, 80))
    grid += "".join(f'<line y1="{top}" y2="{bot}" x1="{x}" x2="{x}" stroke="rgba(255,255,255,.03)" stroke-width="1.5"/>' for x in range(60, w, 120))
    pts = [(790, .80), (840, .70), (890, .74), (940, .52), (990, .56), (1040, .34), (1080, .22)]
    ys = [(x, top + (bot - top) * f) for x, f in pts]
    line = " ".join(f"{x},{y:.0f}" for x, y in ys)
    area = f"790,{bot} " + line + f" 1080,{bot}"
    nodes = "".join(f'<circle cx="{x}" cy="{y:.0f}" r="7" fill="#15171b" stroke="{ORANGE}" stroke-width="3" opacity=".55"/>' for x, y in ys[1:-1])
    bars = "".join(f'<rect x="{800 + i * 48}" y="{bot - hh}" width="28" height="{hh}" fill="rgba(255,255,255,.035)"/>'
                   for i, hh in enumerate([70, 110, 95, 160, 140, 210]))
    ticks = "".join(f'<text x="{w - 18}" y="{y - 10}" text-anchor="end" font-family="DMSans" font-weight="800" font-size="15" letter-spacing="2" fill="rgba(255,255,255,.16)">{v}</text>'
                    for y, v in zip(range(top + 80, bot, 160), (".612", ".548", ".491", ".437")))
    return (f'<svg class="chart" viewBox="0 0 {w} {h}" width="{w}" height="{h}">'
            f'<defs><linearGradient id="ar" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{ORANGE}" stop-opacity=".16"/>'
            f'<stop offset="1" stop-color="{ORANGE}" stop-opacity="0"/></linearGradient></defs>'
            f'{grid}{bars}<polygon points="{area}" fill="url(#ar)"/>'
            f'<polyline points="{line}" fill="none" stroke="{ORANGE}" stroke-width="5" stroke-linejoin="round" stroke-linecap="round" opacity=".55"/>{nodes}{ticks}</svg>')


CSS = f"""
.chart{{position:absolute;inset:0}}
.bg{{position:absolute;inset:0;background:radial-gradient(80% 55% at 85% 30%,rgba(255,106,19,.10),transparent 60%),
  radial-gradient(120% 90% at 10% 100%,#0b0c0f,transparent 60%),linear-gradient(180deg,#1b1d22,#121317 70%,#0d0e11)}}
.top{{position:absolute;left:64px;right:64px;display:flex;align-items:center;justify-content:space-between}}
.top .b{{display:flex;align-items:center;gap:14px;font-family:DMSans;font-weight:800;font-size:22px;letter-spacing:6px;color:#fff}}
.top .b img{{width:50px;height:50px}} .top .b i{{font-style:normal;color:{ORANGE}}}
.top .t{{font-family:DMSans;font-weight:800;font-size:16px;letter-spacing:6px;color:rgba(255,255,255,.55)}}
.rule{{position:absolute;left:64px;right:64px;height:2px;background:linear-gradient(90deg,{ORANGE},rgba(255,106,19,.15) 45%,rgba(255,255,255,.06))}}
.hl{{position:absolute;left:60px;font-family:Anton;color:#fff;line-height:.9;letter-spacing:1px;text-shadow:0 10px 40px rgba(0,0,0,.5)}}
.hl .o{{color:{ORANGE}}}
.bar{{position:absolute;left:64px;width:132px;height:10px;background:{ORANGE}}}
.fol{{position:absolute;left:62px;font-family:Anton;color:#fff;line-height:1}}
.fol .o{{color:{ORANGE}}}
.sub{{position:absolute;left:64px;right:64px;font-family:DMSans;font-weight:600;color:rgba(255,255,255,.72);letter-spacing:.5px}}
.cta{{position:absolute;left:64px;right:64px;display:flex;align-items:center;gap:26px;padding:28px 34px;border-radius:18px;
  background:linear-gradient(90deg,rgba(255,106,19,.16),rgba(255,106,19,.04));border:2px solid rgba(255,106,19,.55)}}
.cta svg{{width:58px;height:58px;flex:none}}
.cta div{{font-family:DMSans;font-weight:800;color:#fff;line-height:1.18}}
.foot{{position:absolute;left:64px;right:64px;display:flex;align-items:center;justify-content:space-between}}
.foot .u{{font-family:Anton;font-size:46px;color:#fff;letter-spacing:2px}} .foot .u i{{font-style:normal;color:{ORANGE}}}
.foot img{{width:132px;height:132px;border-radius:50%;box-shadow:0 0 0 1px rgba(255,106,19,.25),0 18px 50px rgba(0,0,0,.6)}}
"""


LABEL = {"THE QUANT PICK": "TODAY'S PICKS"}          # internal series names fans never see


def render(cta_key="follow_daily", fmt="feed", series=None):
    w, h = SIZES[fmt]
    story = fmt == "story"
    icon, text = CTAS[cta_key]
    q = C.b64(os.path.join(ROOT, "assets", "q-192.png"), "image/png")
    badge = C.b64(os.path.join(ROOT, "assets", "logo-512.png"), "image/png")
    y0 = 150 if story else 50                       # story: clear of Instagram's top UI
    hl = 170 if story else 158
    yh = y0 + (230 if story else 150)
    yb = yh + hl * 3 * .9 + (80 if story else 58)
    yf = yb + (80 if story else 62)
    ys = yf + (122 if story else 108)
    yc = ys + (120 if story else 94)
    tsize = 36 if len(text) < 34 else 32
    body = (f'<div class="bg"></div>{_chart(w, h, story)}'
            f'<div class="top" style="top:{y0}px"><div class="b"><img src="{q}"><span>CBB<i>QUANT</i></span></div>'
            f'<div class="t">{C.esc(LABEL.get(series, series or "COLLEGE BASKETBALL ANALYTICS").upper())}</div></div>'
            f'<div class="rule" style="top:{y0 + 78}px"></div>'
            f'<div class="hl" style="top:{yh}px;font-size:{hl}px">THE GAME.<br>BEYOND THE<br><span class="o">BOX SCORE.</span></div>'
            f'<div class="bar" style="top:{yb:.0f}px"></div>'
            f'<div class="fol" style="top:{yf:.0f}px;font-size:{96 if story else 88}px">FOLLOW <span class="o">@CBBQUANT</span></div>'
            f'<div class="sub" style="top:{ys:.0f}px;font-size:{31 if story else 29}px">Daily projections. Player rankings. Advanced analytics.</div>'
            f'<div class="cta" style="top:{yc:.0f}px">{ICONS[icon]}<div style="font-size:{tsize}px">{C.esc(text)}</div></div>'
            f'<div class="foot" style="bottom:{250 if story else 54}px"><div class="u">CBBQUANT<i>.COM</i></div><img src="{badge}"></div>')
    return C.page(body, CSS, "#121317", w, h)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--examples", required=True)
    a = ap.parse_args()
    import daily as DL
    os.makedirs(a.examples, exist_ok=True)
    for k in CTAS:
        DL.shoot(render(k, "feed"), os.path.join(a.examples, f"closing-{k}.png"))
    DL.shoot(render("save_gameday", "story", "WEEKEND WATCHLIST"), os.path.join(a.examples, "closing-story.png"), *SIZES["story"])
    print("ok")
