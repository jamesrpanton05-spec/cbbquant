"""Classic-era scores (1949-50 .. 1999-2000) from Prof. John Trono's NCAA Men's College Basketball Scores Archive
(Saint Michael's College): https://academics.smcvt.edu/jtrono/BBallArchive.htm

Scores only: date, teams, score, home/away/neutral. Games between two teams classified as Division I that season.
Provenance and quality grade per season are recorded. The raw files are NOT committed to the public repository
(redistribution permission has not been confirmed); only derived ratings are. Attribution is shown wherever
Classic-era ratings appear.

    python3 pipeline/trono_ingest.py probe            # print the key/caveat pages (format discovery)
    python3 pipeline/trono_ingest.py season 1976      # 1975-76 -> data/history/classic_raw/1976.json.gz
"""
import gzip, html, json, os, re, sys, time, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "history", "classic_raw")
BASE = "https://academics.smcvt.edu/jtrono/NCAA_Archive/"
MON = {1: 10, 2: 11, 3: 12, 4: 1, 5: 2, 6: 3, 7: 4}


def get(url, tries=4):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "cbbquant-research (business@cbbquant.com)"}), timeout=40) as r:
                return r.read().decode("latin-1")
        except Exception as e:
            if "404" in str(e):
                return None
            time.sleep(2 + 3 * i)
    return None


def text(h):
    h = re.sub(r"(?is)<(script|style).*?</\1>", "", h or "")
    h = re.sub(r"(?i)<br\s*/?>|</p>|</tr>|</li>", "\n", h)
    return html.unescape(re.sub(r"<[^>]+>", " ", h))


def names(season):
    a, b = (season - 1) % 100, season % 100
    stem = "99_2000" if season == 2000 else f"{a:02d}_{b:02d}"
    dts = [f"{stem}_dts.htm", f"{stem}.dts.htm"]
    return stem, dts, [f"{stem}_ncaa.htm", f"{stem}_NCAA.htm"], [f"{stem}_nit.htm", f"{stem}_NIT.htm"], [f"{stem}_dat.htm"]


LINE_D = re.compile(r"^\s*(\d{3,4})\s+([A-Z0-9&]{2,4})\s+(\d{1,3})\s+([A-Z0-9&]{2,4})\s+(\d{1,3})\s+([HAN])\s*$")
LINE_N = re.compile(r"^\s*([A-Z0-9&]{2,4})\s+(\d{1,3})\s+([A-Z0-9&]{2,4})\s+(\d{1,3})\s*([HAN])?\s*$")


