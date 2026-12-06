"""CBBQuant editorial franchises: analytical series with their own visual identity.

Each franchise answers one question with a finding (never just a chart of available data), is computed from the
current model file (data.json) and frozen signals, and is rendered in its own look on the shared CBBQuant frame.

    python3 social/player-index/franchise.py render --date D [--only valuation,luck,...] [--out DIR]
    python3 social/player-index/franchise.py plan   --date D      # package the franchise the calendar picks for today

Franchises (validated definitions, see docs in each builder):
  VALUATION GAP      TAR rank vs AP rank: where the numbers and the poll disagree most (both directions)
  THE LUCK FACTOR    results propped up / held down by shooting variance the model expects to fade
  CONTENDER INDEX    teams top-25 nationally in BOTH adjusted offense and adjusted defense (the balance profile)
  RESUME VS REALITY  record vs. underlying quality: who has won more (or less) than their play suggests
  BEHIND THE RANKING one team, four factors on each end vs. the D-I average: why TAR rates them where it does
"""
import argparse, datetime as dt, json, math, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import concepts as C
import daily as DL

ROOT = DL.ROOT
OR = C.ORANGE

# ------------------------------------------------------------------ identities
STYLE = {
    "VALUATION GAP": {"accent": "#a78bfa", "motif": "lines", "kicker": "WHERE TAR AND THE POLL DISAGREE"},
    "THE LUCK FACTOR": {"accent": "#22d3ee", "motif": "dots", "kicker": "RESULTS VS. WHAT'S SUSTAINABLE"},
    "CONTENDER INDEX": {"accent": "#f5c542", "motif": "bars", "kicker": "BUILT ON BOTH ENDS"},
    "RESUME VS REALITY": {"accent": "#2dd4bf", "motif": "split", "kicker": "RECORD VS. UNDERLYING QUALITY"},
    "BEHIND THE RANKING": {"accent": "#60a5fa", "motif": "grid", "kicker": "WHY TAR RATES THEM HERE"},
    "RIVALRY FILES": {"accent": "#d9b77a", "motif": "archive", "kicker": "THE HISTORY BETWEEN THEM"},
}


def motif(kind, col):
    if kind == "lines":
        return (f'<div style="position:absolute;inset:0;background:repeating-linear-gradient(115deg,{C._rgba(col, .07)} 0 2px,transparent 2px 26px)"></div>')
    if kind == "dots":
        return (f'<div style="position:absolute;inset:0;background-image:radial-gradient({C._rgba(col, .16)} 1.6px,transparent 1.8px);background-size:28px 28px;'
                f'mask-image:linear-gradient(180deg,#000,transparent 70%);-webkit-mask-image:linear-gradient(180deg,#000,transparent 70%)"></div>')
    if kind == "bars":
        return (f'<div style="position:absolute;left:0;right:0;top:0;height:12px;background:linear-gradient(90deg,{col},#fff3c4,{col})"></div>'
                f'<div style="position:absolute;inset:0;background:radial-gradient(80% 50% at 50% 0%,{C._rgba(col, .20)},transparent 70%)"></div>')
    if kind == "split":
        return (f'<div style="position:absolute;inset:0;background:linear-gradient(90deg,{C._rgba(col, .12)} 0 50%,{C._rgba("#fb7185", .10)} 50% 100%)"></div>')
    if kind == "grid":
        return (f'<div style="position:absolute;inset:0;background-image:linear-gradient({C._rgba(col, .08)} 1px,transparent 1px),'
                f'linear-gradient(90deg,{C._rgba(col, .08)} 1px,transparent 1px);background-size:54px 54px"></div>')
    if kind == "archive":
        return ('<div style="position:absolute;inset:0;background:radial-gradient(90% 70% at 50% 30%,#3a2c1a,#120d07 80%)"></div>'
                '<div style="position:absolute;inset:0;background-image:radial-gradient(rgba(255,240,210,.05) 1px,transparent 1.2px);background-size:5px 5px"></div>'
                '<div style="position:absolute;inset:26px;border:2px solid rgba(217,183,122,.35);border-radius:6px"></div>')
    return ""


