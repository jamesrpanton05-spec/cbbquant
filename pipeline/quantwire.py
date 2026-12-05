#!/usr/bin/env python3
"""QuantWire: automated college basketball news + CBBQuant's own data stories.

  python3 pipeline/quantwire.py ingest      pull publisher feeds -> tag, filter, dedupe, rank -> data/news/wire.json
  python3 pipeline/quantwire.py originals   deterministic data stories from CBBQuant data -> data/news/originals.json
  python3 pipeline/quantwire.py all

External items keep only what a feed reader shows: headline, publisher, time, link to the original, a short teaser
from the feed itself (trimmed), and the thumbnail the publisher put in its feed. Never the article body.
Originals are filled-in templates over verified numbers in data.json / players / rankings archive; nothing invented.
"""
import datetime as dt, email.utils, glob, hashlib, html, json, os, re, sys, time, urllib.request
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
NEWS = os.path.join(ROOT, "data", "news")
CT = ZoneInfo("America/Chicago")
UA = {"User-Agent": "QuantWire/1.0 (+https://cbbquant.com; RSS reader)", "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml"}

# Publisher feeds (RSS is offered by these publishers for exactly this: headlines + links in readers/aggregators).
# cbb=True: the feed is college-basketball-only, so items need no further relevance test.
FEEDS = [
    {"pub": "ESPN", "url": "https://www.espn.com/espn/rss/ncb/news", "cbb": True},
    {"pub": "CBS Sports", "url": "https://www.cbssports.com/rss/headlines/college-basketball/", "cbb": True},
    {"pub": "Yahoo Sports", "url": "https://sports.yahoo.com/college-basketball/rss.xml", "cbb": True},
    {"pub": "NCAA.com", "url": "https://www.ncaa.com/news/basketball-men/d1/rss.xml", "cbb": True},
    {"pub": "FOX Sports", "url": "https://api.foxsports.com/v2/content/optimized-rss?partnerKey=MB0Wehpmuj2lUhuRhQaafhBjAJqaPU244mlTDK1i&size=30&tags=fs/cbk", "cbb": True},
    {"pub": "On3", "url": "https://www.on3.com/feed/", "cbb": False},
    {"pub": "SB Nation", "url": "https://www.sbnation.com/rss/college-basketball/index.xml", "cbb": True},
    # discovery across many outlets (each item names its original publisher, and links to it)
    {"pub": "Google News", "url": "https://news.google.com/rss/search?q=%22college+basketball%22+when:1d&hl=en-US&gl=US&ceid=US:en", "cbb": False, "agg": True},
]
CATS = [("injury", r"\b(injur|out for|ruled out|questionable|day-to-day|sidelined|surgery|torn|sprain|concussion|return(s|ed)? from|status for)\b"),
        ("transfer", r"\btransfer portal|transfers? to|commits? to .* transfer|enters? (the )?portal\b"),
        ("recruiting", r"\b(recruit|commit(s|ment)|signs? with|class of 20\d\d|five-star|four-star|247sports|on3 rankings)\b"),
        ("coaching", r"\b(fired|hires?d?|coaching (change|search)|head coach .* (out|named)|contract extension|resign)\b"),
        ("rankings", r"\b(ap (top 25|poll)|coaches poll|power rankings?|top 25 (and 1|rankings)|net rankings?)\b"),
        ("bracketology", r"\b(bracketology|bubble watch|projected field|ncaa tournament (odds|projection|bracket))\b"),
        ("recap", r"\b(beats?|defeats?|tops|routs?|stuns?|upsets?|holds off|rallies|survives?|takeaways)\b"),
        ("preview", r"\b(preview|prediction|picks?|odds|spread|how to watch|best bets?)\b")]
DROP = r"(\bwomen[’'`]?s\b|\bwbb\b|\blady\b|\bfootball\b|\bcfb\b|\bnfl\b|volleyball|softball|baseball|hockey|soccer|prediction market|\bparlay\b|promo code|betting promo)"
BLOCK_PUBS = {"Robinhood", "Kalshi", "Polymarket", "DraftKings", "FanDuel", "BetMGM", "Caesars Sportsbook"}
BBALL = r"basketball|hoops|\bcbb\b|ncaa tournament|march madness|final four|big dance|\bkenpom\b|\bguard\b|\bforward\b|\bcenter\b|\bpoints?\b.*\brebounds?\b"
BREAKING_CATS = {"injury", "coaching", "transfer"}


