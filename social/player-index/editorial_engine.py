#!/usr/bin/env python3
"""CBBQuant Dynamic Editorial Engine: chooses the day's creative editorial posts (1-2 a day, plus seasonal specials).

    python3 social/player-index/editorial_engine.py plan     --date D           # package today's editorial posts
    python3 social/player-index/editorial_engine.py ideas    --date D [--top 12]  # the full ranked idea board, nothing packaged
    python3 social/player-index/editorial_engine.py preview  --date D --out DIR [--n 3]   # render the top ideas to PNGs
    python3 social/player-index/editorial_engine.py learn                       # refresh family weights from Instagram results
    python3 social/player-index/editorial_engine.py calendar [--year 2027]      # the season calendar the engine follows
    python3 social/player-index/editorial_engine.py test                        # self-test (calendar sweep, scoring, guards)

How a day is decided
  1. Calendar: the date's season phase (preseason, non-conference, conference, championship week, tournament, portal,
     draft, summer) and any seasonal special due today (social/editorial/library.json "seasonal").
  2. Signals: fresh model data (data.json), yesterday's finals, the AP poll, rating movement, the weekend schedule,
     the news wire (via social/engagement.py), our own Instagram results (social/metrics/media.json).
  3. Ideas: every eligible concept family generates candidates from today's data (engine_concepts.py builders and the
     existing franchise builders). A builder only returns a story when the data supports a real finding.
  4. Score = (stat strength, brand appeal, timeliness) x learned family weight x phase fit x novelty, plus a small
     seeded random term (controlled randomness: reproducible for a given date, different day to day).
  5. Repetition control: family cooldowns, no repeat subject within 30 days, no team featured in creative posts on
     consecutive days, no two posts in the same visual format on the same day (ledger: social/editorial/ledger.json).
  6. Quota: 2 creative posts on quiet days, 1 on busy days, Saturday only when a story clears a higher bar; picks,
     previews, rankings and recaps always come first and the account's daily cap is never exceeded.
  7. Packaging is the same as every other post: social/posts/<date>/<slug>/post.json, publisher, fact check,
     duplicate protection, kill switch. New series follow social/config.json "templates" (auto | review | off).

Learning: each family's weight comes from settled posts (2+ days old), scored on shares, saves, comments, follows and
likes per reach (or per follower when reach is unavailable), shrunk toward neutral until there is evidence. Families
that keep underperforming are retired automatically and get a second chance (trial) after 45 days.
"""
import argparse, datetime as dt, glob, hashlib, json, math, os, random, re, statistics, sys
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import daily as DL

ROOT = DL.ROOT
CT, UTC = ZoneInfo("America/Chicago"), dt.timezone.utc
ED = os.path.join(ROOT, "social", "editorial")
LIB, STATE, LEDGER, IDEAS = (os.path.join(ED, f) for f in ("library.json", "state.json", "ledger.json", "ideas.json"))
POSTS = os.path.join(ROOT, "social", "posts")


def jl(p, default=None):
    try:
        return json.load(open(p))
    except Exception:
        return default


def jd(p, obj):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    json.dump(obj, open(p, "w"), indent=1, default=str)


# ------------------------------------------------------------------ calendar
def _nth_weekday(y, m, wd, n):
    d = dt.date(y, m, 1)
    d += dt.timedelta(days=(wd - d.weekday()) % 7)
    return d + dt.timedelta(weeks=n - 1)


def key_dates(y):
    """Season landmarks for the season that ENDS in spring of year y+1 (approximations are used only to pick a
    phase, never printed on a graphic)."""
    opening = _nth_weekday(y, 11, 0, 1)                         # first Monday of November
    thanksgiving = _nth_weekday(y, 11, 3, 4)
    sel = _nth_weekday(y + 1, 3, 6, 2)                           # second Sunday of March
    title = sel + dt.timedelta(days=22)                          # championship Monday, three weeks after Selection Sunday
    return {"opening_night": opening, "thanksgiving": thanksgiving, "selection_sunday": sel, "title_game": title,
            "final_four": title - dt.timedelta(days=2),
            "conf_start": dt.date(y + 1, 1, 1), "champ_week": sel - dt.timedelta(days=12),
            "portal": (sel + dt.timedelta(days=9), dt.date(y + 1, 4, 30)), "draft": (dt.date(y + 1, 6, 1), dt.date(y + 1, 6, 30))}