def shell(series, title, sub, body, label, w=1080, h=1350):
    st = STYLE[series]
    col = st["accent"]
    q = C.b64(os.path.join(ROOT, "assets", "q-192.png"), "image/png")
    head = (f'<div style="position:absolute;left:56px;right:56px;top:118px">'
            f'<div style="font-family:DMSans;font-weight:800;font-size:19px;letter-spacing:6px;color:{col}">{C.esc(series)}</div>'
            f'<div style="font-family:Anton;font-size:{min(108, C.fit(title, 968, k=.45))}px;line-height:.95;color:#fff;margin-top:12px">{C.esc(title)}</div>'
            f'<div style="font-family:DMSans;font-weight:600;font-size:24px;color:#c9ccd0;margin-top:14px;line-height:1.3">{C.esc(sub)}</div></div>')
    page = (motif(st["motif"], col) + f'<div class="brand"><img src="{q}"><span>CBB<i>QUANT</i></span></div>' + head + body +
            f'<div class="foot"><div class="u">CBBQUANT<i>.COM</i></div><div class="d">{C.esc(label.upper())}</div></div>')
    import coverage as CV
    return C.page(page, CV.CSS, "#08090c", w, h)


def tm(D, tid):
    return D.team(tid)


def logo(D, tid, s):
    return DL.logo_box(tid, D, s, s, "#0d0f13")


def rank_of(vals, reverse=True):
    order = sorted(vals.items(), key=lambda kv: kv[1], reverse=reverse)
    return {k: i + 1 for i, (k, _) in enumerate(order)}


# ------------------------------------------------------------------ data helpers
def teams(D):
    return {t["id"]: t for t in D.d["teams"]}


def adj_ranks(D):
    T = teams(D)
    return rank_of({k: t["adjO"] for k, t in T.items()}), rank_of({k: t["adjD"] for k, t in T.items()}, reverse=False)


def luck_scores(date):
    try:
        S = json.load(open(os.path.join(ROOT, "data", "signals", f"{date}.json")))["teams"]
        return {k: v["score"] for k, v in S.items()}, S
    except Exception:
        return {}, {}


# ------------------------------------------------------------------ builders: each returns (finding, html, facts) or None
def valuation_gap(D, label, date):
    """AP top 25 vs TAR. Overvalued: AP rank much better than TAR rank. Undervalued: TAR top 25, unranked or far
    lower in the poll (unranked counted as AP 30). Finding requires a gap of 15+ spots on each side."""
    T, ap = teams(D), DL._ap()
    rows = []
    for tid, t in T.items():
        r, a = t.get("rank0"), ap.get(tid)
        if not r or (r > 25 and not a):
            continue
        rows.append((tid, a or 30, r, (a or 30) - r))       # positive = TAR likes them more than the poll
    over = sorted([x for x in rows if x[1] <= 25 and x[3] <= -15], key=lambda x: x[3])[:4]
    under = sorted([x for x in rows if x[2] <= 25 and x[3] >= 15], key=lambda x: -x[3])[:4]
    if len(over) < 2 or len(under) < 2:
        return None
    col = STYLE["VALUATION GAP"]["accent"]
    def row(x, y, good):
        tid, a, r, g = x
        c2 = "#4ade80" if good else "#fb7185"
        apl = f"AP {a}" if a <= 25 else "UNRANKED"
        return (f'<div style="position:absolute;left:56px;right:56px;top:{y}px;height:88px;display:flex;align-items:center;gap:22px;'
                f'border-bottom:1px solid rgba(255,255,255,.08)">{logo(D, tid, 76)}'
                f'<div style="flex:1;font-family:Anton;font-size:40px;color:#fff">{C.esc(tm(D, tid)["name"].upper())}</div>'
                f'<div style="width:150px;text-align:right;font-family:DMSans;font-weight:800;font-size:20px;color:#c9ccd0">{apl}</div>'
                f'<div style="width:40px;text-align:center;font-family:Anton;font-size:30px;color:{c2}">→</div>'
                f'<div style="width:150px;font-family:Anton;font-size:40px;color:{c2}">TAR {r}</div></div>')
    body = (f'<div style="position:absolute;left:56px;top:372px;font-family:DMSans;font-weight:800;font-size:20px;letter-spacing:5px;color:#4ade80">UNDERVALUED</div>'
            + "".join(row(x, 404 + i * 90, True) for i, x in enumerate(under)) +
            f'<div style="position:absolute;left:56px;top:{420 + len(under) * 90}px;font-family:DMSans;font-weight:800;font-size:20px;letter-spacing:5px;color:#fb7185">OVERVALUED</div>'
            + "".join(row(x, 452 + len(under) * 90 + i * 90, False) for i, x in enumerate(over)))
    top_u, top_o = under[0], over[0]
    title = "THE VALUATION GAP"
    sub = f"{tm(D, top_u[0])['name']} is No. {top_u[2]} in TAR and {'unranked' if top_u[1] > 25 else 'No. ' + str(top_u[1])} in the poll. {tm(D, top_o[0])['name']} is the reverse."
    html = shell("VALUATION GAP", title, sub, body, label)
    facts = {"under": [x[:3] for x in under], "over": [x[:3] for x in over]}
    cap = [f"The Valuation Gap: where TAR and the AP poll disagree most.", "",
           "Undervalued by the poll:"] + [f"• {tm(D, x[0])['name']}: TAR No. {x[2]}, {'unranked' if x[1] > 25 else 'AP No. ' + str(x[1])}" for x in under] + \
          ["", "Rated higher by the poll than by TAR:"] + [f"• {tm(D, x[0])['name']}: AP No. {x[1]}, TAR No. {x[2]}" for x in over] + \
          ["", "Which gap closes first? Tell us below.", "", "Full TAR ratings for all 365 teams: cbbquant.com"]
    return sub, html, facts, cap