def fetch(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=25) as r:
        return r.read()


def txt(e, *tags):
    for t in tags:
        x = e.find(t)
        if x is not None and (x.text or "").strip():
            return x.text.strip()
    return ""


def clean(s, n=None):
    s = html.unescape(re.sub(r"<[^>]+>", " ", s or ""))
    s = re.sub(r"\s+", " ", s).strip()
    if n and len(s) > n:
        s = s[:n].rsplit(" ", 1)[0] + "…"
    return s


def when(s):
    if not s:
        return None
    try:
        return email.utils.parsedate_to_datetime(s).astimezone(dt.timezone.utc)
    except Exception:
        try:
            return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(dt.timezone.utc)
        except Exception:
            return None


NS = {"media": "http://search.yahoo.com/mrss/", "atom": "http://www.w3.org/2005/Atom", "content": "http://purl.org/rss/1.0/modules/content/"}


def parse(blob, feed):
    root = ET.fromstring(blob)
    items = root.findall(".//item") or root.findall(".//atom:entry", NS)
    out = []
    for it in items[:60]:
        title = clean(txt(it, "title", "atom:title") if it.find("title") is not None else (it.findtext("atom:title", "", NS)))
        link = txt(it, "link") or ""
        if not link:
            l = it.find("atom:link", NS)
            link = l.get("href") if l is not None else ""
        pub_name = feed["pub"]
        src = it.find("source")
        if feed.get("agg") and src is not None and (src.text or "").strip():
            pub_name = src.text.strip()                        # Google News: credit the original outlet
            title = re.sub(r"\s+-\s+" + re.escape(pub_name) + r"$", "", title)
        ts = when(txt(it, "pubDate", "{http://purl.org/dc/elements/1.1/}date") or it.findtext("atom:updated", "", NS) or it.findtext("atom:published", "", NS))
        desc = "" if feed.get("agg") else clean(txt(it, "description", "atom:summary") or it.findtext("atom:summary", "", NS), 220)
        thumb = None
        for tag in ("media:thumbnail", "media:content"):
            m = it.find(tag, NS)
            if m is not None and m.get("url") and (m.get("medium") in (None, "image") and not m.get("url", "").endswith((".mp4", ".m3u8"))):
                thumb = m.get("url"); break
        if not thumb:
            enc = it.find("enclosure")
            if enc is not None and (enc.get("type") or "").startswith("image"):
                thumb = enc.get("url")
        if title and link and ts:
            out.append({"title": title, "url": link.strip(), "pub": pub_name, "via": feed["pub"] if feed.get("agg") else None,
                        "ts": ts.isoformat(timespec="minutes"), "teaser": desc, "thumb": thumb if not feed.get("agg") else None, "cbb": feed["cbb"]})
    return out


# ---------------- tagging ----------------
def taggers():
    d = json.load(open(os.path.join(ROOT, "data.json")))
    teams = {t["id"]: t for t in d["teams"]}
    phrases = {}
    try:
        names = json.load(open(os.path.join(ROOT, "data", "espn_names.json")))
    except Exception:
        names = {}
    for tid, t in teams.items():
        for p in {t["name"]} | set(names.get(tid, [])):
            p = p.strip()
            if len(p) >= 4 and p.lower() not in ("state", "saint"):
                phrases.setdefault(p.lower(), set()).add(tid)
    P = json.load(open(os.path.join(ROOT, "players.json")))
    rows = [dict(zip(P["keys"], r)) for r in P["rows"]]
    players = {r["n"].lower(): (str(r["pid"]), r["t"]) for r in rows if r.get("rk") and r["rk"] <= 600 and len(r["n"]) > 6}
    # longest phrases first so "Kansas State" wins over "Kansas"
    plist = sorted(phrases.items(), key=lambda kv: -len(kv[0]))
    return teams, plist, players


def tag(item, T):
    teams, plist, players = T
    text = f" {item['title']} {item.get('teaser', '')} ".lower()
    hit, used = [], text
    for p, ids in plist:
        if len(ids) == 1 and re.search(r"(?<![a-z])" + re.escape(p) + r"(?![a-z])", used):
            hit += list(ids)
            used = re.sub(r"(?<![a-z])" + re.escape(p) + r"(?![a-z])", " ", used)
    pl = [pid for n, (pid, tid) in players.items() if n in text]
    hit = list(dict.fromkeys(hit + [players[n][1] for n in players if n in text]))
    confs = sorted({teams[t]["conf"] for t in hit if teams.get(t, {}).get("conf")})
    cat = next((c for c, rx in CATS if re.search(rx, text)), "news")
    return {**item, "teams": hit[:6], "players": pl[:4], "confs": confs, "cat": cat}


