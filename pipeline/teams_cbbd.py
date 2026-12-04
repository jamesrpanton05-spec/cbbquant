"""Team, game, line and result data from the CollegeBasketballData.com API (CBBD).

Produces the same raw tables the site's model (tools/update.js) has always used, computed from per-game box scores,
written with the team spellings already in data.json so team ids, history and the ledger stay stable:
  off.csv / def.csv  team,season,last3,home,away   (points per possession)
  poss.csv efg.csv opp3.csv oppft.csv tov.csv orb.csv ftr.csv defg.csv dtov.csv dorb.csv dftr.csv   team,season
  sos.csv            team,wins,losses,rating        (rating = average opponent SRS, the same scale as before)
  games.csv results.csv vegas.csv
"""
import json, os
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from lib import ET, FetchError, clean, ct_day_bounds_utc, http, log, norm, season_for, write_csv

BASE = "https://api.collegebasketballdata.com"
CACHE = os.environ.get("CBBD_CACHE", ".cache/cbbd")
LINE_PROVIDERS = ["consensus", "ESPN BET", "DraftKings", "FanDuel", "Bovada", "William Hill (New Jersey)", "teamrankings", "numberfire"]

# CBBD school name -> data.json (TeamRankings) spelling. Filled by the first live run's report; matching below handles most.
OVERRIDES_FILE = os.path.join(os.path.dirname(__file__), "team_aliases.json")


class Calls:
    n = 0


def get(path, key, params, label=None):
    Calls.n += 1
    return http("GET", BASE + path, headers={"Authorization": f"Bearer {key}", "Accept": "application/json"}, params=params, label=label or path)


# ---------- team name matching ----------
EXPAND = [("e ", ["east ", "eastern "]), ("w ", ["west ", "western "]), ("n ", ["north ", "northern "]), ("s ", ["south ", "southern "]),
          ("c ", ["central "]), ("se ", ["southeast ", "southeastern "]), ("nw ", ["northwestern "]), ("sw ", ["southwest ", "southwestern "])]


def name_keys(name):
    """Possible normalized spellings of one data.json team name."""
    out = {norm(name)}
    low = name.lower()
    for pre, alts in EXPAND:
        if low.startswith(pre):
            for a in alts:
                out.add(norm(a + name[len(pre):]))
    low2 = low.replace(" so", " southern").replace(" st", " state").replace("mt ", "mount ").replace(" car", " carolina")
    out.add(norm(low2))
    return out


def build_matcher(our_names, cbbd_teams):
    overrides = {}
    try:
        with open(OVERRIDES_FILE) as f:
            overrides = json.load(f)
    except (OSError, ValueError):
        pass
    idx = {}
    for n in our_names:
        for k in name_keys(n):
            idx.setdefault(k, n)
    mapping, unmatched = {}, []
    for t in cbbd_teams:
        school = t.get("school") or ""
        if school in overrides:
            mapping[school] = overrides[school]; continue
        cands = [school, t.get("shortDisplayName"), t.get("displayName"), t.get("abbreviation")]
        hit = None
        for c in cands:
            if c and norm(c) in idx:
                hit = idx[norm(c)]; break
        if not hit and t.get("displayName") and t.get("mascot"):
            dn = t["displayName"].replace(t["mascot"], "").strip()
            hit = idx.get(norm(dn))
        if hit:
            mapping[school] = hit
        else:
            unmatched.append(school)
    return mapping, unmatched


# ---------- season game box scores (cached by week) ----------
def window_rows(key, season, start, end, depth=0):
    fn = os.path.join(CACHE, f"gt-{season}-{start[:10]}-{end[:10]}.json")
    final = datetime.fromisoformat(end.replace("Z", "+00:00")) < datetime.now(timezone.utc) - timedelta(days=4)
    if final and os.path.exists(fn):
        with open(fn) as f:
            return json.load(f)
    rows = get("/games/teams", key, {"season": season, "startDateRange": start, "endDateRange": end}, label="CBBD /games/teams")
    if len(rows) >= 2900 and depth < 4:  # possible page cap: split the window
        s, e = datetime.fromisoformat(start.replace("Z", "+00:00")), datetime.fromisoformat(end.replace("Z", "+00:00"))
        mid = (s + (e - s) / 2).strftime("%Y-%m-%dT%H:%M:%SZ")
        rows = window_rows(key, season, start, mid, depth + 1) + window_rows(key, season, mid, end, depth + 1)
    if final:
        os.makedirs(CACHE, exist_ok=True)
        with open(fn, "w") as f:
            json.dump(rows, f, separators=(",", ":"))
    return rows