def luck_factor(D, label, date):
    """Signal luck score (points per 100 possessions of shooting variance and close-game luck baked into results;
    data/signals). Among TAR top 75, the four most positive (running hot) and four most negative (due)."""
    L, S = luck_scores(date)
    T = teams(D)
    pool = [(k, v) for k, v in L.items() if (T.get(k, {}).get("rank0") or 999) <= 75 and (T[k].get("w", 0) + T[k].get("l", 0)) >= 5]
    if len(pool) < 10:
        return None
    hot = sorted(pool, key=lambda x: -x[1])[:4]
    due = sorted(pool, key=lambda x: x[1])[:4]
    col = STYLE["THE LUCK FACTOR"]["accent"]
    mx = max(abs(v) for _, v in hot + due) or 1
    def bar(tid, v, y):
        w = 380 * abs(v) / mx
        c2 = "#fb923c" if v > 0 else col
        x0 = 540 if v > 0 else 540 - w
        why = max(((S.get(tid) or {}).get("parts") or {}).items(), key=lambda kv: abs(kv[1]), default=("", 0))[0]
        whyl = {"shot": "own shooting", "opp3": "opponents' 3PT%", "oppft": "opponents' FT%", "close": "close games"}.get(why, "")
        return (f'<div style="position:absolute;left:{x0}px;top:{y + 22}px;width:{w}px;height:44px;background:{c2};border-radius:6px;opacity:.9"></div>'
                f'<div style="position:absolute;{"left:56px" if v > 0 else "right:56px"};top:{y}px;width:420px;{"text-align:left" if v > 0 else "text-align:right"};'
                f'display:flex;{"flex-direction:row" if v > 0 else "flex-direction:row-reverse"};align-items:center;gap:14px">'
                f'{logo(D, tid, 64)}<div><div style="font-family:Anton;font-size:32px;color:#fff">{C.esc(tm(D, tid)["name"].upper())}</div>'
                f'<div style="font-family:DMSans;font-weight:700;font-size:17px;color:#c9ccd0">{v:+.1f} · {whyl}</div></div></div>')
    body = (f'<div style="position:absolute;left:539px;top:380px;width:2px;height:820px;background:rgba(255,255,255,.25)"></div>'
            f'<div style="position:absolute;left:56px;top:376px;font-family:DMSans;font-weight:800;font-size:19px;letter-spacing:4px;color:#fb923c">RUNNING HOT</div>'
            f'<div style="position:absolute;right:56px;top:376px;font-family:DMSans;font-weight:800;font-size:19px;letter-spacing:4px;color:{col}">DUE FOR BETTER LUCK</div>'
            + "".join(bar(t, v, 420 + i * 98) for i, (t, v) in enumerate(hot))
            + "".join(bar(t, v, 820 + i * 98) for i, (t, v) in enumerate(due)))
    h0, d0 = hot[0], due[0]
    sub = f"{tm(D, h0[0])['name']}'s results carry {h0[1]:+.1f} points per 100 possessions of variance TAR expects to fade. {tm(D, d0[0])['name']} is owed {abs(d0[1]):.1f}."
    html = shell("THE LUCK FACTOR", "THE LUCK FACTOR", sub, body, label)
    cap = ["The Luck Factor: whose results are running ahead of (or behind) their play.", "",
           "Running hot:"] + [f"• {tm(D, t)['name']} ({v:+.1f})" for t, v in hot] + ["", "Due for better luck:"] + \
          [f"• {tm(D, t)['name']} ({v:+.1f})" for t, v in due] + \
          ["", "Luck score = points per 100 possessions from shooting variance and close games that historically don't hold.",
           "Full breakdown: cbbquant.com"]
    return sub, html, {"hot": hot, "due": due}, cap


