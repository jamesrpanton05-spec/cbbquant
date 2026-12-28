#!/usr/bin/env python3
"""CBBQuant copy desk: the last edit every caption gets before it leaves for Instagram (called from instagram.publish).

    python3 social/copydesk.py preview <post-id>          # show the final caption + the metadata it records
    python3 social/copydesk.py build-db                   # (re)build social/data/teams_social.json for every D-I team
    python3 social/copydesk.py verify-handles             # confirm official accounts through Instagram Business Discovery
    python3 social/copydesk.py resolve-locations          # look up Instagram location Pages for venues (needs Meta access)
    python3 social/copydesk.py lint "<caption>"

What it does, deterministically per post (re-running gives the same caption, so duplicate protection still works):
  * Headline: for clear story types (marquee matchup, upset, statement win, ranking debate) it may open with a human
    headline from a rotating pool; never the same headline twice in 21 days; never for posts that already lead strong.
  * Debate starter: on roughly half the posts, a question that fits the story (who scares you most, are we sleeping on
    them ...), rotated so the same question is not reused within the last 12 posts, skipped if the caption already asks.
  * Hashtags: at most 5 (Instagram's limit since Dec 2025): fan-base tags for the featured programs, the conference tag
    when one league is the subject, #CollegeBasketball/#CBB, and season-event tags (#MarchMadness only in March, etc.).
  * Mentions: an official team account only when the post is about that team, only accounts verified through Instagram
    Business Discovery, at most 1 per post and once per team per 7 days. Never mass tagging.
  * Location: the actual game venue from ESPN's game data (neutral sites included); the Instagram location_id is used
    only when a Page ID for that exact venue has been verified, otherwise the venue is written in the caption.
  * Lint: strips stock AI phrasing, collapses repeated emoji and exclamation marks, enforces Instagram's limits.
The choices are written back to post.json ("copy") so growth.py can learn which headlines, questions, hashtags,
mentions and locations work. strategy.json (written weekly by growth.py) shifts the odds toward what performs.
"""
import datetime as dt, hashlib, json, os, re, sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
DB = os.path.join(ROOT, "social", "data", "teams_social.json")
LOC = os.path.join(ROOT, "social", "data", "locations.json")
LEDGER = os.path.join(ROOT, "social", "data", "copy_ledger.json")
STRATEGY = os.path.join(ROOT, "social", "editorial", "strategy.json")
POSTS = os.path.join(ROOT, "social", "posts")

MAX_TAGS, MAX_MENTIONS = 5, 1

