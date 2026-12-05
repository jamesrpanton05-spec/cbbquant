"""ESPN public scoreboard / box-score data (no key). Primary source for games, team stats, player box scores,
betting odds, rosters (class, position, height) and the injury feed.

Game-level data is archived permanently in data/games/<season>/<YYYYMMDD>.json.gz so each game is fetched once,
and the full season can be re-aggregated any time (that archive is also the historical record)."""
import gzip, json, os, re, time
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from lib import ET, FetchError, clean, http, log, norm

B = "https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
PAUSE = float(os.environ.get("ESPN_PAUSE", "0.25"))  # polite spacing between requests


class Calls:
    n = 0


def get(url, params=None, label=None):
    Calls.n += 1
    time.sleep(PAUSE)
    return http("GET", url, params=params, label=label or url.replace(B, "espn"), timeout=45)


# ---------------- parsing ----------------
def mk(v):
    """'5-16' -> (5, 16); '18' -> 18"""
    if v is None or v == "" or v == "--":
        return None
    if isinstance(v, str) and "-" in v[1:]:
        a, b = v.split("-", 1)
        try:
            return int(a), int(b)
        except ValueError:
            return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


TEAMSTAT = {"fieldGoalsMade-fieldGoalsAttempted": ("fgm", "fga"), "threePointFieldGoalsMade-threePointFieldGoalsAttempted": ("tpm", "tpa"),
            "freeThrowsMade-freeThrowsAttempted": ("ftm", "fta"), "offensiveRebounds": "orb", "defensiveRebounds": "drb", "totalRebounds": "reb",
            "assists": "ast", "steals": "stl", "blocks": "blk", "turnovers": "tov", "totalTurnovers": "ttov", "fouls": "pf"}
PCOLS = ["minutes", "points", "fieldGoalsMade-fieldGoalsAttempted", "threePointFieldGoalsMade-threePointFieldGoalsAttempted", "freeThrowsMade-freeThrowsAttempted",
         "offensiveRebounds", "defensiveRebounds", "assists", "turnovers", "steals", "blocks", "fouls"]


def parse_summary(s, ev):
    """Compact record of one final game."""
    comp = ev["competitions"][0]
    side = {c["team"]["id"]: c for c in comp["competitors"]}
    teams = {}
    for t in s.get("boxscore", {}).get("teams", []):
        tid = t["team"]["id"]; rec = {}
        for st in t.get("statistics", []):
            k = TEAMSTAT.get(st.get("name"))
            v = mk(st.get("displayValue"))
            if not k or v is None:
                continue
            if isinstance(k, tuple):
                if isinstance(v, tuple):
                    rec[k[0]], rec[k[1]] = v
            else:
                rec[k] = v
        c = side.get(tid, {})
        rec.update(id=tid, ha=c.get("homeAway"), pts=float(c.get("score") or 0))
        teams[tid] = rec
    players = []
    for grp in s.get("boxscore", {}).get("players", []):
        tid = grp["team"]["id"]
        for st in grp.get("statistics", []):
            keys = st.get("keys") or []
            ix = {k: i for i, k in enumerate(keys)}
            if "minutes" not in ix:
                continue
            for a in st.get("athletes", []):
                if a.get("didNotPlay") or not a.get("stats"):
                    continue
                vals = a["stats"]
                row = [a["athlete"]["id"], a["athlete"].get("displayName", ""), tid, 1 if a.get("starter") else 0]
                for k in PCOLS:
                    v = mk(vals[ix[k]]) if k in ix and ix[k] < len(vals) else None
                    if "-" in k:
                        row += list(v) if isinstance(v, tuple) else [None, None]
                    else:
                        row.append(v if not isinstance(v, tuple) else None)
                players.append(row)
    period = (ev.get("status") or {}).get("period") or 2
    return {"id": ev["id"], "date": comp.get("date") or ev.get("date"), "neutral": bool(comp.get("neutralSite")), "period": period,
            "venue": (comp.get("venue") or {}).get("fullName"), "teams": list(teams.values()), "players": players}