def contender_index(D, label, date):
    """Teams ranked top 25 nationally in BOTH adjusted offense and adjusted defense, ordered by TAR."""
    T = teams(D)
    ro, rd = adj_ranks(D)
    c = sorted([k for k in T if ro[k] <= 25 and rd[k] <= 25], key=lambda k: T[k]["rank0"])
    if len(c) < 3:
        return None
    c = c[:8]
    col = STYLE["CONTENDER INDEX"]["accent"]
    def cell(v, good=25):
        a = max(.15, 1 - (v - 1) / good)
        return f'<div style="width:150px;height:66px;display:grid;place-items:center;background:{C._rgba(col, a * .55)};border-radius:8px;font-family:Anton;font-size:30px;color:#fff">{v}</div>'
    hdr = (f'<div style="position:absolute;left:56px;right:56px;top:378px;display:flex;align-items:center;gap:12px;font-family:DMSans;font-weight:800;font-size:16px;letter-spacing:3px;color:#c9ccd0">'
           f'<div style="flex:1">TEAM</div><div style="width:150px;text-align:center">TAR</div><div style="width:150px;text-align:center">OFFENSE</div><div style="width:150px;text-align:center">DEFENSE</div></div>')
    rows = "".join(
        f'<div style="position:absolute;left:56px;right:56px;top:{416 + i * 92}px;display:flex;align-items:center;gap:12px">'
        f'<div style="flex:1;display:flex;align-items:center;gap:16px">{logo(D, k, 64)}<div style="font-family:Anton;font-size:32px;color:#fff">{C.esc(T[k]["name"].upper())}</div></div>'
        f'{cell(T[k]["rank0"])}{cell(ro[k])}{cell(rd[k])}</div>' for i, k in enumerate(c))
    n = len([k for k in T if ro[k] <= 25 and rd[k] <= 25])
    sub = f"Only {n} teams rank top 25 nationally in both adjusted offense and adjusted defense."
    html = shell("CONTENDER INDEX", "THE CONTENDER INDEX", sub, hdr + rows, label)
    cap = ["The Contender Index: teams ranked top 25 nationally on BOTH ends (adjusted for opponent).", ""] + \
          [f"• {T[k]['name']}: TAR No. {T[k]['rank0']}, offense No. {ro[k]}, defense No. {rd[k]}" for k in c] + \
          ["", "Who's missing that you'd put on this list?", "", "Every team's profile: cbbquant.com"]
    return sub, html, {"teams": c}, cap