# ------------------------------------------------------------------ audience database (curated + derived)
# Fan-base hashtags fans actually use (well-established, widely used tags only; anything doubtful is left out).
FAN_TAGS = {
    "kentucky": ["BBN"], "kansas": ["RockChalk"], "north-carolina": ["GoHeels"], "purdue": ["BoilerUp"], "illinois": ["Illini"],
    "duke": ["GoDuke"], "uconn": ["UConn"], "michigan-state": ["GoGreen"], "michigan": ["GoBlue"], "indiana": ["IUBB"],
    "arizona": ["BearDown"], "gonzaga": ["ZagUp"], "houston": ["GoCoogs"], "tennessee": ["GBO"], "texas": ["HookEm"],
    "alabama": ["RollTide"], "auburn": ["WarEagle"], "florida": ["GoGators"], "baylor": ["SicEm"], "villanova": ["GoNova"],
    "iowa-state": ["Cyclones"], "wisconsin": ["OnWisconsin"], "ohio-state": ["GoBucks"], "creighton": ["GoJays"], "arkansas": ["WPS"],
    "lsu": ["GeauxTigers"], "oregon": ["GoDucks"], "ucla": ["GoBruins"], "usc": ["FightOn"], "louisville": ["GoCards"],
    "virginia": ["GoHoos"], "iowa": ["Hawkeyes"], "nebraska": ["GBR"], "texas-tech": ["WreckEm"], "ole-miss": ["HottyToddy"],
    "missouri": ["MIZ"], "georgia": ["GoDawgs"], "oklahoma": ["BoomerSooner"], "oklahoma-st": ["GoPokes"], "kansas-st": ["EMAW"],
    "byu": ["GoCougs"], "providence": ["GoFriars"], "xavier": ["LetsGoX"], "notre-dame": ["GoIrish"], "nc-state": ["GoPack"],
    "wake-forest": ["GoDeacs"], "florida-st": ["Noles"], "pittsburgh": ["H2P"], "virginia-tech": ["Hokies"], "maryland": ["Terps"],
    "penn-st": ["WeAre"], "minnesota": ["SkiUMah"], "northwestern": ["GoCats"], "west-virginia": ["HailWV"], "tcu": ["GoFrogs"],
    "cincinnati": ["Bearcats"], "vanderbilt": ["AnchorDown"], "mississippi-st": ["HailState"], "texas-a-m": ["GigEm"],
    "san-diego-st": ["GoAztecs"], "marquette": ["WeAreMarquette"], "syracuse": ["Cuse"], "memphis": ["GoTigersGo"],
    "south-carolina": ["Gamecocks"], "dayton": ["GoFlyers"], "st-john-s": ["SJUBB"], "utah": ["GoUtes"], "colorado": ["SkoBuffs"],
    "arizona-st": ["ForksUp"], "washington": ["GoHuskies"], "oregon-st": ["GoBeavs"], "clemson": ["Clemson"], "miami": ["GoCanes"],
    "georgetown": ["HoyaSaxa"], "seton-hall": ["SetonHall"], "butler": ["GoDawgs"], "rutgers": ["RFiveO"], "smu": ["PonyUp"],
}
# Candidate official men's basketball accounts. NOT used until Business Discovery confirms the account exists and
# looks official (name matches the school, basketball account, substantial following): see verify_handles().
CANDIDATE_HANDLES = {
    "kentucky": "kentuckymbb", "duke": "dukembb", "kansas": "kuhoops", "north-carolina": "unc_basketball", "purdue": "boilerball",
    "illinois": "illinimbb", "uconn": "uconnmbb", "michigan-state": "msu_basketball", "michigan": "umichbball", "indiana": "iuhoosiermbb",
    "arizona": "arizonambb", "gonzaga": "zagmbb", "houston": "uhcougarmbk", "tennessee": "vol_hoops", "texas": "texasmbb",
    "alabama": "alabamambb", "auburn": "auburnmbb", "florida": "gatorsmbk", "baylor": "baylormbb", "villanova": "novambb",
    "iowa-state": "cyclonembb", "wisconsin": "badgermbb", "ucla": "uclambb", "louisville": "louisvillembb", "creighton": "bluejaymbb",
    "marquette": "marquettembb", "arkansas": "razorbackmbb", "st-john-s": "stjohnsbball", "vanderbilt": "vandymbb", "texas-tech": "texastechmbb",
}
CONF_TAGS = {"B10": "B1GMBB", "SEC": "SECMBB", "ACC": "ACCMBB", "B12": "Big12MBB", "BE": "BIGEASTmbb", "WCC": "WCChoops", "A10": "A10MBB"}
DISCOVERY = ["CollegeBasketball", "CBB"]

