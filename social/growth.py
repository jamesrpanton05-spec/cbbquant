#!/usr/bin/env python3
"""CBBQuant growth system: weekly dashboard + automatic strategy refinement.

    python3 social/growth.py weekly [--end YYYY-MM-DD]    # dashboard (reports/growth/) + strategy.json for next week
    python3 social/growth.py strategy                      # print the current strategy

Objective: growth, not volume. The score that drives every decision is a SHAREABILITY value per post:
    (shares x4 + saves x3 + comments x2 + follows x8 + likes x1) per 1,000 accounts reached
(sends, saves and debates are what put a post in front of new people; likes alone are not). When Meta does not return
reach for this token, the same value is computed per 1,000 followers from the interactions we do have and the dashboard
says so. Nothing is estimated or filled in: unavailable metrics are shown as unavailable.

Refinement (social/editorial/strategy.json, read by the editorial engine, the copy desk and the publisher):
  * weights per family/series, school, conference, layout, headline style and question use, from settled posts
    (2+ days old), shrunk toward neutral until each idea has enough exposure (min 4 posts) to judge fairly;
  * an exploration budget (25% of creative posts go to trial ideas and experimental layouts) so new ideas keep coming;
  * posting hours for editorial slots from measured performance by hour (CT);
  * a volume check: if days with more posts get less per post, the creative cap is lowered (posting more is not growing).
"""
import argparse, datetime as dt, json, math, os, statistics, sys
from zoneinfo import ZoneInfo

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
CT = ZoneInfo("America/Chicago")
MDIR = os.path.join(ROOT, "social", "metrics")
POSTS = os.path.join(ROOT, "social", "posts")
OUT = os.path.join(ROOT, "reports", "growth")
STRATEGY = os.path.join(ROOT, "social", "editorial", "strategy.json")
W = {"shares": 4, "saved": 3, "comments": 2, "follows": 8, "likes": 1}
MIN_N = 4


def jl(p, d=None):
    try:
        return json.load(open(p))
    except Exception:
        return d


def latest(e):
    s = e.get("snapshots") or {}
    return s[max(s)] if s else None


def followers_on(fol, date):
    ks = [k for k in sorted(fol) if k <= date and (fol[k] or {}).get("followers") is not None]
    return fol[ks[-1]]["followers"] if ks else None


def rows(med, fol, start=None, end=None, settled=True):
    """One row per published post with its metrics, dimensions and shareability value."""
    now = dt.datetime.now(dt.timezone.utc)
    out = []
    for mid, e in med.items():
        try:
            pub = dt.datetime.fromisoformat(e["published_at"])
        except Exception:
            continue
        d = pub.astimezone(CT).date()
        if start and d < start or end and d > end:
            continue
        s = latest(e)
        if not s:
            continue
        m = jl(os.path.join(POSTS, e["id"], "post.json"), {}) or {}
        cp = m.get("copy") or {}
        f = followers_on(fol, d.isoformat())
        inter = sum((s.get(k) or 0) * w for k, w in W.items())
        reach = s.get("reach")
        base, basis = (reach, "reach") if reach else (f, "followers") if f else (None, None)
        val = inter / base * 1000 if base else None
        players = [p.get("n") for p in ((m.get("facts") or {}).get("players") or []) if isinstance(p, dict) and p.get("n")]
        if (m.get("facts") or {}).get("player_name"):
            players.append(m["facts"]["player_name"])
        out.append({"id": e["id"], "mid": mid, "permalink": e.get("permalink"), "date": d.isoformat(), "hour": pub.astimezone(CT).hour,
                    "weekday": pub.astimezone(CT).strftime("%a"), "series": e.get("series"), "kind": e.get("kind"),
                    "family": m.get("concept"), "layout": m.get("layout") or m.get("format_name") or m.get("format"),
                    "format": e.get("format") or ("carousel" if len(m.get("slides") or []) > 1 else "single"),
                    "teams": e.get("teams") or m.get("teams") or [], "players": players,
                    "headline": cp.get("headline"), "headline_kind": cp.get("headline_kind"), "question": bool(cp.get("question")),
                    "hashtags": cp.get("hashtags") or [], "mention": bool(cp.get("mentions")), "location": bool(cp.get("location_id")),
                    "venue": bool(cp.get("venue")), "style": cp.get("style"), "metrics": s, "value": val, "basis": basis,
                    "settled": (now - pub).days >= 2})
    return out