def resume_vs_reality(D, label, date):
    """Win% vs. TAR rank among teams with 6+ games. 'Record ahead of play': top-25 record by win% with TAR rank 60+;
    'Play ahead of record': TAR top 30 with a win% at or below .600."""
    T = teams(D)
    elig = [k for k, t in T.items() if t.get("w", 0) + t.get("l", 0) >= 6]
    wp = {k: T[k]["w"] / (T[k]["w"] + T[k]["l"]) for k in elig}
    ahead = sorted([k for k in elig if wp[k] >= .8 and T[k]["rank0"] >= 60], key=lambda k: -T[k]["rank0"])[:4]
    behind = sorted([k for k in elig if T[k]["rank0"] <= 30 and wp[k] <= .6], key=lambda k: T[k]["rank0"])[:4]
    if len(ahead) < 2 or len(behind) < 2:
        return None
    def card(k, x, y, good):
        t = T[k]
        c2 = "#2dd4bf" if good else "#fb7185"
        return (f'<div style="position:absolute;left:{x}px;top:{y}px;width:470px;height:180px;background:rgba(8,9,12,.72);border:1px solid {C._rgba(c2, .5)};'
                f'border-radius:16px;display:flex;align-items:center;gap:18px;padding:0 22px">{logo(D, k, 86)}'
                f'<div><div style="font-family:Anton;font-size:34px;color:#fff">{C.esc(t["name"].upper())}</div>'
                f'<div style="font-family:Anton;font-size:46px;color:{c2};margin-top:4px">{t["w"]}-{t["l"]} <span style="font-size:28px;color:#c9ccd0">· TAR {t["rank0"]}</span></div></div></div>')
    body = (f'<div style="position:absolute;left:56px;top:372px;font-family:DMSans;font-weight:800;font-size:19px;letter-spacing:4px;color:#2dd4bf">BETTER THAN THEIR RECORD</div>'
            f'<div style="position:absolute;left:554px;top:372px;font-family:DMSans;font-weight:800;font-size:19px;letter-spacing:4px;color:#fb7185">RECORD AHEAD OF THEIR PLAY</div>'
            + "".join(card(k, 56, 412 + i * 196, True) for i, k in enumerate(behind))
            + "".join(card(k, 554, 412 + i * 196, False) for i, k in enumerate(ahead)))
    b0, a0 = T[behind[0]], T[ahead[0]]
    sub = f"{b0['name']} is {b0['w']}-{b0['l']} and No. {b0['rank0']} in TAR. {a0['name']} is {a0['w']}-{a0['l']} and No. {a0['rank0']}."
    html = shell("RESUME VS REALITY", "RÉSUMÉ VS. REALITY", sub, body, label)
    cap = ["Résumé vs. Reality: records say one thing, the underlying numbers say another.", "",
           "Better than their record:"] + [f"• {T[k]['name']} ({T[k]['w']}-{T[k]['l']}, TAR No. {T[k]['rank0']})" for k in behind] + \
          ["", "Record ahead of their play:"] + [f"• {T[k]['name']} ({T[k]['w']}-{T[k]['l']}, TAR No. {T[k]['rank0']})" for k in ahead] + \
          ["", "Which résumé is lying? cbbquant.com"]
    return sub, html, {"behind": behind, "ahead": ahead}, cap