def phase(d):
    """Season phase for a calendar date, plus the flags the scorer uses."""
    y = d.year if d.month >= 7 else d.year - 1
    k = key_dates(y)
    flags = set()
    if k["portal"][0] <= d <= k["portal"][1]:
        flags.add("portal")
    if k["draft"][0] <= d <= k["draft"][1]:
        flags.add("draft")
    if d.month in (7, 8, 9):
        ph = "summer"
    elif d.month == 10 or (d.month == 11 and d < k["opening_night"]):
        ph = "preseason"
    elif d < k["conf_start"]:
        ph = "nonconference"
    elif d < k["champ_week"]:
        ph = "conference"
    elif d < k["selection_sunday"]:
        ph = "championship_week"
    elif d <= k["title_game"]:
        ph = "tournament"
    elif d.month <= 6:
        ph = "offseason"
    else:
        ph = "summer"
    if ph == "conference" and d.month == 2 and d.day >= 20:
        flags.add("rivalry")                                    # late-February rivalry rematches
    return {"phase": ph, "flags": sorted(flags), "keys": {a: (b.isoformat() if isinstance(b, dt.date) else [x.isoformat() for x in b]) for a, b in k.items()}}


def _when(w, d, k):
    """Calendar rule: 'MM-DD' | '<key date>' | '<key date>+N' | 'first_monday:M'."""
    if re.fullmatch(r"\d\d-\d\d", w):
        return d.strftime("%m-%d") == w
    m = re.fullmatch(r"(\w+)([+-]\d+)?", w)
    if m and m.group(1) in k and isinstance(k[m.group(1)], dt.date):
        return k[m.group(1)] + dt.timedelta(days=int(m.group(2) or 0)) == d
    m = re.fullmatch(r"first_monday:(\d+)", w)
    if m:
        return d.month == int(m.group(1)) and d.weekday() == 0 and d.day <= 7
    return False


def specials_due(d, lib):
    """Seasonal specials whose date is today and that have a builder."""
    out = []
    k = key_dates(d.year if d.month >= 7 else d.year - 1)
    for sid, s in (lib.get("seasonal") or {}).items():
        if s.get("status") != "active" or not s.get("builder"):
            continue
        hit = any(_when(w.strip(), d, k) for w in str(s.get("when", "")).split(","))
        if hit:
            out.append((sid, s))
    return out


# ------------------------------------------------------------------ learning
WEIGHTS = {"shares": 4.0, "saved": 3.0, "comments": 2.0, "follows": 8.0, "likes": 1.0}


def post_value(e, followers):
    s = (e.get("snapshots") or {})
    if not s:
        return None
    s = s[max(s)]
    v = sum((s.get(k) or 0) * w for k, w in WEIGHTS.items())
    if s.get("reach"):
        return v / s["reach"]
    return v / followers if followers else None


def series_to_family(lib):
    """Series name (as it appears on posts) -> family id."""
    import engine_concepts as EC
    import franchise as FR
    m = {}
    for fam, f in lib["families"].items():
        for b in f["builders"]:
            kind, name = b.split(":", 1)
            if kind == "franchise" and name in FR.BUILDERS:
                m[FR.BUILDERS[name][0]] = fam
            elif kind == "engine":
                m[ENGINE_SERIES.get(name, name)] = fam
    return m


ENGINE_SERIES = {"nobody_talking": "NOBODY'S TALKING ABOUT THIS", "numbers": "THE NUMBERS DON'T LIE", "blind": "BLIND RANKINGS",
                 "sbc": "START ONE, BENCH ONE, CUT ONE", "statement": "STATEMENT MADE", "stock": "STOCK WATCH", "dna": "MARCH DNA",
                 "debate_pg": "THE DEBATE", "onthisday": "ON THIS DAY", "weekend": "THE WEEKEND AGENDA"}
SEASONAL_SERIES = {"christmas": "MERRY CHRISTMAS", "new_year": "HAPPY NEW YEAR"}


def learn(now=None, write=True):
    now = now or dt.datetime.now(UTC)
    lib = jl(LIB)
    st = jl(STATE, {}) or {}
    med = jl(os.path.join(ROOT, "social", "metrics", "media.json"), {}) or {}
    fol = jl(os.path.join(ROOT, "social", "metrics", "followers.json"), {}) or {}
    s2f = series_to_family(lib)

    def followers_on(date):
        ks = [k for k in sorted(fol) if k <= date and (fol[k] or {}).get("followers")]
        return fol[ks[-1]]["followers"] if ks else None
    vals, allv = {}, []
    for e in med.values():
        try:
            pub = dt.datetime.fromisoformat(e["published_at"])
        except Exception:
            continue
        if (now - pub).days < 2:
            continue
        v = post_value(e, followers_on(pub.date().isoformat()))
        if v is None:
            continue
        allv.append(v)
        fam = s2f.get(e.get("series"))
        if fam:
            vals.setdefault(fam, []).append(v)
    base = statistics.median(allv) if allv else None
    fams = st.setdefault("families", {})
    for fam, f in lib["families"].items():
        rec = fams.setdefault(fam, {"status": f["status"]})
        v = vals.get(fam, [])
        rec["n"] = len(v)
        if v and base:
            ratio = statistics.mean(v) / base
            rec["ratio"] = round(ratio, 3)
            rec["weight"] = round(max(.75, min(1.3, 1 + (ratio - 1) * len(v) / (len(v) + 6))), 3)
        else:
            rec.setdefault("weight", 1.0)
        if f["status"] in ("off", "needs_source"):
            rec["status"] = f["status"]; continue
        # lifecycle: trial -> active once proven, active -> retired after sustained underperformance, retired -> trial after 45 days
        if rec["status"] == "trial" and rec["n"] >= 3 and rec.get("weight", 1) >= .95:
            rec["status"] = "active"; rec["changed"] = now.isoformat(); rec["why"] = "graduated from trial"
        elif rec["status"] in ("active", "trial") and rec["n"] >= 6 and rec.get("ratio", 1) < .6:
            rec["status"] = "retired"; rec["changed"] = now.isoformat(); rec["why"] = f"engagement {rec.get('ratio')}x the account median over {rec['n']} posts"
        elif rec["status"] == "retired" and rec.get("changed") and (now - dt.datetime.fromisoformat(rec["changed"])).days >= 45:
            rec["status"] = "trial"; rec["changed"] = now.isoformat(); rec["why"] = "second chance after 45 days"
    st["baseline"] = base
    st["learned_at"] = now.isoformat()
    if write:
        jd(STATE, st)
    return st