def group(rs, key, multi=False, min_n=1):
    g = {}
    for r in rs:
        if r["value"] is None:
            continue
        ks = r[key] if multi else [r[key]]
        for k in ks or []:
            if k in (None, "", []):
                continue
            g.setdefault(str(k), []).append(r["value"])
    base = statistics.mean([r["value"] for r in rs if r["value"] is not None] or [0]) or 1e-9
    out = {}
    for k, v in g.items():
        if len(v) < min_n:
            continue
        mean = statistics.mean(v)
        out[k] = {"n": len(v), "value": round(mean, 2), "index": round(mean / base, 3),
                  "weight": round(max(.75, min(1.3, 1 + (mean / base - 1) * len(v) / (len(v) + MIN_N))), 3)}
    return dict(sorted(out.items(), key=lambda kv: -kv[1]["value"]))


def totals(rs, k):
    v = [r["metrics"].get(k) for r in rs if r["metrics"].get(k) is not None]
    return sum(v) if v else None


def per_k(rs, k):
    pairs = [(r["metrics"].get(k), r["metrics"].get("reach")) for r in rs if r["metrics"].get(k) is not None and r["metrics"].get("reach")]
    if not pairs:
        return None
    return round(sum(a for a, _ in pairs) / sum(b for _, b in pairs) * 1000, 2)


def week_bounds(end):
    return end - dt.timedelta(days=6), end


def svg_line(vals, labels, w=640, h=160, color="#FF6A13"):
    pts = [v for v in vals if v is not None]
    if len(pts) < 2:
        return None
    lo, hi = min(pts), max(pts)
    xs = [20 + i * (w - 40) / max(1, len(vals) - 1) for i in range(len(vals))]
    ys = [None if v is None else h - 24 - (v - lo) / (hi - lo or 1) * (h - 48) for v in vals]
    path = " ".join(f"{x:.0f},{y:.0f}" for x, y in zip(xs, ys) if y is not None)
    lab = "".join(f'<text x="{x:.0f}" y="{h - 4}" font-size="11" text-anchor="middle" fill="#888">{l}</text>' for x, l in zip(xs, labels))
    dots = "".join(f'<circle cx="{x:.0f}" cy="{y:.0f}" r="3.5" fill="{color}"/>' for x, y in zip(xs, ys) if y is not None)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}"><rect width="100%" height="100%" fill="#0f1115"/>'
            f'<polyline points="{path}" fill="none" stroke="{color}" stroke-width="3"/>{dots}{lab}</svg>')


