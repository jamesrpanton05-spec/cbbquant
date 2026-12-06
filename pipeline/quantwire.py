#!/usr/bin/env python3
"""QuantWire: automated college basketball news + CBBQuant's own data stories.

  python3 pipeline/quantwire.py ingest      pull publisher feeds -> tag, filter, dedupe, rank -> data/news/wire.json
  python3 pipeline/quantwire.py originals   deterministic data stories from CBBQuant data -> data/news/originals.json
  python3 pipeline/quantwire.py all

External items keep only: the headline exactly as published, the publisher, the time, the link to the original and
the URL of the lead image the publisher itself supplies in its feed (media:thumbnail / media:content / enclosure).
The image is displayed from the publisher's own server, credited and linked to the story; it is never downloaded,
copied or re-hosted. No teasers or article text are stored or shown.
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
    {"pub": "ESPN", "reg": "rss-espn", "url": "https://www.espn.com/espn/rss/ncb/news", "cbb": True},
    {"pub": "CBS Sports", "reg": "rss-cbs", "url": "https://www.cbssports.com/rss/headlines/college-basketball/", "cbb": True},
    {"pub": "Yahoo Sports", "reg": "rss-yahoo", "url": "https://sports.yahoo.com/college-basketball/rss.xml", "cbb": True},
    {"pub": "NCAA.com", "reg": "rss-ncaa", "url": "https://www.ncaa.com/news/basketball-men/d1/rss.xml", "cbb": True},
    {"pub": "On3", "reg": "rss-on3", "url": "https://www.on3.com/feed/", "cbb": False},
    {"pub": "SB Nation", "reg": "rss-sbnation", "url": "https://www.sbnation.com/rss/college-basketball/index.xml", "cbb": True},
    # Not used: Google News RSS (its terms allow personal, non-commercial display only, no public display) and
    # FOX Sports RSS (offered for personal, non-commercial use). Re-check publisher terms before adding any feed.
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
        if not thumb:                                          # some feeds put the lead image in the description / content
            raw = (it.findtext("content:encoded", "", NS) or "") + (it.findtext("description") or "")
            m = re.search(r'<img[^>]+src=["\']([^"\']+)', raw)
            thumb = m.group(1) if m else None
        thumb = html.unescape(thumb or "").strip()
        thumb = thumb if thumb.startswith("https://") and not re.search(r"\.(mp4|m3u8|gif)(\?|$)|pixel|spacer|1x1", thumb) else None
        if title and link and ts:
            out.append({"title": title, "url": link.strip(), "pub": pub_name, "ts": ts.isoformat(timespec="minutes"),
                        "_text": desc, "cbb": feed["cbb"], "img": thumb})          # _text: used for tagging only, never stored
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
    text = f" {item['title']} {item.get('_text', '')} ".lower()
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


def allowed_feeds():
    """Only feeds listed in the source compliance register (data/sources.json) and not marked prohibited."""
    reg = {x["id"]: x["status"] for x in json.load(open(os.path.join(ROOT, "data", "sources.json")))["sources"]}
    return [f for f in FEEDS if reg.get(f.get("reg")) in ("permitted", "uncertain")]


def trending(items, now):
    """Teams/players getting unusually many stories: last 24h (counting each outlet in a cluster) vs. their
    average 24h over the prior 3 days. Needs at least 3 stories today to qualify."""
    from collections import Counter
    cur, base = Counter(), Counter()
    for i in items:
        age = (now - dt.datetime.fromisoformat(i["ts"])).total_seconds() / 3600
        w = 1 + len(i.get("also", []))
        for e in [("t", t) for t in i.get("teams", [])] + [("p", p) for p in i.get("players", [])]:
            if age <= 24:
                cur[e] += w
            elif age <= 96:
                base[e] += w / 3
    rows = [{"type": k[0], "id": k[1], "n": n, "lift": round(n / (base[k] + 1), 2)} for k, n in cur.items() if n >= 3]
    rows.sort(key=lambda r: (-r["lift"], -r["n"]))
    return rows[:10]


def ingest():
    os.makedirs(NEWS, exist_ok=True)
    T = taggers()
    teams = T[0]
    path = os.path.join(NEWS, "wire.json")
    old = json.load(open(path)) if os.path.exists(path) else {"items": []}
    seen = {i["id"]: i for i in old["items"]}
    report = {}
    for f in allowed_feeds():
        try:
            got = parse(fetch(f["url"]), f)
        except Exception as e:
            report[f["pub"]] = f"error: {str(e)[:60]}"; continue
        kept = 0
        for it in got:
            if re.search(DROP, (it["title"] + " " + it.get("_text", "")).lower()) or it["pub"] in BLOCK_PUBS:
                continue
            it = tag(it, T)
            if not it["cbb"] and (not it["teams"] or not re.search(BBALL, (it["title"] + " " + it.get("_text", "")).lower())):
                continue                                   # general feeds: only basketball items about our teams/players
            iid = hashlib.sha1(re.sub(r"[?#].*$", "", it["url"]).encode()).hexdigest()[:12]
            it["id"] = iid
            it.pop("_text", None)
            if iid not in seen:
                seen[iid] = it; kept += 1
            elif it.get("img") and not seen[iid].get("img"):
                seen[iid]["img"] = it["img"]                # backfill images for stories already on the wire
        report[f["pub"]] = f"{len(got)} read, {kept} new"
    now = dt.datetime.now(dt.timezone.utc)
    allowed = {f["pub"] for f in allowed_feeds()}
    items = [{k: v for k, v in i.items() if k not in ("teaser", "thumb", "via")} for i in seen.values()
             if i.get("pub") in allowed and not re.search(DROP, i["title"].lower()) and i["pub"] not in BLOCK_PUBS
             and (i.get("cbb") or re.search(BBALL, i["title"].lower()))]
    items = [i for i in items if now - dt.datetime.fromisoformat(i["ts"]) < dt.timedelta(days=10) and dt.datetime.fromisoformat(i["ts"]) < now + dt.timedelta(hours=1)]
    items.sort(key=lambda i: i["ts"], reverse=True)
    # dedupe: same story from several outlets -> one cluster (earliest = primary, others listed as also covering)
    clusters = []
    for i in sorted(items, key=lambda i: i["ts"]):
        tk = tokens(i["title"])
        for c in clusters:
            j = c[0]
            gap = abs((dt.datetime.fromisoformat(i["ts"]) - dt.datetime.fromisoformat(j["ts"])).total_seconds())
            if gap < 36 * 3600:
                inter = len(tk & c[1]); uni = len(tk | c[1]) or 1
                same_game = len(set(i["teams"])) >= 2 and set(i["teams"]) == set(j["teams"]) and gap < 18 * 3600 and {i["cat"], j["cat"]} <= {"recap", "news", "rankings"}
                if same_game or inter / uni >= .5 or (set(i["teams"]) and set(i["teams"]) == set(j["teams"]) and inter >= 3 and i["cat"] == j["cat"]):
                    c[2].append(i); break
        else:
            clusters.append([i, tk, []])
    out = []
    for first, _, rest in clusters:
        group = sorted([first] + rest, key=lambda x: x["ts"])
        primary, dupes = group[-1], group[:-1]          # the newest version leads (a recap supersedes the preview)
        top = [t for t in primary["teams"] if teams.get(t, {}).get("rank0", 999) <= 25]
        age_h = (now - dt.datetime.fromisoformat(primary["ts"])).total_seconds() / 3600
        score = 40 + 12 * len(dupes) + 10 * len(top) + (18 if primary["cat"] in BREAKING_CATS else 0) - 1.2 * age_h
        out.append({**primary, "also": sorted({d["pub"] for d in dupes if d["pub"] != primary["pub"]})[:5], "score": round(score, 1),
                    "breaking": primary["cat"] in BREAKING_CATS and age_h < 6})
        if not out[-1].get("img"):
            out[-1].pop("img", None)
    out.sort(key=lambda i: i["ts"], reverse=True)
    trend = trending(out, now)
    json.dump({"updated": now.isoformat(timespec="minutes"), "sources": report, "trending": trend, "items": out[:500]}, open(path, "w"), separators=(",", ":"))
    return report, len(out)


# ---------------- originals (templates over verified data) ----------------
# Editorial rules: a story runs only when it clears a threshold that makes it news, each (series, subject) runs at
# most once in RULES[series]["cooldown"] days, and each series has a daily cap. Nothing is published "because a number
# changed".
RULES = {
    "TAR MOVERS": {"min": 12, "top": 100, "cooldown": 3, "cap": 2},        # daily rank move of 12+ spots inside the top 100
    "WEEKLY MOVERS": {"min": 15, "top": 100, "cooldown": 6, "cap": 2},     # 7-day move of 15+ spots
    "MOST IMPROVED": {"min": 3.0, "cooldown": 6, "cap": 1},                # 7-day rating gain of 3+ points
    "pTAR MOVERS": {"min": 10, "top": 100, "cooldown": 3, "cap": 1},
    "BREAKOUT": {"min": 40, "top": 50, "cooldown": 6, "cap": 1},           # player enters top 50 after rising 40+ in a week
    "DAILY PROJECTIONS": {"cooldown": 1, "cap": 1},
    "MODEL VS. MARKET": {"min": 5.0, "cooldown": 1, "cap": 1},             # 5+ point gap with a posted line
    "UPSET ALERT": {"min": 7.0, "top": 150, "cooldown": 2, "cap": 3},      # projected underdog of 7+ wins, a top-150 team involved
    "MARQUEE MATCHUPS": {"top": 30, "cooldown": 1, "cap": 1},              # both teams in the TAR top 30 within 7 days
    "ANOMALY": {"min": 2.0, "top": 75, "cooldown": 7, "cap": 1},           # record 2+ wins away from what efficiency projects
    "CONFERENCE POWER": {"cooldown": 7, "cap": 1},
    "MODEL REPORT": {"min": 20, "cooldown": 7, "cap": 1},                  # weekly, once 20+ games are graded
    "STANDOUT": {"min": 28.0, "cooldown": 1, "cap": 2},                    # game score 28+
}


def originals():
    d = json.load(open(os.path.join(ROOT, "data.json")))
    teams = {t["id"]: t for t in d["teams"]}
    now = dt.datetime.now(dt.timezone.utc)
    asof = d.get("asOf")
    day = now.astimezone(CT).date().isoformat()
    path = os.path.join(NEWS, "originals.json")
    old = json.load(open(path)) if os.path.exists(path) else {"items": []}
    recent = {}
    for i in old["items"]:
        recent.setdefault((i["series"], i.get("key")), []).append(dt.datetime.fromisoformat(i["ts"]))
    count, out = {}, []
    for i in old["items"]:          # daily caps count stories already published today
        if dt.datetime.fromisoformat(i["ts"]).astimezone(CT).date().isoformat() == day:
            count[i["series"]] = count.get(i["series"], 0) + 1
    def add(series, title, body, link, tids=(), stats=(), pri=50, key=None, players=()):
        r = RULES.get(series, {"cooldown": 1, "cap": 1})
        k = key or title
        last = max(recent.get((series, k), []), default=None)
        if last and now - last < dt.timedelta(days=r["cooldown"]) or count.get(series, 0) >= r["cap"]:
            return
        count[series] = count.get(series, 0) + 1
        out.append({"id": hashlib.sha1(f"{series}|{k}|{day}".encode()).hexdigest()[:12], "kind": "original", "series": series, "key": k,
                    "title": title, "body": body, "link": link, "teams": [t for t in tids if t], "players": list(players), "stats": list(stats),
                    "ts": now.isoformat(timespec="minutes"), "asof": asof, "score": pri})
    T = lambda i: teams[i]["name"] if i in teams else i
    R = RULES
    sys.path.insert(0, os.path.join(ROOT, "pipeline"))
    import rank_archive as RA
    # daily TAR movers
    for n, t in sorted(((t["prevRank"] - t["rank0"], t) for t in teams.values() if t.get("prevRank") and t["rank0"] <= R["TAR MOVERS"]["top"]), key=lambda x: -abs(x[0])):
        if abs(n) < R["TAR MOVERS"]["min"]:
            break
        verb = "climbs" if n > 0 else "slides"
        add("TAR MOVERS", f"{t['name']} {verb} {abs(n)} spots to No. {t['rank0']} in the CBBQuant ratings",
            f"{t['name']} moved from No. {t['prevRank']} to No. {t['rank0']} (rating {t['tar0']:+.1f}) after the latest results.",
            f"#team-{t['id']}", [t["id"]], [(f"{'+' if n > 0 else '−'}{abs(n)}", "spots")], 48 + min(15, abs(n) / 2) - t["rank0"] / 10, t["id"])
    # weekly movers + most improved (only with a real snapshot a week back)
    wk = RA.team_change(day, 7)
    if wk:
        mv = sorted(((c["rank_from"] - c["rank_to"], i, c) for i, c in wk.items() if c["rank_to"] <= R["WEEKLY MOVERS"]["top"]), key=lambda x: -abs(x[0]))
        for n, i, c in mv:
            if abs(n) < R["WEEKLY MOVERS"]["min"]:
                break
            add("WEEKLY MOVERS", f"{T(i)} {'up' if n > 0 else 'down'} {abs(n)} spots this week, now No. {c['rank_to']}",
                f"Seven days ago {T(i)} was No. {c['rank_from']} ({c['vs']}). Rating {c['tar_from']:+.1f} → {c['tar_to']:+.1f}.", f"#team-{i}", [i],
                [(f"{'+' if n > 0 else '−'}{abs(n)}", "spots in 7 days")], 62, i)
        gain = sorted(((c["tar_to"] - c["tar_from"], i, c) for i, c in wk.items()), key=lambda x: -x[0])
        if gain and gain[0][0] >= R["MOST IMPROVED"]["min"]:
            g, i, c = gain[0]
            add("MOST IMPROVED", f"Most improved this week: {T(i)} (+{g:.1f} rating points)",
                f"{T(i)}'s CBBQuant rating rose from {c['tar_from']:+.1f} to {c['tar_to']:+.1f} since {c['vs']}; rank {c['rank_from']} → {c['rank_to']}.",
                f"#team-{i}", [i], [(f"+{g:.1f}", "rating")], 60, i)
    # player movers / breakouts (daily rankings archive; real snapshots only)
    mvp = RA.movers(day, days=1, n=3, limit=R["pTAR MOVERS"]["top"])
    if mvp:
        for n, x in mvp["risers"]:
            if n >= R["pTAR MOVERS"]["min"]:
                add("pTAR MOVERS", f"{x['name']} jumps {n} spots to No. {x['rank']} in the player rankings",
                    f"{x['name']} ({T(x['team'])}) is now rated {x['ptar']:.1f} by pTAR, up {n} places since yesterday.", "#rankings",
                    [x["team"]], [(f"+{n}", "spots")], 54, x["pid"], [x["pid"]])
    brk = RA.movers(day, days=7, n=5, limit=R["BREAKOUT"]["top"])
    if brk:
        for n, x in brk["risers"]:
            if n >= R["BREAKOUT"]["min"]:
                add("BREAKOUT", f"Breakout: {x['name']} rises {n} spots in a week to No. {x['rank']}",
                    f"{x['name']} ({T(x['team'])}) has climbed from outside the top {x['rank'] + n - 1} to No. {x['rank']} in CBBQuant's player rankings.",
                    "#rankings", [x["team"]], [(f"+{n}", "in 7 days")], 63, x["pid"], [x["pid"]])
    # today's slate
    gs = [g for g in d.get("games", []) if g.get("a") in teams and g.get("b") in teams and g.get("wp") is not None]
    if len(gs) >= 3:
        gs.sort(key=lambda g: teams[g["a"]]["rank0"] + teams[g["b"]]["rank0"])
        lines = []
        for g in gs[:4]:
            fav, wp = (g["b"], g["wp"]) if g["wp"] >= .5 else (g["a"], 1 - g["wp"])
            lines.append(f"{T(g['a'])} at {T(g['b'])}: {T(fav)} {wp * 100:.0f}%, by {abs(g['m']):.1f}")
        add("DAILY PROJECTIONS", f"The model's card for {now.astimezone(CT):%A}: {len(gs)} games projected", " · ".join(lines) + ".", "#slate",
            [x for g in gs[:4] for x in (g["a"], g["b"])], [], 50, day)
        gap = sorted(((abs(g["m"] + g["vs"]), g) for g in gs if g.get("vs") is not None and g.get("m") is not None), key=lambda x: -x[0])
        if gap and gap[0][0] >= R["MODEL VS. MARKET"]["min"]:
            e, g = gap[0]
            side = g["b"] if g["m"] + g["vs"] > 0 else g["a"]
            add("MODEL VS. MARKET", f"Biggest model-market gap today: {T(side)} ({e:.1f} points)",
                f"{T(g['a'])} at {T(g['b'])}: CBBQuant projects {T(g['b'])} {'-' if g['m'] > 0 else '+'}{abs(g['m']):.1f}; the market line is {T(g['b'])} {g['vs']:+.1f}. A projection, not a guarantee.",
                "#slate", [g["a"], g["b"]], [(f"{e:.1f}", "pt gap")], 61, day)
    # upsets (ledger: m = B's projected margin)
    for L in (d.get("ledger") or [])[-120:]:
        if L.get("as") is None or L.get("m") is None or L["a"] not in teams or L["b"] not in teams:
            continue
        b_won = L["bs"] > L["as"]
        if abs(L["m"]) >= R["UPSET ALERT"]["min"] and (L["m"] > 0) != b_won and min(teams[L["a"]]["rank0"], teams[L["b"]]["rank0"]) <= R["UPSET ALERT"]["top"]:
            w, l = (L["b"], L["a"]) if b_won else (L["a"], L["b"])
            add("UPSET ALERT", f"{T(w)} upsets {T(l)}, {max(L['as'], L['bs'])}-{min(L['as'], L['bs'])}",
                f"CBBQuant had {T(l)} (No. {teams[l]['rank0']}) favored by {abs(L['m']):.1f} before tipoff on {L['d']}.", f"#team-{w}", [w, l],
                [(f"{abs(L['m']):.1f}", "pt underdog")], 64 + min(20, abs(L["m"])), f"{L['a']}@{L['b']}{L['d']}")
    # marquee matchups (next 7 days, from the schedule snapshot)
    try:
        sch = json.load(open(os.path.join(ROOT, "data", "live", "upcoming.json")))
        top = R["MARQUEE MATCHUPS"]["top"]
        mq = [g for g in sch["games"] if g["home"] in teams and g["away"] in teams and max(teams[g["home"]]["rank0"], teams[g["away"]]["rank0"]) <= top]
        mq.sort(key=lambda g: teams[g["home"]]["rank0"] + teams[g["away"]]["rank0"])
        if mq:
            add("MARQUEE MATCHUPS", f"Circle these: {len(mq)} top-{top} matchups in the next 7 days",
                " · ".join(f"{dt.datetime.fromisoformat(g['date'].replace('Z', '+00:00')).astimezone(CT):%a %b %-d}: No. {teams[g['away']]['rank0']} {T(g['away'])} at No. {teams[g['home']]['rank0']} {T(g['home'])}" for g in mq[:5]) + ".",
                "#scores", [x for g in mq[:5] for x in (g["away"], g["home"])], [], 57, day)
    except Exception as e:
        print("marquee skipped:", e)
    # anomaly: record far from efficiency (weekly)
    an = sorted(((t["luck"] * (t["w"] + t["l"]), t) for t in teams.values() if t["rank0"] <= R["ANOMALY"]["top"] and t.get("luck") is not None), key=lambda x: -abs(x[0]))
    if an and abs(an[0][0]) >= R["ANOMALY"]["min"]:
        lw, t = an[0]
        add("ANOMALY", f"{t['name']}'s record is {abs(lw):.1f} wins {'better' if lw > 0 else 'worse'} than its efficiency",
            f"{t['name']} is {t['w']}-{t['l']}, but its scoring margins project about {t['w'] - lw:.1f} wins. Close games {'have broken its way' if lw > 0 else 'have gone against it'}; results like that tend not to last.",
            f"#team-{t['id']}", [t["id"]], [(f"{lw:+.1f}", "wins vs. expected")], 55, t["id"])
    # conference strength (weekly)
    by = {}
    for t in teams.values():
        if t.get("conf"):
            by.setdefault(t["conf"], []).append(t["tar0"])
    cr = sorted(((sum(v) / len(v), c, len(v)) for c, v in by.items() if len(v) >= 6), reverse=True)
    if cr:
        add("CONFERENCE POWER", f"Conference power rankings: {cr[0][1]} on top",
            "Average CBBQuant rating by conference: " + "; ".join(f"{c} {a:+.1f}" for a, c, n in cr[:6]) + ".", "#rankings", [], [(f"{cr[0][0]:+.1f}", cr[0][1])], 45, day[:8])
    # model report (weekly once enough games are graded)
    try:      # only verified pregame projections (Model Performance Center)
        pa = json.load(open(os.path.join(ROOT, "data", "performance.json")))["out_of_sample"]["all"]
    except Exception:
        pa = {}
    if pa.get("ats") and pa["ats"][0] + pa["ats"][1] >= R["MODEL REPORT"]["min"]:
        w, l = pa["ats"][0], pa["ats"][1]
        add("MODEL REPORT", f"CBBQuant against the line: {w}-{l} ({w / (w + l) * 100:.0f}%) on {pa['n']} graded games",
            f"Straight-up winners {pa['su']}-{pa['n'] - pa['su']}; average margin error {pa['mae_margin']} points (market: {pa['market_mae_margin']}). Only projections logged before tipoff count.",
            "#performance", [], [(f"{w}-{l}", "ATS")], 42, "ats")
    # standouts (latest box scores)
    try:
        sys.path.insert(0, os.path.join(ROOT, "social", "player-index"))
        import daily as DL
        D = DL.Data(day)
        for c in DL.s_potn(D)[:3]:
            gs_ = float(re.findall(r"[\d.]+", c["why"])[0])
            if gs_ < R["STANDOUT"]["min"]:
                continue
            p = c["player"]
            add("STANDOUT", f"{p.get('name')} ({p.get('team')}): {c['line']}", f"Best individual game of the night by game score ({gs_:.1f}).",
                f"#team-{p.get('tid') or ''}", [p.get("tid")], c.get("stats", []), 57, p.get("name"), [str(c.get("hero"))] if c.get("hero") else [])
    except Exception as e:
        print("standouts skipped:", str(e)[:120])
    os.makedirs(NEWS, exist_ok=True)
    keep = {i["id"]: i for i in old["items"] if now - dt.datetime.fromisoformat(i["ts"]) < dt.timedelta(days=21)}
    for i in out:
        keep.setdefault(i["id"], i)
    items = sorted(keep.values(), key=lambda i: i["ts"], reverse=True)[:200]
    json.dump({"updated": now.isoformat(timespec="minutes"), "rules": RULES, "items": items}, open(path, "w"), separators=(",", ":"))
    return len(out)


def upcoming(days=7):
    """Next 7 days of the schedule (for marquee matchups and team pages), refreshed once a day."""
    p = os.path.join(ROOT, "data", "live", "upcoming.json")
    today = dt.datetime.now(CT).date()
    try:
        if json.load(open(p)).get("built") == today.isoformat():
            return
    except Exception:
        pass
    sys.path.insert(0, os.path.join(ROOT, "pipeline"))
    import espn
    mp = json.load(open(os.path.join(ROOT, "data", "espn_map.json")))["map"]
    games = []
    for i in range(1, days + 1):
        day = today + dt.timedelta(days=i)
        for e in espn.scoreboard(day):
            c = e["competitions"][0]
            side = {x["homeAway"]: x["team"]["id"] for x in c["competitors"]}
            games.append({"id": e["id"], "date": e["date"], "home": mp.get(side.get("home")), "away": mp.get(side.get("away")), "neutral": c.get("neutralSite"),
                          "tv": ", ".join(b for x in c.get("broadcasts") or [] for b in x.get("names", []))})
    os.makedirs(os.path.dirname(p), exist_ok=True)
    json.dump({"built": today.isoformat(), "games": games}, open(p, "w"), separators=(",", ":"))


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
        try:
            upcoming()
        except Exception as e:
            print("upcoming:", e)
        print("originals:", originals())