def behind_the_ranking(D, label, date, tid=None):
    """One team whose TAR and AP rank differ by 15+ (or a top-10 TAR team): offensive and defensive four factors vs. the
    D-I average, sorted by how far each is from average. The largest edges explain the rating."""
    T, ap = teams(D), DL._ap()
    if tid is None:
        cands = sorted([k for k, t in T.items() if t.get("rank0") and t["rank0"] <= 30 and ((ap.get(k) or 30) - t["rank0"]) >= 15],
                       key=lambda k: T[k]["rank0"])
        if not cands:
            return None
        tid = cands[0]
    t = T[tid]
    avg = {k: sum(x[k] for x in T.values()) / len(T) for k in ("eFG", "tov", "orb", "ftr", "dEFG", "dTOV", "dORB", "dFTR")}
    good_high = {"eFG": 1, "tov": -1, "orb": 1, "ftr": 1, "dEFG": -1, "dTOV": 1, "dORB": -1, "dFTR": -1}
    names = {"eFG": "Effective FG%", "tov": "Turnover rate", "orb": "Off. rebound rate", "ftr": "Free-throw rate",
             "dEFG": "Opp. effective FG%", "dTOV": "Forced turnover rate", "dORB": "Opp. off. rebound rate", "dFTR": "Opp. free-throw rate"}
    rows = sorted(((k, t[k], avg[k], (t[k] - avg[k]) * good_high[k]) for k in avg), key=lambda r: -r[3])
    col = STYLE["BEHIND THE RANKING"]["accent"]
    mx = max(abs(r[3]) for r in rows) or 1
    def row(r, y):
        k, v, a, d = r
        w = 300 * abs(d) / mx
        c2 = "#4ade80" if d > 0 else "#fb7185"
        return (f'<div style="position:absolute;left:56px;right:56px;top:{y}px;height:86px;display:flex;align-items:center;border-bottom:1px solid rgba(255,255,255,.07)">'
                f'<div style="width:360px;font-family:DMSans;font-weight:700;font-size:24px;color:#fff">{names[k]}'
                f'<div style="font-size:15px;color:#9aa0a8;margin-top:4px;letter-spacing:2px">{"OFFENSE" if not k.startswith("d") else "DEFENSE"} · D-I AVG {a:.1f}</div></div>'
                f'<div style="width:110px;font-family:Anton;font-size:40px;color:#fff;text-align:right;padding-right:22px">{v:.1f}</div>'
                f'<div style="position:relative;flex:1;height:40px"><div style="position:absolute;left:{150 if d > 0 else 150 - w}px;width:{w}px;top:4px;height:32px;background:{c2};border-radius:5px"></div>'
                f'<div style="position:absolute;left:149px;top:0;width:2px;height:40px;background:rgba(255,255,255,.35)"></div></div></div>')
    body = (f'<div style="position:absolute;right:56px;top:30px">{logo(D, tid, 84)}</div>'
            + "".join(row(r, 392 + i * 92) for i, r in enumerate(rows)))
    best = rows[0]
    a_ = ap.get(tid)
    sub = f"TAR No. {t['rank0']}, {'unranked' if not a_ else 'AP No. ' + str(a_)}. The biggest reason: {names[best[0]].lower()} at {best[1]:.1f} vs. a D-I average of {best[2]:.1f}."
    html = shell("BEHIND THE RANKING", f"WHY TAR LOVES {t['name'].upper()}" if best[3] > 0 else f"BEHIND {t['name'].upper()}", sub, body, label)
    cap = [f"Behind the Ranking: why TAR has {t['name']} at No. {t['rank0']}{'' if a_ else ' while the poll has them unranked'}.", ""] + \
          [f"• {names[k]}: {v:.1f} (D-I avg {a:.1f})" for k, v, a, d in rows[:4]] + \
          ["", f"Is {t['name']} for real? Make your case.", "", "Every team's four factors: cbbquant.com"]
    return sub, html, {"team": tid, "factors": [(k, round(v, 1), round(a, 1)) for k, v, a, d in rows]}, cap


BUILDERS = {"valuation": ("VALUATION GAP", valuation_gap), "luck": ("THE LUCK FACTOR", luck_factor),
            "contender": ("CONTENDER INDEX", contender_index), "resume": ("RESUME VS REALITY", resume_vs_reality),
            "behind": ("BEHIND THE RANKING", behind_the_ranking)}


def render_all(date, only=None, out=None):
    D = DL.Data(date)
    label = dt.date.fromisoformat(date).strftime("%B %-d, %Y")
    out = out or f"/tmp/franchise/{date}"
    os.makedirs(out, exist_ok=True)
    res = {}
    for k, (series, fn) in BUILDERS.items():
        if only and k not in only:
            continue
        r = fn(D, label, date)
        if not r:
            res[k] = {"skipped": "no qualifying finding today"}; continue
        sub, html, facts, cap = r
        p = os.path.join(out, f"{k}.png")
        DL.shoot(html, p)
        q = DL.QA.get(p, {})
        res[k] = {"series": series, "finding": sub, "png": p, "qa": q.get("ok"), "errors": q.get("errors"), "caption": "\n".join(cap)}
    return res



# ------------------------------------------------------------------ editorial calendar
CALENDAR = {0: ["contender", "behind"], 1: ["valuation", "resume"], 2: ["behind", "luck"], 3: ["luck", "valuation"],
            4: ["behind", "contender"], 5: [], 6: ["resume", "valuation", "luck"]}      # Mon=0 ... Sat is the big slate
QUIET_GAMES = 15


def recent_series(days=6):
    try:
        led = json.load(open(os.path.join(ROOT, "social", "posts", "published.json")))
    except Exception:
        return set()
    cut = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)).isoformat()
    return {x.get("series") for x in led if (x.get("published_at") or "") >= cut}


def quiet(D, date):
    try:
        mq = json.load(open(os.path.join(ROOT, "data", "marquee", f"{date}.json")))
        tier1 = sum(1 for g in mq.get("games", []) if g.get("tier") == 1)
    except Exception:
        tier1 = 0
    return len(D.d.get("games", [])) < QUIET_GAMES or tier1 == 0