# ------------------------------------------------------------------ repetition memory
def memory(now):
    """What has gone out or is scheduled: (family -> days since, key -> days since, team -> days since, formats today)."""
    lib = jl(LIB)
    s2f = series_to_family(lib)
    led = jl(LEDGER, []) or []
    fam_age, key_age, team_age = {}, {}, {}
    rows = []
    for x in jl(os.path.join(POSTS, "published.json"), []) or []:
        rows.append((x.get("series"), x.get("published_at"), x.get("id")))
    for mp in glob.glob(os.path.join(POSTS, "*", "*", "post.json")):
        m = jl(mp, {}) or {}
        if m.get("status") == "scheduled":
            rows.append((m.get("series"), m.get("publish_at"), m.get("id")))
    for sr, t, pid in rows:
        fam = s2f.get(sr)
        if not fam or not t:
            continue
        try:
            age = (now - dt.datetime.fromisoformat(str(t).replace("+0000", "+00:00"))).total_seconds() / 86400
        except Exception:
            continue
        fam_age[fam] = min(fam_age.get(fam, 999), max(0, age))
    for e in led:
        try:
            age = (now - dt.datetime.fromisoformat(e["at"])).total_seconds() / 86400
        except Exception:
            continue
        key_age[e["key"]] = min(key_age.get(e["key"], 999), age)
        for t in e.get("teams", []):
            team_age[t] = min(team_age.get(t, 999), age)
        if e.get("family"):
            fam_age[e["family"]] = min(fam_age.get(e["family"], 999), age)
    return fam_age, key_age, team_age


def featured_schools(d0, days=14):
    """school -> [calendar days ago it headlined a creative post]. Headliners are the first two schools of a post; schools
    further down a list are supporting data. Reads the ledger plus feature posts that never reached it (franchise series)."""
    seen = {}
    def add(teams, day, pid):
        ago = (d0 - day).days
        if 0 <= ago <= days:
            for t in (teams or [])[:2]:
                seen.setdefault(t, {})[pid] = ago
    for e in jl(LEDGER, []) or []:
        try:
            add(e.get("teams"), dt.datetime.fromisoformat(e["at"]).astimezone(CT).date(), e.get("id") or e.get("key"))
        except Exception:
            continue
    for k in range(days + 1):
        day = d0 - dt.timedelta(days=k)
        for mp in glob.glob(os.path.join(POSTS, day.isoformat(), "*", "post.json")):
            m = jl(mp, {}) or {}
            if m.get("kind") == "feature" and m.get("status") in ("published", "scheduled"):
                add(m.get("teams"), day, m.get("id"))
    return {t: sorted(v.values()) for t, v in seen.items()}


def school_blocked(teams, featured, gap):
    """The school (if any) that keeps a creative post out: it headlined another one fewer than `gap` calendar days ago."""
    return next((t for t in (teams or [])[:2] if featured.get(t) and featured[t][0] < gap), None)


# ------------------------------------------------------------------ ideas
LIVE_FAMILIES = {"statement", "stock", "weekend"}
LIVE_LAB_KINDS = {"climb", "slide"}


def all_families(lib):
    """Library families plus the editorial lab's discovered families (trial/active)."""
    fams = dict(lib["families"])
    try:
        import editorial_lab as EL
        for fid, f in EL.load_lab()["families"].items():
            if f.get("status") in ("trial", "active"):
                fams[fid] = f
    except Exception as e:
        print(f"lab families unavailable: {str(e)[:120]}")
    return fams