def season_rows(key, season, today_ct):
    start = datetime(season - 1, 10, 25, tzinfo=timezone.utc)
    stop = datetime.now(timezone.utc) + timedelta(hours=1)
    rows, s = [], start
    f = lambda x: x.strftime("%Y-%m-%dT%H:%M:%SZ")
    while s < stop:
        e = min(s + timedelta(days=7), stop)
        rows += window_rows(key, season, f(s), f(e))
        s = e
    seen, out = set(), []
    for r in rows:
        k = (r.get("gameId"), r.get("teamId"))
        if k in seen:
            continue
        seen.add(k); out.append(r)
    return out


def g(d, *path):
    for p in path:
        if d is None:
            return None
        d = d.get(p)
    return d


def team_tables(rows, mapping, srs):
    """Aggregate per-game rows into the season tables update.js reads."""
    by = defaultdict(list)
    for r in rows:
        ts, os_ = r.get("teamStats") or {}, r.get("opponentStats") or {}
        pts, opp = g(ts, "points", "total"), g(os_, "points", "total")
        if pts is None or opp is None:
            continue  # not played yet
        name = mapping.get(r.get("team"))
        if not name:
            continue
        by[name].append(r)
    T = defaultdict(dict)
    for name, games in by.items():
        games.sort(key=lambda r: r.get("startDate") or "")
        def eff(sel, side):
            pts = poss = 0.0
            for r in sel:
                st = r.get("teamStats") if side == "o" else r.get("opponentStats")
                p1, p2 = g(r, "teamStats", "possessions"), g(r, "opponentStats", "possessions")
                pp = [x for x in (p1, p2) if x]
                if not pp:
                    continue
                pts += g(st, "points", "total") or 0; poss += sum(pp) / len(pp)
            return round(pts / poss, 4) if poss else None
        home = [r for r in games if r.get("isHome") and not r.get("neutralSite")]
        away = [r for r in games if not r.get("isHome") and not r.get("neutralSite")]
        last3 = games[-3:]
        T["off"][name] = [eff(games, "o"), eff(last3, "o"), eff(home, "o"), eff(away, "o")]
        T["def"][name] = [eff(games, "d"), eff(last3, "d"), eff(home, "d"), eff(away, "d")]
        pos = [g(r, "teamStats", "possessions") for r in games if g(r, "teamStats", "possessions")]
        T["poss"][name] = [round(sum(pos) / len(pos), 1) if pos else None]
        def S(side, *p):
            return sum((g(r, side, *p) or 0) for r in games)
        fgm, fga, tpm = S("teamStats", "fieldGoals", "made"), S("teamStats", "fieldGoals", "attempted"), S("teamStats", "threePointFieldGoals", "made")
        ofgm, ofga, otpm, otpa = S("opponentStats", "fieldGoals", "made"), S("opponentStats", "fieldGoals", "attempted"), S("opponentStats", "threePointFieldGoals", "made"), S("opponentStats", "threePointFieldGoals", "attempted")
        oftm, ofta, fta, = S("opponentStats", "freeThrows", "made"), S("opponentStats", "freeThrows", "attempted"), S("teamStats", "freeThrows", "attempted")
        orb, drb, oorb, odrb = S("teamStats", "rebounds", "offensive"), S("teamStats", "rebounds", "defensive"), S("opponentStats", "rebounds", "offensive"), S("opponentStats", "rebounds", "defensive")
        tov, otov = S("teamStats", "turnovers", "total"), S("opponentStats", "turnovers", "total")
        possum = sum(pos) or None
        pct = lambda a, b: round(100 * a / b, 1) if b else None
        T["efg"][name] = [pct(fgm + .5 * tpm, fga)]
        T["opp3"][name] = [pct(otpm, otpa)]
        T["oppft"][name] = [pct(oftm, ofta)]
        T["tov"][name] = [pct(tov, possum)]
        T["orb"][name] = [pct(orb, orb + odrb)]
        T["ftr"][name] = [pct(fta, fga)]
        T["defg"][name] = [pct(ofgm + .5 * otpm, ofga)]
        T["dtov"][name] = [pct(otov, possum)]
        T["dorb"][name] = [pct(oorb, oorb + drb)]
        T["dftr"][name] = [pct(ofta, ofga)]
        w = sum(1 for r in games if g(r, "teamStats", "points", "total") > g(r, "opponentStats", "points", "total"))
        opp_srs = [srs[r["opponent"]] for r in games if r.get("opponent") in srs]
        T["sos"][name] = [w, len(games) - w, round(sum(opp_srs) / len(opp_srs), 2) if opp_srs else 0.0]
    return T