def weekly(end=None, write=True):
    end = end or (dt.datetime.now(CT).date() - dt.timedelta(days=1))
    start, _ = week_bounds(end)
    pstart, pend = start - dt.timedelta(days=7), start - dt.timedelta(days=1)
    med = jl(os.path.join(MDIR, "media.json"), {}) or {}
    fol = jl(os.path.join(MDIR, "followers.json"), {}) or {}
    st = jl(os.path.join(ROOT, "social", "state.json"), {}) or {}
    unavailable = set(st.get("unsupported_metrics") or [])
    seen = set()
    for e in med.values():
        for s in (e.get("snapshots") or {}).values():
            seen |= {k for k, v in s.items() if v is not None}
    have = lambda k: k in seen
    allr = rows(med, fol)
    wk = [r for r in allr if start.isoformat() <= r["date"] <= end.isoformat()]
    pw = [r for r in allr if pstart.isoformat() <= r["date"] <= pend.isoformat()]
    settled = [r for r in allr if r["settled"]]
    f_end, f_start = followers_on(fol, end.isoformat()), followers_on(fol, (start - dt.timedelta(days=1)).isoformat())
    f_pstart = followers_on(fol, (pstart - dt.timedelta(days=1)).isoformat())
    net = (f_end - f_start) if f_end is not None and f_start is not None else None
    pnet = (f_start - f_pstart) if f_start is not None and f_pstart is not None else None
    rate = round(net / f_start * 100, 2) if net is not None and f_start else None
    mean = lambda rs: round(statistics.mean([r["value"] for r in rs if r["value"] is not None]), 2) if any(r["value"] is not None for r in rs) else None
    basis = "per 1,000 accounts reached" if have("reach") else "per 1,000 followers (reach not available for this token)"
    # trends: last 8 weeks
    trend = []
    for i in range(7, -1, -1):
        e_ = end - dt.timedelta(days=7 * i); s_ = e_ - dt.timedelta(days=6)
        rs = [r for r in allr if s_.isoformat() <= r["date"] <= e_.isoformat()]
        trend.append({"week": e_.strftime("%b %-d"), "posts": len(rs), "value": mean(rs), "followers": followers_on(fol, e_.isoformat())})
    dims = {
        "schools": group(settled, "teams", multi=True, min_n=2), "players": group(settled, "players", multi=True, min_n=2),
        "conferences": {}, "series": group(settled, "series"), "families": group(settled, "family"), "formats": group(settled, "format"),
        "layouts": group(settled, "layout"), "headlines": group(settled, "headline_kind"), "caption_style": group(settled, "style"),
        "hashtags": group(settled, "hashtags", multi=True, min_n=2), "hours": group(settled, "hour"), "weekday": group(settled, "weekday"),
        "question": group(settled, "question"), "mention": group(settled, "mention"), "location": group(settled, "location"),
    }
    teams = {t["id"]: t for t in (jl(os.path.join(ROOT, "data.json"), {}) or {}).get("teams", [])}
    for r in settled:
        r["confs"] = sorted({teams[t]["conf"] for t in r["teams"] if t in teams})
    dims["conferences"] = group(settled, "confs", multi=True, min_n=2)
    g = {"week": f"{end.isocalendar()[0]}-W{end.isocalendar()[1]:02d}", "start": start.isoformat(), "end": end.isoformat(), "basis": basis,
         "followers": f_end, "net_new": net, "net_new_prev": pnet, "growth_rate_pct": rate, "posts": len(wk), "posts_prev": len(pw),
         "value": mean(wk), "value_prev": mean(pw),
         "non_follower_reach": totals(wk, "reach_non_follower") if have("reach_non_follower") else None,
         "reach": totals(wk, "reach") if have("reach") else None,
         "shares_per_1k": per_k(wk, "shares"), "saves_per_1k": per_k(wk, "saved"), "comments": totals(wk, "comments"),
         "follows": totals(wk, "follows") if have("follows") else None, "profile_visits": totals(wk, "profile_visits") if have("profile_visits") else None,
         "unavailable": sorted({"reach", "shares", "saved", "follows", "profile_visits", "views"} - seen),
         "trend": trend, "dims": dims, "top_posts": sorted([r for r in wk if r["value"] is not None], key=lambda r: -r["value"])[:5]}
    strat = refine(g, allr)
    g["strategy_changes"] = strat.get("changes", [])
    if write:
        write_dashboard(g)
        os.makedirs(os.path.dirname(STRATEGY), exist_ok=True)
        json.dump(strat, open(STRATEGY, "w"), indent=1, default=str)
    return g, strat