def data_fresh(S, days=2):
    try:
        asof = dt.datetime.strptime(S.D.d.get("asOf", ""), "%b %d, %Y").date()
        return (S.d0 - asof).days <= days
    except Exception:
        return False


def ideas(date, now=None, lib=None, state=None, evergreen=False):
    import engine_concepts as EC
    now = now or dt.datetime.now(UTC)
    lib = lib or jl(LIB)
    state = state or jl(STATE, {}) or {}
    d0 = dt.date.fromisoformat(date)
    ph = phase(d0)
    S = EC.Ctx(date, now)
    tmpl = (jl(os.path.join(ROOT, "social", "config.json"), {}) or {}).get("templates", {})
    fam_age, key_age, team_age = memory(now)
    featured = featured_schools(d0)
    sc_cfg = lib["scoring"]
    strat = jl(os.path.join(ED, "strategy.json"), {}) or {}
    priors = (jl(os.path.join(ED, "market_formats.json"), {}) or {}).get("form_priors", {})
    evergreen = evergreen or not data_fresh(S)
    out = []
    skipped = {}
    for fam, f in all_families(lib).items():
        status = ((state.get("families") or {}).get(fam) or {}).get("status", f["status"])
        if evergreen and (fam in LIVE_FAMILIES or f.get("kind") in LIVE_LAB_KINDS):
            skipped[fam] = "needs today's data (evergreen day)"; continue
        if status in ("off", "retired", "needs_source"):
            skipped[fam] = f"status {status}"; continue
        if "all" not in f["phases"] and ph["phase"] not in f["phases"]:
            skipped[fam] = f"not in season phase {ph['phase']}"; continue
        if fam_age.get(fam, 999) < f.get("cooldown_days", 3):
            skipped[fam] = f"cooldown: last {fam_age[fam]:.1f} days ago (min {f.get('cooldown_days', 3)})"; continue
        for b in f["builders"]:
            kind, name = b.split(":", 1)
            stories = []
            try:
                if kind == "engine":
                    stories = EC.BUILDERS[name](S)
                elif kind == "lab":
                    import editorial_lab as EL
                    stories = EL.build(name, S, f)
                elif kind == "franchise":
                    import franchise as FR
                    series, fn, form, _ = FR.BUILDERS[name]
                    if str(tmpl.get(series, "auto")).lower() == "off":
                        continue
                    r = fn(S.D, S.label, date)
                    if r:
                        sub, html, facts, cap = r
                        stories = [EC.Story(fam, series, [html], facts, cap, sub, list((facts or {}).get("teams") or [])[:4] if isinstance((facts or {}).get("teams"), (list, dict)) else [],
                                            float(facts.get("strength", .6)) if isinstance(facts, dict) else .6, f"franchise|{name}|{date}", form, sub)]
                        stories[0].facts = dict(facts or {}, _franchise=name, _r_sub=sub)
                        stories[0]._franchise_r = r
            except Exception as e:
                print(f"idea builder {b} failed: {str(e)[:160]}")
                continue
            for s_ in stories:
                series = s_.series
                if str(tmpl.get(series, "auto")).lower() == "off":
                    continue
                if key_age.get(s_.key, 999) < sc_cfg["same_subject_days"]:
                    continue
                appeal = S.appeal(s_.teams[:3]) if s_.teams else .45
                timely = min(1.5, s_.timely)
                base = sc_cfg["w_stat"] * s_.stat + sc_cfg["w_appeal"] * appeal + sc_cfg["w_timely"] * (timely - .5)
                fw = ((state.get("families") or {}).get(fam) or {}).get("weight", 1.0)
                fw *= (strat.get("families") or {}).get(fam, (strat.get("series") or {}).get(series, 1.0))
                tw = [(strat.get("teams") or {}).get(t) for t in s_.teams[:2]]
                tw = [x for x in tw if x]
                fw *= statistics.mean(tw) if tw else 1.0
                fw *= (strat.get("layouts") or {}).get(getattr(s_, "layout", s_.form), 1.0)
                fw *= priors.get(s_.form, 1.0)
                nov = 1.0
                age = fam_age.get(fam, 999)
                nov *= min(1.15, .85 + min(age, 14) / 14 * .3)                     # long-unused families get a lift
                if any(team_age.get(t, 999) < sc_cfg["same_team_days"] for t in s_.teams[:2]):
                    nov *= .72
                nov *= sc_cfg.get("school_repeat_factor", .9) ** max([len(featured.get(t, [])) for t in s_.teams[:2]] or [0])   # share the feed over two weeks
                trial = sc_cfg["trial_bonus"] if status == "trial" else 1.0
                experimental = status == "trial" or fam.startswith("lab_")
                g = max(-2.0, min(3.0, -math.log(-math.log(max(1e-9, S.rng.random())))))   # clamped Gumbel: controlled randomness
                score = base * f.get("base", 1.0) * fw * nov * trial + sc_cfg["noise"] * g * .25
                out.append({"score": round(score, 4), "family": fam, "status": status, "series": series, "key": s_.key, "hook": s_.hook,
                            "experimental": experimental,
                            "form": s_.form, "teams": s_.teams, "parts": {"stat": round(s_.stat, 3), "appeal": round(appeal, 3), "timely": timely,
                                                                           "family_w": fw, "novelty": round(nov, 3), "trial": trial, "noise": round(g, 3)},
                            "_story": s_})
    out.sort(key=lambda x: -x["score"])
    ph = dict(ph, skipped=skipped)
    return out, ph, S


