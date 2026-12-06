#!/usr/bin/env python3
"""CBBQuant editorial planner: turns the day's slate into a schedule of posts (multi-post days).

  plan     --date D [--board FILE] [--games a@b,c@d] [--max 5]   pregame posts (+ Friday WEEKEND WATCHLIST)
  postgame --date D --board FILE                                   reaction posts for significant finals

Every post is a folder social/posts/<date>/<slug>/ with post-N.png slides, story-N.png, x.png, caption.txt, post.json:
  id, series, kind (pregame|postgame|feature), tipoff_utc, publish_at (UTC), stale_after (UTC), validate, sha256.
Uses only model projections already in data.json and ESPN scoreboard facts. Nothing is invented.
"""
import argparse, datetime as dt, json, os, re, sys
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import daily as DL
import concepts as C
import closing as CL

ROOT = DL.ROOT
POSTS = DL.POSTS
ET, CT, UTC = ZoneInfo("America/New_York"), ZoneInfo("America/Chicago"), dt.timezone.utc


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def tipoff_utc(date, tstr):
    m = re.match(r"\s*(\d{1,2}):(\d{2})\s*([AP]M)", tstr or "")
    if not m:
        return None
    h, mi = int(m.group(1)) % 12 + (12 if m.group(3) == "PM" else 0), int(m.group(2))
    d = dt.date.fromisoformat(date)
    return dt.datetime(d.year, d.month, d.day, h, mi, tzinfo=ET).astimezone(UTC)


def load_board(path):
    try:
        return json.load(open(path)) if path else {}
    except Exception:
        return {}


def game_state(board, a, b):
    """'pre' | 'in' | 'post' | None (unknown) from the ESPN board snapshot."""
    return (board.get("games", {}).get(f"{a}@{b}") or {}).get("state")


# ------------------------------------------------------------------ pregame
def pick_for(D, g):
    """THE QUANT PICK candidate for any slate game (no edge threshold; small edges are labelled as leans)."""
    for c in DL.s_pick_all(D):
        if c["teams"] == [g["a"], g["b"]]:
            return c
    return None


def insights():
    """Learned from the account's own engagement by social/metrics.py report (weekly). Neutral until there's data."""
    try:
        return json.load(open(os.path.join(ROOT, "social", "insights.json")))
    except Exception:
        return {}


def sweight(series, ins=None):
    v = ((ins if ins is not None else insights()).get("series") or {}).get(series) or {}
    return v.get("weight", 1.0) if v.get("n", 0) >= 3 else 1.0


def interest(D, g):
    a, b = D.team(g["a"]), D.team(g["b"])
    wp = g.get("wp") or .5
    comp = (1 - abs(wp - .5) * 2) * 14                  # competitive games are more interesting
    edge = min(abs((g.get("m") or 0) + (g.get("vs") or 0)), 6) * 1.2 if g.get("vs") is not None else 0
    return DL.national(a, b) + comp + edge