def refine(g, allr):
    old = jl(STRATEGY, {}) or {}
    d = g["dims"]
    s = {"updated": dt.datetime.now(dt.timezone.utc).isoformat(), "week": g["week"], "objective": "shareability " + g["basis"],
         "exploration": .25, "min_exposure": MIN_N,
         "families": {k: v["weight"] for k, v in d["families"].items() if v["n"] >= 2},
         "series": {k: v["weight"] for k, v in d["series"].items() if v["n"] >= 2},
         "teams": {k: v["weight"] for k, v in d["schools"].items()},
         "conferences": {k: v["weight"] for k, v in d["conferences"].items()},
         "layouts": {k: v["weight"] for k, v in d["layouts"].items() if v["n"] >= 2},
         "copy": dict(old.get("copy") or {"headline_rate": .6, "question_rate": .5}),
         "hours": [], "quota": dict(old.get("quota") or {}), "changes": []}
    # questions / headlines: move rates toward what measurably works (bounded, small steps)
    q = d["question"]
    if q.get("True", {}).get("n", 0) >= MIN_N and q.get("False", {}).get("n", 0) >= MIN_N:
        lift = q["True"]["value"] / max(q["False"]["value"], 1e-9)
        new = round(max(.3, min(.8, s["copy"]["question_rate"] + (.05 if lift > 1.1 else -.05 if lift < .9 else 0))), 2)
        if new != s["copy"]["question_rate"]:
            s["changes"].append(f"Debate questions on {new:.0%} of posts (was {s['copy']['question_rate']:.0%}): posts with a question score {lift:.2f}x those without.")
        s["copy"]["question_rate"] = new
    # posting hours for editorial slots: the two best measured hours between 9 AM and 9 PM CT
    hrs = [(int(h), v) for h, v in d["hours"].items() if 9 <= int(h) <= 21 and v["n"] >= 3]
    if len(hrs) >= 2:
        best = sorted(hrs, key=lambda x: -x[1]["value"])[:2]
        s["hours"] = sorted(h for h, _ in best)
        s["changes"].append("Editorial slots move to " + " and ".join(dt.time(h).strftime("%-I %p") for h in s["hours"]) + " CT (best measured hours).")
    # volume check: more posts per day should not mean less per post
    by_day = {}
    for r in allr:
        if r["value"] is not None and r["settled"]:
            by_day.setdefault(r["date"], []).append(r["value"])
    pts = [(len(v), statistics.mean(v)) for v in by_day.values()]
    if len(pts) >= 10:
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        mx, my = statistics.mean(xs), statistics.mean(ys)
        sx = math.sqrt(sum((x - mx) ** 2 for x in xs)); sy = math.sqrt(sum((y - my) ** 2 for y in ys))
        r_ = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / (sx * sy) if sx and sy else 0
        s["volume_correlation"] = round(r_, 2)
        if r_ <= -.3:
            s["quota"]["max_creative_per_day"] = 1
            s["changes"].append(f"Creative posts capped at 1 a day: busier days score less per post (correlation {r_:+.2f}).")
        elif r_ >= .2 and (old.get("quota") or {}).get("max_creative_per_day") == 1:
            s["quota"].pop("max_creative_per_day", None)
            s["changes"].append("Creative cap back to 2 a day: volume is no longer hurting per-post results.")
    nmap = {"families": d["families"], "teams": d["schools"], "layouts": d["layouts"]}
    for k, lab in (("families", "concept"), ("teams", "school"), ("layouts", "layout")):
        ok = lambda name: (nmap[k].get(name) or {}).get("n", 0) >= MIN_N        # announce only with fair exposure
        for name, w in [x for x in sorted(s[k].items(), key=lambda kv: -kv[1]) if ok(x[0])][:2]:
            if w >= 1.08:
                s["changes"].append(f"More {lab} '{name}' (weight {w:.2f}).")
        for name, w in [x for x in sorted(s[k].items(), key=lambda kv: kv[1]) if ok(x[0])][:1]:
            if w <= .9:
                s["changes"].append(f"Less {lab} '{name}' (weight {w:.2f}).")
    if not s["changes"]:
        s["changes"].append("Not enough settled posts with comparable exposure to change anything yet: defaults hold, experiments continue.")
    return s


def fmt(v, suf="", nd=0):
    if v is None:
        return "—"
    return f"{v:,.{nd}f}{suf}" if isinstance(v, (int, float)) else str(v)


