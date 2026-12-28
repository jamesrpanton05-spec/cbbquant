#!/usr/bin/env python3
"""PLAYER POWER RANKINGS: the weekly photo-first carousel (every Monday, 9:13 AM CT). The only renderer for this series.

  python3 social/player-index/power_rankings.py run     [--date D]             package today's edition (safe to repeat)
  python3 social/player-index/power_rankings.py preview [--date D] --out DIR   render only, nothing is scheduled
        --cover school | --pid espn:123    force the school-color cover / test another player as No. 1

  slide 1  full-frame photograph of the No. 1 player, PLAYER POWER RANKINGS, "No. 1 — name", school logo upper right.
           No publishable photo that is sharp enough (or it fails visual QA): the school-color cover, never a skipped week.
  slide 2  the top 10: logo, name, school, movement since the previous weekly edition, pTAR
  slide 3  the CBBQuant follow graphic (closing.py)

Design approved by the owner, Dec 2026. Do not redesign without his request. Type: Barlow Semi Condensed ExtraBold
(headline) and Inter Tight (everything else), both SIL OFL, in fonts/. Every package is stamped with RENDERER;
social/guard.py refuses this series from any other renderer. If the rankings change before the post goes out, `run`
rebuilds it.
"""
import argparse, datetime as dt, glob, json, os, sys
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import closing as CL
import concepts as C
import daily as DL
import photos as PH

ROOT, CT, UTC = DL.ROOT, ZoneInfo("America/Chicago"), dt.timezone.utc
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import rank_archive as RA

SERIES, SLUG, RENDERER = "PLAYER POWER RANKINGS", "player-power-rankings", "photo-first-v1"
SLOT, STALE = dt.time(9, 13), dt.time(23, 0)          # CT
W, H = 1080, 1350
MAX_UPSCALE = 1.7                                     # a smaller source looks soft at full bleed: use the school cover
UP, DOWN = "#35c27a", "#e5564f"


# ------------------------------------------------------------------ data
def key(pid):
    return str(pid).split(":")[-1]


def top(D, n=10):
    return sorted((p for p in D.players if p.get("rk")), key=lambda p: p["rk"])[:n]


def data_date(D):
    P = json.load(open(os.path.join(ROOT, "players.json")))
    try:
        return dt.datetime.strptime(P["asOf"].strip(), "%b %d, %Y").date().isoformat()
    except Exception:
        return D.date


def movement(rows, date):
    """({pid: {'dir','n'}}, previous edition date) against the archived rankings one week back; ({}, None) without them."""
    bdate, base = RA.baseline(date)
    if not base:
        return {}, None
    out = {}
    for p in rows:
        prev = (base.get(str(p["pid"])) or {}).get("rank")
        if prev is None or prev > 10:
            out[p["pid"]] = {"dir": "new", "n": 0}
        else:
            d = prev - p["rk"]
            out[p["pid"]] = {"dir": "up" if d > 0 else "down" if d < 0 else "same", "n": abs(d)}
    return out, bdate


def cover_photo(pid):
    """Sharpest photo of the player with recorded publication rights: {'file','credit','focus'} or None."""
    from PIL import Image
    k = key(pid)
    if not DL.PR.publishable(k):
        return None
    ap = (PH.rj(PH.APPROVED, {}) or {}).get(k) or {}
    cr = PH.credits().get(k) or {}
    line = lambda r: " / ".join(x for x in ((r.get("credit") or "").strip(), (r.get("license") or "").strip()) if x and not x.startswith("Owner-approved"))
    pool = [{"file": os.path.join(HERE, "photos", f"{k}-full.jpg"), "credit": line(cr or ap), "focus": ap.get("focus")}]
    pool += [{"file": os.path.join(HERE, "photos", a["file"]), "credit": line(a), "focus": a.get("focus")}
             for a in ap.get("alternates", []) if a.get("license") and a.get("file")]
    best = None
    for x in pool:
        if not os.path.exists(x["file"]):
            continue
        iw, ih = Image.open(x["file"]).size
        x["scale"] = max(W / iw, H / ih)
        if x["scale"] <= MAX_UPSCALE and (best is None or x["scale"] < best["scale"]):
            best = x
    return best


# ------------------------------------------------------------------ rendering
_FONTS = None