# player row layout after the 4 id fields: min, pts, fgm, fga, tpm, tpa, ftm, fta, orb, drb, ast, tov, stl, blk, pf
PI = {k: i for i, k in enumerate(["aid", "name", "tid", "starter", "min", "pts", "fgm", "fga", "tpm", "tpa", "ftm", "fta", "orb", "drb", "ast", "tov", "stl", "blk", "pf"])}


def scoreboard(day):
    return get(B + "/scoreboard", {"dates": day.strftime("%Y%m%d"), "groups": 50, "limit": 500}, label=f"espn scoreboard {day:%Y%m%d}").get("events", [])


def store_path(season, day):
    return os.path.join(ROOT, "data", "games", str(season), f"{day:%Y%m%d}.json.gz")


def load_day(season, day):
    p = store_path(season, day)
    if not os.path.exists(p):
        return None
    with gzip.open(p, "rt") as f:
        return json.load(f)


def save_day(season, day, games):
    p = store_path(season, day)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with gzip.open(p, "wt") as f:
        json.dump(games, f, separators=(",", ":"))


def sync_season(season, today_et, budget_s=1500):
    """Make sure every date from the season start through yesterday is archived. Refetches the last 3 days
    (late corrections) and any day that had unfinished games. Returns (all games, stats)."""
    start = datetime(season - 1, 11, 1).date()
    intraday = os.environ.get("INTRADAY") == "1"
    # intraday refresh: include today's completed games and reuse already-archived finals (the morning run re-verifies)
    last = today_et if intraday else today_et - timedelta(days=1)
    t0, fetched_days, summaries = time.time(), 0, 0
    games, d = [], start
    while d <= last:
        cached = load_day(season, d)
        recent = (last - d).days < 3
        if cached is not None and not recent and not cached.get("pending"):
            games += cached["games"]; d += timedelta(days=1); continue
        if time.time() - t0 > budget_s:
            raise FetchError(f"ESPN backfill time budget reached at {d}; the next run continues from here")
        evs = scoreboard(d)
        old = {g["id"]: g for g in (cached or {}).get("games", [])}
        day_games, pending = [], 0
        for ev in evs:
            st = ev.get("status", {}).get("type", {})
            if not st.get("completed"):
                if st.get("state") != "post":
                    pending += 1
                continue
            if ev["id"] in old and (not recent or intraday):
                day_games.append(old[ev["id"]]); continue
            try:
                s = get(B + "/summary", {"event": ev["id"]}, label=f"espn summary {ev['id']}")
                g = parse_summary(s, ev); summaries += 1
                if len(g["teams"]) == 2:
                    day_games.append(g)
            except FetchError as e:
                log(f"ESPN summary {ev['id']} failed ({e}); will retry next run"); pending += 1
        save_day(season, d, {"date": d.isoformat(), "pending": pending, "games": day_games})
        games += day_games; fetched_days += 1; d += timedelta(days=1)
    return games, {"days_fetched": fetched_days, "summaries_fetched": summaries, "games_in_archive": len(games)}


# ---------------- team name matching (ESPN -> data.json spelling) ----------------
OVR = os.path.join(os.path.dirname(__file__), "espn_teams.json")  # learned id -> name map, reviewed in the health report


