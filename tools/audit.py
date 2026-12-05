"""Site audit: links, duplicates, sitemap, data consistency, projections, secrets, page weight, basic accessibility.

    python3 tools/audit.py            # prints findings; exit code 1 if any FAIL
Writes reports/audit.json (also shown on /health/ via data/health.json when run in CI).
"""
import glob
import gzip
import json
import os
import re
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
F = []


def add(level, area, msg):
    F.append({"level": level, "area": area, "msg": msg})


def j(p):
    return json.load(open(os.path.join(ROOT, p)))


def static_pages():
    pages = glob.glob(os.path.join(ROOT, "team", "*", "index.html")) + glob.glob(os.path.join(ROOT, "player", "*", "index.html")) + \
        glob.glob(os.path.join(ROOT, "conference", "*", "index.html")) + glob.glob(os.path.join(ROOT, "news", "*", "index.html"))
    titles, canon, broken = Counter(), Counter(), Counter()
    for p in pages:
        s = open(p).read()
        titles[re.search(r"<title>(.*?)</title>", s).group(1)] += 1
        canon[re.search(r'rel="canonical" href="([^"]+)"', s).group(1)] += 1
        for h in re.findall(r"href='(/[^'#]*)'|href=\"(/[^\"#]*)\"", s):
            h = h[0] or h[1]
            if h in ("/",) or h.startswith("/#"):
                continue
            path = os.path.join(ROOT, h.strip("/"))
            if not (os.path.isfile(path) or os.path.isfile(os.path.join(path, "index.html"))):
                broken[h] += 1
        if "<img" in s and 'alt=' not in s:
            add("warn", "Accessibility", f"image without alt text in {os.path.relpath(p, ROOT)}")
    dup_t = [t for t, n in titles.items() if n > 1]
    dup_c = [t for t, n in canon.items() if n > 1]
    add("fail" if broken else "ok", "Links", f"{len(pages)} static pages; broken internal links: {dict(list(broken.items())[:10]) or 'none'}")
    add("fail" if dup_c else ("warn" if dup_t else "ok"), "Duplicates", f"duplicate canonicals {dup_c[:5] or 'none'}; duplicate titles {dup_t[:5] or 'none'}")
    sm = open(os.path.join(ROOT, "sitemap.xml")).read()
    locs = re.findall(r"<loc>https://cbbquant.com/(.*?)</loc>", sm)
    miss = [l for l in locs if l and not os.path.isfile(os.path.join(ROOT, l.strip("/"), "index.html"))]
    add("fail" if miss else "ok", "SEO", f"sitemap {len(locs)} URLs; missing pages: {miss[:5] or 'none'}")
    noncanon = len(pages) + 1 - len(locs)
    if noncanon:
        add("warn", "SEO", f"{noncanon} static pages not in sitemap")


def data_checks():
    d = j("data.json")
    T = d["teams"]
    ranks = [t["rank0"] for t in T]
    add("fail" if len(set(ranks)) != len(ranks) or sorted(ranks) != list(range(1, len(T) + 1)) else "ok", "Data", f"team ranks 1..{len(T)} unique and contiguous")
    srt = sorted(T, key=lambda t: t["rank0"])
    bad = [t["name"] for a, t in zip(srt, srt[1:]) if t["tar0"] > a["tar0"] + 1e-9]
    add("fail" if bad else "ok", "Data", f"ranks ordered by rating{': out of order ' + str(bad[:5]) if bad else ''}")
    nconf = sum(1 for t in T if not t.get("conf"))
    add("warn" if nconf else "ok", "Data", f"teams without a conference: {nconf}")
    # projections: margin sign vs win probability (m = home margin, wp = home win prob)
    inc = [f"{g['a']}@{g['b']}" for g in d.get("games", []) if g.get("m") is not None and g.get("wp") is not None and abs(g["m"]) > .5 and (g["m"] > 0) != (g["wp"] > .5)]
    add("fail" if inc else "ok", "Projections", f"margin and win probability agree on the favorite in all {len(d.get('games', []))} games{': ' + str(inc[:5]) if inc else ''}")
    nol = sum(1 for g in d.get("games", []) if g.get("vs") is None)
    add("warn" if nol else "ok", "Projections", f"games without a market line: {nol} (shown as 'No line', never invented)")
    # records: data.json W-L vs box-score archive
    mism = []
    for t in T:
        p = os.path.join(ROOT, "data", "teams", f"{t['id']}.json")
        if not os.path.exists(p):
            continue
        r = json.load(open(p))["results"]
        w = sum(1 for x in r if x["pts"] > x["opp_pts"])
        if (w, len(r) - w) != (t.get("w"), t.get("l")):
            mism.append(f"{t['name']} {t.get('w')}-{t.get('l')} vs archive {w}-{len(r) - w}")
    add("warn" if mism else "ok", "Data", f"team records vs box-score archive: {len(mism)} differ" + (f" e.g. {mism[:4]}" if mism else ""))
    P = j("players.json")
    rows = [dict(zip(P["keys"], r)) for r in P["rows"]]
    rk = [r["rk"] for r in rows if r.get("rk")]
    add("fail" if len(set(rk)) != len(rk) else "ok", "Data", f"player ranks unique ({len(rk)} ranked)")
    odd = [r["n"] for r in rows if r.get("ts") is not None and not (0 <= r["ts"] <= 100) or r.get("ppg") is not None and r["ppg"] > 50]
    add("fail" if odd else "ok", "Data", f"player stats in plausible ranges{': ' + str(odd[:5]) if odd else ''}")
    if d.get("source", "").startswith("TeamRankings"):
        add("fail", "Data", "data.json source label is stale (says TeamRankings)")