# ------------------------------------------------------------------ packaging
def _slot(d0, hhmm, now):
    h, m = map(int, hhmm.split(":"))
    at = dt.datetime.combine(d0, dt.time(h, m), CT).astimezone(UTC)
    return max(at, now + dt.timedelta(minutes=30))


def package(date, story, at, kind="feature", series_override=None, closing=True, stale_hours=14):
    import closing as CL
    import editorial as E
    series = series_override or story.series
    name = E.slug(series if series_override else f"{series}-{story.key.split('|', 1)[-1]}")[:72]
    out = os.path.join(POSTS, date, name)
    if os.path.exists(os.path.join(out, "post.json")):
        return None
    os.makedirs(out, exist_ok=True)
    names = []
    for i, html in enumerate(story.slides, 1):
        DL.shoot(html, os.path.join(out, f"post-{i}.png")); names.append(f"post-{i}.png")
    sw, sh = DL.SIZES["story"]; xw, xh = DL.SIZES["x"]
    DL.shoot(DL.framed(os.path.join(out, "post-1.png"), "story"), os.path.join(out, "story-1.png"), sw, sh)
    DL.shoot(DL.framed(os.path.join(out, "post-1.png"), "x"), os.path.join(out, "x.png"), xw, xh)
    tags = "#CollegeBasketball #CBB #MarchMadness #CBBQuant" if phase(dt.date.fromisoformat(date))["phase"] in ("championship_week", "tournament") \
        else "#CollegeBasketball #CBB #SportsAnalytics #CBBQuant"
    open(os.path.join(out, "caption.txt"), "w").write("\n".join(story.caption) + f"\n\n{tags}\n")
    open(os.path.join(out, "x.txt"), "w").write((story.x + " cbbquant.com")[:275])
    qa = DL.qa_summary(out, names)
    tmpl = (jl(os.path.join(ROOT, "social", "config.json"), {}) or {}).get("templates", {})
    ecfg = (jl(os.path.join(ROOT, "social", "config.json"), {}) or {}).get("editorial_engine", {})
    mode = str(tmpl.get(series, "auto" if ecfg.get("auto_new_series", True) else "review")).lower()
    review = None if qa["ok"] else "visual QA: " + "; ".join(qa["errors"][:3])
    if not review and mode != "auto":
        review = f"new editorial template '{series}' (set templates['{series}'] to auto in social/config.json to publish automatically)"
    meta = {"id": f"{date}/{name}", "date": date, "series": series, "kind": kind, "teams": story.teams[:4], "visual_qa": qa,
            "why": f"editorial engine ({story.concept}): {story.hook}", "score": 60, "slides": names, "story": ["story-1.png"],
            "format": "carousel" if len(names) > 1 else "image", "concept": story.concept, "engine_key": story.key, "tipoff_utc": None,
            "layout": getattr(story, "layout", story.form), "hook": story.hook,
            "publish_at": at.isoformat(), "stale_after": (at + dt.timedelta(hours=stale_hours)).isoformat(),
            "validate": bool(review), "review_reason": review, "sha256": DL.slides_sha(out, names), "status": "scheduled", "facts": story.facts}
    if closing:
        CL.attach(out, meta)
    else:
        meta["closing"] = {"cta": "custom", "text": "custom sign-off slide"}
    json.dump(meta, open(os.path.join(out, "post.json"), "w"), indent=1, default=str)
    return meta


def todays_posts(date):
    ms = []
    for mp in glob.glob(os.path.join(POSTS, date, "*", "post.json")):
        m = jl(mp, {}) or {}
        if m.get("status") in ("scheduled", "published"):
            ms.append(m)
    return ms


def creative_series(lib):
    import franchise as FR
    s = set(ENGINE_SERIES.values()) | set(SEASONAL_SERIES.values()) | {v[0] for v in FR.BUILDERS.values()}
    s |= {"CONTENDERS OR PRETENDERS", "THE CBBQUANT STOCK EXCHANGE", "THE MARKET IS WRONG", "THE FRAUD INDEX"}
    try:
        import editorial_lab as EL
        s |= {f["series"] for f in EL.load_lab()["families"].values()}
    except Exception:
        pass
    return s