# ------------------------------------------------------------------ copy pools (human, specific, rotating)
HEADLINES = {
    "marquee": ["{a} vs. {b}. Prime time.", "Two heavyweights. One statement to make.", "{a}. {b}. Clear your evening.",
                "This one's going to be loud.", "Circle this one: {a} vs. {b}."],
    "upset": ["They just put America on notice.", "Nobody saw this coming. Almost nobody.", "{w} wasn't supposed to win this one.",
              "Bracket chaos, December edition." , "Check the score again."],
    "statement": ["Statement made.", "{w} just answered a lot of questions.", "That's a message, not a win.", "{w} meant that one."],
    "rankings": ["The poll isn't telling the whole story.", "Here's where the numbers disagree with the poll.", "Our board, no politics."],
    "debate": ["Settle this one in the comments.", "Pick a side.", "No wrong answers. Some bad ones."],
}
QUESTIONS = {
    "matchup": ["Who are you taking?", "Who wins this one?", "Give us a final score.", "Which side are you on?"],
    "team": ["Are we sleeping on {t}?", "Is {t} a Final Four team?", "Buying or selling {t}?", "{t} fans, how are we feeling?",
             "Is {t} for real?"],
    "rank": ["Which team should be ranked higher?", "What's your biggest disagreement?", "Who's too low on this list?",
             "Who's missing?"],
    "march": ["Who scares you most in March?", "Which of these teams wins a title first?", "Who's your sleeper?"],
    "player": ["Best player in America right now?", "Who's the toughest cover in the country?"],
}
BANNED = [r"\bgame[- ]changer\b", r"\blet'?s dive in\b", r"\bdive into\b", r"\bunleash(ed|es)?\b", r"\bbuckle up\b",
          r"\byou won'?t believe\b", r"\bin the world of\b", r"\belevat(e|es|ed|ing)\b", r"\bdelve\b", r"\btestament to\b",
          r"\bnavigat(e|ing) the\b", r"\bit'?s worth noting\b", r"\bseamless(ly)?\b", r"\blandscape\b", r"\brealm\b"]
SERIES_KIND = {"THE QUANT PICK": "matchup", "GAME PREVIEW": "matchup", "UPSET ALERT": "upset", "BREAKING": "upset", "STATEMENT WIN": "statement",
               "STATEMENT MADE": "statement", "TOP 25 RANKINGS": "rankings", "POWER RANKINGS": "rankings", "VALUATION GAP": "rankings",
               "THE MARKET IS WRONG": "rankings", "NOBODY'S TALKING ABOUT THIS": "team", "BLIND RANKINGS": "debate", "THE DEBATE": "debate",
               "START ONE, BENCH ONE, CUT ONE": "debate", "MARCH DNA": "march", "IF MARCH STARTED TODAY": "march",
               "NOBODY WANTS TO PLAY THESE TEAMS": "march", "CONTENDER INDEX": "march", "PLAYER POWER RANKINGS": "rankings"}


def jl(p, d=None):
    try:
        return json.load(open(p))
    except Exception:
        return d


def jd(p, o):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    json.dump(o, open(p, "w"), indent=1, default=str)


def u(key):
    return int(hashlib.sha256(key.encode()).hexdigest()[:8], 16) / 0xFFFFFFFF


def tagify(name):
    s = re.sub(r"[^A-Za-z0-9]", "", name)
    return s if 3 <= len(s) <= 24 else None


def build_db():
    sys.path.insert(0, os.path.join(ROOT, "social"))
    import names as NM
    d = json.load(open(os.path.join(ROOT, "data.json")))
    old = jl(DB, {"teams": {}}) or {"teams": {}}
    out = {"about": "Per-team audience data. fan_tags: curated, widely used fan hashtags. school_tag: derived from the school's "
                    "display name (always safe, never invented). handle: official account, only filled after Business Discovery "
                    "verification (verified_at). conf_tag: league hashtag. Edit freely; build-db keeps verified handles.",
           "teams": {}}
    for t in d["teams"]:
        disp = NM.display(t["id"], t["name"])
        prev = (old.get("teams") or {}).get(t["id"], {})
        out["teams"][t["id"]] = {"name": disp, "conf": t["conf"], "school_tag": tagify(disp), "fan_tags": FAN_TAGS.get(t["id"], []),
                                 "conf_tag": CONF_TAGS.get(t["conf"]), "candidate_handle": CANDIDATE_HANDLES.get(t["id"]),
                                 "handle": prev.get("handle"), "verified_at": prev.get("verified_at"), "handle_check": prev.get("handle_check")}
    jd(DB, out)
    return out