def fonts():
    global _FONTS
    if _FONTS is None:
        f = lambda fam, fn, w: f"@font-face{{font-family:'{fam}';font-weight:{w};src:url({C.b64(os.path.join(HERE, 'fonts', fn), 'font/ttf')})}}"
        _FONTS = f("Barlow SC", "BarlowSemiCondensed-ExtraBold.ttf", 800) + f("Barlow SC", "BarlowSemiCondensed-SemiBold.ttf", 600) + f("Inter Tight", "InterTight.ttf", "100 900")
    return _FONTS


def page(body, bg):
    """Clean page: no grain, texture or vignette over the photograph."""
    return (f"<!doctype html><html><head><meta charset='utf-8'><style>{fonts()}*{{margin:0;padding:0;box-sizing:border-box}}html,body{{background:#000}}"
            f"#cv{{position:relative;width:{W}px;height:{H}px;overflow:hidden;background:{bg};color:#fff;font-family:'Inter Tight'}}"
            f"#cv>div,#cv>img{{position:absolute}}</style></head><body><div id='cv'>{body}</div></body></html>")


def esc(s):
    return C.esc(s.replace("'", "\u2019"))


def name_of(p):
    return esc(p["n"])


def has_logo(D, tid):
    return (D.M.get(tid) or {}).get("status") == "ok" and bool(DL.logo_file(tid))


def clean_mark(tid):
    """logo_file(), minus stray registration specks some files carry in their corners (UConn). The mark itself, including
    any TM sign, is untouched: only tiny specks sitting in at least three of the four corners are dropped."""
    f = DL.logo_file(tid)
    import numpy as np
    from PIL import Image
    from scipy import ndimage
    im = Image.open(f).convert("RGBA"); px = np.array(im); ah = px[..., 3] > 8
    lab, n = ndimage.label(ah, structure=np.ones((3, 3)))
    if n < 4:
        return f
    hh, ww = ah.shape; specks = {}
    for i, (sy, sx) in enumerate(ndimage.find_objects(lab), 1):
        if (sy.stop - sy.start) < .04 * hh and (sx.stop - sx.start) < .04 * ww:
            top_, left = sy.start < .02 * hh, sx.start < .02 * ww
            if (top_ or sy.stop > .98 * hh) and (left or sx.stop > .98 * ww):
                specks[(top_, left)] = i
    if len(specks) < 3:
        return f
    px[np.isin(lab, list(specks.values()))] = 0
    out = os.path.join(DL.TRIM_DIR, f"{tid}-clean.png"); os.makedirs(DL.TRIM_DIR, exist_ok=True)
    im = Image.fromarray(px); im.crop(im.getchannel("A").getbbox()).save(out)
    return out


def mark(D, tid, bw, bh, bg):
    """The school's licensed mark, unaltered, sized by visible artwork. A mark that would sink into the background gets a
    crisp white keyline; never a glow or a shadow."""
    from PIL import Image
    f = clean_mark(tid)
    w0, h0 = Image.open(f).size
    a, area = w0 / h0, (min(bw, bh) * .9) ** 2
    w, h = (area * a) ** .5, (area / a) ** .5
    k = min(1, bw / w, bh / h); w, h = w * k, h * k
    m = D.M.get(tid) or {}
    tone, B = DL._hex_rgb(m.get("tone") or m.get("bright") or "#ffffff"), DL._hex_rgb(bg)
    sink = DL._contrast(tone, B) < 2.2 or sum((x - y) ** 2 for x, y in zip(tone, B)) ** .5 < 110
    o = max(1.2, min(w, h) / 130)
    line = " ".join(f"drop-shadow({x * o:.1f}px {y * o:.1f}px 0 #fff)" for x, y in ((1, 0), (-1, 0), (0, 1), (0, -1)))
    return (f'<div data-qa="logo" data-tid="{tid}" style="width:{bw}px;height:{bh}px;display:flex;align-items:center;justify-content:center">'
            f'<img src="{C.b64(f, "image/png")}" style="width:{w:.0f}px;height:{h:.0f}px{";filter:" + line if sink else ""}"></div>')


def _brand(plain=False):
    q = "#fff" if plain else C.ORANGE
    return f'<div style="left:64px;top:66px;font-weight:800;font-size:21px;letter-spacing:5px">CBB<span style="color:{q}">QUANT</span></div>'


def _headline(p):
    who = f"No. 1 \u2014 {name_of(p)}"
    return (f'<div style="left:60px;bottom:188px;font-family:\'Barlow SC\';font-weight:800;font-size:153px;line-height:.9;letter-spacing:-1px;white-space:nowrap">PLAYER POWER<br>RANKINGS</div>'
            f'<div style="left:64px;bottom:106px;font-family:\'Barlow SC\';font-weight:600;font-size:{min(50, int(940 / max(1, len(who)) / .47))}px;line-height:1.1;white-space:nowrap">{who}</div>')


