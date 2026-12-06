"""Static, crawlable pages + sitemap + social preview images.

The app is a single-page site with hash routes, which search engines and link previews can't see. This writes a small
real page for every team, conference and article (title, description, canonical URL, Open Graph/Twitter tags, JSON-LD
and the key numbers as plain HTML), each linking into the live app. Also sitemap.xml and robots.txt, and a 1200x630
preview image per team (Pillow, built from our own ratings and the approved logo files).

    python3 pipeline/seo.py            # everything
    python3 pipeline/seo.py --no-images
"""
import datetime as dt
import html
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = "https://cbbquant.com"
E = html.escape
OG_TOP = 120          # custom preview card for the top 120; everyone else shares the default card (keeps the repo small)


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title>
<meta name="description" content="{desc}">
<link rel="canonical" href="{url}">
<meta property="og:type" content="{ogtype}"><meta property="og:site_name" content="CBBQuant">
<meta property="og:title" content="{title}"><meta property="og:description" content="{desc}">
<meta property="og:url" content="{url}"><meta property="og:image" content="{img}">
<meta name="twitter:card" content="summary_large_image"><meta name="twitter:title" content="{title}">
<meta name="twitter:description" content="{desc}"><meta name="twitter:image" content="{img}">
<link rel="icon" href="/assets/logo-96.png">
<script type="application/ld+json">{ld}</script>
<link rel="preconnect" href="https://fonts.googleapis.com"><link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700;800&family=JetBrains+Mono:wght@500;700&display=swap" rel="stylesheet">
<style>body{{margin:0;background:#07090c;color:#e6edf3;font:16px/1.55 Inter,system-ui,-apple-system,Segoe UI,sans-serif}}
header{{position:sticky;top:0;background:rgba(7,9,12,.94);backdrop-filter:blur(8px);border-bottom:1px solid #1e2733;z-index:2}}
.bar{{max-width:960px;margin:0 auto;padding:0 18px;height:56px;display:flex;align-items:center;gap:18px}}.bar a{{color:#8b98a8;text-decoration:none;font-size:14px;font-weight:600}}
.bar .b{{display:flex;align-items:center;gap:8px;color:#e6edf3;font-weight:800;font-size:18px;margin-right:auto}}.bar .b img{{width:30px;height:30px}}.bar .b i{{font-style:normal;color:#ff7a1a}}
main{{max-width:960px;margin:0 auto;padding:28px 18px 40px}}a{{color:#ff7a1a}}h1{{font-size:34px;line-height:1.1;margin:.15em 0 .3em;letter-spacing:-.02em}}h2{{font-size:13px;letter-spacing:.16em;text-transform:uppercase;margin:34px 0 8px;border-bottom:1px solid #2b3644;padding-bottom:6px}}
.k{{color:#ff7a1a;font-size:12px;letter-spacing:.14em;font-weight:800}}table{{border-collapse:collapse;width:100%;margin:8px 0}}
td,th{{border-bottom:1px solid #1e2733;padding:9px 8px;text-align:left;font-size:14px}}th{{color:#8b98a8;font-weight:600}}td{{font-variant-numeric:tabular-nums}}
ul{{padding-left:18px}}li{{margin:4px 0}}
.cta{{display:inline-block;margin:14px 0;padding:11px 18px;border-radius:10px;background:#ff7a1a;color:#07090c;font-weight:800;text-decoration:none}}
footer{{color:#8b98a8;font-size:12px;margin-top:36px;border-top:1px solid #1e2733;padding-top:14px}}
@media (max-width:640px){{.bar a.n{{display:none}}h1{{font-size:28px}}}}</style></head><body>
<header><div class="bar"><a class="b" href="/"><img src="/assets/q-96.png" alt="">CBB<i>Quant</i></a><a class="n" href="/#rankings">Rankings</a><a class="n" href="/#scores">Scores</a><a class="n" href="/conference/">Conferences</a><a class="n" href="/era/">Era vs Era</a></div></header><main>
<div class="k">CBBQUANT · BEYOND THE BOX SCORE</div>
{body}
<footer>CBBQuant ratings update daily. Free, no account needed. <a href="/">cbbquant.com</a></footer>
</main></body></html>
"""


def write(path, **kw):
    full = os.path.join(ROOT, path.strip("/"), "index.html")
    os.makedirs(os.path.dirname(full), exist_ok=True)
    kw.setdefault("ogtype", "website")
    kw["ld"] = json.dumps(kw["ld"], separators=(",", ":")).replace("</", "<\\/")
    open(full, "w").write(PAGE.format(**kw))


def team_pages(d, images):
    teams = sorted(d["teams"], key=lambda t: t["rank0"])
    asof = d.get("asOf", "")
    news = {}
    for f in ("data/news/originals.json", "data/news/articles.json"):
        try:
            for i in json.load(open(os.path.join(ROOT, f)))["items"]:
                for t in i.get("teams", []):
                    news.setdefault(t, []).append(i)
        except Exception:
            pass
    games = {}
    for g in d.get("games", []):
        for side in ("a", "b"):
            games.setdefault(g.get(side), []).append(g)
    by = {t["id"]: t for t in teams}
    urls = []
    for t in teams:
        url = f"{SITE}/team/{t['id']}/"
        rec = f"{t['w']}-{t['l']}"
        cf = f" ({t['conf']})" if t.get("conf") else ""
        desc = (f"{t['name']}{cf} is No. {t['rank0']} in the CBBQuant ratings at {t['tar0']:+.1f} "
                f"with a {rec} record. Offense {t['adjO']:.1f}, defense {t['adjD']:.1f}, tempo {t['adjT']:.1f}. Updated {asof}.")
        rows = [("CBBQuant rank", f"No. {t['rank0']}" + (f" (was {t['prevRank']})" if t.get("prevRank") and t["prevRank"] != t["rank0"] else "")),
                ("Rating (TAR)", f"{t['tar0']:+.1f}"), ("Record", rec), ("Conference", t.get("conf") or "—"),
                ("Adj. offense", f"{t['adjO']:.1f}"), ("Adj. defense", f"{t['adjD']:.1f}"), ("Adj. tempo", f"{t['adjT']:.1f}"),
                ("Effective FG%", f"{t['eFG']:.1f}"), ("Strength of schedule", f"{t['sos']:+.1f}" if isinstance(t.get("sos"), (int, float)) else "—")]
        gl = ""
        for g in games.get(t["id"], [])[:3]:
            if g.get("a") in by and g.get("b") in by and g.get("wp") is not None:
                opp = g["b"] if g["a"] == t["id"] else g["a"]
                p = g["wp"] if g["b"] == t["id"] else 1 - g["wp"]
                gl += f"<li>{'vs.' if g['b'] == t['id'] else 'at'} <a href='/team/{opp}/'>{E(by[opp]['name'])}</a>: {p * 100:.0f}% win probability</li>"
        tf = _tfile(t["id"]) or {}
        lk = lambda o, fb: f"<a href='/team/{o}/'>{E(by[o]['name'])}</a>" if o in by else fb
        res = tf.get("results", [])
        rh = ("<h2>Results</h2><table><tr><th>Date</th><th>Opponent</th><th>Result</th></tr>" + "".join(
            f"<tr><td>{x['date'][:10]}</td><td>{'at ' if x['ha'] == 'A' else 'vs. '}{lk(x['opp'], 'Non-D-I')}</td><td>{'W' if x['pts'] > x['opp_pts'] else 'L'} {x['pts']}-{x['opp_pts']}</td></tr>"
            for x in res[::-1]) + "</table>") if res else ""
        uh = ("<h2>Upcoming</h2><ul>" + "".join(
            f"<li>{x['date'][:10]}: {'at ' if x['ha'] == 'A' else 'vs. '}{lk(x['opp'], E(x.get('opp_name') or 'TBD'))}</li>"
            for x in tf.get("upcoming", [])[:12]) + "</ul><p>Projected scores and win probabilities for every game are in the <a href='/#team-" + t["id"] + "'>interactive profile</a>.</p>") if tf.get("upcoming") else ""
        nl = "".join(f"<li>{E(i['title'])}</li>" for i in sorted(news.get(t["id"], []), key=lambda i: i["ts"], reverse=True)[:5])
        body = (f"<h1>{E(t['name'])}</h1><p>{E(desc)}</p>"
                f"<a class='cta' href='/#team-{t['id']}'>Open the full {E(t['name'])} profile →</a>"
                "<table>" + "".join(f"<tr><th>{k}</th><td>{E(str(v))}</td></tr>" for k, v in rows) + "</table>"
                + (f"<h2>Today</h2><ul>{gl}</ul>" if gl else "") + rh + uh + (f"<h2>CBBQuant Data Desk</h2><ul>{nl}</ul>" if nl else "")
                + "<p>More: " + (f"<a href='/conference/{slug(t['conf'])}/'>{E(t['conf'])} ratings</a> · " if t.get("conf") else "") + "<a href='/#rankings'>All teams</a></p>")
        ld = {"@context": "https://schema.org", "@type": "SportsTeam", "name": t["name"], "sport": "Basketball",
              "url": url}
        if t.get("conf"):
            ld["memberOf"] = {"@type": "SportsOrganization", "name": t["conf"]}
        img = f"{SITE}/og/team/{t['id']}.jpg" if t["rank0"] <= OG_TOP and (images or os.path.exists(os.path.join(ROOT, "og", "team", f"{t['id']}.jpg"))) else f"{SITE}/assets/og-default.png"
        write(f"team/{t['id']}", title=E(f"{t['name']} basketball ratings & projections | CBBQuant"), desc=E(desc), url=url, img=img, body=body, ld=ld)
        urls.append((url, "daily", "0.7"))
    # conferences
    confs = {}
    for t in teams:
        if t.get("conf"):
            confs.setdefault(t["conf"], []).append(t)
    for c, ts in confs.items():
        url = f"{SITE}/conference/{slug(c)}/"
        avg = sum(t["tar0"] for t in ts) / len(ts)
        desc = f"{c} men's basketball: all {len(ts)} teams ranked by CBBQuant rating. Conference average {avg:+.1f}. Updated {asof}."
        body = (f"<h1>{E(c)} ratings</h1><p>{E(desc)}</p><a class='cta' href='/#wire-conf-{E(c)}'>{E(c)} news on QuantWire →</a>"
                "<table><tr><th>#</th><th>Team</th><th>Rating</th><th>Record</th></tr>"
                + "".join(f"<tr><td>{t['rank0']}</td><td><a href='/team/{t['id']}/'>{E(t['name'])}</a></td><td>{t['tar0']:+.1f}</td><td>{t['w']}-{t['l']}</td></tr>" for t in ts)
                + "</table>")
        ld = {"@context": "https://schema.org", "@type": "SportsOrganization", "name": c, "sport": "Basketball", "url": url,
              "member": [{"@type": "SportsTeam", "name": t["name"], "url": f"{SITE}/team/{t['id']}/"} for t in ts]}
        write(f"conference/{slug(c)}", title=E(f"{c} basketball ratings | CBBQuant"), desc=E(desc), url=url, img=f"{SITE}/assets/og-default.png", body=body, ld=ld)
        urls.append((url, "daily", "0.6"))
    # conference index: every league ranked by average rating
    rk = sorted(confs.items(), key=lambda kv: -sum(t["tar0"] for t in kv[1]) / len(kv[1]))
    url = f"{SITE}/conference/"
    desc = f"All {len(rk)} Division I conferences ranked by average CBBQuant rating, with each league's best team. Updated {asof}."
    body = (f"<h1>Conference power</h1><p>{E(desc)}</p><table><tr><th>#</th><th>Conference</th><th>Avg rating</th><th>Teams</th><th>Best team</th></tr>"
            + "".join(f"<tr><td>{i + 1}</td><td><a href='/conference/{slug(c)}/'>{E(c)}</a></td><td>{sum(t['tar0'] for t in ts) / len(ts):+.1f}</td><td>{len(ts)}</td>"
                      f"<td><a href='/team/{ts[0]['id']}/'>{E(ts[0]['name'])}</a> (No. {ts[0]['rank0']})</td></tr>" for i, (c, ts) in enumerate(rk)) + "</table>")
    write("conference", title=E("College basketball conference power rankings | CBBQuant"), desc=E(desc), url=url,
          img=f"{SITE}/assets/og-default.png", body=body, ld={"@context": "https://schema.org", "@type": "CollectionPage", "name": "Conference power", "url": url})
    urls.append((url, "daily", "0.6"))
    return urls


def _tfile(tid, cache={}):
    if tid not in cache:
        try:
            cache[tid] = json.load(open(os.path.join(ROOT, "data", "teams", f"{tid}.json")))
        except Exception:
            cache[tid] = None
    return cache[tid]


def player_pages(d):
    """A page for every ranked player (enough games and minutes for a reliable rating)."""
    try:
        P = json.load(open(os.path.join(ROOT, "players.json")))
    except Exception:
        return []
    by = {t["id"]: t for t in d["teams"]}
    rows = [dict(zip(P["keys"], r)) for r in P["rows"]]
    byid = {r["pid"]: r for r in rows}
    rows = [r for r in rows if r.get("eg") and r.get("rk") and str(r["pid"]).startswith("espn:")]
    try:
        comps = json.load(open(os.path.join(ROOT, "data", "players", "comps.json")))["comps"]
    except Exception:
        comps = {}
    try:
        hist = json.load(open(os.path.join(ROOT, "data", "players", "history.json")))
    except Exception:
        hist = {}
    keep, urls = set(), []
    total = len(rows)
    for r in rows:
        n = str(r["pid"]).split(":")[1]
        keep.add(n)
        t = by.get(r["t"], {"name": r["t"], "id": r["t"]})
        url = f"{SITE}/player/{n}/"
        desc = (f"{r['n']} ({t['name']}, {r.get('ps') or ''} {r.get('y') or ''}) is No. {r['rk']} of {total} in CBBQuant's player rankings (pTAR {r['ptar']:+.1f}): "
                f"{r['ppg']:.1f} points, {r['rpg']:.1f} rebounds, {r['apg']:.1f} assists per game. Updated {P.get('asOf', '')}.").replace("  ", " ")
        rws = [("CBBQuant player rank", f"No. {r['rk']} of {total}"), ("pTAR", f"{r['ptar']:+.1f}"), ("Team", t["name"]), ("Role", r.get("rl") or "—"),
               ("Class · Height", f"{r.get('y') or '—'} · {r.get('ht') or '—'}"), ("Games · Minutes per game", f"{r['gp']} · {r.get('mpg') or '—'}"),
               ("Points / Rebounds / Assists", f"{r['ppg']:.1f} / {r['rpg']:.1f} / {r['apg']:.1f}"), ("True shooting %", f"{r['ts']:.1f}"),
               ("Effective FG %", f"{r['efg']:.1f}"), ("Offensive rating", f"{r['ortg']:.1f}"), ("Usage %", f"{r['usg']:.1f}"),
               ("Assist % · Turnover %", f"{r['ast']:.1f} · {r['tov']:.1f}"), ("Off. / Def. rebound %", f"{r['orb']:.1f} / {r['drb']:.1f}"),
               ("Block % · Steal %", f"{r['blk']:.1f} · {r['stl']:.1f}"), ("Share of team minutes", f"{r['min']:.1f}%")]
        tf = _tfile(r["t"])
        gl = ""
        if tf and n in tf.get("players", {}):
            g = tf["players"][n]["g"][-10:][::-1]
            gl = ("<h2>Recent games</h2><table><tr><th>Date</th><th>Opponent</th><th>MIN</th><th>PTS</th><th>REB</th><th>AST</th><th>FG</th></tr>"
                  + "".join(f"<tr><td>{x[0]}</td><td>{'at ' if x[2] == 'A' else ''}{E(by[x[1]]['name']) if x[1] in by else 'Non-D-I'}</td><td>{x[4] or ''}</td><td>{x[5] or 0}</td><td>{x[6]}</td><td>{x[7] or 0}</td><td>{x[8]}-{x[9]}</td></tr>" for x in g)
                  + "</table>")
        hs = hist.get(r["pid"], [])
        hh = ("<h2>Ranking history</h2><ul>" + "".join(f"<li>{x[0]}: No. {x[1]} ({x[2]:+.1f})</li>" for x in hs[::-1][:10]) + "</ul>") if len(hs) > 1 else ""
        cl = [byid[c] for c, _ in comps.get(r["pid"], []) if c in byid]
        ch = ("<h2>Statistical comparables</h2><ul>" + "".join(f"<li><a href='/player/{str(c['pid']).split(':')[1]}/'>{E(c['n'])}</a> ({E(by[c['t']]['name']) if c['t'] in by else ''})</li>" for c in cl) + "</ul>") if cl else ""
        body = (f"<h1>{E(r['n'])}</h1><p>{E(desc)}</p><a class='cta' href='/#player-{n}'>Open the interactive profile →</a>"
                "<table>" + "".join(f"<tr><th>{k}</th><td>{E(str(v))}</td></tr>" for k, v in rws) + "</table>" + gl + hh + ch +
                f"<p><a href='/team/{t['id']}/'>{E(t['name'])}: schedule, projections and roster</a></p>")
        ld = {"@context": "https://schema.org", "@type": "Person", "name": r["n"], "url": url,
              "memberOf": {"@type": "SportsTeam", "name": t["name"], "url": f"{SITE}/team/{t['id']}/"}}
        write(f"player/{n}", title=E(f"{r['n']} ({t['name']}) stats, ranking & game log | CBBQuant"), desc=E(desc), url=url,
              img=f"{SITE}/assets/og-default.png", body=body, ld=ld, ogtype="profile")
        urls.append((url, "daily", "0.5"))
    pd = os.path.join(ROOT, "player")
    if os.path.isdir(pd):
        import shutil
        for x in os.listdir(pd):
            if x not in keep:
                shutil.rmtree(os.path.join(pd, x), ignore_errors=True)
    return urls


def article_pages():
    urls = []
    try:
        arts = json.load(open(os.path.join(ROOT, "data/news/articles.json")))["items"]
    except Exception:
        return urls
    for a in arts:
        url = f"{SITE}/news/{a['slug']}/"
        desc = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", a.get("body") or a.get("html", "")))[:200].strip()
        ld = {"@context": "https://schema.org", "@type": "NewsArticle", "headline": a["title"], "datePublished": a["ts"],
              "author": {"@type": "Person" if a.get("author") else "Organization", "name": a.get("author") or "CBBQuant"},
              "publisher": {"@type": "Organization", "name": "CBBQuant", "url": SITE}, "mainEntityOfPage": url}
        body = f"<h1>{E(a['title'])}</h1><div class='k'>{E(a.get('author') or 'CBBQuant')} · {a['ts'][:10]}</div>{a.get('html', '')}"
        write(f"news/{a['slug']}", title=E(a["title"] + " | CBBQuant"), desc=E(desc), url=url, img=f"{SITE}/assets/og-default.png",
              body=body, ld=ld, ogtype="article")
        urls.append((url, "weekly", "0.8"))
    return urls


def og_images(d):
    from PIL import Image, ImageDraw, ImageFont
    out = os.path.join(ROOT, "og", "team")
    os.makedirs(out, exist_ok=True)
    fonts = [f for f in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", os.path.join(ROOT, "social/player-index/fonts/Inter-Bold.ttf")) if os.path.exists(f)]
    F = lambda n: ImageFont.truetype(fonts[-1], n) if fonts else ImageFont.load_default()
    for f in os.listdir(out):
        os.remove(os.path.join(out, f))
    for t in d["teams"]:
        if t["rank0"] > OG_TOP:
            continue
        im = Image.new("RGB", (1200, 630), "#07090c")
        dr = ImageDraw.Draw(im)
        dr.rectangle([0, 0, 1200, 10], fill="#ff7a1a")
        lp = os.path.join(ROOT, "assets/logos", f"{t['id']}-256.png")
        if os.path.exists(lp):
            lg = Image.open(lp).convert("RGBA").resize((300, 300))
            im.paste(lg, (840, 165), lg)
        dr.text((70, 70), "CBBQUANT · BEYOND THE BOX SCORE", font=F(26), fill="#8a96a3")
        name = t["name"].upper()
        size = 92
        while size > 40 and dr.textlength(name, font=F(size)) > 740:
            size -= 4
        dr.text((70, 150), name, font=F(size), fill="#e8edf2")
        dr.text((70, 290), f"No. {t['rank0']}", font=F(120), fill="#ff7a1a")
        dr.text((70, 440), f"RATING {t['tar0']:+.1f}   ·   {t['w']}-{t['l']}   ·   {t['conf']}", font=F(32), fill="#e8edf2")
        dr.text((70, 540), f"cbbquant.com · {d.get('asOf', '')}", font=F(24), fill="#8a96a3")
        im.save(os.path.join(out, f"{t['id']}.jpg"), quality=80, optimize=True)


def default_og():
    from PIL import Image, ImageDraw, ImageFont
    p = os.path.join(ROOT, "assets", "og-default.png")
    if os.path.exists(p):
        return
    f = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    F = (lambda n: ImageFont.truetype(f, n)) if os.path.exists(f) else (lambda n: ImageFont.load_default())
    im = Image.new("RGB", (1200, 630), "#07090c")
    dr = ImageDraw.Draw(im)
    dr.rectangle([0, 0, 1200, 10], fill="#ff7a1a")
    dr.text((70, 210), "CBBQUANT", font=F(130), fill="#e8edf2")
    dr.text((76, 380), "BEYOND THE BOX SCORE", font=F(44), fill="#ff7a1a")
    dr.text((76, 470), "Ratings · projections · live scores · news. Free.", font=F(30), fill="#8a96a3")
    im.save(p, optimize=True)


def main():
    images = "--no-images" not in sys.argv
    d = json.load(open(os.path.join(ROOT, "data.json")))
    default_og()
    urls = [(SITE + "/", "hourly", "1.0"), (SITE + "/era/", "weekly", "0.8")]
    urls += team_pages(d, images)
    urls += player_pages(d)
    urls += article_pages()
    if images:
        og_images(d)
    today = dt.date.today().isoformat()
    sm = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    sm += [f"<url><loc>{u}</loc><lastmod>{today}</lastmod><changefreq>{c}</changefreq><priority>{p}</priority></url>" for u, c, p in urls]
    sm.append("</urlset>")
    open(os.path.join(ROOT, "sitemap.xml"), "w").write("\n".join(sm) + "\n")
    open(os.path.join(ROOT, "robots.txt"), "w").write(
        f"User-agent: *\nAllow: /\nDisallow: /raw/\nDisallow: /snapshots/\nDisallow: /social/\nDisallow: /tools/\nDisallow: /reports/\nDisallow: /health/\n\nSitemap: {SITE}/sitemap.xml\n")
    print(f"{len(urls)} urls")


if __name__ == "__main__":
    main()