def verify_handles(tok=None, uid=None):
    """Instagram Business Discovery (instagram_basic + pages_read_engagement): confirm each candidate account exists,
    is named for the school and looks like the official basketball account. Only confirmed accounts become `handle`."""
    import instagram as IG
    tok = tok or os.environ.get("IG_ACCESS_TOKEN")
    if not tok:
        return {"ok": False, "error": "no token"}
    uid = uid or IG.ig_user_id(tok)
    db = jl(DB) or build_db()
    res = {}
    for tid, r in db["teams"].items():
        h = r.get("candidate_handle")
        if not h or r.get("handle"):
            continue
        try:
            bd = IG.call("GET", uid, {"fields": f"business_discovery.username({h}){{username,name,biography,followers_count}}", "access_token": tok}, tries=1)
            b = bd.get("business_discovery") or {}
            text = f"{b.get('name', '')} {b.get('biography', '')}".lower()
            school = r["name"].lower().split()[0]
            ok = b.get("username", "").lower() == h.lower() and school in text and ("basketball" in text or "hoops" in text or "mbb" in text) \
                and (b.get("followers_count") or 0) >= 5000
            r["handle_check"] = {"at": dt.datetime.now(dt.timezone.utc).isoformat(), "ok": ok, "followers": b.get("followers_count"), "name": b.get("name")}
            if ok:
                r["handle"] = h; r["verified_at"] = r["handle_check"]["at"]
            res[tid] = ok
        except Exception as e:
            r["handle_check"] = {"at": dt.datetime.now(dt.timezone.utc).isoformat(), "ok": False, "error": str(e)[:160]}
            res[tid] = False
    jd(DB, db)
    return {"ok": True, "checked": len(res), "verified": sum(res.values())}


def resolve_locations(venues, tok=None):
    """Instagram location_id = a Facebook Page with location data. Lookup uses Pages Search, which Meta only allows with
    Page Public Metadata Access. A Page is accepted only if its name matches the venue exactly (case-insensitive) and
    it carries a city; otherwise nothing is stored. Never guesses."""
    import instagram as IG
    tok = tok or os.environ.get("IG_ACCESS_TOKEN")
    loc = jl(LOC, {"venues": {}, "notes": ""}) or {"venues": {}}
    for v in venues:
        if not v or v in loc["venues"]:
            continue
        try:
            r = IG.call("GET", "pages/search", {"q": v, "fields": "id,name,location", "access_token": tok}, tries=1, base="https://graph.facebook.com/v21.0")
            hit = next((p for p in r.get("data", []) if p.get("name", "").strip().lower() == v.strip().lower() and (p.get("location") or {}).get("city")), None)
            loc["venues"][v] = {"page_id": hit["id"], "city": hit["location"]["city"], "verified": "pages_search exact name"} if hit else {"page_id": None, "checked": dt.date.today().isoformat()}
        except Exception as e:
            loc["notes"] = f"Pages Search unavailable ({str(e)[:120]}). Needs Page Public Metadata Access, or add verified Page IDs by hand."
            break
    jd(LOC, loc)
    return loc


# ------------------------------------------------------------------ context
def venue_for(meta):
    """Actual venue from ESPN game data: postgame archive (data/games) or the live board. None if unknown."""
    v = (meta.get("facts") or {}).get("venue") or meta.get("venue")
    if v:
        return v
    if meta.get("kind") not in ("pregame", "postgame") or len(meta.get("teams") or []) != 2:
        return None
    try:
        import glob, gzip
        em = (jl(os.path.join(ROOT, "data", "espn_map.json"), {}) or {}).get("map", {})
        want = set(meta["teams"])
        day = meta.get("date", meta["id"][:10]).replace("-", "")
        nxt = (dt.date.fromisoformat(meta.get("date", meta["id"][:10])) + dt.timedelta(days=1)).strftime("%Y%m%d")
        for f in glob.glob(os.path.join(ROOT, "data", "games", "*", f"{day}.json.gz")) + glob.glob(os.path.join(ROOT, "data", "games", "*", f"{nxt}.json.gz")):
            for g in json.load(gzip.open(f)).get("games", []):
                ids = {em.get(str(t.get("id"))) for t in g.get("teams", [])}
                if ids == want and g.get("venue"):
                    return g["venue"]
    except Exception:
        pass
    return None