def write_dashboard(g):
    os.makedirs(OUT, exist_ok=True)
    tr = g["trend"]
    for name, key, col in (("followers", "followers", "#FF6A13"), ("shareability", "value", "#4cc9f0")):
        sv = svg_line([t[key] for t in tr], [t["week"] for t in tr], color=col)
        if sv:
            open(os.path.join(OUT, f"{name}.svg"), "w").write(sv)
    def wow(a, b, suf=""):
        if a is None or b is None:
            return ""
        return f" ({a - b:+,.1f}{suf} vs last week)" if isinstance(a, float) else f" ({a - b:+,}{suf} vs last week)"
    L = [f"# CBBQuant growth dashboard · {g['week']} ({g['start']} to {g['end']})", ""]
    L += ["## The week", "", "| Metric | Value |", "|---|---|",
          f"| Followers | {fmt(g['followers'])} |", f"| Net new followers | {fmt(g['net_new'])}{wow(g['net_new'], g['net_new_prev'])} |",
          f"| Follower growth rate | {fmt(g['growth_rate_pct'], '%', 2)} |", f"| Posts | {g['posts']}{wow(g['posts'], g['posts_prev'])} |",
          f"| Shareability per post ({g['basis']}) | {fmt(g['value'], '', 1)}{wow(g['value'], g['value_prev'])} |",
          f"| Non-follower reach | {fmt(g['non_follower_reach'])} |", f"| Shares per 1,000 reached | {fmt(g['shares_per_1k'], '', 2)} |",
          f"| Saves per 1,000 reached | {fmt(g['saves_per_1k'], '', 2)} |", f"| Comments | {fmt(g['comments'])} |",
          f"| Follows from posts | {fmt(g['follows'])} |", f"| Profile visits | {fmt(g['profile_visits'])} |", ""]
    if g["unavailable"]:
        L += [f"> **Not available yet:** {', '.join(g['unavailable'])}. Meta returns these only when the token has the "
              "`instagram_manage_insights` permission. Regenerate the token with it (social/INSTAGRAM_SETUP.md, step 3) and they "
              "appear here automatically; until then shareability uses comments and likes per 1,000 followers.", ""]
    L += ["## Trend (8 weeks)", "", "![followers](followers.svg)", "", "![shareability](shareability.svg)", "",
          "| Week ending | Posts | Shareability | Followers |", "|---|---|---|---|"]
    L += [f"| {t['week']} | {t['posts']} | {fmt(t['value'], '', 1)} | {fmt(t['followers'])} |" for t in g["trend"]]
    def table(title, key, n=8):
        rows_ = list(g["dims"][key].items())[:n]
        out = ["", f"## {title}", ""]
        if not rows_:
            return out + [f"_Not enough settled posts yet (each needs {2 if key in ('schools', 'players', 'hashtags', 'conferences') else 1}+)._"]
        out += ["| | Posts | Shareability | vs. average |", "|---|---|---|---|"]
        out += [f"| {k} | {v['n']} | {v['value']:.1f} | {v['index']:.2f}x |" for k, v in rows_]
        return out
    for title, key in (("Best schools", "schools"), ("Best players", "players"), ("Best conferences", "conferences"),
                       ("Content series", "series"), ("Editorial concepts", "families"), ("Graphic formats", "formats"), ("Layouts", "layouts"),
                       ("Headline types", "headlines"), ("Caption style", "caption_style"), ("Hashtags", "hashtags"), ("Publishing hour (CT)", "hours"),
                       ("Day of week", "weekday"), ("Debate question", "question"), ("Official-account mention", "mention"), ("Location tag", "location")):
        L += table(title, key)
    L += ["", "## Top posts this week", ""]
    L += [f"- [{r['id']}]({r.get('permalink') or ''}) · {r['series']} · {r['value']:.1f}" for r in g["top_posts"]] or ["- No settled posts yet."]
    L += ["", "## What changes next week (applied automatically)", ""] + [f"- {c}" for c in g["strategy_changes"]]
    L += ["", "_Shareability = (shares×4 + saves×3 + comments×2 + follows×8 + likes) per 1,000 accounts reached, or per 1,000 followers when "
              "reach is unavailable. Ideas need 4 posts before their weight moves fully; 25% of creative posts stay reserved for experiments._"]
    md = "\n".join(L) + "\n"
    open(os.path.join(OUT, f"{g['week']}.md"), "w").write(md)
    open(os.path.join(OUT, "latest.md"), "w").write(md)
    json.dump({k: v for k, v in g.items() if k != "top_posts"}, open(os.path.join(OUT, "latest.json"), "w"), indent=1, default=str)
    return md


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["weekly", "strategy"])
    ap.add_argument("--end")
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    if a.cmd == "weekly":
        g, s = weekly(dt.date.fromisoformat(a.end) if a.end else None, write=not a.dry)
        print(json.dumps({"week": g["week"], "posts": g["posts"], "followers": g["followers"], "net_new": g["net_new"],
                          "value": g["value"], "unavailable": g["unavailable"], "changes": s["changes"]}, indent=1))
    else:
        print(json.dumps(jl(STRATEGY, {}), indent=1))
