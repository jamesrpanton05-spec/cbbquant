#!/usr/bin/env python3
"""Weekly signature series on fixed days. Idempotent: safe to run any number of times.

  python3 weekly.py run --date D [--now ISO] [--preview DIR] [--force SERIES]

  Monday    PLAYER POWER RANKINGS (published as POWER RANKINGS, top 5): planned by editorial.py; rebuilt here if missing
  Saturday  THE CBBQUANT 30: top 30 teams by TAR + the week's movers, in the layout of the owner's Week 5 carousel

Run by daily-content.yml with the morning plan, and again by weekly-series.yml as a retry if that run failed.
"""
import argparse, datetime as dt, glob, json, os, re, sys
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import closing as CL
import concepts as C
import daily as DL
import editorial as E
import specials as SP

ROOT, CT, UTC = DL.ROOT, ZoneInfo("America/Chicago"), dt.timezone.utc
O = C.ORANGE
S30 = "THE CBBQUANT 30"
# thin white keyline so a mark reads on a bar of its own color
OUTLINE = " ".join(f"drop-shadow({x}px {y}px 0 rgba(255,255,255,.92))" for x, y in ((1.3, 0), (-1.3, 0), (0, 1.3), (0, -1.3)))


def week_label():
    """'Week 8' from the AP poll file, the same numbering the site uses; empty when unknown (never guessed)."""
    try:
        m = re.search(r"\d+", str(json.load(open(os.path.join(ROOT, "social", "data", "ap_poll.json"))).get("week")))
        return f"Week {m.group()}" if m else ""
    except Exception:
        return ""


def last_week(date):
    """team -> rank from the archive 7 days back (6-8 accepted), or {}."""
    d = dt.date.fromisoformat(date)
    for k in (7, 6, 8):
        f = os.path.join(ROOT, "data", "rankings", "teams", f"{d - dt.timedelta(days=k)}.json")
        if os.path.exists(f):
            j = json.load(open(f)); i = j["keys"].index("rank") if "rank" in j.get("keys", []) else 3
            return {r[0]: r[i] for r in j["rows"]}
    return {}


def _bar_color(hexc):
    """School color, darkened until white text reads on it."""
    h = (hexc or "#333333").lstrip("#"); r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    while .2126 * r + .7152 * g + .0722 * b > 105:
        r, g, b = r * .93, g * .93, b * .93
    return f"#{int(r):02x}{int(g):02x}{int(b):02x}"


def _head(title, sub, kicker=""):
    q = C.b64(os.path.join(ROOT, "assets", "q-192.png"), "image/png")
    rule = f"height:2px;flex:1;background:linear-gradient(90deg,transparent,{O})"
    return (f'<div style="position:absolute;inset:0;background:radial-gradient(60% 40% at 0% 100%,{C._rgba(O, .30)},transparent 70%),radial-gradient(50% 35% at 100% 0%,{C._rgba(O, .16)},transparent 70%),linear-gradient(180deg,#15161a,#08090c 75%)"></div>'
            f'<div style="position:absolute;left:44px;right:44px;top:32px;display:flex;align-items:center;gap:22px"><div style="{rule}"></div>'
            f'<img src="{q}" style="width:44px;height:44px"><div style="font-family:DMSans;font-weight:800;font-size:24px;letter-spacing:5px;color:#fff;margin-left:-8px">CBB<span style="color:{O}">QUANT</span></div>'
            f'<div style="{rule};transform:scaleX(-1)"></div></div>'
            f'<div style="position:absolute;left:0;right:0;top:92px;text-align:center;font-family:Anton;font-size:132px;line-height:1.12;color:#fff;white-space:nowrap;transform:skewX(-8deg)">{title}</div>'
            f'<div style="position:absolute;left:0;right:0;top:256px;text-align:center;font-family:DMSans;font-weight:600;font-size:25px;letter-spacing:9px;color:#d5d8dc">{C.esc(sub)}</div>')


def _foot(label):
    return (f'<div style="position:absolute;left:44px;right:44px;bottom:84px;height:2px;background:linear-gradient(90deg,{O},transparent 50%,{O})"></div>'
            f'<div style="position:absolute;left:44px;right:44px;bottom:36px;display:flex;justify-content:space-between;font-family:DMSans;font-weight:700;font-size:19px;letter-spacing:3px;color:#cfd3d8">'
            f'<span>TRUE ADJUSTED RATING (TAR) · {C.esc(label.upper())}</span><span style="color:#fff">CBBQUANT.COM</span></div>')