def strategy():
    return jl(STRATEGY, {}) or {}


def history():
    return jl(LEDGER, {"posts": []}) or {"posts": []}


# ------------------------------------------------------------------ the edit
def lint(text):
    t = text
    for pat in BANNED:
        t = re.sub(pat, "", t, flags=re.I)
    t = re.sub(r"!{2,}", "!", t)
    t = re.sub(r"([\U0001F300-\U0001FAFF])\1+", r"\1", t)
    t = re.sub(r"[ \t]{2,}", " ", t)
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()


def finalize(caption, meta, record=False):
    """Return (final_caption, copy_meta). Deterministic for a given post id + copy ledger state at first call."""
    pid = meta.get("id", "")
    cached = (meta.get("copy") or {}).get("caption")
    if cached:
        return cached, meta["copy"]
    db = (jl(DB) or {}).get("teams") or {}
    st = strategy()
    hist = history()["posts"][-60:]
    series = meta.get("series", "")
    kind = SERIES_KIND.get(series) or ("upset" if meta.get("kind") == "postgame" and "UPSET" in series else None)
    teams = [t for t in (meta.get("teams") or []) if t in db]
    nm = lambda t: db[t]["name"]
    body_lines = [l for l in caption.strip().split("\n")]
    # strip any existing hashtag-only lines (we rebuild them)
    body_lines = [l for l in body_lines if not re.fullmatch(r"\s*(#\w+\s*)+", l)]
    body = "\n".join(body_lines).strip()
    copy = {"series": series, "kind": kind}

    # 1. headline (only for clear story types, and not when the caption already opens with a strong line)
    first = body.split("\n", 1)[0]
    used = {h.get("headline") for h in hist[-40:]}
    hl_rate = (st.get("copy") or {}).get("headline_rate", .6)
    if kind in HEADLINES and u("hl:" + pid) < hl_rate and len(first) > 60:
        pool = HEADLINES[kind]
        ctx = {"a": nm(teams[0]) if teams else "", "b": nm(teams[1]) if len(teams) > 1 else "",
               "w": nm(teams[0]) if teams else ""}
        cands = [p.format(**ctx) for p in pool if ("{b}" not in p or ctx["b"]) and ("{a}" not in p or ctx["a"])]
        cands = [c for c in cands if c not in used] or cands
        if cands:
            hl = cands[int(u("hlpick:" + pid) * len(cands)) % len(cands)]
            body = hl + "\n\n" + body
            copy["headline"] = hl; copy["headline_kind"] = kind

    # 2. debate starter (about half, varied, never twice in the last 12)
    q_rate = (st.get("copy") or {}).get("question_rate", .5)
    if not body.rstrip().endswith("?") and "👇" not in body[-40:] and u("q:" + pid) < q_rate:
        qk = {"matchup": "matchup", "upset": "team", "statement": "team", "rankings": "rank", "debate": "rank", "march": "march",
              "player": "player", "team": "team"}.get(kind or "", "rank" if len(teams) > 2 else "team" if teams else None)
        if qk:
            recent = {h.get("question") for h in hist[-12:]}
            t0 = nm(teams[0]) if teams else ""
            qs = [q.format(t=t0) for q in QUESTIONS[qk] if "{t}" not in q or t0]
            qs = [q for q in qs if q not in recent] or qs
            if qs:
                q = qs[int(u("qpick:" + pid) * len(qs)) % len(qs)]
                body = body.rstrip() + "\n\n" + q
                copy["question"] = q

    # 3. mention (official account, verified, the post's main subject, max 1, once per team per 7 days)
    mentions = []
    lead = teams[0] if teams else None
    if lead and (db.get(lead) or {}).get("handle") and kind in ("statement", "team", "upset", "player"):
        recent_m = [h for h in hist if lead in (h.get("mentions_team") or [])]
        if not recent_m or (dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(recent_m[-1]["at"])).days >= 7:
            mentions.append("@" + db[lead]["handle"])
    if mentions and not any(m in body for m in mentions):
        body = body.rstrip() + "\n\n" + " ".join(mentions)
    copy["mentions"] = mentions

    # 4. venue (actual game venue only) + optional verified location_id
    v = venue_for(meta)
    loc = ((jl(LOC, {}) or {}).get("venues") or {}).get(v or "", {})
    copy["venue"] = v
    copy["location_id"] = loc.get("page_id") if v else None
    if v and "📍" not in body:
        body = body.rstrip() + f"\n📍 {v}"

    # 5. hashtags (<= 5, relevant, prioritized)
    tags = []
    national = len(meta.get("teams") or []) >= 4          # a national list is not about its first two teams
    for t in ([] if national else teams[:2]):
        r = db[t]
        tag = (r.get("fan_tags") or [None])[0] or r.get("school_tag")
        if tag:
            tags.append(tag)
    confs = {db[t]["conf"] for t in teams}
    if not national and len(confs) == 1 and teams and db[teams[0]].get("conf_tag"):
        tags.append(db[teams[0]]["conf_tag"])
    d0 = dt.date.fromisoformat(meta.get("date", pid[:10] or dt.date.today().isoformat()))
    if d0.month == 3 or (d0.month == 4 and d0.day <= 8):
        tags.append("MarchMadness")
    tags += {"MERRY CHRISTMAS": ["MerryChristmas"], "HAPPY NEW YEAR": ["HappyNewYear"]}.get(series, [])
    for x in DISCOVERY:
        tags.append(x)
    ply = (meta.get("facts") or {}).get("player_name")
    if ply and kind == "player":
        tags.insert(1, tagify(ply))
    seen, final_tags = set(), []
    for tg in tags:
        if tg and tg.lower() not in seen:
            seen.add(tg.lower()); final_tags.append(tg)
    final_tags = final_tags[:MAX_TAGS]
    copy["hashtags"] = final_tags
    out = lint(body) + "\n\n" + " ".join("#" + t for t in final_tags)
    out = out[:2200]
    copy["caption"] = out
    copy["style"] = ("headline+" if copy.get("headline") else "") + ("question" if copy.get("question") else "statement")
    if record:
        h = history()
        h["posts"].append({"id": pid, "at": dt.datetime.now(dt.timezone.utc).isoformat(), "headline": copy.get("headline"), "question": copy.get("question"),
                           "mentions_team": [lead] if mentions else [], "hashtags": final_tags})
        h["posts"] = h["posts"][-400:]
        jd(LEDGER, h)
    return out, copy


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "preview"
    sys.path.insert(0, os.path.join(ROOT, "social"))
    if cmd == "build-db":
        d = build_db(); print(len(d["teams"]), "teams;", sum(1 for t in d["teams"].values() if t["fan_tags"]), "with curated fan tags")
    elif cmd == "verify-handles":
        print(json.dumps(verify_handles()))
    elif cmd == "resolve-locations":
        print(json.dumps(resolve_locations(sys.argv[2:]), indent=1))
    elif cmd == "lint":
        print(lint(sys.argv[2]))
    else:
        pid = sys.argv[2]
        m = json.load(open(os.path.join(POSTS, pid, "post.json")))
        cap, c = finalize(open(os.path.join(POSTS, pid, "caption.txt")).read(), m)
        print(cap); print("---"); print(json.dumps({k: v for k, v in c.items() if k != "caption"}, indent=1))