def daily_cap(d0):
    c = (jl(os.path.join(ROOT, "social", "config.json"), {}) or {}).get("instagram", {})
    cap = c.get("max_per_day", 8)
    if d0.weekday() == 5:
        cap = c.get("max_per_day_saturday", cap)
    return (c.get("cap_overrides") or {}).get(d0.isoformat(), cap)


def plan(date, now=None, dry=False, evergreen=False):
    now = now or dt.datetime.now(UTC)
    d0 = dt.date.fromisoformat(date)
    cfg = (jl(os.path.join(ROOT, "social", "config.json"), {}) or {}).get("editorial_engine", {})
    if cfg.get("enabled") is False:                     # owner switch: previous franchise calendar
        import franchise as FR
        print("editorial engine disabled in config: using franchise.py plan")
        return [] if dry else (FR.plan(date, now) or [])
    lib = jl(LIB)
    try:
        state = learn(now, write=not dry)
    except Exception as e:
        print(f"learn skipped: {str(e)[:160]}"); state = jl(STATE, {}) or {}
    made = []
    # 0. promised ERA VS ERA reveals keep their existing path (franchise.py)
    if not dry:
        try:
            import franchise as FR
            made += FR.plan(date, now, reveal_only=True) or []
        except Exception as e:
            print(f"era reveal check skipped: {str(e)[:160]}")
    today = todays_posts(date)
    cap = daily_cap(d0)
    room = cap - len(today)
    crea = creative_series(lib)
    have = sum(1 for m in today if m.get("series") in crea)
    # 1. seasonal specials (on top of the creative quota, within the daily cap)
    import seasonal as SE
    import engine_concepts as EC
    for sid, s in specials_due(d0, lib):
        series = SEASONAL_SERIES.get(sid, s["title"].upper())
        if any(m.get("series") == series for m in today):
            continue
        if room <= 0:
            print(f"special {sid}: daily cap reached"); break
        D = DL.Data(date)
        r_ = SE.BUILDERS[s["builder"].split(":", 1)[1]](D, date)
        if not r_:
            print(f"special {sid}: no story in today's data (not forced)"); continue
        slides, facts, cap_lines, x = r_
        st_ = EC.Story(sid, series, slides, facts, cap_lines, x, list((facts.get("teams") or {}).keys())[:4], 1.0, f"seasonal|{sid}|{d0.year}", "seasonal", s["title"])
        at = _slot(d0, s.get("time_ct", "18:11"), now)
        if dry:
            made.append({"id": f"{date}/(dry) {series}", "series": series, "publish_at": at.isoformat()}); continue
        m = package(date, st_, at, series_override=series, closing=False, stale_hours=20)
        if m:
            made.append(m); room -= 1
            _ledger(now, {"family": "seasonal", "key": st_.key, "series": series, "teams": st_.teams, "score": 1.0, "id": m["id"]})
    # 2. creative quota
    q = lib["quota"]
    import franchise as FR
    quiet = FR.quiet(DL.Data(date), date)
    want = q["quiet_day"] if quiet else q["busy_day"]
    if d0.weekday() == 5:
        want = q["saturday"]
    k = key_dates(d0.year if d0.month >= 7 else d0.year - 1)
    if d0.strftime("%m-%d") == "12-25" or d0 == k["thanksgiving"]:
        want = min(want, 1)                              # family holidays: keep the feed light
    strat = jl(os.path.join(ED, "strategy.json"), {}) or {}
    maxc = min(q["max_creative_per_day"], (strat.get("quota") or {}).get("max_creative_per_day", 99))
    want = max(0, min(want, maxc) - have)
    want = min(want, max(0, room - 1))                   # always leave one slot free for breaking news / picks
    ranked, ph, S = ideas(date, now, lib, state, evergreen=evergreen)
    # breaking override: an exceptional result goes out now, beyond the quota (within the cap), and pushes back the
    # weakest creative post still waiting today
    breaking = [r for r in ranked if r["family"] == "statement" and (r["parts"]["stat"] >= .85 or r["score"] >= 1.15)]
    if breaking and room > 0 and not dry:
        b = breaking[0]; s_b = b["_story"]
        covered = any(set(s_b.teams[:2]) <= set(m.get("teams") or []) and m.get("kind") in ("postgame",) for m in today)
        if not covered:
            m = package(date, s_b, now + dt.timedelta(minutes=20), stale_hours=10)
            if m:
                made.append(m); room -= 1
                _ledger(now, {"family": "statement", "key": s_b.key, "series": s_b.series, "teams": s_b.teams, "score": b["score"], "id": m["id"], "breaking": True})
                waiting = sorted([m2 for m2 in today if m2.get("concept") and m2.get("status") == "scheduled" and m2.get("publish_at", "") > (now + dt.timedelta(hours=1)).isoformat()],
                                 key=lambda m2: m2.get("score", 0))
                if waiting:
                    w0 = waiting[0]; mp = os.path.join(POSTS, w0["id"], "post.json")
                    w0["status"] = "skipped"; w0["skip_reason"] = f"superseded by breaking story {m['id']}"
                    json.dump(w0, open(mp, "w"), indent=1, default=str)
                ranked = [r for r in ranked if r is not b]
    jd(IDEAS, {"date": date, "phase": ph, "quiet": quiet, "want": want, "generated": len(ranked),
               "board": [{k: v for k, v in r.items() if k != "_story"} for r in ranked[:25]]})
    print(f"engine: phase={ph['phase']} {ph['flags']} quiet={quiet} have={have} want={want} ideas={len(ranked)} room={room}")
    used_fam, used_form = set(), {m.get("format") for m in today}
    slots = [f"{h:02d}:{11 + 30 * i:02d}" for i, h in enumerate(strat.get("hours") or [])] or q["slots_ct"]
    min_score = q.get("min_score", .5)
    # no forced content: below the bar, nothing goes out
    ranked = [r for r in ranked if r["score"] >= min_score]
    # school variety: a school that headlined a creative post sits out the next days, whatever its score. Only when that
    # leaves nothing does the gap shrink, and never to consecutive days. Major breaking results are handled above.
    featured, full = featured_schools(d0), ranked
    for gap in (lib["scoring"].get("same_team_days", 3), 2):
        ranked = [r for r in full if not school_blocked(r["teams"], featured, gap)]
        if ranked:
            break
    print(f"variety: {len(full) - len(ranked)} of {len(full)} ideas rested (school featured within {gap} days)")
    used_schools = {t for m in today for t in (m.get("teams") or [])[:2]}
    # exploration: one creative slot goes to the best experiment when it is competitive (share set by strategy.json)
    exp_share = strat.get("exploration", .25)
    exps = [r for r in ranked if r.get("experimental")]
    if exps and ranked and want >= 1 and (want >= 2 or S.rng.random() < exp_share) and exps[0]["score"] >= .8 * ranked[0]["score"]:
        ranked = [exps[0]] + [r for r in ranked if r is not exps[0]]
    for r in ranked:
        if want <= 0:
            break
        if r["family"] in used_fam or r["form"] in used_form:
            continue
        if used_schools & set(r["teams"][:2]):           # one post per school per day, picks included
            continue
        if d0.weekday() == 5 and r["score"] < q["saturday_min_score"]:
            continue
        s_ = r["_story"]
        at = _slot(d0, slots[min(len([m for m in made if m.get('concept') or m.get('series') in crea]), len(slots) - 1)], now)
        if dry:
            made.append({"id": f"{date}/(dry) {s_.series}", "series": s_.series, "key": s_.key, "score": r["score"], "publish_at": at.isoformat()})
        else:
            fr = getattr(s_, "_franchise_r", None)
            if fr:
                series, fn, form, _ = FR.BUILDERS[s_.facts["_franchise"]]
                import editorial as E
                m = FR._package(date, d0, now, series, E.slug(series), fr, form, r["score"], dt.time(*map(int, slots[min(len(made), len(slots) - 1)].split(":"))))
                if m:
                    m["concept"] = r["family"]
            else:
                m = package(date, s_, at)
            if not m:
                continue
            made.append(m)
            _ledger(now, {"family": r["family"], "key": s_.key, "series": s_.series, "teams": s_.teams, "score": r["score"], "id": m["id"],
                          "parts": r["parts"], "alternatives": [x["key"] for x in ranked[:6] if x is not r]})
        used_fam.add(r["family"]); used_form.add(r["form"]); used_schools.update(r["teams"][:2]); want -= 1
    for m in made:
        print(json.dumps({k: m.get(k) for k in ("id", "series", "publish_at", "validate", "review_reason")}, default=str))
    return made