def fmt_et(iso, tbd):
    if tbd or not iso:
        return "TBD"
    d = datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(ET)
    return d.strftime("%-I:%M %p ET")


def run(key, raw_dir, our_names, today_ct):
    """Fetch everything and write raw CSVs. Returns a metadata dict for the health report."""
    meta = {"source": "CollegeBasketballData.com API", "calls": 0}
    season = season_for(today_ct)
    teams = get("/teams", key, {"season": season}, label="CBBD /teams")
    mapping, unmatched = build_matcher(our_names, teams)
    srs_rows = get("/ratings/srs", key, {"season": season}, label="CBBD /ratings/srs")
    srs = {r["team"]: r["rating"] for r in srs_rows if r.get("rating") is not None}
    rows = season_rows(key, season, today_ct)
    T = team_tables(rows, mapping, srs)
    hdr = {"off": "team,season,last3,home,away", "def": "team,season,last3,home,away", "sos": "team,wins,losses,rating"}
    for k, table in T.items():
        write_csv(os.path.join(raw_dir, k + ".csv"), (hdr.get(k) or "team,season").split(","),
                  [[clean(n)] + ["" if v is None else v for v in vals] for n, vals in sorted(table.items())])
    # today's games, yesterday's results, today's lines
    t0, t1 = ct_day_bounds_utc(today_ct)
    y0, y1 = ct_day_bounds_utc(today_ct - timedelta(days=1))
    today = get("/games", key, {"season": season, "startDateRange": t0, "endDateRange": t1}, label="CBBD /games today")
    gr = []
    for x in today:
        a, h = mapping.get(x.get("awayTeam")), mapping.get(x.get("homeTeam"))
        if not a or not h:
            continue
        arena = ", ".join(v for v in [x.get("venue"), x.get("city"), x.get("state")] if v)
        gr.append([clean(a), clean(h), 1 if x.get("neutralSite") else 0, fmt_et(x.get("startDate"), x.get("startTimeTbd")), clean(arena)])
    write_csv(os.path.join(raw_dir, "games.csv"), ["away", "home", "neutral", "time", "arena"], gr)
    yest = get("/games", key, {"season": season, "startDateRange": y0, "endDateRange": y1}, label="CBBD /games yesterday")
    rr = []
    for x in yest:
        a, h = mapping.get(x.get("awayTeam")), mapping.get(x.get("homeTeam"))
        if a and h and x.get("awayPoints") is not None and x.get("homePoints") is not None and str(x.get("status", "final")).lower() in ("final", "completed", "post"):
            rr.append([clean(a), clean(h), x["awayPoints"], x["homePoints"]])
    write_csv(os.path.join(raw_dir, "results.csv"), ["away", "home", "away_score", "home_score"], rr)
    lines = get("/lines", key, {"season": season, "startDateRange": t0, "endDateRange": t1}, label="CBBD /lines")
    vr, flips, checks = [], 0, 0
    for x in lines:
        a, h = mapping.get(x.get("awayTeam")), mapping.get(x.get("homeTeam"))
        if not a or not h or not x.get("lines"):
            continue
        L = sorted(x["lines"], key=lambda l: LINE_PROVIDERS.index(l["provider"]) if l.get("provider") in LINE_PROVIDERS else 99)
        L = [l for l in L if l.get("spread") is not None]
        if not L:
            continue
        l = L[0]
        if l.get("homeMoneyline") is not None and l["spread"] != 0:
            checks += 1
            if (l["spread"] < 0) != (l["homeMoneyline"] < 0):
                flips += 1
        vr.append([clean(a), clean(h), l["spread"], l.get("overUnder") if l.get("overUnder") is not None else ""])
    if checks >= 5 and flips / checks > .8:  # provider reports the spread from the away side: convert to the home spread
        vr = [[a, h, -s, t] for a, h, s, t in vr]
        meta["spread_sign"] = "flipped (provider reports away spread)"
    write_csv(os.path.join(raw_dir, "vegas.csv"), ["away", "home", "home_spread", "total"], vr)
    meta.update({"season": season, "teams_in_api": len(teams), "teams_mapped": len(set(mapping.values())), "unmatched_api_teams": sorted(unmatched)[:80],
                 "game_rows": len(rows), "teams_with_stats": len(T["off"]), "games_today": len(gr), "games_today_api": len(today),
                 "results_yesterday": len(rr), "lines_today": len(vr), "srs_teams": len(srs), "calls": Calls.n})
    return meta