def tokens(s):
    return {w for w in re.findall(r"[a-z0-9']+", s.lower()) if len(w) > 2 and w not in {"the", "and", "for", "with", "from", "after", "into", "over", "college", "basketball"}}


def ingest():
    os.makedirs(NEWS, exist_ok=True)
    T = taggers()
    teams = T[0]
    path = os.path.join(NEWS, "wire.json")
    old = json.load(open(path)) if os.path.exists(path) else {"items": []}
    seen = {i["id"]: i for i in old["items"]}
    report = {}
    for f in FEEDS:
        try:
            got = parse(fetch(f["url"]), f)
        except Exception as e:
            report[f["pub"]] = f"error: {str(e)[:60]}"; continue
        kept = 0
        for it in got:
            if re.search(DROP, (it["title"] + " " + it.get("teaser", "")).lower()) or it["pub"] in BLOCK_PUBS:
                continue
            it = tag(it, T)
            if not it["cbb"] and (not it["teams"] or not re.search(BBALL, (it["title"] + " " + it.get("teaser", "")).lower())):
                continue                                   # general feeds: only basketball items about our teams/players
            iid = hashlib.sha1(re.sub(r"[?#].*$", "", it["url"]).encode()).hexdigest()[:12]
            it["id"] = iid
            if iid not in seen:
                seen[iid] = it; kept += 1
        report[f["pub"]] = f"{len(got)} read, {kept} new"
    now = dt.datetime.now(dt.timezone.utc)
    items = [i for i in seen.values() if not re.search(DROP, (i["title"] + " " + i.get("teaser", "")).lower()) and i["pub"] not in BLOCK_PUBS
             and (i.get("cbb") or re.search(BBALL, (i["title"] + " " + i.get("teaser", "")).lower()))]
    items = [i for i in items if now - dt.datetime.fromisoformat(i["ts"]) < dt.timedelta(days=10) and dt.datetime.fromisoformat(i["ts"]) < now + dt.timedelta(hours=1)]
    items.sort(key=lambda i: i["ts"], reverse=True)
    # dedupe: same story from several outlets -> one cluster (earliest = primary, others listed as also covering)
    clusters = []
    for i in sorted(items, key=lambda i: i["ts"]):
        tk = tokens(i["title"])
        for c in clusters:
            j = c[0]
            if abs((dt.datetime.fromisoformat(i["ts"]) - dt.datetime.fromisoformat(j["ts"])).total_seconds()) < 36 * 3600:
                inter = len(tk & c[1]); uni = len(tk | c[1]) or 1
                if inter / uni >= .5 or (set(i["teams"]) and set(i["teams"]) == set(j["teams"]) and inter >= 3 and i["cat"] == j["cat"]):
                    c[2].append(i); break
        else:
            clusters.append([i, tk, []])
    out = []
    for primary, _, dupes in clusters:
        top = [t for t in primary["teams"] if teams.get(t, {}).get("rank0", 999) <= 25]
        age_h = (now - dt.datetime.fromisoformat(primary["ts"])).total_seconds() / 3600
        score = 40 + 12 * len(dupes) + 10 * len(top) + (18 if primary["cat"] in BREAKING_CATS else 0) + (6 if primary["thumb"] else 0) - 1.2 * age_h
        out.append({**primary, "also": sorted({d["pub"] for d in dupes if d["pub"] != primary["pub"]})[:5], "score": round(score, 1),
                    "breaking": primary["cat"] in BREAKING_CATS and age_h < 6})
    out.sort(key=lambda i: i["ts"], reverse=True)
    json.dump({"updated": now.isoformat(timespec="minutes"), "sources": report, "items": out[:500]}, open(path, "w"), separators=(",", ":"))
    return report, len(out)