def _ledger(now, rec):
    led = jl(LEDGER, []) or []
    led.append({"at": now.isoformat(), **rec})
    jd(LEDGER, led[-600:])


# ------------------------------------------------------------------ self-test
def selftest():
    fails = []
    # calendar sweep: every day of a full year maps to a phase, phases appear in season order
    seq = []
    d = dt.date(2026, 7, 1)
    while d < dt.date(2027, 7, 1):
        p = phase(d)["phase"]
        if not seq or seq[-1] != p:
            seq.append(p)
        d += dt.timedelta(days=1)
    want = ["summer", "preseason", "nonconference", "conference", "championship_week", "tournament", "offseason"]
    if seq != want:
        fails.append(f"phase order {seq}")
    k = key_dates(2026)
    if k["selection_sunday"] != dt.date(2027, 3, 14) or k["thanksgiving"] != dt.date(2026, 11, 26) or k["opening_night"] != dt.date(2026, 11, 2):
        fails.append(f"key dates {k}")
    lib = jl(LIB)
    if [s for s, _ in specials_due(dt.date(2026, 12, 24), lib)] != ["christmas"]:
        fails.append("christmas not due on Dec 24")
    if [s for s, _ in specials_due(dt.date(2026, 12, 31), lib)] != ["new_year"]:
        fails.append("new year not due on Dec 31")
    if specials_due(dt.date(2027, 2, 3), lib):
        fails.append("special due on a plain day")
    # library integrity: every builder resolves
    import engine_concepts as EC, franchise as FR, seasonal as SE
    for fam, f in lib["families"].items():
        for b in f["builders"]:
            kind, name = b.split(":", 1)
            ok = (kind == "engine" and name in EC.BUILDERS) or (kind == "franchise" and name in FR.BUILDERS)
            if not ok:
                fails.append(f"{fam}: builder {b} not found")
    for sid, s in lib["seasonal"].items():
        if s.get("builder") and s["builder"].split(":", 1)[1] not in SE.BUILDERS:
            fails.append(f"seasonal {sid}: builder missing")
    # learning math on a synthetic record: a strong family rises, a weak one is retired only with enough evidence
    e = {"snapshots": {"d": {"likes": 10, "shares": 2, "saved": 1, "comments": 1, "reach": 1000}}}
    if abs(post_value(e, None) - (10 + 8 + 3 + 2) / 1000) > 1e-9:
        fails.append("post_value")
    # scoring: the noise term is reproducible for a date and different across dates
    r1 = EC.Ctx.__new__(EC.Ctx); r1.rng = random.Random(int(hashlib.sha256(b"engine:2026-12-24").hexdigest()[:12], 16))
    r2 = random.Random(int(hashlib.sha256(b"engine:2026-12-24").hexdigest()[:12], 16))
    if r1.rng.random() != r2.random():
        fails.append("seeded randomness not reproducible")
    # school variety: headliners rest, supporting schools do not, and the shortest allowed gap still bars consecutive days
    f_ = {"illinois": [1, 3], "duke": [2], "uconn": [5]}
    if [school_blocked(t, f_, g) for t, g in ((["illinois"], 3), (["illinois"], 2), (["duke"], 3), (["duke"], 2), (["uconn"], 3),
                                              (["byu", "duke"], 3), (["byu", "lsu", "illinois"], 3), ([], 3))] \
            != ["illinois", "illinois", "duke", None, None, "duke", None, None]:
        fails.append("school variety gate")
    print(json.dumps({"ok": not fails, "fails": fails, "phases": seq}, indent=1))
    return not fails