def plan(date, board, games=None, mx=5, now=None):
    D = DL.Data(date)
    now = now or dt.datetime.now(UTC)
    asof = str(D.d.get("asOf", ""))
    try:
        adate = dt.datetime.strptime(asof.strip(), "%b %d, %Y").date().isoformat()
    except ValueError:
        adate = None
    if adate and adate != date and not games:
        # stale slate guard: never plan today's posts from yesterday's games (Dec 6 2026 incident)
        print(f"STALE SLATE: data.json is for {adate}, plan date is {date}; not planning. Re-run after the data update.")
        sys.exit(3)
    slate = D.d.get("games", [])
    if games:
        want = [tuple(x.split("@")) for x in games]
        slate = [g for g in slate if (g["a"], g["b"]) in want]
        missing = [f"{a}@{b}" for a, b in want if not any((g["a"], g["b"]) == (a, b) for g in slate)]
        if missing:
            print(f"not on today's slate: {missing}")
    # marquee detection: ranked games, sleeper / fraud stories, TAR-vs-AP-vs-market gaps, upset risk, fan draw.
    # Frozen to data/marquee/<date>.json (with the day's signals snapshot) so postgame verdicts can cite it.
    try:
        import marquee as MQ
        mq = MQ.snapshot(date, D.d, board=board)
        order = {g["game"]: i for i, g in enumerate(mq["games"])}
        tier1 = sum(g["tier"] == 1 for g in mq["games"])
        mqg = {g["game"]: g for g in mq["games"]}
    except Exception as e:                                 # never let detection break the day's coverage
        print(f"marquee detection failed, falling back to interest(): {str(e)[:200]}")
        order, tier1, mqg = {}, 0, {}
    ranked = sorted(slate, key=lambda g: (order.get(f"{g['a']}@{g['b']}", 10 ** 6), -interest(D, g)))
    n = mx if games else max(2 if len(slate) >= 4 else 1, min(mx, len(slate) // 4 + 1))
    cap = MAX_PREGAME_SAT if dt.date.fromisoformat(date).weekday() == 5 else MAX_PREGAME     # Saturdays: the big-brand slate
    n = n if games else min(cap, max(n, tier1))           # tier-1 games are covered even past the usual count
    posts, used = [], set()
    for g in ranked:
        if len(posts) >= n:
            break
        if not games and (g["a"] in used or g["b"] in used):
            continue
        tip = tipoff_utc(date, g.get("time"))
        st = game_state(board, g["a"], g["b"])
        if st in ("in", "post") or (tip and now >= tip):
            print(f"skip {g['a']}@{g['b']}: already started ({st or 'past tipoff'})"); continue
        c = pick_for(D, g)
        mg = mqg.get(f"{g['a']}@{g['b']}")
        w = None
        if mg:
            import coverage as CV
            w = CV.watch_series(mg)
        if w:                                               # the story is a sleeper / fraud flag: say why it matters
            c = {"series": w[0], "kind": "watch", "focus": w[1], "teams": [g["a"], g["b"]], "mg": mg, "date": date,
                 "time": g.get("time", ""), "score": mg["score"], "why": "; ".join(mg["reasons"][:2]),
                 "logged": (CV.SG.load(date) or {}).get("logged_at"),
                 "ranks": {tid: (f"AP NO. {x['ap']} · TAR NO. {x['rank']}" if x["ap"] else f"TAR NO. {x['rank']}") for tid, x in mg["teams"].items()}}
        if not c:
            continue
        up = [u for u in DL.s_upset(D) if u["teams"] == [g["a"], g["b"]]]
        if up and not games and not w and up[0]["score"] * sweight(up[0]["series"]) > c["score"] * sweight(c["series"]):
            c = up[0]
        c["tipoff_utc"] = tip.isoformat() if tip else None
        posts.append(c); used |= {g["a"], g["b"]}
    used = set()                                  # slide-1 headlines: the most specific true one, varied across the day
    for c in sorted(posts, key=lambda c: -(c.get("score") or 0)):
        if c.get("kind") == "pick":
            c["hook"] = DL.hook_title(c, D, used); used.add(c["hook"])
    schedule(posts, date, now)
    out = [package(D, c, date, "pregame") for c in posts]
    # player feature (if a publishable photo exists) on lighter slates
    feat = [c for c in DL.candidates(D) if c["kind"] == "player" and DL.photo_ok(c["hero"])]
    if feat and len(out) < 3:
        f = feat[0]; f["publish_at"] = (dt.datetime.combine(dt.date.fromisoformat(date), dt.time(9, 41), CT)).astimezone(UTC).isoformat()
        out.append(package(D, f, date, "feature"))
    if dt.date.fromisoformat(date).weekday() == 0:          # Mondays: the weekly Power Rankings (Featured Five)
        pr = [c for c in DL.s_power(D) if DL.photo_ok(c["hero"])]
        if pr:
            f = dict(pr[0], teams=[])
            f["publish_at"] = dt.datetime.combine(dt.date.fromisoformat(date), dt.time(9, 13), CT).astimezone(UTC).isoformat()
            f["stale_after"] = dt.datetime.combine(dt.date.fromisoformat(date), dt.time(23, 0), CT).astimezone(UTC).isoformat()
            out.insert(0, package(D, f, date, "feature"))
    if dt.date.fromisoformat(date).weekday() == 4 and board.get("saturday"):
        out.append(watchlist(D, date, board["saturday"]))
    sp = weekly_special(date, [o for o in out if o])
    if sp:
        out.append(sp)
    try:
        import coverage as CV
        if dt.date.fromisoformat(date).weekday() in CV.SF_DAYS:
            sf = CV.make_ss(date)                    # THE STOCK REPORT (owner: stock report only)
            if sf:
                out.append(sf)
    except Exception as e:
        print(f"STOCK REPORT skipped: {str(e)[:200]}")
    return [o for o in out if o]


# recurring editorial series, one a day on its own day (Monday stays the Player Power Rankings)
ROTATION = {1: "market", 2: "stock", 3: "contenders"}      # Tue, Wed, Thu (Sunday's Fraud Index -> SLEEPERS & FRAUDS)
MAX_PREGAME = 4                                                      # hard daily cap on pregame game posts
MAX_PREGAME_SAT = 6                                                  # Saturdays, when most brand programs play
MAX_POSTGAME = 2                                                     # and on postgame reactions/verdicts (all runs)
SPECIAL_SLOTS = ["13:05", "15:35", "20:15", "21:05", "11:50"]           # CT; first one clear of the day's other posts


def weekly_special(date, posts):
    key = ROTATION.get(dt.date.fromisoformat(date).weekday())
    if not key:
        return None
    taken = [dt.datetime.fromisoformat(p["publish_at"]) for p in posts if p.get("publish_at")]
    d = dt.date.fromisoformat(date)
    for s in SPECIAL_SLOTS:
        h, m = map(int, s.split(":"))
        at = dt.datetime.combine(d, dt.time(h, m), CT).astimezone(UTC)
        if all(abs((at - t).total_seconds()) >= 45 * 60 for t in taken) and at > dt.datetime.now(UTC) + dt.timedelta(minutes=20):
            try:
                import specials
                return specials.package(date, key, s)
            except Exception as e:          # never let a special break the day's game coverage
                print(f"special {key} skipped: {str(e)[:200]}")
                return None
    return None


def schedule(posts, date, now):
    """Spread pregame posts through the day: earliest 10:13 CT, >= 75 min apart, each >= 3h before its tipoff."""
    d = dt.date.fromisoformat(date)
    h = insights().get("best_start_hour_ct")             # learned best morning hour (9-13 CT), default 10:13
    start = dt.time(h, 13) if isinstance(h, int) and 9 <= h <= 13 else dt.time(10, 13)
    slot = max(dt.datetime.combine(d, start, CT).astimezone(UTC), now + dt.timedelta(minutes=10))
    used = []
    for c in sorted(posts, key=lambda c: c.get("tipoff_utc") or "9"):
        tip = dt.datetime.fromisoformat(c["tipoff_utc"]) if c.get("tipoff_utc") else None
        at = slot
        if tip and at > tip - dt.timedelta(hours=3):     # previews land >= 3h before tipoff (owner rule, Dec 6 2026)
            at = max(now + dt.timedelta(minutes=5), tip - dt.timedelta(hours=3))
        while any(abs((at - u).total_seconds()) < 25 * 60 for u in used) and at - dt.timedelta(minutes=30) > now:
            at -= dt.timedelta(minutes=30)                 # same tip time as another post: go out a bit earlier
        used.append(at)
        c["publish_at"] = at.isoformat()
        c["stale_after"] = (tip - dt.timedelta(minutes=10)).isoformat() if tip else (at + dt.timedelta(hours=8)).isoformat()
        slot = max(slot, at + dt.timedelta(minutes=75))


# ------------------------------------------------------------------ postgame
def postgame(date, board):
    """Reaction posts for significant finals on today's slate: upsets (winner's pregame win prob <= 35%) and
    statement results (beat the projection by 12+). Uses the pregame projection stored in data.json."""
    D = DL.Data(date)
    out = []
    for g in D.d.get("games", []):
        r = (board.get("games", {}) or {}).get(f"{g['a']}@{g['b']}") or {}
        if r.get("state") != "post" or r.get("as") is None:
            continue
        a, b = D.team(g["a"]), D.team(g["b"])
        as_, bs = int(r["as"]), int(r["bs"])
        act_b = bs - as_
        win, lose = (b, a) if act_b > 0 else (a, b)
        wp_win = g["wp"] if act_b > 0 else 1 - g["wp"]
        beat = (act_b - g["m"]) if act_b > 0 else (g["m"] - act_b)
        if wp_win <= .35:
            series, why = "UPSET ALERT", f"{win['name']} won with a {wp_win * 100:.0f}% pregame win probability"
        elif beat >= 12 and DL.national(a, b) >= 6:
            series, why = "STATEMENT WIN", f"{win['name']} beat the projection by {beat:.0f}"
        else:
            continue
        ws, ls_ = (bs, as_) if act_b > 0 else (as_, bs)
        c = {"series": series, "score": 60 + DL.national(a, b) + (1 - wp_win) * 20, "kind": "final", "teams": [g["a"], g["b"]],
             "winner": win["id"], "final": {g["a"]: as_, g["b"]: bs}, "proj": {g["a"]: round((g["tt"] - g["m"]) / 2), g["b"]: round((g["tt"] + g["m"]) / 2)} if g.get("tt") else {},
             "wp": {g["b"]: g["wp"], g["a"]: 1 - g["wp"]}, "time": "FINAL", "why": why,
             "line": f"{win['name']} {ws}, {lose['name']} {ls_}"}
        now = dt.datetime.now(UTC)
        c["publish_at"] = (now + dt.timedelta(minutes=2)).isoformat()
        c["stale_after"] = (now + dt.timedelta(hours=14)).isoformat()
        out.append(c)
    import glob as _g
    prior = []                                         # postgame posts already made today (earlier runs)
    for f in _g.glob(os.path.join(POSTS, date, "*", "post.json")):
        try:
            m = json.load(open(f))
        except Exception:
            continue
        if m.get("kind") == "postgame":
            prior.append(frozenset(m.get("teams") or []))
    room = max(0, MAX_POSTGAME - len(prior))
    if not room:
        print(f"postgame cap reached ({MAX_POSTGAME} today)"); return []
    out = [c for c in out if frozenset(c["teams"]) not in prior]
    made = []
    try:
        import coverage as CV
        made = CV.verdicts(date, min(2, room))       # graded sleeper / fraud verdicts take the game's postgame slot
    except Exception as e:
        print(f"verdicts skipped: {str(e)[:200]}")
    done = {frozenset(m.get("teams") or []) for m in made}
    try:
        sys.path.insert(0, os.path.join(ROOT, "social")); import engagement as EN
        out = EN.rank(out, lambda c: c["score"], lambda c: c["teams"])
    except Exception:
        out = sorted(out, key=lambda c: -c["score"])
    out = [c for c in out if frozenset(c["teams"]) not in done][:max(0, room - len(made))]
    return made + [package(D, c, date, "postgame") for c in out]


# ------------------------------------------------------------------ extra templates (same series look)
def render_final(c, D, label, fmt="feed"):
    """Reveal slide for postgame posts: final score + what the model expected."""
    w, h = DL.SIZES[fmt]
    story = fmt == "story"
    A, B = D.team(c["teams"][0]), D.team(c["teams"][1])
    win = D.team(c["winner"])
    q = C.b64(os.path.join(ROOT, "assets", "q-192.png"), "image/png")
    top0, PAD = (150, 60) if story else (44, 54)
    def col(t):
        f, p, wp = c["final"][t["id"]], c["proj"].get(t["id"]), c["wp"].get(t["id"])
        exp = " · ".join(x for x in [f"PROJ {p}" if p is not None else "", f"PREGAME WIN {wp * 100:.0f}%" if wp is not None else ""] if x)
        return (f'<div style="display:flex;flex-direction:column;align-items:center;width:420px">{DL._mark(t, D, 170)}'
                f'<div class="score" style="font-size:170px;margin-top:14px;color:{"#fff" if t["id"] == win["id"] else "#8d939b"}">{f}</div>'
                f'<div class="crank" style="font-size:19px;margin-top:6px">{C.esc(t["name"].upper())}</div>'
                f'<div class="crank" style="font-size:16px;margin-top:8px;color:#9aa0a8">{exp}</div></div>')
    body = (f'{DL._bg_split(A, B, dim=True)}'
            f'<div class="brand" style="left:{PAD}px;top:{top0}px"><img src="{q}"><span>CBB<i>QUANT</i></span></div>'
            f'<div style="position:absolute;right:{PAD}px;top:{top0 + 8}px;font-family:DMSans;font-weight:800;font-size:18px;letter-spacing:5px;color:#fff">{C.esc(c["series"])}</div>'
            f'<div style="position:absolute;left:0;right:0;top:{top0 + 92}px;text-align:center;font-family:DMSans;font-weight:800;font-size:22px;letter-spacing:8px;color:{C.ORANGE}">FINAL</div>'
            f'<div style="position:absolute;left:{PAD}px;right:{PAD}px;top:{top0 + 150}px;display:flex;justify-content:space-between">{col(A)}{col(B)}</div>'
            f'<div class="blk" style="position:absolute;left:{PAD}px;right:{PAD}px;top:{top0 + (900 if story else 720)}px;--c:{C.ORANGE};--kc:{C.ORANGE}">'
            f'<div class="k" style="font-size:19px">WHY IT MATTERS</div>'
            f'<div class="v" style="font-size:{C.fit(c["why"], w - 2 * PAD - 40, k=.47, cap=66)}px;white-space:normal;text-transform:none;line-height:1.05">{C.esc(c["why"])}</div></div>'
            f'<div class="foot" style="left:{PAD}px;right:{PAD}px;bottom:{230 if story else 30}px"><div class="u" style="font-size:22px">CBBQUANT<i>.COM</i></div><div class="d" style="font-size:15px">{C.esc(label.upper())}</div></div>')
    return C.page(body, DL.COVER_CSS, "#08090c", w, h)


def render_watch_list(c, D, label, fmt="feed"):
    w, h = DL.SIZES[fmt]
    story = fmt == "story"
    q = C.b64(os.path.join(ROOT, "assets", "q-192.png"), "image/png")
    top0, PAD = (150, 60) if story else (44, 54)
    rows = ""
    for gm in c["games"]:
        A, B = D.team(gm["a"]), D.team(gm["b"])
        def nm(t):
            r = t.get("rank0")
            return f'<span style="font-family:DMSans;font-weight:800;font-size:15px;letter-spacing:3px;color:#9aa0a8;margin-right:8px">{"NO. " + str(r) if r else ""}</span>{C.esc(t["name"])}'
        rows += (f'<div style="padding:{30 if story else 20}px 0 {24 if story else 16}px;border-bottom:1px solid rgba(255,255,255,.13)">'
                 f'<div style="display:grid;grid-template-columns:84px 1fr 44px 84px 1fr;align-items:center;gap:14px">'
                 f'{DL._mark(A, D, 80)}<div style="font-family:Anton;font-size:40px;color:#fff;white-space:nowrap;overflow:hidden">{nm(A)}</div>'
                 f'<div style="font-family:DMSans;font-weight:800;font-size:16px;color:#9aa0a8;text-align:center">{"VS" if gm.get("neutral") else "AT"}</div>'
                 f'{DL._mark(B, D, 80)}<div style="font-family:Anton;font-size:40px;color:#fff;white-space:nowrap;overflow:hidden">{nm(B)}</div></div>'
                 f'<div style="font-family:DMSans;font-weight:800;font-size:16px;letter-spacing:4px;color:{C.ORANGE};padding:10px 0 0 98px">{C.esc(gm.get("time", ""))}{" · " + C.esc(gm["tv"]) if gm.get("tv") else ""}</div></div>')
    body = (f'<div class="bgp" style="background:radial-gradient(90% 60% at 50% 20%,#1a1d24,#08090c 75%)"></div>'
            f'<div class="brand" style="left:{PAD}px;top:{top0}px"><img src="{q}"><span>CBB<i>QUANT</i></span></div>'
            f'<div class="ttl" style="position:absolute;left:{PAD}px;top:{top0 + 70}px;font-size:92px">SATURDAY\'S BEST</div>'
            f'<div style="position:absolute;left:{PAD}px;right:{PAD}px;top:{top0 + 200}px">{rows}</div>'
            f'<div class="foot" style="left:{PAD}px;right:{PAD}px;bottom:{230 if story else 30}px"><div class="u" style="font-size:22px">CBBQUANT<i>.COM</i></div><div class="d" style="font-size:15px">{C.esc(label.upper())}</div></div>')
    return C.page(body, DL.COVER_CSS, "#08090c", w, h)


def watchlist(D, date, sat_games):
    sat = [g for g in sat_games if g.get("a") in D.teams and g.get("b") in D.teams]
    if len(sat) < 3:
        return None
    for g in sat:
        g["int"] = DL.national(D.team(g["a"]), D.team(g["b"]))
    top = sorted(sorted(sat, key=lambda g: -g["int"])[:5], key=lambda g: g.get("start") or "")   # the five biggest, in tipoff order
    c = {"series": "WEEKEND WATCHLIST", "score": 80, "kind": "watchlist", "teams": [top[0]["a"], top[0]["b"]], "games": top,
         "time": "SATURDAY", "why": "Friday watchlist", "sat_date": (dt.date.fromisoformat(date) + dt.timedelta(days=1)).isoformat()}
    c["publish_at"] = dt.datetime.combine(dt.date.fromisoformat(date), dt.time(17, 37), CT).astimezone(UTC).isoformat()
    c["stale_after"] = dt.datetime.combine(dt.date.fromisoformat(date) + dt.timedelta(days=1), dt.time(11, 0), CT).astimezone(UTC).isoformat()
    return package(D, c, date, "feature")


# ------------------------------------------------------------------ packaging + captions
HASH = {"THE QUANT PICK": "#CollegeBasketball #CBB #SportsAnalytics", "UPSET WATCH": "#CollegeBasketball #CBB #UpsetAlert",
        "UPSET ALERT": "#CollegeBasketball #CBB #UpsetAlert", "STATEMENT WIN": "#CollegeBasketball #CBB",
        "WEEKEND WATCHLIST": "#CollegeBasketball #CBB #SaturdayHoops"}
ASK = {"THE QUANT PICK": "Who are you taking?", "UPSET WATCH": "Upset or nah?", "UPSET ALERT": "Did you see this coming?",
       "STATEMENT WIN": "Contender or one-night wonder?", "WEEKEND WATCHLIST": "Which game are you locked in on?"}


def team_tag(t):
    return "#" + re.sub(r"[^A-Za-z0-9]", "", t["name"].replace("St", "State") if t["name"].endswith(" St") else t["name"])


def caption(c, D, label, closing=None):
    tms = [D.team(t) for t in c.get("teams", [])]
    if c["kind"] == "watch":
        import coverage as CV
        return CV.watch_caption(c, D)
    if c["kind"] in ("pick",):
        base = DL.caption(c, D, label).split("\n#")[0].rstrip()
    elif c["kind"] == "matchup":
        A, B = tms
        base = f'Upset Watch: {c["sub"]}\n\n{c["big"]} {c["big_label"].title()}.\n\nCBBQuant · Beyond the Box Score · cbbquant.com'
    elif c["kind"] == "final":
        base = f'{c["series"].title()}: {c["line"]}.\n\n{c["why"]}.\n\nCBBQuant · Beyond the Box Score · cbbquant.com'
    elif c["kind"] == "watchlist":
        base = "Weekend Watchlist: Saturday's biggest games.\n\n" + "\n".join(
            f'{D.team(g["a"])["name"]} {"vs." if g.get("neutral") else "at"} {D.team(g["b"])["name"]} · {g.get("time", "")}' for g in c["games"]) + "\n\ncbbquant.com"
    else:
        base = DL.caption(c, D, label).split("\n#")[0].rstrip()
    tags = " ".join(dict.fromkeys([team_tag(t) for t in tms] + HASH.get(c["series"], "#CollegeBasketball #CBB").split() + ["#CBBQuant"]))
    follow = "" if closing else f"\n\n{CL.FOLLOW_LINE}"     # no closing slide: a quiet follow prompt instead
    return f"{base}\n\n{ASK.get(c['series'], 'Thoughts?')}{follow}\n\n{tags}\n"


def slide_html(c, D, label, fmt):
    k = c["kind"]
    if k == "watch":
        import coverage as CV
        cov = DL.render_cover(c, D, label, fmt, title=c["series"], cta="SWIPE: WHY IT MATTERS")
        return [cov, CV.render_why(c, D, label)] if fmt == "feed" else [cov] if fmt == "story" else [CV.render_why(c, D, label)]
    if k == "final":
        return [DL.render_cover(c, D, label, fmt, cta="SWIPE FOR THE RESULT"), render_final(c, D, label, fmt)] if fmt != "x" else [render_final(c, D, label, "feed")]
    if k == "watchlist":
        sat = dt.date.fromisoformat(c.get("sat_date") or D.date)
        cover = DL.render_cover(dict(c, date_line=f'SATURDAY, {sat.strftime("%b %-d").upper()} · 5 GAMES TO WATCH'), D, label, fmt, title="WEEKEND WATCHLIST", cta="SWIPE FOR THE SLATE")
        return [cover, render_watch_list(c, D, label, fmt)] if fmt != "x" else [render_watch_list(c, D, label, "feed")]
    sl = DL.slides(c, D, label, fmt)
    if False and k == "pick" and c.get("disagree") and fmt == "feed" and sl:   # retired (owner, Dec 6 2026): market the matchup, not the disagreement
        x = c["disagree"]
        tip = ""
        if c.get("tipoff_utc"):
            tct = dt.datetime.fromisoformat(c["tipoff_utc"]).astimezone(CT)
            tip = f'{tct.strftime("%a %-I:%M %p").upper()} CT · '
        sl[0] = DL.render_disagree(c, D, label, x["market"], x["model"], x["spread"], x["margin"], x["gap"], tip)
    return sl


def facts_of(c, D):
    """What the graphic states, recorded so social/guard.py can re-check it against fresh data before posting."""
    f = {"teams": {t: {"name": D.team(t).get("name"), "rank0": D.team(t).get("rank0")} for t in c.get("teams") or []}}
    if c.get("kind") == "pick":
        f["pick"] = {"side": c.get("pick"), "line": c.get("line"), "edge": c.get("edge"), "winner": c.get("winner"), "win_by": c.get("win_by")}
    if c.get("final"):
        f["final"] = c["final"]
    if c.get("kind") == "featured":
        f["top5"] = [p["pid"] for p in sorted((p for p in D.players if p.get("rk")), key=lambda p: p["rk"])[:5]]
    if c.get("games"):
        f["games"] = [f'{g["a"]}@{g["b"]}' for g in c["games"]]
    return f


def auto_validate(D, c, date):
    """Big model-vs-market gaps are validated automatically (social/validate_pick.py) instead of waiting for the owner.
    Pass: publish on the latest line; if the model picks the market underdog outright, lead with the disagreement cover.
    Fail: hold this post only, with the failing checks as the reason."""
    if c.get("kind") != "pick" or not c.get("validate"):
        return
    sys.path.insert(0, os.path.join(ROOT, "social")); import validate_pick as VP
    g = next((x for x in D.d.get("games", []) if [x["a"], x["b"]] == c["teams"][:2]), None)
    if not g:
        c["review_reason"] = "validation: game not found on the slate"; return
    r = VP.validate(date, g, d=D.d)
    c["validation"] = r
    if not r["ok"]:
        c["review_reason"] = "validation failed: " + "; ".join(f"{x['check']}: {x['detail']}" for x in r["checks"] if not x["ok"])
        return
    a, b = c["teams"][0], c["teams"][1]
    line_b, edge = r["line_b"], r["edge"]
    side, line = (b, line_b) if edge > 0 else (a, -line_b)
    c.update(validate=False, line=round(line, 1), edge=round(abs(edge), 1), pick=side,
             why=(c.get("why") or "").replace("FLAGGED FOR VALIDATION", "auto-validated"))
    fav = b if line_b < 0 else a
    if c.get("winner") and c["winner"] != fav and abs(edge) >= 6:
        c["disagree"] = {"market": fav, "model": c["winner"], "spread": -abs(line_b), "margin": c["win_by"], "gap": abs(edge)}


def package(D, c, date, kind):
    import hashlib, shutil, glob
    auto_validate(D, c, date)
    label = dt.date.fromisoformat(date).strftime("%B %-d, %Y")
    name = slug(c["series"] + "-" + "-".join(c.get("teams", [])[:2]))
    out = os.path.join(POSTS, date, name)
    os.makedirs(out, exist_ok=True)
    for f in glob.glob(os.path.join(out, "*.png")):
        os.remove(f)
    feed = [hh for hh in slide_html(c, D, label, "feed") if hh]
    names = []
    for i, hh in enumerate(feed, 1):
        n = f"post-{i}.png"; DL.shoot(hh, os.path.join(out, n)); names.append(n)
    sw, sh_ = DL.SIZES["story"]
    st = slide_html(c, D, label, "story") or []
    for i, n in enumerate(names, 1):
        hh = st[i - 1] if i - 1 < len(st) and st[i - 1] else DL.framed(os.path.join(out, n), "story")
        DL.shoot(hh, os.path.join(out, f"story-{i}.png"), sw, sh_)
    xs = slide_html(c, D, label, "x")
    xw, xh = DL.SIZES["x"]
    if xs and xs[0] and c["kind"] in ("pick",):
        DL.shoot(xs[0], os.path.join(out, "x.png"), xw, xh)
    else:
        DL.shoot(DL.framed(os.path.join(out, names[-1]), "x"), os.path.join(out, "x.png"), xw, xh)
    close = CL.select(f"{date}/{name}", c["series"], c["kind"], len(names))   # branded follow slide (~50% of posts)
    if close:
        n = f"post-{len(names) + 1}.png"
        DL.shoot(CL.render(close["cta"], "feed", c["series"]), os.path.join(out, n))
        DL.shoot(CL.render(close["cta"], "story", c["series"]), os.path.join(out, f"story-{len(names) + 1}.png"), sw, sh_)
        names.append(n)
    open(os.path.join(out, "caption.txt"), "w").write(caption(c, D, label, closing=close))
    try:                                           # Reel version with licensed music (series in config music.reel_series)
        import reel as RL
        if RL.wanted(c["series"]):
            json.dump({"story": [f"story-{i}.png" for i in range(1, len(names) + 1)]}, open(os.path.join(out, "post.json"), "w"))
            RL.make(out)
    except Exception as e:
        print(f"reel skipped: {str(e)[:160]}")
    if c["kind"] == "watch":                      # new designs are held until the owner approves the template
        import coverage as CV
        if CV.template_mode(c["series"]) != "auto":
            c["validate"] = True; c["review_reason"] = "new template: held until the owner approves this design"
    qa = DL.qa_summary(out, names)                 # automated visual QA: a failing post is held, never published
    if not qa["ok"]:
        c["validate"] = True
        c["review_reason"] = "visual QA: " + "; ".join(qa["errors"][:4])
    meta = {"id": f"{date}/{name}", "date": date, "series": c["series"], "kind": kind, "teams": c.get("teams"), "visual_qa": qa,
            "focus": c.get("focus"), "review_reason": c.get("review_reason"), "validation": c.get("validation"), "hook": c.get("hook"),
            "why": c.get("why"), "score": round(c.get("score", 0), 1), "slides": names,
            "story": [f"story-{i}.png" for i in range(1, len(names) + 1)], "tipoff_utc": c.get("tipoff_utc"),
            "publish_at": c.get("publish_at"), "stale_after": c.get("stale_after"), "validate": bool(c.get("validate")),
            "sha256": DL.slides_sha(out, names), "status": "scheduled", "facts": facts_of(c, D), "closing": close}
    json.dump(meta, open(os.path.join(out, "post.json"), "w"), indent=1)
    print(json.dumps({k: meta[k] for k in ("id", "series", "publish_at", "validate")}))
    return meta


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("plan"); p.add_argument("--date", required=True); p.add_argument("--board"); p.add_argument("--games"); p.add_argument("--max", type=int, default=5)
    q = sp.add_parser("postgame"); q.add_argument("--date", required=True); q.add_argument("--board", required=True)
    a = ap.parse_args()
    board = load_board(a.board)
    res = plan(a.date, board, a.games.split(",") if a.games else None, a.max) if a.cmd == "plan" else postgame(a.date, board)
    print(f"{len(res)} post(s) packaged")


if __name__ == "__main__":
    main()