# TeamRankings spelling (data.json) -> ESPN location names
TR2ESPN = {"Abl Christian": ["Abilene Christian"], "Albany": ["UAlbany", "Albany NY"], "CS Bakersfield": ["Cal State Bakersfield", "CSU Bakersfield"],
  "CS Fullerton": ["Cal State Fullerton", "CSU Fullerton"], "CS Northridge": ["Cal State Northridge", "CSUN"], "Cal Baptist": ["California Baptist"],
  "F Dickinson": ["Fairleigh Dickinson"], "Florida Intl": ["Florida International", "FIU"], "Illinois Chicago": ["UIC"], "J Madison": ["James Madison"],
  "Loyola Chi": ["Loyola Chicago"], "Loyola Mymt": ["Loyola Marymount"], "Loyola MD": ["Loyola Maryland"], "Maryland ES": ["Maryland Eastern Shore"],
  "Miss Valley St": ["Mississippi Valley State"], "Mt St Mary's": ["Mount St. Mary's"], "NC A&T": ["North Carolina A&T"], "NC Central": ["North Carolina Central"],
  "NC Asheville": ["UNC Asheville"], "NC Greensboro": ["UNC Greensboro"], "NC Wilmington": ["UNC Wilmington"], "NW State": ["Northwestern State"],
  "Prairie View": ["Prairie View A&M"], "Purdue FW": ["Purdue Fort Wayne"], "SC Upstate": ["South Carolina Upstate", "USC Upstate"], "SE Louisiana": ["SE Louisiana", "Southeastern Louisiana"],
  "SF Austin": ["Stephen F. Austin"], "SIU Edward": ["SIU Edwardsville"], "S Carolina St": ["South Carolina State"], "Tenn Tech": ["Tennessee Tech"],
  "Texas A&M-CC": ["Texas A&M-Corpus Christi", "Texas A&M Corpus Christi"], "Texas So": ["Texas Southern"], "UL Monroe": ["UL Monroe", "Louisiana Monroe"],
  "UT Martin": ["UT Martin", "Tennessee Martin"], "UT Rio Grande": ["UT Rio Grande Valley"], "Hou Christian": ["Houston Christian"], "Charleston So": ["Charleston Southern"],
  "Coastal Car": ["Coastal Carolina"], "Georgia So": ["Georgia Southern"], "Middle Tenn": ["Middle Tennessee"], "LSU New Orleans": ["New Orleans"],
  "IU Indy": ["IU Indianapolis", "IU Indy"], "St Thomas": ["St. Thomas-Minnesota", "St. Thomas (MN)", "St. Thomas"], "Miami OH": ["Miami (OH)", "Miami OH"],
  "LIU": ["Long Island University", "LIU"], "Queens": ["Queens University", "Queens"], "Tarleton St": ["Tarleton State", "Tarleton"], "Seattle": ["Seattle U", "Seattle"],
  "Penn": ["Pennsylvania", "Penn"], "Bethune": ["Bethune-Cookman"], "AR-Pine Bluff": ["Arkansas-Pine Bluff"], "Boston U": ["Boston University"],
  "G Washington": ["George Washington"], "FGCU": ["Florida Gulf Coast"], "Hawai'i": ["Hawai'i", "Hawaii"], "Kansas City": ["Kansas City", "UMKC"],
  "App State": ["App State", "Appalachian State"], "UCSB": ["UC Santa Barbara"], "UCSD": ["UC San Diego"], "E Texas A&M": ["East Texas A&M"],
  "Grambling": ["Grambling", "Grambling State"], "McNeese": ["McNeese", "McNeese State"], "Nicholls": ["Nicholls", "Nicholls State"], "Sam Houston": ["Sam Houston", "Sam Houston State"],
  "UMass": ["Massachusetts", "UMass"], "Ole Miss": ["Ole Miss", "Mississippi"], "UConn": ["UConn", "Connecticut"], "NC State": ["NC State"],
  "St. John's": ["St. John's"], "Saint Mary's": ["Saint Mary's"], "Detroit Mercy": ["Detroit Mercy"], "Little Rock": ["Little Rock"], "Omaha": ["Omaha"],
  "SE Missouri St": ["Southeast Missouri State"], "S Dakota St": ["South Dakota State"], "N Dakota St": ["North Dakota State"], "S Indiana": ["Southern Indiana"],
  "E Tennessee St": ["East Tennessee State"], "W Georgia": ["West Georgia"], "W Florida": ["West Florida"], "Utah Tech": ["Utah Tech"], "UMass Lowell": ["UMass Lowell"]}