def school_color(D, tid):
    """Background for the school cover, taken from the school's own palette: its dark color when the mark has one (Illinois
    navy, Purdue black), else its main color, deepened only as far as white type needs."""
    import colorsys
    from PIL import Image
    main = DL._hex_rgb(D.team(tid).get("color"))
    if has_logo(D, tid):
        im = Image.open(DL.logo_file(tid)).convert("RGBA"); im.thumbnail((128, 128))
        n, tot = {}, 0
        for r, g, b, a in list(im.getdata()):
            if a < 200:
                continue
            _, l, sat = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
            tot += 1
            if l < .3 and (sat > .35 or l < .15):
                n.setdefault((r // 32, g // 32, b // 32), []).append((r, g, b))
        if n:
            px = max(n.values(), key=len)
            dark = tuple(sorted(v[i] for v in px)[len(px) // 2] for i in range(3))
            if len(px) >= .1 * tot and sum((x - y) ** 2 for x, y in zip(dark, main)) ** .5 > 60:
                main = tuple(max(v, 14) for v in dark)
    while DL._contrast(main, (255, 255, 255)) < 3.4:
        main = tuple(v * .96 for v in main)
    return "#%02x%02x%02x" % tuple(int(v) for v in main)


def render_cover(D, p, photo):
    tid = p["t"]
    if photo:
        fx, fy = (float(v) for v in photo["focus"].split(",")) if photo.get("focus") else (50, 30)
        logo = f'<div style="right:56px;top:48px">{mark(D, tid, 124, 124, "#101010")}</div>' if has_logo(D, tid) else ""
        credit = f'<div style="right:64px;bottom:46px;font-weight:500;font-size:17px;color:rgba(255,255,255,.78)">Photo: {C.esc(photo["credit"])}</div>' if photo["credit"] else ""
        body = (f'<img src="{C.b64(photo["file"], "image/jpeg")}" style="inset:0;width:{W}px;height:{H}px;object-fit:cover;object-position:{fx}% {fy}%">'
                f'<div style="left:0;right:0;top:0;height:230px;background:linear-gradient(180deg,rgba(0,0,0,.38),transparent)"></div>'
                f'<div style="left:0;right:0;bottom:0;height:760px;background:linear-gradient(0deg,rgba(0,0,0,.86) 0%,rgba(0,0,0,.74) 34%,rgba(0,0,0,.42) 66%,transparent 100%)"></div>'
                f'{_brand()}{logo}{_headline(p)}{credit}')
        return page(body, "#000")
    # no suitable photo: flat school color with the school's mark as the picture
    bg = school_color(D, tid)
    if has_logo(D, tid):
        art = f'<div style="left:{(W - 640) // 2}px;top:190px">{mark(D, tid, 640, 600, bg)}</div>'
    else:                                             # no licensed mark: the school's name, set large
        nm = D.team(tid)["name"].upper()
        art = f'<div style="left:64px;top:300px;width:950px;font-family:\'Barlow SC\';font-weight:800;font-size:{min(190, int(940 / max(len(x) for x in nm.split()) / .62))}px;line-height:.9;color:rgba(255,255,255,.3)">{esc(nm)}</div>'
    return page(f'{art}{_brand(plain=True)}{_headline(p)}', bg)


def _move(m):
    if not m:
        return ""
    if m["dir"] == "new":
        return f'<span style="color:{UP};font-size:22px;font-weight:700;letter-spacing:1px">NEW</span>'
    if m["dir"] == "same":
        return '<span style="color:#7d838b;font-size:28px;font-weight:600">\u2013</span>'
    up = m["dir"] == "up"
    tri = "0,14 16,14 8,0" if up else "0,0 16,0 8,14"
    return (f'<svg width="16" height="14" viewBox="0 0 16 14" style="margin-right:8px"><polygon points="{tri}" fill="{UP if up else DOWN}"/></svg>'
            f'<span style="color:{UP if up else DOWN};font-size:28px;font-weight:700">{m["n"]}</span>')


def render_table(D, rows, date):
    mv, prev = movement(rows, date)
    label = dt.date.fromisoformat(date).strftime("%B %-d, %Y").upper()
    grid = "display:grid;grid-template-columns:62px 82px minmax(0,1fr) 130px 120px;align-items:center"
    small = "font-weight:600;font-size:18px;letter-spacing:2px;color:#9aa0a8"
    out = ""
    for p in rows:
        t = D.team(p["t"])
        logo = mark(D, p["t"], 62, 58, "#0e1014") if has_logo(D, p["t"]) else \
            f'<div style="width:10px;height:54px;margin-left:26px;background:{t.get("color") or "#888"}"></div>'
        out += (f'<div style="{grid};height:98px;border-bottom:1px solid rgba(255,255,255,.13)">'
                f'<div style="font-size:34px;font-weight:700;color:{"#fff" if p["rk"] == 1 else "#8f959d"}">{p["rk"]}</div><div>{logo}</div>'
                f'<div style="min-width:0"><div style="font-size:{min(35, int(520 / max(1, len(p["n"])) / .52))}px;font-weight:700;line-height:1.15;white-space:nowrap">{name_of(p)}</div>'
                f'<div style="font-size:22px;font-weight:500;color:#9aa0a8;line-height:1.25;white-space:nowrap">{esc(t["name"])}</div></div>'
                f'<div style="display:flex;align-items:center;justify-content:flex-end">{_move(mv.get(p["pid"]))}</div>'
                f'<div style="font-size:38px;font-weight:700;text-align:right">{p["ptar"]:.1f}</div></div>')
    note = "pTAR: points per 100 possessions above an average player."
    if prev:
        note += f' Movement since {dt.date.fromisoformat(prev).strftime("%b %-d")}.'
    body = (f'<div style="left:64px;top:66px;{small}">PLAYER POWER RANKINGS \u00b7 {label}</div>'
            f'<div style="left:61px;top:96px;font-family:\'Barlow SC\';font-weight:800;font-size:92px;line-height:1">The top 10</div>'
            f'<div style="left:64px;right:64px;top:212px;{grid};height:34px;border-bottom:2px solid #fff;padding-bottom:10px;{small}"><i></i><i></i><i></i>'
            f'<span style="text-align:right">{"MOVE" if prev else ""}</span><span style="text-align:right;letter-spacing:1px">pTAR</span></div>'
            f'<div style="left:64px;right:64px;top:246px">{out}</div>'
            f'<div style="left:64px;bottom:50px;font-size:20px;font-weight:500;color:#9aa0a8">{note}</div>'
            f'<div style="right:64px;bottom:50px;font-weight:800;font-size:17px;letter-spacing:4px">CBB<span style="color:{C.ORANGE}">QUANT</span></div>')
    return page(body, "#0e1014"), mv, prev


# ------------------------------------------------------------------ package
def caption(D, rows, photo, mv, ask):
    p1 = rows[0]
    head = f"{p1['n']} is No. 1 in this week's Player Power Rankings."
    if (mv.get(p1["pid"]) or {}).get("dir") == "same":
        head = f"{p1['n']} stays No. 1 in this week's Player Power Rankings."
    lines = [head, ""] + [f"{p['rk']}. {p['n']}, {D.team(p['t'])['name']}: {p['ptar']:.1f}" for p in rows]
    lines += ["", "Ranked by pTAR, our player rating. Full rankings at cbbquant.com."]
    if photo and photo["credit"]:
        lines += ["", f"Photo: {photo['credit']}"]
    return "\n".join(lines + ["", ask, "", "#CollegeBasketball #CBB #PlayerRankings #CBBQuant"]) + "\n"


def build(date, now=None, out_dir=None, cover=None, pid=None):
    """Render and package the edition. out_dir: preview only (no schedule). cover='school' skips the photo."""
    now = now or dt.datetime.now(UTC)
    D = DL.Data(date)
    rows = top(D)
    if [p["rk"] for p in rows] != list(range(1, 11)):
        raise RuntimeError("the top 10 is not a clean 1-10 ranking")
    if pid:
        if not out_dir:
            raise RuntimeError("--pid is for previews only")
        rows[0] = dict(next(p for p in D.players if key(p["pid"]) == key(pid)), rk=1)
    out = out_dir or os.path.join(DL.POSTS, date, SLUG)
    os.makedirs(out, exist_ok=True)
    for f in glob.glob(os.path.join(out, "*.png")):
        os.remove(f)
    photo = None if cover == "school" else cover_photo(rows[0]["pid"])
    s1, s2, s3 = (os.path.join(out, f"post-{i}.png") for i in (1, 2, 3))
    DL.shoot(render_cover(D, rows[0], photo), s1)
    note = None
    if photo and DL.QA.get(s1, {}).get("errors"):     # e.g. the logo is lost against the picture
        note, photo = f"photo cover failed visual QA ({DL.QA[s1]['errors'][0]}); school cover used", None
        DL.shoot(render_cover(D, rows[0], None), s1)
    dd = data_date(D)
    html, mv, prev = render_table(D, rows, dd)
    DL.shoot(html, s2)
    cta = "follow_daily"
    DL.shoot(CL.render(cta, "feed", SERIES), s3)
    names = ["post-1.png", "post-2.png", "post-3.png"]
    qa = DL.qa_summary(out, names)
    sw, sh = DL.SIZES["story"]
    for i in (1, 2):
        DL.shoot(DL.framed(os.path.join(out, names[i - 1]), "story"), os.path.join(out, f"story-{i}.png"), sw, sh)
    DL.shoot(CL.render(cta, "story", SERIES), os.path.join(out, "story-3.png"), sw, sh)
    DL.shoot(DL.framed(s1, "x"), os.path.join(out, "x.png"), *DL.SIZES["x"])
    open(os.path.join(out, "caption.txt"), "w").write(caption(D, rows, photo, mv, CL.CTAS["ranked_higher"][1]))
    d = dt.date.fromisoformat(date)
    slot = dt.datetime.combine(d, SLOT, CT).astimezone(UTC)
    # a late build goes out as soon as the images are live on the site
    pub = slot if slot - now >= dt.timedelta(minutes=25) else now + dt.timedelta(minutes=25)
    meta = {"id": f"{date}/{SLUG}", "date": date, "series": SERIES, "kind": "feature", "renderer": RENDERER, "teams": [],
            "why": "weekly flagship (Mondays)", "score": 95, "visual_qa": qa, "cover": "photo" if photo else "school color",
            "cover_note": note, "review_reason": None if qa["ok"] else "visual QA: " + "; ".join(qa["errors"][:4]), "slides": names,
            "story": ["story-1.png", "story-2.png", "story-3.png"], "tipoff_utc": None, "publish_at": pub.isoformat(),
            "stale_after": dt.datetime.combine(d, STALE, CT).astimezone(UTC).isoformat(), "validate": not qa["ok"],
            "sha256": DL.slides_sha(out, names), "status": "scheduled", "data_as_of": dd, "previous_edition": prev,
            "facts": {"teams": {}, "top10": facts(D)},
            "closing": {"cta": cta, "text": CL.CTAS[cta][1], "icon": CL.CTAS[cta][0]}}
    json.dump(meta, open(os.path.join(out, "post.json"), "w"), indent=1)
    return meta


def facts(D):
    return [[str(p["pid"]), p["ptar"]] for p in top(D)]


def ensure(date, now=None):
    """Today's edition exists and still matches the current rankings. Builds or rebuilds it only when needed."""
    now = now or dt.datetime.now(UTC)
    f = os.path.join(DL.POSTS, date, SLUG, "post.json")
    try:
        led = {x.get("id") for x in json.load(open(os.path.join(DL.POSTS, "published.json")))}
    except Exception:
        led = set()
    if f"{date}/{SLUG}" in led:
        return {"date": date, "series": SERIES, "result": "already published"}
    if os.path.exists(f):
        m = json.load(open(f))
        same = [list(x) for x in (m.get("facts") or {}).get("top10") or []] == facts(DL.Data(date))
        if m.get("status") not in ("scheduled", "held") or m.get("attempt") or (same and m.get("renderer") == RENDERER):
            return {"date": date, "series": SERIES, "result": f"already packaged ({m.get('status')})", "id": m["id"]}
    if now.astimezone(CT).hour >= 22:
        return {"date": date, "series": SERIES, "result": "too late today"}
    m = build(date, now)
    return {"date": date, "series": SERIES, "result": "packaged", **{k: m[k] for k in ("id", "publish_at", "cover", "validate", "review_reason")}}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest="cmd", required=True)
    today = dt.datetime.now(CT).date().isoformat()
    r = sp.add_parser("run"); r.add_argument("--date", default=today)
    v = sp.add_parser("preview"); v.add_argument("--date", default=today); v.add_argument("--out", required=True)
    v.add_argument("--cover", choices=["school"]); v.add_argument("--pid")
    a = ap.parse_args()
    if a.cmd == "run":
        print(json.dumps(ensure(a.date)))
    else:
        m = build(a.date, out_dir=a.out, cover=a.cover, pid=a.pid)
        print(json.dumps({k: m[k] for k in ("cover", "cover_note", "visual_qa", "previous_edition", "data_as_of")}))