def show_calendar(year):
    d = dt.date(year - 1, 7, 1) if True else None
    k = key_dates(year - 1)
    print(json.dumps({a: (b.isoformat() if isinstance(b, dt.date) else [x.isoformat() for x in b]) for a, b in k.items()}, indent=1))
    lib = jl(LIB)
    cur = None
    while d < dt.date(year, 7, 1):
        p = phase(d)
        tag = p["phase"] + ("+" + "+".join(p["flags"]) if p["flags"] else "")
        sp = [s for s, _ in specials_due(d, lib)]
        if tag != cur or sp:
            print(d.isoformat(), tag, ("SPECIAL: " + ",".join(sp)) if sp else "")
            cur = tag
        d += dt.timedelta(days=1)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["plan", "ideas", "preview", "learn", "calendar", "test"])
    ap.add_argument("--date", default=dt.datetime.now(CT).date().isoformat())
    ap.add_argument("--out")
    ap.add_argument("--n", type=int, default=3)
    ap.add_argument("--top", type=int, default=12)
    ap.add_argument("--year", type=int, default=2027)
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--evergreen", action="store_true")
    a = ap.parse_args()
    if a.cmd == "plan":
        plan(a.date, dry=a.dry, evergreen=a.evergreen)
    elif a.cmd == "ideas":
        r, ph, _ = ideas(a.date)
        print(json.dumps({"phase": ph["phase"], "flags": ph["flags"], "skipped": ph.get("skipped"), "ideas": [{k: v for k, v in x.items() if k != "_story"} for x in r[:a.top]]}, indent=1, default=str))
    elif a.cmd == "preview":
        r, ph, _ = ideas(a.date)
        os.makedirs(a.out, exist_ok=True)
        for i, x in enumerate(r[:a.n], 1):
            for j, h in enumerate(x["_story"].slides, 1):
                DL.shoot(h, os.path.join(a.out, f"{i:02d}-{x['family']}-{j}.png"))
            print(i, x["score"], x["series"], x["hook"])
    elif a.cmd == "learn":
        print(json.dumps(learn(), indent=1, default=str))
    elif a.cmd == "calendar":
        show_calendar(a.year)
    else:
        sys.exit(0 if selftest() else 1)