def match_teams(our_names, espn_teams):
    from teams_cbbd import name_keys
    idx = {}
    for n in our_names:
        for k in name_keys(n):
            idx.setdefault(k, n)
    for n in our_names:
        for alt in TR2ESPN.get(n, []):
            idx[norm(alt)] = n
    try:
        with open(OVR) as f:
            fixed = json.load(f)
    except (OSError, ValueError):
        fixed = {}
    m, un = {}, []
    for t in espn_teams:
        tid = t["id"]
        if tid in fixed:
            m[tid] = fixed[tid]; continue
        hit = None
        for c in [t.get("location"), t.get("shortDisplayName"), t.get("nickname"), t.get("displayName"), t.get("abbreviation")]:
            if c and norm(c) in idx:
                hit = idx[norm(c)]; break
        if not hit and t.get("location"):
            loc = t["location"].replace("University", "").replace("Univ.", "").strip()
            hit = idx.get(norm(loc))
        if hit:
            m[tid] = hit
        else:
            un.append(f"{tid}:{t.get('location')}")
    # each of our teams should map from exactly one ESPN team
    seen = defaultdict(list)
    for tid, n in m.items():
        seen[n].append(tid)
    dup = {n: ids for n, ids in seen.items() if len(ids) > 1}
    return m, un, dup


def espn_teams():
    d = get(B + "/teams", {"groups": 50, "limit": 500}, label="espn teams")
    return [x["team"] for x in d["sports"][0]["leagues"][0]["teams"]]


# ---------------- team tables (same raw format as before) ----------------
def poss_est(t, o):
    """Possessions from the box score (standard estimate), averaged over both teams."""
    f = lambda x, y: (x.get("fga", 0) - x.get("orb", 0) + x.get("ttov", x.get("tov", 0)) + .475 * x.get("fta", 0))
    return (f(t, o) + f(o, t)) / 2


NON_D1 = -25.0          # rating used for non-Division I opponents (they lose to D-I teams by ~25 on average)
MARGIN_CAP = 25.0       # blowout cap for the rating fit
SOS_A, SOS_B = 1.58, 1.105  # maps ESPN-based schedule strength onto the TeamRankings scale the model was built on
                            # (fitted Dec 4, 2026 against TeamRankings' values for all 362 teams, r = 0.83)


def srs(games, ids):
    """Simple Rating System from capped scoring margins (iterative), D-I vs D-I games. Points-per-game scale."""
    opp = defaultdict(list)
    for g in games:
        if len(g["teams"]) != 2:
            continue
        a, b = g["teams"]
        if a["id"] in ids and b["id"] in ids:
            h = 0 if g["neutral"] else 3.0
            ma = a["pts"] - b["pts"] - (h if a.get("ha") == "home" else -h)
            ma = max(-MARGIN_CAP, min(MARGIN_CAP, ma))
            opp[a["id"]].append((b["id"], ma)); opp[b["id"]].append((a["id"], -ma))
    r = {t: 0.0 for t in opp}
    for _ in range(300):
        nr = {t: sum(m + r[o] for o, m in L) / len(L) for t, L in opp.items()}
        mu = sum(nr.values()) / len(nr)
        r = {t: v - mu for t, v in nr.items()}
    return r, opp