def plan(date, now=None):
    """Package today's franchise post(s): the weekday's franchise, skipping any used in the last 6 days or with no
    real finding today; a quiet slate gets a second evergreen post instead of filler. Returns package metas."""
    import editorial as ED
    from zoneinfo import ZoneInfo
    CT, UTC = ZoneInfo("America/Chicago"), dt.timezone.utc
    now = now or dt.datetime.now(UTC)
    D = DL.Data(date)
    d0 = dt.date.fromisoformat(date)
    label = d0.strftime("%B %-d, %Y")
    want = 2 if quiet(D, date) else 1
    used = recent_series()
    order = CALENDAR[d0.weekday()] or (["luck", "valuation"] if quiet(D, date) else [])
    try:                                             # learning loop: better-performing franchises first (3+ posts)
        sw = (json.load(open(os.path.join(ROOT, "social", "insights.json"))).get("series") or {})
        pos = {k: i for i, k in enumerate(order)}
        order = sorted(order, key=lambda k: (-(sw.get(BUILDERS[k][0], {}).get("weight", 1.0)) if sw.get(BUILDERS[k][0], {}).get("n", 0) >= 3 else -1.0, pos[k]))
    except Exception:
        pass
    made, slots = [], [dt.time(9, 41), dt.time(20, 11)]
    for key in order:
        if len(made) >= want:
            break
        series, fn = BUILDERS[key]
        if series in used:
            continue
        r = fn(D, label, date)
        if not r:
            continue
        sub, html, facts, cap = r
        name = ED.slug(series)
        out = os.path.join(ROOT, "social", "posts", date, name)
        if os.path.exists(os.path.join(out, "post.json")):
            made.append(json.load(open(os.path.join(out, "post.json")))); continue
        os.makedirs(out, exist_ok=True)
        DL.shoot(html, os.path.join(out, "post-1.png"))
        sw, sh_ = DL.SIZES["story"]; xw, xh = DL.SIZES["x"]
        DL.shoot(DL.framed(os.path.join(out, "post-1.png"), "story"), os.path.join(out, "story-1.png"), sw, sh_)
        DL.shoot(DL.framed(os.path.join(out, "post-1.png"), "x"), os.path.join(out, "x.png"), xw, xh)
        caption = "\n".join(cap) + "\n\n#CollegeBasketball #CBB #SportsAnalytics #CBBQuant\n"
        open(os.path.join(out, "caption.txt"), "w").write(caption)
        open(os.path.join(out, "x.txt"), "w").write(x_copy(series, sub))
        qa = DL.qa_summary(out, ["post-1.png"])
        at = max(dt.datetime.combine(d0, slots[len(made)], CT).astimezone(UTC), now + dt.timedelta(minutes=30))
        meta = {"id": f"{date}/{name}", "date": date, "series": series, "kind": "feature", "teams": [], "visual_qa": qa,
                "why": f"franchise: {sub}", "score": 60, "slides": ["post-1.png"], "story": ["story-1.png"],
                "tipoff_utc": None, "publish_at": at.isoformat(), "stale_after": (at + dt.timedelta(hours=14)).isoformat(),
                "validate": not qa["ok"], "review_reason": None if qa["ok"] else "visual QA: " + "; ".join(qa["errors"][:3]),
                "sha256": DL.slides_sha(out, ["post-1.png"]), "status": "scheduled", "facts": facts}
        json.dump(meta, open(os.path.join(out, "post.json"), "w"), indent=1, default=str)
        made.append(meta)
        print(json.dumps({k: meta[k] for k in ("id", "series", "publish_at", "validate")}))
    return made


def x_copy(series, finding):
    """X is not Instagram: one sharp line, the finding, a link. <= 270 characters."""
    s = f"{finding} {'#CBB' if len(finding) < 230 else ''}\n\n{series.title()} → cbbquant.com"
    return s[:270]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["render", "plan"])
    ap.add_argument("--date", required=True)
    ap.add_argument("--only")
    ap.add_argument("--out")
    x = ap.parse_args()
    if x.cmd == "plan":
        plan(x.date); sys.exit(0)
    r = render_all(x.date, set(x.only.split(",")) if x.only else None, x.out)
    print(json.dumps({k: {kk: vv for kk, vv in v.items() if kk != "caption"} for k, v in r.items()}, indent=1))