def slide_rankings(D, rows, wk, label):
    cells = ""
    for i, t in enumerate(rows):
        col, r = divmod(i, 10)
        c = _bar_color(t.get("color")); nm = t["name"]
        cells += (f'<div style="position:absolute;left:{16 + col * 352}px;top:{318 + r * 90}px;width:344px;height:82px;display:grid;grid-template-columns:42px 60px minmax(0,1fr) 72px;align-items:center;gap:7px;padding:0 10px 0 4px;'
                  f'background:linear-gradient(90deg,{c},{C._rgba(c, .72)});border:1px solid rgba(255,255,255,.14)">'
                  f'<div style="font-family:Anton;font-size:34px;color:#fff;text-align:center">{i + 1}</div>'
                  f'<div style="display:grid;place-items:center;filter:{OUTLINE}">{SP.logo_box(D, t["id"], 56, 54).replace('class="lg rim"', "").replace('class="lg"', "")}</div>'
                  f'<div style="font-family:DMSans;font-weight:800;font-size:{C.fit(nm, 134, k=.58, cap=25)}px;color:#fff;white-space:nowrap;text-shadow:0 1px 3px rgba(0,0,0,.6)">{C.esc(nm)}</div>'
                  f'<div style="font-family:Anton;font-size:28px;color:#fff;text-align:right;text-shadow:0 1px 3px rgba(0,0,0,.6)">{t["tar0"]:+.1f}</div></div>')
    return C.page(_head("THE CBBQUANT 30", (wk.upper() + " " if wk else "") + "POWER RANKINGS") + cells + _foot(label), SP.CSS.replace("var(--a)", O), "#08090c", 1080, 1350)


def movers(rows, prev, teams):
    now = {t["id"]: i + 1 for i, t in enumerate(rows)}
    pool = set(now) | {t for t, r in prev.items() if r <= 30}
    d = [(prev[t] - teams[t]["rank0"], t) for t in pool if t in prev and t in teams]
    up = sorted([x for x in d if x[0] > 0], key=lambda x: (-x[0], teams[x[1]]["rank0"]))[:5]
    dn = sorted([x for x in d if x[0] < 0], key=lambda x: (x[0], teams[x[1]]["rank0"]))[:5]
    return up, dn


def slide_movers(D, up, dn, teams, wk, label):
    def panel(x, head, arrow, color, rows):
        out = "".join(f'<div style="display:grid;grid-template-columns:96px 1fr 96px;align-items:center;height:138px;border-top:1px solid rgba(255,255,255,.14)">'
                      f'<div style="display:grid;place-items:center">{SP.logo_box(D, t, 84, 76)}</div>'
                      f'<div style="padding-left:12px;min-width:0"><div style="font-family:DMSans;font-weight:800;font-size:{C.fit(teams[t]["name"], 262, k=.56, cap=31)}px;color:#fff;white-space:nowrap">{C.esc(teams[t]["name"])}</div>'
                      f'<div style="font-family:DMSans;font-weight:700;font-size:19px;color:#aeb4bc;margin-top:4px">No. {teams[t]["rank0"] + d} to No. {teams[t]["rank0"]}</div></div>'
                      f'<div style="font-family:Anton;font-size:44px;color:{color};text-align:right">{d:+d}</div></div>' for d, t in rows)
        return (f'<div style="position:absolute;left:{x}px;top:330px;width:508px;padding:0 20px 8px;border:2px solid {color};border-radius:16px;background:rgba(10,12,15,.72)">'
                f'<div style="display:flex;align-items:center;gap:14px;height:88px;font-family:Anton;font-size:44px;color:#fff"><span style="color:{color};font-family:DMSans;font-size:34px">{arrow}</span>{head}</div>{out}</div>')
    body = (_head("ON THE MOVE", "RANK CHANGE VS. LAST WEEK") + panel(24, "RISERS", "&#9650;", SP.GREEN, up) + panel(548, "FALLERS", "&#9660;", SP.RED, dn) + _foot(label))
    return C.page(body, SP.CSS.replace("var(--a)", O), "#08090c", 1080, 1350)