def team_tables(games, mapping):
    ids = set(mapping)
    rating, opp = srs(games, ids)
    by, allg = defaultdict(list), defaultdict(list)
    for g in games:
        if len(g["teams"]) != 2:
            continue
        a, b = g["teams"]
        for t, o in ((a, b), (b, a)):
            if t["id"] in ids:
                allg[t["id"]].append((g, t, o))          # record and schedule strength: every game
                if o["id"] in ids:
                    by[t["id"]].append((g, t, o))        # efficiency and four factors: D-I vs D-I only
    T = defaultdict(dict)
    pct = lambda x, y: round(100 * x / y, 1) if y else None
    for tid, rows in by.items():
        name = mapping[tid]
        rows.sort(key=lambda r: r[0]["date"])
        def eff(sel, side):
            pts = poss = 0.0
            for g, t, o in sel:
                p = poss_est(t, o)
                if p <= 0:
                    continue
                pts += (t if side == "o" else o)["pts"]; poss += p
            return round(pts / poss, 4) if poss else None
        home = [r for r in rows if r[1].get("ha") == "home" and not r[0]["neutral"]]
        away = [r for r in rows if r[1].get("ha") == "away" and not r[0]["neutral"]]
        T["off"][name] = [eff(rows, "o"), eff(rows[-3:], "o"), eff(home, "o"), eff(away, "o")]
        T["def"][name] = [eff(rows, "d"), eff(rows[-3:], "d"), eff(home, "d"), eff(away, "d")]
        P = [poss_est(t, o) * (40 / (40 + 5 * max(0, g["period"] - 2))) for g, t, o in rows]
        T["poss"][name] = [round(sum(P) / len(P), 1)]
        S = lambda side, k: sum((r[1] if side == "t" else r[2]).get(k, 0) for r in rows)
        possum = sum(poss_est(t, o) for g, t, o in rows)
        T["efg"][name] = [pct(S("t", "fgm") + .5 * S("t", "tpm"), S("t", "fga"))]
        T["opp3"][name] = [pct(S("o", "tpm"), S("o", "tpa"))]
        T["oppft"][name] = [pct(S("o", "ftm"), S("o", "fta"))]
        T["tov"][name] = [pct(sum(r[1].get("ttov", r[1].get("tov", 0)) for r in rows), possum)]
        T["orb"][name] = [pct(S("t", "orb"), S("t", "orb") + S("o", "drb"))]
        T["ftr"][name] = [pct(S("t", "fta"), S("t", "fga"))]
        T["defg"][name] = [pct(S("o", "fgm") + .5 * S("o", "tpm"), S("o", "fga"))]
        T["dtov"][name] = [pct(sum(r[2].get("ttov", r[2].get("tov", 0)) for r in rows), possum)]
        T["dorb"][name] = [pct(S("o", "orb"), S("o", "orb") + S("t", "drb"))]
        T["dftr"][name] = [pct(S("o", "fta"), S("o", "fga"))]
        every = allg[tid]
        w = sum(1 for g, t, o in every if t["pts"] > o["pts"])
        ops = [rating.get(o["id"], 0.0) if o["id"] in ids else NON_D1 for g, t, o in every]
        raw = sum(ops) / len(ops) if ops else 0.0
        T["sos"][name] = [w, len(every) - w, round(SOS_A + SOS_B * raw, 2)]
    return T, rating


# ---------------- today's games, odds, results ----------------
def fmt_et(iso):
    try:
        return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(ET).strftime("%-I:%M %p ET")
    except (ValueError, AttributeError):
        return "TBD"


def slate(day, mapping):
    games, lines = [], []
    for ev in scoreboard(day):
        comp = ev["competitions"][0]
        cs = {c["homeAway"]: c for c in comp["competitors"]}
        if "home" not in cs or "away" not in cs:
            continue
        a, h = mapping.get(cs["away"]["team"]["id"]), mapping.get(cs["home"]["team"]["id"])
        if not a or not h:
            continue
        v = comp.get("venue") or {}
        addr = v.get("address") or {}
        arena = ", ".join(x for x in [v.get("fullName"), addr.get("city"), addr.get("state")] if x)
        tbd = (comp.get("timeValid") is False)
        games.append([clean(a), clean(h), 1 if comp.get("neutralSite") else 0, "TBD" if tbd else fmt_et(comp.get("date")), clean(arena)])
        for o in comp.get("odds") or []:
            sp, ou = o.get("spread"), o.get("overUnder")
            if sp is None:
                continue
            # ESPN's spread is from the home side (negative = home favored); details like "ILL -6.5" confirm the favorite
            det = o.get("details") or ""
            fav_home = None
            hab, aab = cs["home"]["team"].get("abbreviation", ""), cs["away"]["team"].get("abbreviation", "")
            if det.startswith(hab + " "):
                fav_home = True
            elif det.startswith(aab + " "):
                fav_home = False
            s = float(sp)
            if fav_home is not None and (s < 0) != fav_home and s != 0:
                s = -s
            lines.append([clean(a), clean(h), s, ou if ou is not None else ""])
            break
    return games, lines