def freshness():
    h = j("data/health.json")
    for r in h["rows"]:
        if r["status"] == "fail":
            add("fail", "Freshness", f"{r['area']} · {r['check']}: {r['detail']}")
    add("ok", "Freshness", f"health check {h['overall']} at {h['checked']}")


def security():
    pats = [r"EAA[A-Za-z0-9]{40,}", r"ghp_[A-Za-z0-9]{30,}", r"AKIA[0-9A-Z]{16}", r"sk-[A-Za-z0-9]{30,}", r"-----BEGIN [A-Z ]*PRIVATE KEY"]
    hits = []
    for p in glob.glob(os.path.join(ROOT, "**", "*"), recursive=True):
        if "/.git/" in p or not os.path.isfile(p) or os.path.getsize(p) > 3e6 or p.endswith((".png", ".jpg", ".webp", ".gz", ".otf", ".ttf", ".woff", ".woff2", ".pdf", ".onnx", ".task", ".mp4", ".ico")):
            continue
        try:
            s = open(p, errors="ignore").read()
        except Exception:
            continue
        for pat in pats:
            if re.search(pat, s):
                hits.append(os.path.relpath(p, ROOT))
    add("fail" if hits else "ok", "Security", f"secrets committed: {hits or 'none found'}")
    s = open(os.path.join(ROOT, "index.html")).read()
    blank = len(re.findall(r'target="_blank"', s))
    safe = len(re.findall(r'target="_blank" rel="noopener', s))
    add("ok" if blank == safe else "warn", "Security", f"external links opened in new tabs with rel=noopener: {safe}/{blank}")
    if "dangerouslySetInnerHTML" in s:
        add("warn", "Security", "article HTML is rendered from repository markdown (owner-controlled); keep publishing limited to the owner")


def weight():
    for f, lim in (("index.html", 400e3), ("data.json", 1.5e6), ("players.json", 2.5e6), ("data/news/wire.json", 400e3), ("data/performance.json", 600e3)):
        p = os.path.join(ROOT, f)
        if os.path.exists(p):
            sz = os.path.getsize(p)
            add("warn" if sz > lim else "ok", "Performance", f"{f}: {sz / 1e3:.0f} KB")
    s = open(os.path.join(ROOT, "index.html")).read()
    add("warn", "Performance", "Tailwind is compiled in the browser from its CDN script; precompiling CSS would speed up first paint") if "cdn.tailwindcss.com" in s else None


def script_sanity():
    """Duplicate top-level declarations in the app's module script break the whole page."""
    from collections import Counter
    s = open(os.path.join(ROOT, "index.html")).read()
    m = "\n".join(re.findall(r'<script type="module">([\s\S]*?)</script>', s))
    names = re.findall(r'^(?:async\s+)?function\s+([A-Za-z_$][\w$]*)|^(?:const|let|var)\s+([A-Za-z_$][\w$]*)', m, re.M)
    c = Counter(a or b for a, b in names)
    d = [k for k, v in c.items() if v > 1]
    add("fail" if d else "ok", "Code", f"duplicate top-level declarations: {d or 'none'}")


def a11y():
    s = open(os.path.join(ROOT, "index.html")).read()
    add("ok" if '<html lang="en">' in s else "warn", "Accessibility", "page language declared")
    add("ok" if "maximum-scale=1" not in s and "user-scalable=no" not in s else "fail", "Accessibility", "pinch zoom not disabled")
    imgs = len(re.findall(r"<img ", s))
    alts = len(re.findall(r"<img [^>]*alt=", s))
    add("ok" if imgs == alts else "warn", "Accessibility", f"app images with alt text: {alts}/{imgs}")


if __name__ == "__main__":
    for fn in (static_pages, data_checks, freshness, security, weight, script_sanity, a11y):
        try:
            fn()
        except Exception as e:
            add("warn", fn.__name__, f"check could not run: {e}")
    os.makedirs(os.path.join(ROOT, "reports"), exist_ok=True)
    json.dump(F, open(os.path.join(ROOT, "reports", "audit.json"), "w"), indent=1)
    for x in F:
        print(f"{x['level'].upper():5} {x['area']:<14} {x['msg'][:220]}")
    sys.exit(1 if any(x["level"] == "fail" for x in F) else 0)