def parse(t, dated, season):
    out = []
    for ln in t.splitlines():
        m = (LINE_D if dated else LINE_N).match(ln)
        if not m:
            continue
        if dated:
            d, a, sa, b, sb, f = m.groups()
            d = int(d); mon, day = MON.get(d // 100), d % 100
            if not mon or not 1 <= day <= 31:
                continue
            yr = season - 1 if mon >= 10 else season
            date = f"{yr}-{mon:02d}-{day:02d}"
        else:
            a, sa, b, sb, f = m.groups(); date = None
        out.append([date, a, int(sa), b, int(sb), f or "N"])
    return out


def season(year):
    stem, dts, ncaa, nit, dat = names(year)
    first = lambda fs: next(((f, x) for f in fs for x in [get(BASE + f)] if x), (None, None))
    fd, hd = first(dts)
    games = parse(text(hd), True, year) if hd else []
    if not games:                                  # undated seasons: ordered file, no dates (order is chronological)
        fd, hd = first(dat)
        games = parse(text(hd), False, year) if hd else []
    fn, hn = first(ncaa); fi, hi = first(nit)
    T = parse(text(hn), False, year) if hn else []
    N = parse(text(hi), False, year) if hi else []
    key = lambda a, sa, b, sb: (frozenset((a, b)), frozenset(((a, sa), (b, sb))))
    tk = {key(g[0], g[1], g[2], g[3]) for g in T}; nk = {key(g[0], g[1], g[2], g[3]) for g in N}
    for g in games:   # tag postseason rows inside the season file (if present there)
        k = key(g[1], g[2], g[3], g[4])
        g.append("ncaa" if k in tk else "nit" if k in nk else "")
    obj = {"season": year, "source": "Trono NCAA Men's College Basketball Scores Archive (Saint Michael's College)",
           "source_url": "https://academics.smcvt.edu/jtrono/BBallArchive.htm", "files": [fd, fn, fi],
           "fetched": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "dated": bool(games and games[0][0]),
           "columns": ["date", "team_a", "score_a", "team_b", "score_b", "site_for_a", "postseason_tag"],
           "games": games, "ncaa": T, "nit": N}
    os.makedirs(RAW, exist_ok=True)
    json.dump(obj, gzip.open(os.path.join(RAW, f"{year}.json.gz"), "wt"), separators=(",", ":"))
    return {"season": year, "games": len(games), "ncaa": len(T), "nit": len(N), "tagged_ncaa_in_season_file": sum(g[6] == "ncaa" for g in games),
            "dated": obj["dated"], "files": obj["files"]}


def key_table():
    """Team acronym key -> {code: name}."""
    t = text(get(BASE + "Translation.htm"))
    out = {}
    for ln in t.splitlines():
        m = re.match(r"^\s*([A-Z0-9&]{2,4})\s*[-=:]?\s+([A-Za-z].{1,60}?)\s*$", ln)
        if m:
            out[m.group(1)] = m.group(2).strip()
    return out


# verified against the archive key (Translation.htm); anything else is matched by name, never guessed by code
OVR = {"CON": "uconn", "NCC": "charlotte", "ANY": "albany", "CHA": "charleston", "ARL": "little-rock", "UTC": "chattanooga",
       "FLA": "florida-atlantic", "AME": "american", "BOU": "boston-u", "CIT": "the-citadel", "CAS": "sacramento-st",
       "DET": "detroit-mercy", "FUL": "cs-fullerton", "CNO": "cs-northridge", "CCS": "c-connecticut", "CMI": "c-michigan",
       "APB": "ar-pine-bluff", "APP": "app-state", "HOB": "hou-christian", "ILC": "illinois-chicago", "IUP": "iu-indy",
       "KTS": "kent-st", "LLA": "louisiana", "SWL": "louisiana", "LMN": "ul-monroe", "NEL": "ul-monroe", "LOC": "loyola-mymt",
       "MBC": "umbc", "MCN": "mcneese", "MDE": "maryland-es", "MDT": "middle-tenn", "MFL": "miami", "MIS": "ole-miss",
       "MKC": "kansas-city", "MOM": "monmouth", "MVS": "miss-valley-st", "NEO": "lsu-new-orleans", "NIC": "nicholls",
       "NWL": "nw-state", "SAC": "sacred-heart", "SAM": "sam-houston", "SJP": "saint-joseph-s", "TEA": "ut-arlington",
       "TES": "texas-so", "TSA": "utsa", "UTM": "ut-martin", "VIC": "vcu", "WGR": "green-bay", "WML": "milwaukee",
       "CRP": "texas-a-m-cc", "PAN": "ut-rio-grande", "CSL": "cal-poly"}


def norm(x):
    x = x.lower().replace("&", "and").replace("'", "")
    for a, b in (("state", "st"), ("saint", "st"), ("university", ""), ("univ", ""), ("college", ""), ("mount", "mt")):
        x = x.replace(a, b)
    return re.sub(r"[^a-z0-9]", "", x)


def match_codes(key):
    names = json.load(open(os.path.join(ROOT, "data", "espn_names.json")))
    idx = {}
    for slug, vs in names.items():
        for v in vs + [slug.replace("-", " ")]:
            idx.setdefault(norm(v), slug)
    out, miss = {}, []
    for c, n in key.items():
        s = OVR.get(c) if OVR.get(c) in names else None
        s = s or idx.get(norm(n))
        out[c] = {"name": n, "slug": s}
        if not s:
            miss.append(f"{c} {n}")
    return out, miss


if __name__ == "__main__":
    c = sys.argv[1]
    if c == "probe":
        for p in ("Translation.htm", "Neutral.htm", "Number_of_teams_and_games.htm"):
            print("=====", p); print("\n".join(l for l in text(get(BASE + p)).splitlines() if l.strip())[:3500])
        print("=====", "keys parsed:", len(key_table()))
    elif c == "key":
        k, miss = match_codes(key_table())
        json.dump(k, open(os.path.join(ROOT, "data", "history", "classic_team_codes.json"), "w"), indent=0, sort_keys=True)
        print(len(k), "codes;", len(miss), "without a current-school match (defunct or renamed; kept under archive name):")
        print("; ".join(miss))
    elif c == "season":
        for y in sys.argv[2:]:
            print(json.dumps(season(int(y))))