def results(games_archive, day, mapping):
    out = []
    for g in games_archive:
        if not g["date"]:
            continue
        d = datetime.fromisoformat(g["date"].replace("Z", "+00:00")).astimezone(ET).date()
        if d != day or len(g["teams"]) != 2:
            continue
        t = {x.get("ha"): x for x in g["teams"]}
        if "home" in t and "away" in t and t["away"]["id"] in mapping and t["home"]["id"] in mapping:
            out.append([clean(mapping[t["away"]["id"]]), clean(mapping[t["home"]["id"]]), int(t["away"]["pts"]), int(t["home"]["pts"])])
    return out


# ---------------- rosters & injuries ----------------
CLS = {"freshman": "Fr", "sophomore": "So", "junior": "Jr", "senior": "Sr", "graduate": "Sr", "fifth": "Sr", "redshirt": None}


def rosters(team_ids, cache_path, max_age_days=7):
    """Class/position/height per athlete. Refreshed weekly (365 requests) and kept in data/rosters.json."""
    try:
        with open(cache_path) as f:
            c = json.load(f)
        if (datetime.now(timezone.utc) - datetime.fromisoformat(c["fetched"])).days < max_age_days and len(c["athletes"]) > 3000:
            return c["athletes"], False
    except (OSError, ValueError, KeyError):
        pass
    out = {}
    for tid in team_ids:
        try:
            d = get(f"{B}/teams/{tid}/roster", label=f"espn roster {tid}")
        except FetchError as e:
            log(f"roster {tid} failed ({e})"); continue
        for a in d.get("athletes", []):
            exp = ((a.get("experience") or {}).get("displayValue") or "").lower()
            cl = next((v for k, v in CLS.items() if k in exp and v), "")
            pos = (a.get("position") or {}).get("abbreviation") or ""
            out[a["id"]] = {"cl": cl, "pos": pos, "ht": (a.get("displayHeight") or "").replace("' ", "-").replace('"', ""), "num": a.get("jersey"),
                            "inj": [(i.get("status") or i.get("type", {}).get("description") or "", (i.get("details") or {}).get("type") or i.get("shortComment") or "") for i in a.get("injuries") or []]}
    os.makedirs(os.path.dirname(cache_path), exist_ok=True)
    with open(cache_path, "w") as f:
        json.dump({"fetched": datetime.now(timezone.utc).isoformat(), "athletes": out}, f, separators=(",", ":"))
    return out, True


def injuries():
    """League-wide injury feed. Returns [(espn team id, athlete name, status, note, date)]."""
    d = get(B + "/injuries", label="espn injuries")
    out = []
    for team in d.get("injuries", []):
        tid = str((team.get("team") or {}).get("id") or team.get("id") or "")
        for i in team.get("injuries", []):
            a = i.get("athlete") or {}
            st = (i.get("status") or "").upper().replace("DAY-TO-DAY", "GTD")
            st = {"OUT": "OUT", "QUESTIONABLE": "QUESTIONABLE", "DOUBTFUL": "DOUBTFUL", "GTD": "GTD", "PROBABLE": None}.get(st, "OUT" if "OUT" in st else None)
            if not st:
                continue
            note = (i.get("details") or {}).get("type") or i.get("shortComment") or ""
            out.append((tid, a.get("displayName", ""), st, clean(note)[:60], (i.get("date") or "")[:10]))
    return out