def build_30(date, now, at="07:30", preview=None):
    D = DL.Data(date)
    teams = {t["id"]: t for t in D.d["teams"]}
    rows = sorted(teams.values(), key=lambda t: t["rank0"])[:30]
    if [t["rank0"] for t in rows] != list(range(1, 31)):
        raise RuntimeError("top 30 is not a clean 1-30 ranking")
    wk, label = week_label(), dt.date.fromisoformat(date).strftime("%B %-d, %Y")
    up, dn = movers(rows, last_week(date), teams)
    slides = [slide_rankings(D, rows, wk, label)]
    if len(up) >= 3 and len(dn) >= 3:
        slides.append(slide_movers(D, up, dn, teams, wk, label))
    name = E.slug(S30 + ("-" + wk if wk else "") + "-" + date)
    out = os.path.join(preview or DL.POSTS, date, name); os.makedirs(out, exist_ok=True)
    names = []
    for i, h in enumerate(slides, 1):
        DL.shoot(h, os.path.join(out, f"post-{i}.png")); names.append(f"post-{i}.png")
    qa = DL.qa_summary(out, names)
    cta = "ranked_higher"; close = {"cta": cta, "text": CL.CTAS[cta][1], "icon": CL.CTAS[cta][0]}
    sw, sh = DL.SIZES["story"]
    for i, n in enumerate(names, 1):
        DL.shoot(DL.framed(os.path.join(out, n), "story"), os.path.join(out, f"story-{i}.png"), sw, sh)
    xw, xh = DL.SIZES["x"]
    DL.shoot(DL.framed(os.path.join(out, names[0]), "x"), os.path.join(out, "x.png"), xw, xh)
    n = f"post-{len(names) + 1}.png"
    DL.shoot(CL.render(cta, "feed", S30), os.path.join(out, n)); DL.shoot(CL.render(cta, "story", S30), os.path.join(out, f"story-{len(names) + 1}.png"), sw, sh)
    names.append(n)
    a, b = rows[0], rows[1]
    cap = [f"{a['name']} is No. 1 in The CBBQuant 30{' for ' + wk if wk else ''}.", "",
           f"{a['name']} ({a['w']}-{a['l']}) leads at {a['tar0']:+.1f} TAR. {b['name']} is next at {b['tar0']:+.1f}."]
    if up and dn and len(slides) > 1:
        cap.append(f"Biggest climb: {teams[up[0][1]]['name']}, up {up[0][0]} to No. {teams[up[0][1]]['rank0']}. Biggest drop: {teams[dn[0][1]]['name']}, down {-dn[0][0]} to No. {teams[dn[0][1]]['rank0']}.")
    cap += ["", "TAR is our True Adjusted Rating.", "", CL.CTAS[cta][1], "", "#CollegeBasketball #CBB #CollegeHoops #CBBQuant"]
    open(os.path.join(out, "caption.txt"), "w").write("\n".join(cap) + "\n")
    d = dt.date.fromisoformat(date); hh, mm = map(int, at.split(":"))
    slot = dt.datetime.combine(d, dt.time(hh, mm), CT).astimezone(UTC)
    pub = max(slot, now + dt.timedelta(minutes=25))                 # late build: go out as soon as the images are live
    meta = {"id": f"{date}/{name}", "date": date, "series": S30, "kind": "feature", "teams": [], "why": "weekly signature series", "score": 95,
            "visual_qa": qa, "review_reason": None if qa["ok"] else "visual QA: " + "; ".join(qa["errors"][:4]), "slides": names,
            "story": [f"story-{i}.png" for i in range(1, len(names) + 1)], "tipoff_utc": None, "publish_at": pub.isoformat(),
            "stale_after": dt.datetime.combine(d, dt.time(23, 0), CT).astimezone(UTC).isoformat(), "validate": not qa["ok"],
            "sha256": DL.slides_sha(out, names), "status": "scheduled",
            "facts": {"teams": {t["id"]: {"name": t["name"], "rank0": t["rank0"]} for t in rows[:5]}}, "closing": close}
    json.dump(meta, open(os.path.join(out, "post.json"), "w"), indent=1)
    return meta


def build_power(date, now):
    """Monday's Player Power Rankings, same builder as the morning plan; only used when that run did not leave one."""
    D = DL.Data(date)
    pr = [c for c in DL.s_power(D) if DL.photo_ok(c["hero"])]
    if not pr:
        return None
    d = dt.date.fromisoformat(date); f = dict(pr[0], teams=[])
    slot = dt.datetime.combine(d, dt.time(9, 13), CT).astimezone(UTC)
    f["publish_at"] = max(slot, now + dt.timedelta(minutes=25)).isoformat()
    f["stale_after"] = dt.datetime.combine(d, dt.time(23, 0), CT).astimezone(UTC).isoformat()
    return E.package(D, f, date, "feature")


WEEKLY = {0: ("POWER RANKINGS", build_power), 5: (S30, build_30)}


def run(date, now=None, force=None, preview=None):
    now = now or dt.datetime.now(UTC)
    wd = next((k for k, v in WEEKLY.items() if v[0] == force), dt.date.fromisoformat(date).weekday())
    if wd not in WEEKLY:
        return {"date": date, "result": "no weekly series today"}
    series, fn = WEEKLY[wd]
    if not preview:
        if DL.Data(date).d.get("asOf") and not _fresh(date):
            return {"date": date, "series": series, "result": "waiting for today's data"}
        for mp in glob.glob(os.path.join(DL.POSTS, date, "*", "post.json")):
            m = json.load(open(mp))
            if m.get("series") == series:
                return {"date": date, "series": series, "result": f"already packaged ({m.get('status')})", "id": m["id"]}
        if now.astimezone(CT).hour >= 22:
            return {"date": date, "series": series, "result": "too late today"}
    m = fn(date, now, preview=preview) if fn is build_30 else fn(date, now)
    return {"date": date, "series": series, "result": "packaged" if m else "no candidate (photo not cleared)", **({k: m.get(k) for k in ("id", "publish_at", "validate", "review_reason")} if m else {})}


def _fresh(date):
    try:
        return dt.datetime.strptime(json.load(open(os.path.join(ROOT, "data.json")))["asOf"], "%b %d, %Y").date().isoformat() == date
    except Exception:
        return False


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest="cmd", required=True)
    r = sp.add_parser("run"); r.add_argument("--date", required=True); r.add_argument("--force"); r.add_argument("--preview")
    a = ap.parse_args(); print(json.dumps(run(a.date, force=a.force, preview=a.preview)))