# ---------------- originals (templates over verified data) ----------------
def originals():
    d = json.load(open(os.path.join(ROOT, "data.json")))
    teams = {t["id"]: t for t in d["teams"]}
    now = dt.datetime.now(dt.timezone.utc)
    asof = d.get("asOf")
    day = now.astimezone(CT).date().isoformat()
    out = []
    def add(series, title, body, link, tids=(), stats=(), pri=50, key=None):
        out.append({"id": hashlib.sha1(f"{series}|{key or title}|{asof}".encode()).hexdigest()[:12], "kind": "original", "series": series,
                    "title": title, "body": body, "link": link, "teams": list(tids), "stats": list(stats), "ts": now.isoformat(timespec="minutes"),
                    "asof": asof, "score": pri})
    T = lambda i: teams[i]["name"]
    # 1. TAR movers (vs. previous update)
    mv = [(t["prevRank"] - t["rank0"], t) for t in teams.values() if t.get("prevRank") and t["rank0"] <= 100]
    up = sorted(mv, key=lambda x: -x[0])[:5]; dn = sorted(mv, key=lambda x: x[0])[:5]
    if up and up[0][0] > 0:
        add("TAR MOVERS", f"{up[0][1]['name']} climbs {up[0][0]} spots to No. {up[0][1]['rank0']} in the CBBQuant ratings",
            "Biggest risers since the last update: " + "; ".join(f"{t['name']} {t['prevRank']}→{t['rank0']}" for n, t in up if n > 0) + ".",
            "#rankings", [t["id"] for n, t in up if n > 0], [(f"+{n}", t["name"]) for n, t in up[:3] if n > 0], 62, "up")
    if dn and dn[0][0] < 0:
        add("TAR MOVERS", f"{dn[0][1]['name']} slides {-dn[0][0]} spots to No. {dn[0][1]['rank0']}",
            "Biggest fallers since the last update: " + "; ".join(f"{t['name']} {t['prevRank']}→{t['rank0']}" for n, t in dn if n < 0) + ".",
            "#rankings", [t["id"] for n, t in dn if n < 0], [(f"{n}", t["name"]) for n, t in dn[:3] if n < 0], 58, "down")
    # 2. Today's projections (most consequential games) and model-vs-market gaps
    gs = [g for g in d.get("games", []) if g.get("a") in teams and g.get("b") in teams and g.get("wp") is not None]
    if gs:
        gs.sort(key=lambda g: teams[g["a"]]["rank0"] + teams[g["b"]]["rank0"])
        lines = []
        for g in gs[:5]:
            fav, wp = (g["b"], g["wp"]) if g["wp"] >= .5 else (g["a"], 1 - g["wp"])
            lines.append(f"{T(g['a'])} at {T(g['b'])}: {T(fav)} {wp * 100:.0f}% (by {abs(g['m']):.1f})")
        add("DAILY PROJECTIONS", f"Today's model card: {len(gs)} games projected", " · ".join(lines) + ".", "#slate",
            [x for g in gs[:5] for x in (g["a"], g["b"])], [], 55)
        gap = [(abs(g["m"] + g["vs"]), g) for g in gs if g.get("vs") is not None and g.get("m") is not None]
        gap.sort(key=lambda x: -x[0])
        if gap and gap[0][0] >= 4:
            e, g = gap[0]
            side = g["b"] if g["m"] + g["vs"] > 0 else g["a"]
            add("MODEL VS. MARKET", f"Biggest gap on today's board: {T(side)} ({e:.1f} points)",
                f"{T(g['a'])} at {T(g['b'])}: CBBQuant makes {T(g['b'])} {'-' if g['m'] > 0 else '+'}{abs(g['m']):.1f}; the market line is {T(g['b'])} {g['vs']:+.1f}. "
                "A projection, not a guarantee.", "#slate", [g["a"], g["b"]], [(f"{e:.1f}", "pt gap")], 60, f"{g['a']}@{g['b']}")
    # 3. Upsets from the last results (pregame win probability <= 35%)
    for L in (d.get("ledger") or [])[-80:]:
        if L.get("as") is None or L.get("m") is None or L["a"] not in teams or L["b"] not in teams:
            continue
        b_won = L["bs"] > L["as"]
        # the ledger keeps margin m for team B; win probability is not stored, so use the margin: >= 7 points = clear favourite
        fav_b = L["m"] > 0
        if abs(L["m"]) >= 7 and fav_b != b_won:
            w, l = (L["b"], L["a"]) if b_won else (L["a"], L["b"])
            add("UPSET ALERT", f"{T(w)} upsets {T(l)}, {max(L['as'], L['bs'])}-{min(L['as'], L['bs'])}",
                f"CBBQuant had {T(l)} favored by {abs(L['m']):.1f} before tipoff ({L['d']}).", f"#team-{w}", [w, l],
                [(f"{abs(L['m']):.1f}", "pt underdog")], 64 + min(20, abs(L["m"])), f"{L['a']}@{L['b']}{L['d']}")
    # 4. Conference power rankings (average TAR of each conference)
    by = {}
    for t in teams.values():
        if t.get("conf"):
            by.setdefault(t["conf"], []).append(t["tar0"])
    cr = sorted(((sum(v) / len(v), c, len(v)) for c, v in by.items() if len(v) >= 6), reverse=True)
    if cr:
        add("CONFERENCE POWER", f"{cr[0][1]} leads the conference power rankings",
            "Average CBBQuant rating by conference: " + "; ".join(f"{c} {a:+.1f}" for a, c, n in cr[:6]) + ".", "#rankings", [], [(f"{cr[0][0]:+.1f}", cr[0][1])], 40, cr[0][1])
    # 5. Model performance
    rec = d.get("record") or {}
    if rec.get("w") is not None:
        n = rec["w"] + rec["l"]
        add("MODEL REPORT", f"CBBQuant vs. the spread: {rec['w']}-{rec['l']} ({rec['w'] / max(1, n) * 100:.0f}%)",
            f"Record of CBBQuant's projected sides against the closing market line over {len(rec.get('days', []))} graded day(s). Every pick is logged in Track Record.",
            "#record", [], [(f"{rec['w']}-{rec['l']}", "ATS")], 35)
    # 6. Player movers (from the daily rankings archive, real snapshots only)
    try:
        sys.path.insert(0, os.path.join(ROOT, "pipeline"))
        import rank_archive as RA
        mvp = RA.movers(day, days=1, n=3, limit=100)
        if mvp and mvp["risers"] and mvp["risers"][0][0] > 0:
            r = mvp["risers"]
            add("pTAR MOVERS", f"{r[0][1]['name']} jumps {r[0][0]} spots to No. {r[0][1]['rank']} in the player rankings",
                "Biggest player risers since yesterday: " + "; ".join(f"{x['name']} +{n} (No. {x['rank']})" for n, x in r if n > 0) + ".",
                "#rankings", [x["team"] for n, x in r if n > 0], [], 52)
    except Exception as e:
        print("player movers skipped:", e)
    # 7. Standout performances (box scores of the latest game day)
    try:
        sys.path.insert(0, os.path.join(ROOT, "social", "player-index"))
        import daily as DL
        D = DL.Data(day)
        for c in DL.s_potn(D)[:2]:
            p = c["player"]
            add("STANDOUT", f"{p.get('name')} ({p.get('team')}): {c['line']}", f"Top game score of the night ({c['why']}).",
                f"#team-{p.get('tid') or ''}", [p.get("tid")] if p.get("tid") else [], c.get("stats", []), 57, p.get("name"))
    except Exception as e:
        print("standouts skipped:", str(e)[:120])
    os.makedirs(NEWS, exist_ok=True)
    path = os.path.join(NEWS, "originals.json")
    old = json.load(open(path)) if os.path.exists(path) else {"items": []}
    keep = {i["id"]: i for i in old["items"] if now - dt.datetime.fromisoformat(i["ts"]) < dt.timedelta(days=14)}
    for i in out:
        keep.setdefault(i["id"], i)
    items = sorted(keep.values(), key=lambda i: i["ts"], reverse=True)[:200]
    json.dump({"updated": now.isoformat(timespec="minutes"), "items": items}, open(path, "w"), separators=(",", ":"))
    return len(out)


def espn_names():
    """Team name variants (ESPN location / display name / short name) -> our ids, for tagging headlines."""
    sys.path.insert(0, os.path.join(ROOT, "pipeline"))
    import espn
    mp = json.load(open(os.path.join(ROOT, "data", "espn_map.json")))["map"]
    out = {}
    for t in espn.espn_teams():
        tid = mp.get(t["id"])
        if tid:
            out[tid] = sorted({x for x in (t.get("location"), t.get("displayName"), t.get("shortDisplayName")) if x})
    json.dump(out, open(os.path.join(ROOT, "data", "espn_names.json"), "w"), separators=(",", ":"))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "all"
    if cmd in ("names", "all") and not os.path.exists(os.path.join(ROOT, "data", "espn_names.json")):
        try:
            espn_names()
        except Exception as e:
            print("names:", e)
    if cmd in ("ingest", "all"):
        print(json.dumps(ingest()))
    if cmd in ("originals", "all"):
        print("originals:", originals())
