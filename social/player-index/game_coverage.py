#!/usr/bin/env python3
"""Sleeper / fraud coverage: pregame watch posts, postgame verdicts and the SLEEPERS & FRAUDS carousel.

  python3 social/player-index/game_coverage.py sf --date D [--force]            SLEEPERS & FRAUDS (twice a week, data permitting)
  python3 social/player-index/game_coverage.py verdicts --date D [--max 2]      postgame verdict posts for D's finals
  python3 social/player-index/game_coverage.py verdict --date D --game a@b       one verdict post (e.g. a retrospective)

Designs share the house look (black, orange, Anton / DM Sans), green for sleepers and red for frauds. Logos only:
player photos appear only when the approved photo library has one (never generated). Every number on a graphic comes
from the frozen pregame snapshots (data/signals, data/marquee, data/predictions/log.json) or the final box score.
"""
import argparse, datetime as dt, glob, gzip, json, os, re, sys
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import concepts as C
import daily as DL
import signals as SG
import verdicts as V
import marquee as MQ

CT, UTC = ZoneInfo("America/Chicago"), dt.timezone.utc
GREEN, RED, OR = "#2fd27a", "#ff4d4d", C.ORANGE
SERIES_SF = "UNDERVALUED VS OVERVALUED"
WATCH = ("SLEEPER WATCH", "OVERVALUED WATCH")
SHOWN = {"AHEAD OF THE MARKET": "AHEAD OF THE MARKET.", "WE TOLD YOU": "TAR CALLED IT.", "THE MODEL SAW IT COMING": "NOT AN UPSET TO US.",
         "THE NUMBERS DON'T LIE": "THE NUMBERS WERE RIGHT."}
VERDICTS = ("AHEAD OF THE MARKET", "WE TOLD YOU", "THE MODEL SAW IT COMING", "EVERYONE SLEPT ON THEM", "IT'S TIME TO TAKE THEM SERIOUSLY",
            "OVERVALUED WATCH", "THE NUMBERS DON'T LIE")


def cfg():
    try:
        return json.load(open(os.path.join(ROOT, "social", "config.json")))
    except Exception:
        return {}


def template_mode(series):
    """'auto' (approved recurring template) or 'review' (held for the owner). New designs start in review."""
    t = (cfg().get("templates") or {})
    key = "VERDICT" if series in VERDICTS and series not in WATCH else series
    return t.get(key, "review")


def ct(ts):
    return dt.datetime.fromisoformat(ts).astimezone(CT)


def hm(ts):
    return ct(ts).strftime("%-I:%M %p").replace("AM", "A.M.").replace("PM", "P.M.") + " CT"


def E(x):
    """Escape for display, with true minus signs on negative numbers (a hyphen between digits, as in 5-4, stays)."""
    return C.esc(re.sub(r"(?<![\dA-Za-z])-(?=\d)", "\u2212", str(x)))


def apl(r):
    return f"AP NO. {r}" if r else "UNRANKED"


def rec(t):
    return f"{t['w']}-{t['l']}" if t.get("w") is not None else ""


# ------------------------------------------------------------------ shared look
CSS = f"""
.glow{{position:absolute;inset:0}}
.brand{{position:absolute;left:52px;top:46px;display:flex;align-items:center;gap:12px;z-index:5}}
.brand img{{width:44px;height:44px}}
.brand span{{font-family:DMSans;font-weight:800;font-size:20px;letter-spacing:5px;color:#fff}}.brand span i{{font-style:normal;color:{OR}}}
.tag{{position:absolute;right:52px;top:56px;font-family:DMSans;font-weight:800;font-size:17px;letter-spacing:5px;color:#9aa0a8;z-index:5}}
.h1{{font-family:Anton;color:#fff;line-height:.88;text-transform:uppercase}}
.kick{{font-family:DMSans;font-weight:800;letter-spacing:6px;text-transform:uppercase}}
.foot{{position:absolute;left:52px;right:52px;bottom:34px;display:flex;justify-content:space-between;align-items:center;border-top:2px solid {OR};padding-top:18px;z-index:5}}
.foot .u{{font-family:DMSans;font-weight:800;font-size:20px;letter-spacing:2px;color:#fff}}.foot .u i{{font-style:normal;color:{OR}}}
.foot .d{{font-family:DMSans;font-weight:700;font-size:14px;letter-spacing:4px;color:#9aa0a8}}
.lg{{display:inline-grid;place-items:center;flex:none}}
.lg img{{max-width:100%;max-height:100%;object-fit:contain;filter:drop-shadow(0 -1px 0 rgba(255,255,255,.35)) drop-shadow(0 2px 0 rgba(0,0,0,.55)) drop-shadow(0 8px 12px rgba(0,0,0,.5)) contrast(1.05)}}
.lg.rim img{{filter:drop-shadow(0 0 1.2px rgba(240,240,240,.85)) drop-shadow(0 2px 0 rgba(0,0,0,.55)) drop-shadow(0 8px 12px rgba(0,0,0,.5))}}
.mono{{display:grid;place-items:center;font-family:Anton;line-height:1}}
.card{{position:absolute;left:52px;right:52px;background:linear-gradient(90deg,rgba(255,255,255,.055),rgba(255,255,255,.02));border:1px solid rgba(255,255,255,.08);border-left:8px solid var(--c)}}
.card .nm{{font-family:Anton;color:#fff;text-transform:uppercase;line-height:1;white-space:nowrap}}
.card .mt{{font-family:DMSans;font-weight:800;font-size:17px;letter-spacing:3px;color:#c9ccd0;margin-top:10px;white-space:nowrap}}
.card .mt b{{color:var(--c);font-weight:800}}
.card .ex{{font-family:DMSans;font-weight:600;font-size:20px;color:#a9aeb5;line-height:1.35;margin-top:12px}}
.card .sc{{position:absolute;right:30px;top:0;bottom:0;display:flex;flex-direction:column;justify-content:center;align-items:flex-end}}
.card .sc b{{font-family:Anton;font-weight:400;font-size:84px;line-height:.9;color:var(--c)}}
.card .sc span{{font-family:DMSans;font-weight:800;font-size:13px;letter-spacing:3px;color:#8d939b;margin-top:8px}}
.row{{position:absolute;left:52px;right:52px;display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid rgba(255,255,255,.1)}}
.row .k{{font-family:DMSans;font-weight:800;font-size:17px;letter-spacing:4px;color:#9aa0a8;text-transform:uppercase}}
.row .k small{{display:block;font-weight:600;letter-spacing:.3px;font-size:18px;color:#7d838b;text-transform:none;margin-top:8px}}
.row .v{{font-family:Anton;color:#fff;text-align:right;white-space:nowrap;line-height:1}}
.stamp{{display:inline-flex;align-items:center;gap:12px;border:2px solid var(--c);padding:10px 18px;font-family:DMSans;font-weight:800;font-size:17px;letter-spacing:4px;color:var(--c)}}
.stamp i{{width:10px;height:10px;border-radius:50%;background:var(--c);font-style:normal}}
.chk{{position:absolute;left:52px;right:52px;display:flex;gap:26px;align-items:flex-start;border-bottom:1px solid rgba(255,255,255,.1)}}
.chk .ic{{flex:none;width:58px;height:58px;display:grid;place-items:center;font-family:Anton;font-size:40px;color:#08090c}}
.chk .t{{font-family:Anton;font-size:44px;color:#fff;line-height:1.02;text-transform:uppercase}}
.chk .s{{font-family:DMSans;font-weight:600;font-size:21px;color:#a9aeb5;margin-top:8px;line-height:1.3}}
.swipe{{position:absolute;left:0;right:0;display:flex;justify-content:center;align-items:center;gap:16px;font-family:DMSans;font-weight:800;font-size:24px;letter-spacing:6px;color:#fff}}
.swipe svg{{width:44px;height:20px}}
"""


def frame(body, accent=OR, tag="", label="", glow=True, w=1080, h=1350):
    q = C.b64(os.path.join(ROOT, "assets", "q-192.png"), "image/png")
    g = (f'<div class="glow" style="background:radial-gradient(70% 45% at 50% 0%,{C._rgba(accent, .22)},transparent 70%),'
         f'radial-gradient(60% 40% at 50% 100%,{C._rgba(OR, .10)},transparent 70%)"></div>') if glow else ""
    return C.page(f'{g}<div class="brand"><img src="{q}"><span>CBB<i>QUANT</i></span></div>'
                  f'<div class="tag">{C.esc(tag)}</div>{body}'
                  f'<div class="foot"><div class="u">CBBQUANT<i>.COM</i></div><div class="d">{C.esc(label.upper())}</div></div>',
                  CSS, "#08090c", w, h)


def mark(tid, D, size, bg="#0d0f13"):
    """Team logo centred in a size x size box, sized by its visible artwork (shared with every template)."""
    return DL.logo_box(tid, D, size, size, bg)


# ------------------------------------------------------------------ SLEEPERS & FRAUDS
def last_game(tid):
    try:
        r = json.load(open(os.path.join(ROOT, "data", "teams", f"{tid}.json")))["results"]
        return r[-1] if r else None
    except Exception:
        return None


NEG = ("injur", "out for", "ruled out", "will miss", "sidelined", "suspend", "surgery", "torn", "season-ending", "health",
       "procedure", "hospital", "dismiss", "fired", "resign", "transfer portal", "leaves team", "investigation", "arrest")


def news_flag(tid, hours=72):
    """A reason not to feature this team right now: bad news in the wire (injury, health, suspension, coaching) or a
    key player out / missing. Featuring a team the day its star is hurt is how a media account looks out of touch."""
    now = dt.datetime.now(UTC)
    try:
        W = json.load(open(os.path.join(ROOT, "data", "news", "wire.json")))["items"]
    except Exception:
        W = []
    for it in W:
        if tid not in (it.get("teams") or []):
            continue
        try:
            age = (now - dt.datetime.fromisoformat(it["ts"])).total_seconds() / 3600
        except Exception:
            continue
        if age <= hours and any(k in it.get("title", "").lower() for k in NEG):
            return f"news: {it['title'][:80]}"
    try:
        A = json.load(open(os.path.join(ROOT, "data", "availability", "today.json")))["reported"]
    except Exception:
        A = []
    for r in A:
        if r.get("team") != tid:
            continue
        if r.get("kind") == "verified" and r.get("status") in ("OUT", "DOUBTFUL"):
            return f"{r['name']} {r['status'].lower()}"
        m = re.search(r"averages ([\d.]+) min", r.get("note") or "")
        if r.get("status") == "MISSED LAST GAME" and m and float(m.group(1)) >= 25:
            return f"{r['name']} ({m.group(1)} min) missed the last game"
    return None


BRAND = set(MQ.DRAW)
EN = MQ.EN


def credible_sleeper(t, today=None, ledger=None):
    """Don't call a team a sleeper right after it got blown out: the pick has to survive its most recent evidence.
    Out for 7 days after a 15+ point loss, or after one of our sleeper calls on it missed the line by 10+."""
    today = dt.date.fromisoformat(today) if today else dt.datetime.now(CT).date()
    g = last_game(t["id"])
    if g and g.get("pts") is not None:
        d = dt.datetime.fromisoformat(g["date"].replace("Z", "+00:00")).astimezone(CT).date()
        if (today - d).days <= 7 and g["opp_pts"] - g["pts"] >= 15:
            return False, f"lost by {g['opp_pts'] - g['pts']} on {d:%b %-d}"
    for c in (ledger or {}).get("calls", []):
        if c["team"] == t["id"] and c["call"] in ("sleeper", "quiet_contender") and not c["hit"] and c["cover"] <= -10 \
                and (today - dt.date.fromisoformat(c["date"])).days <= 7:
            return False, f"sleeper call missed by {-c['cover']:.1f} on {c['date']}"
    nf = news_flag(t["id"])
    if nf:
        return False, nf
    return True, None


def sf_select(S, last=None, today=None, ledger=None, need_frauds=True):
    """Up to 3 sleepers and 3 frauds that clear the bar, or None when the data doesn't support an edition."""
    T = list(S.values())
    sl = [t for t in T if "sleeper" in t["labels"] and t["rank"] <= 60 and t["score"] <= -3.5 and (t["ap"] is None or t["ap"] >= t["rank"] + 5)]
    for t in list(sl):
        ok, why = credible_sleeper(t, today, ledger)
        if not ok:
            print(f"sleeper skipped: {t['name']} ({why})"); sl.remove(t)
    lw = {}
    for t in sl:                                         # recent wins make the case; brand teams draw the audience
        g = last_game(t["id"]); lw[t["id"]] = bool(g and g.get("pts") is not None and g["pts"] > g["opp_pts"])
    # strength of the case on the numbers (a recent win helps it); engagement orders, exceptional cases protected
    sl = EN.rank(sl, lambda t: -t["score"] - t["rank"] * .02 + (1.5 if lw[t["id"]] else 0), lambda t: [t["id"]])
    fr = [t for t in T if "fraud" in t["labels"] and t["score"] >= 4 and (t["ap"] is not None or t["rank"] <= 60)]
    fr = [t for t in fr if not news_flag(t["id"])]       # no piling on a team dealing with injuries or a health scare
    fr = EN.rank(fr, lambda t: t["score"] + (6 if t["ap"] else 0) + max(0, t["rank"] - (t["ap"] or t["rank"])) * .15, lambda t: [t["id"]])
    sl, fr = sl[:3], fr[:3]
    if len(sl) < 2 or (need_frauds and len(fr) < 2):
        return None, "not enough clear sleepers" + (" and frauds" if need_frauds else "")
    if not need_frauds:
        fr = []
    if last:
        prev = set(last.get("sleepers", []) + last.get("frauds", []))
        new = [t["id"] for t in sl + fr if t["id"] not in prev]
        days = (dt.date.fromisoformat(last["today"]) - dt.date.fromisoformat(last["date"])).days if last.get("today") else 99
        if len(new) < 2 and days < 7:
            return None, f"only {len(new)} new name(s) since the {last['date']} edition"
    return {"sleepers": sl, "frauds": fr}, None


def sf_cover(sel, D, label):
    def strip(ts, c):
        return "".join(f'<div style="width:170px;height:150px;display:grid;place-items:center">{mark(t["id"], D, 132)}</div>' for t in ts)
    body = (f'<div style="position:absolute;left:0;right:0;top:0;height:675px;background:linear-gradient(180deg,{C._rgba(GREEN, .20)},{C._rgba(GREEN, .04)} 85%,transparent)"></div>'
            f'<div style="position:absolute;left:0;right:0;top:675px;bottom:0;background:linear-gradient(0deg,{C._rgba(RED, .20)},{C._rgba(RED, .04)} 85%,transparent)"></div>'
            f'<div style="position:absolute;left:0;right:0;top:672px;height:6px;background:{OR}"></div>'
            f'<div class="kick" style="position:absolute;left:0;right:0;top:150px;text-align:center;font-size:20px;color:{GREEN}">BETTER THAN THEIR RECORD</div>'
            f'<div class="h1" style="position:absolute;left:0;right:0;top:196px;text-align:center;font-size:150px;color:#fff">UNDERVALUED</div>'
            f'<div style="position:absolute;left:0;right:0;top:420px;display:flex;justify-content:center;gap:24px">{strip(sel["sleepers"], GREEN)}</div>'
            f'<div style="position:absolute;left:{540 - 62}px;top:{675 - 62}px;width:124px;height:124px;border-radius:50%;background:#08090c;border:5px solid {OR};display:grid;place-items:center;font-family:Anton;font-size:76px;color:{OR};z-index:3">&amp;</div>'
            f'<div style="position:absolute;left:0;right:0;top:780px;display:flex;justify-content:center;gap:24px">{strip(sel["frauds"], RED)}</div>'
            f'<div class="h1" style="position:absolute;left:0;right:0;top:960px;text-align:center;font-size:150px;color:#fff">OVERVALUED</div>'
            f'<div class="kick" style="position:absolute;left:0;right:0;top:1170px;text-align:center;font-size:20px;color:{RED}">RESULTS AHEAD OF THE NUMBERS</div>')
    return frame(body, OR, "", label, glow=False)


def sf_list(ts, kind, D, label, tag=None):
    c = GREEN if kind == "sleepers" else RED
    title = "UNDERVALUED" if kind == "sleepers" else "OVERVALUED"
    sub = ("Their results undersell them. The luck should turn." if kind == "sleepers"
           else "Their record is propped up by shooting and close games that rarely hold.")
    cards, top = [], 330
    hgt = 268 if len(ts) == 3 else 330
    for t in ts:
        ap = f"<b>{apl(t['ap'])}</b>" if t["ap"] else "UNRANKED"
        why = "<br>".join(E(x) for x in SG.explain(t, 2))
        cards.append(f'<div class="card" style="--c:{c};top:{top}px;height:{hgt}px">'
                     f'<div style="position:absolute;left:26px;top:0;bottom:0;width:170px;display:grid;place-items:center">{mark(t["id"], D, 150)}</div>'
                     f'<div style="position:absolute;left:222px;right:210px;top:{(hgt - 200) // 2 + 4}px">'
                     f'<div class="nm" style="font-size:{C.fit(t["name"], 560, k=.47, cap=66)}px">{C.esc(t["name"])}</div>'
                     f'<div class="mt">{rec(t)} · TAR NO. {t["rank"]} · {ap}</div>'
                     f'<div class="ex">{why}</div></div>'
                     f'<div class="sc"><b>{E(format(t["score"], "+.1f"))}</b><span>LUCK SCORE</span></div></div>')
        top += hgt + 22
    body = (f'<div class="h1" style="position:absolute;left:52px;top:132px;font-size:128px;color:{c}">{title}</div>'
            f'<div style="position:absolute;left:52px;right:52px;top:262px;font-family:DMSans;font-weight:700;font-size:24px;color:#d7d9dc">{C.esc(sub)}</div>'
            + "".join(cards))
    return frame(body, c, tag or SERIES_SF, label)


def strong(r, n=4, pct=.55):
    """A record worth showing on social: enough calls and a winning rate (the full ledger lives on the site)."""
    t = (r or {}).get("hit", 0) + (r or {}).get("miss", 0)
    return t >= n and (r or {}).get("hit", 0) / t >= pct


def track_line(L):
    r = L.get("record") or {}
    s, f = r.get("sleeper") or {}, r.get("fraud") or {}
    if not (strong(s) or strong(f)):
        return None
    return (s if strong(s) else None), (f if strong(f) else None)


def sf_method(D, label, L):
    rs = track_line(L)
    rows = [("LUCK SCORE", "Points per 100 possessions of shooting and close-game luck baked into a team's results"),
            ("BELOW −2.5", "Sleeper: better than its record. Opponents shooting hot, close losses, cold shooting"),
            ("ABOVE +2.5", "Overvalued: worse than its record. Hot shooting, cold opponents, close wins"),
            ("TAR", "True Adjusted Rating: our rating with that luck stripped out")]
    y, out = 300, []
    for k, v in rows:
        col = GREEN if "BELOW" in k else RED if "ABOVE" in k else "#fff"
        val = "\u22122.5" if "BELOW" in k else "+2.5" if "ABOVE" in k else ""
        out.append(f'<div class="row" style="top:{y}px;height:128px"><div class="k" style="max-width:{640 if val else 960}px">{E(k)}<small>{E(v)}</small></div>'
                   f'<div class="v" style="font-size:64px;color:{col}">{val}</div></div>')
        y += 140
    tr = ""
    if rs:
        s, f = rs
        box = lambda r, c, l: (f'<div style="flex:1;border:1px solid rgba(255,255,255,.1);border-top:6px solid {c};padding:22px 26px"><div class="h1" style="font-size:72px">{r.get("hit", 0)}–{r.get("miss", 0)}</div>'
                               f'<div class="kick" style="font-size:15px;color:#9aa0a8;margin-top:10px">{l}</div></div>') if r else ""
        tr = (f'<div class="kick" style="position:absolute;left:52px;top:{y + 40}px;font-size:18px;color:{OR}">OUR TRACK RECORD · GRADED VS. THE MARKET LINE</div>'
              f'<div style="position:absolute;left:52px;right:52px;top:{y + 80}px;display:flex;gap:22px">'
              + box(s, GREEN, "UNDERVALUED CALLS VS. TOP OPPONENTS") + box(f, RED, "OVERVALUED CALLS VS. REAL TESTS") + '</div>'
              f'<div style="position:absolute;left:52px;right:52px;top:{y + 290}px;font-family:DMSans;font-weight:600;font-size:19px;color:#7d838b">Every call is logged before tip. Full ledger at cbbquant.com.</div>')
    else:
        tr = (f'<div style="position:absolute;left:52px;right:52px;top:{y + 50}px;font-family:Anton;font-size:46px;color:#fff;line-height:1.1;text-transform:uppercase">'
              f'Every call is logged before tip <span style="color:{OR}">and graded after the final.</span></div>'
              f'<div style="position:absolute;left:52px;right:52px;top:{y + 170}px;font-family:DMSans;font-weight:700;font-size:21px;color:#c9ccd0">Follow along all season at cbbquant.com.</div>')
    body = (f'<div class="h1" style="position:absolute;left:52px;top:140px;font-size:110px">HOW WE FLAG THEM</div>' + "".join(out) + tr)
    return frame(body, OR, SERIES_SF, label)


def sf_caption(sel, L):
    sl, fr = sel["sleepers"], sel["frauds"]
    def who(t):
        return f"{t['name']} ({rec(t)}, TAR No. {t['rank']}{', AP No. ' + str(t['ap']) if t['ap'] else ''})"
    s0, f0 = sl[0], fr[0]
    lines = [f"Undervalued vs Overvalued. Who the numbers say you're underrating, and whose results are running ahead of their play.", "",
             f"UNDERVALUED: " + "; ".join(who(t) for t in sl), "",
             f"{s0['name']} is the one we keep coming back to. {SG.explain(s0, 1)[0]}. Results like that don't usually last.", "",
             f"OVERVALUED: " + "; ".join(who(t) for t in fr), "",
             f"{f0['name']}: {_lc(SG.explain(f0, 1)[0])}. The record looks better than the team.", ""]
    rs = track_line(L)
    if rs:
        s, f = rs
        parts = ([f"undervalued {s['hit']}-{s['miss']}"] if s else []) + ([f"overvalued {f['hit']}-{f['miss']}"] if f else [])
        lines += [f"Every one of these calls gets graded against the line. So far: {', '.join(parts)}.", ""]
    else:
        lines += ["Every call is logged before tip and graded after the final. Follow along.", ""]
    lines += ["Who did we get wrong? Make your case below.", "", "Full ratings for all 365 teams at cbbquant.com",
              "", "#CollegeBasketball #CBB #MarchMadness #CBBQuant"]
    return "\n".join(lines) + "\n"


# ------------------------------------------------------------------ pregame watch (sleeper / fraud vs. a real test)
def watch_series(mg):
    """SLEEPER WATCH / FRAUD WATCH for a marquee game whose story is a flag, else None (use the regular series)."""
    T = mg["teams"]
    for tid, t in T.items():
        if set(t["labels"]) & {"sleeper", "quiet_contender"} and any(r.startswith(("Sleeper", "Quiet contender")) and t["name"] in r for r in mg["reasons"]):
            ok, why = credible_sleeper(dict(t, id=tid), None, V.ledger(write=False))
            if ok:
                return "SLEEPER WATCH", tid
            print(f"no SLEEPER WATCH on {t['name']}: {why}")
    return None                                       # no fraud content on social (owner, Dec 5 2026): sleepers only


def render_why(c, D, label):
    """Slide 2 of a WATCH post: why the game matters, with the numbers we logged before tip."""
    mg, f = c["mg"], c["focus"]
    T = mg["teams"]; o = next(x for x in T if x != f)
    t, ot = T[f], T[o]
    col = GREEN if c["series"] == "SLEEPER WATCH" else RED
    S = SG.load(c["date"])["teams"]
    home = mg["b"] == f
    m = mg["model"]["m_b"]; wpb = mg["model"]["wp_b"]; vs = mg["market"]["vs_b"]; mwp = mg["market"]["wp_b"]
    my_wp = wpb if home else (1 - wpb if wpb is not None else None)
    mk_wp = mwp if home else (1 - mwp if mwp is not None else None)
    # spreads as written: vs is the home team's line (+5.5 = getting 5.5); m is the home team's projected margin
    my_line = ((-m if home else m) if m is not None else None)
    line = ((vs if home else -vs) if vs is not None else None)
    oap = f"AP No. {ot['ap']}" if ot["ap"] else "unranked"
    rows = [(f"{t['name']} LUCK SCORE", f"{t['score']:+.1f}", col, " · ".join(SG.explain(S[f], 2))),
            ("RANKINGS", f"TAR NO. {t['rank']} · {apl(t['ap'])}", "#fff", f"{ot['name']}: TAR No. {ot['rank']} · {oap}"),
            ("WIN PROBABILITY", f"{my_wp:.0%} · MARKET {mk_wp:.0%}" if my_wp is not None and mk_wp is not None else "—", "#fff", f"Our model vs. the line, for {t['name']}"),
            ("OUR LINE", (f"{t['name'].upper()} {my_line:+.1f}" if my_line is not None else "—"), OR, f"Market: {t['name']} {line:+.1f}" if line is not None else "")]
    y, out = 360, []
    for k, v, cc, s in rows:
        out.append(f'<div class="row" style="top:{y}px;height:150px"><div class="k" style="max-width:520px">{E(k)}<small>{E(s)}</small></div>'
                   f'<div class="v" style="font-size:{min(70, C.fit(v, 460, k=.45))}px;color:{cc}">{E(v)}</div></div>')
        y += 162
    body = (f'<div class="h1" style="position:absolute;left:52px;top:140px;font-size:104px">WHY IT MATTERS</div>'
            f'<div style="position:absolute;left:52px;top:268px"><span class="stamp" style="--c:{col}"><i></i>LOGGED {C.esc(hm(c["logged"]).upper())} · BEFORE TIP</span></div>'
            + "".join(out) +
            f'<div style="position:absolute;left:52px;right:52px;top:{y + 30}px;font-family:DMSans;font-weight:700;font-size:22px;color:#c9ccd0">We grade this call after the final, win or lose.</div>')
    return frame(body, col, c["series"], label)


def watch_caption(c, D):
    mg, f = c["mg"], c["focus"]
    T = mg["teams"]; o = next(x for x in T if x != f)
    t, ot = T[f], T[o]
    S = SG.load(c["date"])["teams"]
    home = mg["b"] == f
    wpb, mwp = mg["model"]["wp_b"], mg["market"]["wp_b"]
    my_wp = (wpb if home else 1 - wpb) if wpb is not None else None
    mk_wp = (mwp if home else 1 - mwp) if mwp is not None else None
    oname = f"No. {ot['ap']} {ot['name']}" if ot["ap"] else ot["name"]
    if c["series"] == "SLEEPER WATCH":
        head = f"Sleeper watch: {t['name']} vs. {oname}" + (f" ({c['time']})." if c.get("time") else ".")
        body = [f"{t['name']} is {t['w']}-{t['l']} and {'unranked' if not t['ap'] else 'No. ' + str(t['ap']) + ' in the AP poll'}. Our numbers say that undersells them: TAR has them No. {t['rank']}."]
        ex = SG.explain(S[f], 2)
        if ex:
            body.append("Why: " + "; ".join(_lc(x) for x in ex) + ".")
    else:
        head = f"Overvalued watch: {t['name']} vs. {oname}" + (f" ({c['time']})." if c.get("time") else ".")
        body = [f"{t['name']} is {'No. ' + str(t['ap']) + ' in the AP poll' if t['ap'] else str(t['w']) + '-' + str(t['l'])}, but TAR has them No. {t['rank']}. Today is a real test."]
    if my_wp is not None and mk_wp is not None:
        body.append(f"Our model gives {t['name']} a {my_wp:.0%} chance. The line implies about {mk_wp:.0%}.")
    lines = [head, ""] + body + ["", "We'll grade this one after the final, win or lose.", "",
             "Who you got?", "", "cbbquant.com", "",
             " ".join(dict.fromkeys([f"#{t['name'].replace(' ', '').replace('.', '').replace(chr(39), '')}", f"#{ot['name'].replace(' ', '').replace('.', '').replace(chr(39), '')}", "#CollegeBasketball", "#CBB", "#CBBQuant"]))]
    return "\n".join(lines) + "\n"


# ------------------------------------------------------------------ postgame verdict
def box(date, a, b):
    """Final box score facts from the archived ESPN game file (top performers per team, biggest leads)."""
    try:
        s = json.load(open(os.path.join(ROOT, "data", "live", "scores.json")))
        g = next(x for x in s["games"] if {x["home"]["id"], x["away"]["id"]} == {a, b} and x["date"][:10] <= date + "T99")
        G = json.load(open(os.path.join(ROOT, "data", "live", "games", f"{g['id']}.json")))
    except Exception:
        return None
    out = {"venue": g.get("venue"), "neutral": g.get("neutral"), "leads": G.get("leads") or {}, "home": g["home"]["id"], "players": {}}
    for tm in G["boxscore"]["players"]:
        tid = g["home"]["id"] if tm["team"]["id"] == g["home"]["eid"] else g["away"]["id"]
        st = tm["statistics"][0]; K = st["labels"]
        rows = [dict(zip(K, x["stats"]), name=x["athlete"]["displayName"], pid=x["athlete"]["id"]) for x in st["athletes"] if x.get("stats")]
        out["players"][tid] = sorted(rows, key=lambda r: -(int(r["PTS"]) + .7 * int(r["AST"]) + .4 * int(r["REB"])))
    return out


def verdict_card(date, game):
    """Everything a verdict post states, assembled from the frozen pregame records + the box score."""
    a, b = game.split("@")
    e = V.log_games().get(f"{date}|{a}|{b}")
    snap = SG.load(date)
    if not e or not e.get("result") or not V.pregame_ok(e, snap):
        return None
    h = V.headline(e, snap)
    if not h:
        return None
    hl, w, l, why = h
    S = snap["teams"]
    sw, sl = V.side(e, w), V.side(e, l)
    L = V.ledger(write=False)
    calls = [x for x in L["calls"] if x["date"] == date and {x["team"], x["opp"]} == {a, b} and x["call"] in ("sleeper", "quiet_contender")]
    logged = max(snap.get("data_time") or snap["logged_at"], e["recorded"])
    posts = V.published_pregame(date, a, b, e["tip"]) if hl in ("WE TOLD YOU", "AHEAD OF THE MARKET") else []
    return {"series": hl, "kind": "verdict", "date": date, "game": game, "teams": [w, l], "winner": w, "loser": l, "why": "; ".join(why),
            "e": e, "W": S[w], "L": S[l], "sw": sw, "sl": sl, "calls": calls, "record": L["record"], "logged": logged,
            "posts": posts, "box": box(date, a, b), "score": 60 + (26 - (S[l]["ap"] or 26)) * 2 + abs(sw["margin"])}


def v_cover(c, D, label):
    W, Lz, sw, sl = c["W"], c["L"], c["sw"], c["sl"]
    hl = SHOWN.get(c["series"], c["series"])
    words = hl.split()
    if len(hl) > 14:                                   # two balanced lines
        best = min(range(1, len(words)), key=lambda i: abs(len(" ".join(words[:i])) - len(" ".join(words[i:]))))
        lines = [" ".join(words[:best]), " ".join(words[best:])]
    else:
        lines = [hl]
    fs = min(C.fit(max(lines, key=len), 980, k=.46), 170)
    col = RED if hl == "OVERVALUED WATCH" else GREEN
    bx = c.get("box") or {}
    where = ("NEUTRAL · " + (bx.get("venue") or "").upper()) if bx.get("neutral") else (bx.get("venue") or "").upper()
    ly = 230 + len(lines) * fs * .9
    wl = f"{'UNRANKED' if not W['ap'] else 'NO. ' + str(W['ap'])} {W['name'].upper()}"
    ll = f"{'NO. ' + str(Lz['ap']) + ' ' if Lz['ap'] else ''}{Lz['name'].upper()}"
    summary = f"{wl} {'BEAT' if sw['margin'] < 15 else 'ROLLED'} {ll} BY {sw['margin']}"
    def side(t, s, x, dim=False):
        return (f'<div style="position:absolute;left:{x}px;top:{ly + 70:.0f}px;width:440px;display:flex;flex-direction:column;align-items:center;opacity:{.55 if dim else 1}">'
                f'{mark(t["id"], D, 250)}'
                f'<div class="h1" style="font-size:190px;margin-top:18px;color:{"#fff" if not dim else "#c9ccd0"}">{s}</div>'
                f'<div class="kick" style="font-size:19px;color:#fff;margin-top:6px">{C.esc(t["name"].upper())}</div>'
                f'<div class="kick" style="font-size:16px;color:#9aa0a8;margin-top:10px">{apl(t["ap"])} · TAR NO. {t["rank"]}</div></div>')
    body = (f'<div class="h1" style="position:absolute;left:0;right:0;top:140px;text-align:center;font-size:{fs}px;color:{col};text-shadow:0 8px 40px {C._rgba(col, .35)}">{"<br>".join(C.esc(x) for x in lines)}</div>'
            + f'<div class="kick" style="position:absolute;left:40px;right:40px;top:{ly:.0f}px;text-align:center;font-size:23px;color:#fff">{E(summary)}</div>'
            + f'<div style="position:absolute;left:{540 - 60}px;top:{ly + 52:.0f}px;width:120px;height:4px;background:{OR}"></div>'
            + side(W, sw["pts"], 60) + side(Lz, sl["pts"], 580, dim=True) +
            f'<div class="kick" style="position:absolute;left:0;right:0;bottom:200px;text-align:center;font-size:19px;color:#c9ccd0">FINAL · {C.esc(where)}</div>'
            f'<div class="swipe" style="bottom:128px">SWIPE FOR THE RECEIPTS <svg viewBox="0 0 44 20"><path d="M0 10h38M30 2l9 8-9 8" fill="none" stroke="{OR}" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round"/></svg></div>')
    return frame(body, col, "", label)


def v_receipts(c, D, label):
    W, Lz, sw, e = c["W"], c["L"], c["sw"], c["e"]
    tip = e["tip"]
    hrs = (dt.datetime.fromisoformat(tip) - dt.datetime.fromisoformat(c["logged"])).total_seconds() / 3600
    rows = []
    for m in c.get("posts") or []:
        pk = (m.get("facts") or {}).get("pick") or {}
        at = m.get("published_at") or m.get("publish_at")
        hb = (dt.datetime.fromisoformat(tip) - dt.datetime.fromisoformat(at)).total_seconds() / 3600
        side_n = (W if pk.get("side") == W["id"] else Lz)["name"]
        val = f"{side_n.upper()} {pk['line']:+.1f}" if pk.get("line") is not None else side_n.upper()
        rows.append(("OUR PREGAME POST", val, GREEN, f"{m['series'].title()} · posted {ct(at).strftime('%-I:%M %p')} CT, {hb:.1f} hrs before tip"))
    for x in c["calls"]:
        t = W if x["team"] == W["id"] else Lz
        if x["call"] in ("sleeper", "quiet_contender"):
            rows.append((f"{t['name']} · SLEEPER FLAG", f"{t['score']:+.1f}", GREEN, " · ".join(SG.explain(t, 2)) or "Better than its results"))
        elif x["call"] == "poll_overrated":
            rows.append((f"{t['name']} · POLL CHECK", f"AP {t['ap']} · TAR {t['rank']}", RED, f"Ranked {t['rank'] - t['ap']} spots higher by the AP than by our model"))
        else:
            rows.append((f"{t['name']} · OVERVALUED FLAG", f"{t['score']:+.1f}", RED, " · ".join(SG.explain(t, 2))))
    if sw["model_wp"] is not None and sw["mkt_wp"] is not None and sw["model_wp"] > sw["mkt_wp"]:
        rows.append(("WIN PROBABILITY", f"{sw['model_wp']:.0%} · MKT {sw['mkt_wp']:.0%}", "#fff", f"We were higher on {W['name']} than the market"))
    if sw["model_m"] is not None and sw["mkt_m"] is not None and sw["model_m"] > sw["mkt_m"]:
        closer = abs(sw["margin"] - sw["mkt_m"]) - abs(sw["margin"] - sw["model_m"])
        rows.append(("OUR LINE", f"{W['name'].upper()} {-sw['model_m']:+.1f}", OR,
                     f"Market: {W['name']} {sw['line']:+.1f}." + (f" We were {closer:.1f} pts closer to the result." if closer > 0 else "")))
    rows = rows[:5]
    y, out = 352, []
    hgt = 146 if len(rows) >= 5 else 160
    for k, v, cc, s in rows:
        out.append(f'<div class="row" style="top:{y}px;height:{hgt}px"><div class="k" style="max-width:520px">{E(k)}<small>{E(s)}</small></div>'
                   f'<div class="v" style="font-size:{min(66, C.fit(v, 440, k=.45))}px;color:{cc}">{E(v)}</div></div>')
        y += hgt + 10
    lg = ct(c["logged"])
    body = (f'<div class="h1" style="position:absolute;left:52px;top:140px;font-size:120px">BEFORE TIP</div>'
            f'<div style="position:absolute;left:52px;top:272px"><span class="stamp" style="--c:{OR}"><i></i>LOGGED {lg.strftime("%b %-d, %-I:%M %p").upper()} CT · {hrs:.0f} HRS BEFORE TIPOFF</span></div>'
            + "".join(out) +
            f'<div style="position:absolute;left:52px;right:52px;top:{y + 34}px;font-family:DMSans;font-weight:700;font-size:21px;color:#c9ccd0;line-height:1.4">'
            f'Every number on this slide was published on cbbquant.com before tipoff. Nothing here was added after the final.</div>')
    return frame(body, OR, c["series"], label)


def v_scorecard(c, D, label):
    W, Lz, sw, sl = c["W"], c["L"], c["sw"], c["sl"]
    items = []
    for x in sorted(c["calls"], key=lambda x: x["team"] != c["winner"]):
        t = W if x["team"] == W["id"] else Lz
        good = x["hit"]
        if x["call"] in ("sleeper", "quiet_contender"):
            ttl = f"{t['name']} is better than {rec(t)}"
            sub = f"Flagged as a sleeper. {'Beat' if good else 'Fell short of'} the market line by {abs(x['cover']):.1f}."
        elif x["call"] == "poll_overrated":
            ttl = f"{t['name']} is not a top-{10 if t['ap'] <= 10 else 25} team"
            sub = f"AP No. {t['ap']}, TAR No. {t['rank']}. {'Lost by ' + str(-V.side(c['e'], t['id'])['margin']) if not x['won'] else 'Won'} as a {abs(x['line']):.1f}-pt {'favorite' if x['line'] < 0 else 'underdog'}."
        else:
            ttl = f"{t['name']}'s record overstates it"
            sub = f"Flagged as overvalued. {'Fell short of' if good else 'Beat'} the market line by {abs(x['cover']):.1f}."
        items.append((good, ttl, sub))
    if sw["model_m"] is not None and sw["mkt_m"] is not None and abs(sw["model_m"] - sw["mkt_m"]) >= 1:
        side_t = W if sw["model_m"] > sw["mkt_m"] else Lz
        s_ = sw if side_t is W else sl
        good = s_["cover"] > 0
        items.append((good, f"{side_t['name']} {s_['line']:+.1f}", f"Our side against the spread. {'Covered' if good else 'Missed'} by {abs(s_['cover']):.1f}."))
    if sw["model_m"] is not None:
        good = sw["model_m"] > 0
        fav = W if sw["model_m"] > 0 else Lz
        items.append((good, f"{'We picked ' + W['name'] + ' to win' if good else 'We had ' + fav['name'] + ' winning'}",
                      f"Projection: {fav['name']} by {abs(sw['model_m']):.1f}. Final: {W['name']} by {sw['margin']}." + ("" if good else " We missed the straight-up call.")))
    items = [x for x in items if x[0]]                    # social shows the calls that landed; the site keeps every call
    y, out = 300, []
    for good, ttl, sub in items[:5]:
        cc = GREEN if good else RED
        out.append(f'<div class="chk" style="top:{y}px;height:150px"><div class="ic" style="background:{cc}">{"✓" if good else "✗"}</div>'
                   f'<div><div class="t" style="font-size:{min(44, C.fit(ttl, 860, k=.45))}px">{E(ttl)}</div><div class="s">{E(sub)}</div></div></div>')
        y += 162
    r = c["record"]
    s, f = r.get("sleeper") or {}, r.get("fraud") or {}
    strip = "".join(f'<div style="flex:1;background:rgba(255,255,255,.04);border-top:5px solid {cc};padding:16px 22px"><span class="h1" style="font-size:52px">{x["hit"]}–{x["miss"]}</span> <span class="kick" style="font-size:14px;color:#9aa0a8;margin-left:10px">{lab}</span></div>'
                    for x, cc, lab in ((s, GREEN, "UNDERVALUED CALLS"), (f, RED, "OVERVALUED CALLS")) if strong(x))
    tail = (f'<div style="position:absolute;left:52px;right:52px;top:{max(y + 26, 1040)}px;display:flex;gap:18px">{strip}</div>'
            f'<div style="position:absolute;left:52px;right:52px;top:{max(y + 26, 1040) + 112}px;font-family:DMSans;font-weight:600;font-size:17px;color:#7d838b">Graded against the market line. Every call is logged before tip at cbbquant.com.</div>') if strip else (
            f'<div style="position:absolute;left:52px;right:52px;top:{y + 40}px;font-family:Anton;font-size:46px;line-height:1.1;color:#fff;text-transform:uppercase">Logged before tip. <span style="color:{GREEN}">Cashed after the final.</span></div>')
    body = (f'<div class="h1" style="position:absolute;left:52px;top:140px;font-size:120px">WHAT WE CALLED</div>' + "".join(out) + tail)
    return frame(body, OR, c["series"], label)


def v_performers(c, D, label):
    bx = c.get("box")
    if not bx or c["winner"] not in bx["players"]:
        return None
    W, Lz = c["W"], c["L"]
    ps = bx["players"][c["winner"]][:3]
    col = GREEN if c["series"] != "OVERVALUED WATCH" else RED
    y, out = 330, []
    for p in ps:
        fg = p["FG"]; pts = p["PTS"]
        line2 = f'{p["FG"]} FG · {p["3PT"]} 3PT · {p["REB"]} REB · {p["AST"]} AST'
        big = [("PTS", pts)] + ([("AST", p["AST"])] if int(p["AST"]) >= 8 else [("REB", p["REB"])] if int(p["REB"]) >= 10 else [])
        nums = "".join(f'<div style="text-align:right;margin-left:26px"><div class="h1" style="font-size:96px;color:{OR if i == 0 else "#fff"}">{v}</div><div class="kick" style="font-size:14px;color:#9aa0a8;margin-top:6px">{k}</div></div>' for i, (k, v) in enumerate(big))
        out.append(f'<div class="card" style="--c:{col};top:{y}px;height:200px">'
                   f'<div style="position:absolute;left:30px;top:44px;right:300px"><div class="nm" style="font-size:{C.fit(p["name"], 640, k=.47, cap=62)}px">{C.esc(p["name"])}</div>'
                   f'<div class="mt" style="margin-top:14px">{C.esc(line2)}</div></div>'
                   f'<div style="position:absolute;right:30px;top:0;bottom:0;display:flex;align-items:center">{nums}</div></div>')
        y += 222
    ld = bx.get("leads") or {}
    wl = ld.get("home") if bx["home"] == c["winner"] else ld.get("away")
    ll = ld.get("away") if bx["home"] == c["winner"] else ld.get("home")
    leadline = f"{W['name']} led by as many as {wl}. {Lz['name']}'s biggest lead: {ll}." if wl is not None and ll is not None else ""
    body = (f'<div style="position:absolute;left:52px;top:140px;display:flex;align-items:center;gap:26px">{mark(c["winner"], D, 120)}<div class="h1" style="font-size:110px">HOW THEY DID IT</div></div>'
            + "".join(out) +
            (f'<div style="position:absolute;left:52px;right:52px;top:{y + 20}px;font-family:Anton;font-size:40px;color:#fff;line-height:1.15;text-transform:uppercase">{C.esc(leadline)}</div>' if leadline else ""))
    return frame(body, col, c["series"], label)


def _lc(x):
    return x[:1].lower() + x[1:] if x and not x[:2].isupper() else x


def v_caption(c):
    W, Lz, sw, sl, e = c["W"], c["L"], c["sw"], c["sl"], c["e"]
    wl = f"{'Unranked ' if not W['ap'] else 'No. ' + str(W['ap']) + ' '}{W['name']}"
    ll = f"{'No. ' + str(Lz['ap']) + ' ' if Lz['ap'] else ''}{Lz['name']}"
    hl = c["series"]
    open_ = {"EVERYONE SLEPT ON THEM": f"Everyone slept on {W['name']}. The numbers didn't.",
             "IT'S TIME TO TAKE THEM SERIOUSLY": f"It's time to take {W['name']} seriously.",
             "OVERVALUED WATCH": f"Overvalued watch: {Lz['name']}.",
             "THE MODEL SAW IT COMING": f"Not an upset to us. TAR had {W['name']} as the favorite before tip.",
             "WE TOLD YOU": f"TAR called it. Our pregame post backed {W['name']}.",
             "AHEAD OF THE MARKET": f"Ahead of the market. TAR backed {W['name']} before tip, the line moved our way, and {W['name']} delivered.",
             "THE NUMBERS DON'T LIE": "The numbers were right."}[hl]
    story = f"{wl} {sw['pts']}, {ll} {sl['pts']}."
    bx = c.get("box") or {}
    ld = bx.get("leads") or {}
    if ld and bx.get("home"):
        wlead = ld.get("home") if bx["home"] == W["id"] else ld.get("away")
        llead = ld.get("away") if bx["home"] == W["id"] else ld.get("home")
        if wlead is not None and llead is not None:
            story += f" {W['name']} led by as many as {wlead}" + (f", and {Lz['name']} never led by more than {llead}." if llead <= 3 else ".")
    lines = [open_, "", story, ""]
    lg = ct(c["logged"]).strftime("%-I:%M %p CT")
    for m in c.get("posts") or []:
        pk = (m.get("facts") or {}).get("pick") or {}
        at = ct(m.get("published_at") or m.get("publish_at")).strftime("%-I:%M %p CT")
        if pk.get("line") is not None:
            lines += [f"We posted it at {at}: {W['name'] if pk.get('side') == W['id'] else Lz['name']} {pk['line']:+.1f}. Check the feed.", ""]
    pre = [f"What we had before tip (logged {lg}):"]
    for x in sorted(c["calls"], key=lambda x: x["team"] != W["id"]):
        t = W if x["team"] == W["id"] else Lz
        if x["call"] in ("sleeper", "quiet_contender"):
            ex = SG.explain(t, 1)
            pre.append(f"- {t['name']} flagged as a sleeper" + (f". {ex[0]}." if ex else ".") + " That kind of luck doesn't last.")
        elif x["call"] == "poll_overrated":
            pre.append(f"- {t['name']} was No. {t['ap']} in the AP poll but just No. {t['rank']} in TAR.")
        else:
            pre.append(f"- {t['name']} flagged as overvalued ({t['score']:+.1f} luck score).")
    if sw["model_wp"] is not None and sw["mkt_wp"] is not None and sw["model_wp"] > sw["mkt_wp"]:
        pre.append(f"- Our model gave {W['name']} a {sw['model_wp']:.0%} shot. The line ({W['name']} {sw['line']:+.1f}) implied about {sw['mkt_wp']:.0%}.")
    lines += pre + [""]
    r = c["record"]; s_, f_ = r.get("sleeper") or {}, r.get("fraud") or {}
    parts = ([f"undervalued {s_['hit']}-{s_['miss']}"] if strong(s_) else []) + ([f"overvalued {f_['hit']}-{f_['miss']}"] if strong(f_) else [])
    if parts:
        lines += [f"Graded against the line all season: {', '.join(parts)}.", ""]
    lines += ["Who's the next team everyone's sleeping on? Drop it below.", "", "cbbquant.com", "",
              " ".join(dict.fromkeys([f"#{W['name'].replace(' ', '').replace('.', '').replace(chr(39), '')}", "#CollegeBasketball", "#CBB", "#CBBQuant"]))]
    return "\n".join(lines) + "\n"


# ------------------------------------------------------------------ packaging (same post format as the editorial planner)
def package(c, D, date, slides_html, caption, kind, publish_at, stale_after, facts=None, name=None):
    import hashlib, shutil
    import closing as CL
    import re
    name = name or re.sub(r"[^a-z0-9]+", "-", (c["series"] + "-" + "-".join(c.get("teams", [])[:2])).lower()).strip("-")
    out = os.path.join(ROOT, "social", "posts", date, name)
    if os.path.exists(os.path.join(out, "post.json")):
        m = json.load(open(os.path.join(out, "post.json")))
        if m.get("status") in ("published", "publishing"):
            print(f"{date}/{name} already published; not re-rendering"); return m
    os.makedirs(out, exist_ok=True)
    for f in glob.glob(os.path.join(out, "*.png")):
        os.remove(f)
    names = []
    for i, hh in enumerate([x for x in slides_html if x], 1):
        n = f"post-{i}.png"; DL.shoot(hh, os.path.join(out, n)); names.append(n)
    sw_, sh_ = DL.SIZES["story"]
    for i, n in enumerate(names, 1):
        DL.shoot(DL.framed(os.path.join(out, n), "story"), os.path.join(out, f"story-{i}.png"), sw_, sh_)
    xw, xh = DL.SIZES["x"]
    DL.shoot(DL.framed(os.path.join(out, names[0]), "x"), os.path.join(out, "x.png"), xw, xh)
    close = CL.select(f"{date}/{name}", c["series"], kind, len(names))
    if close:
        n = f"post-{len(names) + 1}.png"
        DL.shoot(CL.render(close["cta"], "feed", c["series"]), os.path.join(out, n))
        DL.shoot(CL.render(close["cta"], "story", c["series"]), os.path.join(out, f"story-{len(names) + 1}.png"), sw_, sh_)
        names.append(n)
    open(os.path.join(out, "caption.txt"), "w").write(caption)
    try:                                           # Reel version with licensed music (series in config music.reel_series)
        import reel as RL
        if RL.wanted(c["series"]):
            json.dump({"story": [f"story-{i}.png" for i in range(1, len(names) + 1)]}, open(os.path.join(out, "post.json"), "w"))
            RL.make(out)
    except Exception as e:
        print(f"reel skipped: {str(e)[:160]}")
    mode = template_mode(c["series"])
    qa = DL.qa_summary(out, names)                 # automated visual QA: a failing post is held, never published
    if not qa["ok"]:
        c["validate"] = True
    meta = {"id": f"{date}/{name}", "date": date, "series": c["series"], "kind": kind, "teams": c.get("teams"), "visual_qa": qa,
            "focus": c.get("focus"), "why": c.get("why"), "score": round(c.get("score", 0), 1), "slides": names,
            "story": [f"story-{i}.png" for i in range(1, len(names) + 1)], "tipoff_utc": c.get("tipoff_utc"),
            "publish_at": publish_at, "stale_after": stale_after,
            "validate": mode != "auto" or bool(c.get("validate")),
            "review_reason": ("visual QA: " + "; ".join(qa["errors"][:4])) if not qa["ok"] else
                             ("new template: held until the owner approves this design" if mode != "auto" else None),
            "sha256": DL.slides_sha(out, names), "status": "scheduled", "facts": facts or {}, "closing": close,
            "evidence": c.get("evidence")}
    json.dump(meta, open(os.path.join(out, "post.json"), "w"), indent=1)
    print(json.dumps({k: meta[k] for k in ("id", "series", "publish_at", "validate")}))
    return meta


def already_covered(date, teams, kinds=("postgame",)):
    for f in glob.glob(os.path.join(ROOT, "social", "posts", date, "*", "post.json")):
        try:
            m = json.load(open(f))
        except Exception:
            continue
        if set(m.get("teams") or []) == set(teams) and m.get("kind") in kinds:
            return m
    return None


def make_verdict(date, game, publish_at=None, force=False):
    c = verdict_card(date, game)
    if not c:
        print(f"{game}: no verdict (no frozen pregame evidence or no rule applies)"); return None
    if not force and already_covered(date, c["teams"]):
        print(f"{game}: already covered postgame"); return None
    D = DL.Data(date)
    label = dt.date.fromisoformat(date).strftime("%B %-d, %Y")
    sl = [v_cover(c, D, label), v_receipts(c, D, label), v_scorecard(c, D, label), v_performers(c, D, label)]
    now = dt.datetime.now(UTC)
    pa = publish_at or (now + dt.timedelta(minutes=5)).isoformat()
    facts = {"final": {c["winner"]: c["sw"]["pts"], c["loser"]: c["sl"]["pts"]},
             "calls": [{k: x[k] for k in ("key", "call", "hit", "cover", "line")} for x in c["calls"]],
             "logged": c["logged"], "record": c["record"]}
    c["evidence"] = {"signals": f"data/signals/{date}.json", "prediction": f"data/predictions/log.json#{date}|{game.replace('@', '|')}",
                     "flags_logged": SG.load(date).get("data_time"), "prediction_logged": c["e"]["recorded"], "tip": c["e"]["tip"]}
    return package(c, D, date, sl, v_caption(c), "postgame", pa, (dt.datetime.fromisoformat(pa) + dt.timedelta(hours=20)).isoformat(), facts)


def verdicts(date, mx=2):
    """Verdict posts for the day's most relevant finals with a supported headline (marquee games only)."""
    mq = MQ.load(date) or {}
    rel = {g["game"]: g for g in mq.get("games", [])}
    cands = []
    for x in V.today(date):
        if x["headline"] == "OVERVALUED WATCH":
            continue                                       # no fraud content on social
        g = rel.get(x["game"])
        if not g or not (g["tier"] == 1 or g["score"] >= 55):
            continue                                       # only games people care about get a headline
        cands.append((g.get("stat_score", g["score"]), x))
    made = []
    for _, x in EN.rank(cands, lambda z: z[0], lambda z: [z[1]["winner"], z[1]["loser"]]):
        if len(made) >= mx:
            break
        m = make_verdict(date, x["game"])
        if m:
            made.append(m)
    return made


def make_sf(date, force=False):
    snap = SG.load(date) or SG.snapshot(date)
    lastf = os.path.join(ROOT, "data", "verdicts", "sf_last.json")
    last = json.load(open(lastf)) if os.path.exists(lastf) else None
    if last:
        last["today"] = date
    sel, why = sf_select(snap["teams"], None if force else last, date, V.ledger(write=False))
    if not sel:
        print(f"UNDERVALUED VS OVERVALUED skipped: {why}"); return None
    D = DL.Data(date)
    L = V.ledger(write=True)
    label = dt.date.fromisoformat(date).strftime("%B %-d, %Y")
    sl = [sf_cover(sel, D, label), sf_list(sel["sleepers"], "sleepers", D, label), sf_list(sel["frauds"], "frauds", D, label), sf_method(D, label, L)]
    c = {"series": SERIES_SF, "teams": [], "why": "twice-weekly series", "score": 70,
         "evidence": {"signals": f"data/signals/{date}.json", "logged": snap.get("data_time") or snap["logged_at"]}}
    d = dt.date.fromisoformat(date)
    pa = dt.datetime.combine(d, dt.time(11, 47), CT).astimezone(UTC)
    if pa < dt.datetime.now(UTC) + dt.timedelta(minutes=15):
        pa = dt.datetime.now(UTC) + dt.timedelta(minutes=30)
    facts = {"sleepers": [{k: t[k] for k in ("id", "rank", "ap", "score", "w", "l")} for t in sel["sleepers"]],
             "frauds": [{k: t[k] for k in ("id", "rank", "ap", "score", "w", "l")} for t in sel["frauds"]]}
    m = package(c, D, date, sl, sf_caption(sel, L), "feature", pa.isoformat(), (pa + dt.timedelta(hours=10)).isoformat(), facts,
                name=f"undervalued-vs-overvalued-{date}")
    os.makedirs(os.path.dirname(lastf), exist_ok=True)
    json.dump({"date": date, "sleepers": [t["id"] for t in sel["sleepers"]], "frauds": [t["id"] for t in sel["frauds"]]}, open(lastf, "w"))
    return m


def stock_movers(D, date, n=5):
    """Biggest TAR rank risers and fallers over the longest window we have archived (up to 7 days). Brand programs
    lead among comparable moves (engagement ordering); every move is real archived rank vs. today's rank."""
    sys.path.insert(0, os.path.join(ROOT, "social")); import engagement as ENG
    d0 = dt.date.fromisoformat(date)
    snaps = sorted(f for f in glob.glob(os.path.join(ROOT, "data", "rankings", "teams", "20*.json"))
                   if (d0 - dt.date.fromisoformat(os.path.basename(f)[:10])).days >= 1)
    if not snaps:
        return None
    pick = [f for f in snaps if (d0 - dt.date.fromisoformat(os.path.basename(f)[:10])).days <= 7]
    f = (pick or snaps)[0]
    since = dt.date.fromisoformat(os.path.basename(f)[:10])
    S = json.load(open(f)); K = S["keys"]
    old = {r[0]: dict(zip(K, r)) for r in S["rows"]}
    rows = []
    for tid, t in D.teams.items():
        r0, r1 = (old.get(tid) or {}).get("rank"), t.get("rank0")
        if r0 and r1 and min(r0, r1) <= 75:
            rows.append({"id": tid, "name": D.team(tid)["name"], "from": r0, "to": r1, "chg": r0 - r1, "w": t.get("w"), "l": t.get("l")})
    up = ENG.rank([r for r in rows if r["chg"] >= 3], lambda r: r["chg"], lambda r: [r["id"]])[:n]
    dn = ENG.rank([r for r in rows if r["chg"] <= -3], lambda r: -r["chg"], lambda r: [r["id"]])[:n]
    days = (d0 - since).days
    label = "LAST 7 DAYS" if days >= 7 else f"SINCE {since.strftime('%b %-d').upper()}"
    return {"up": up, "down": dn, "since": since.isoformat(), "label": label} if len(up) >= 3 and len(dn) >= 3 else None


def ss_cover(sel, mv, D, label):
    def strip(ids):
        return "".join(f'<div style="width:170px;height:150px;display:grid;place-items:center">{mark(t, D, 132)}</div>' for t in ids)
    body = (f'<div style="position:absolute;left:0;right:0;top:0;height:675px;background:linear-gradient(180deg,{C._rgba(GREEN, .20)},{C._rgba(GREEN, .04)} 85%,transparent)"></div>'
            f'<div style="position:absolute;left:0;right:0;top:675px;bottom:0;background:linear-gradient(0deg,{C._rgba(OR, .20)},{C._rgba(OR, .04)} 85%,transparent)"></div>'
            f'<div style="position:absolute;left:0;right:0;top:672px;height:6px;background:{OR}"></div>'
            f'<div class="kick" style="position:absolute;left:0;right:0;top:150px;text-align:center;font-size:20px;color:{GREEN}">BETTER THAN THEIR RECORD</div>'
            f'<div class="h1" style="position:absolute;left:0;right:0;top:196px;text-align:center;font-size:150px;color:#fff">UNDERVALUED</div>'
            f'<div style="position:absolute;left:0;right:0;top:420px;display:flex;justify-content:center;gap:24px">{strip([t["id"] for t in sel])}</div>'
            f'<div style="position:absolute;left:{540 - 62}px;top:{675 - 62}px;width:124px;height:124px;border-radius:50%;background:#08090c;border:5px solid {OR};display:grid;place-items:center;font-family:Anton;font-size:76px;color:{OR};z-index:3">&amp;</div>'
            f'<div style="position:absolute;left:0;right:0;top:780px;display:flex;justify-content:center;gap:24px">{strip([mv["up"][0]["id"], mv["up"][1]["id"], mv["down"][0]["id"]])}</div>'
            f'<div class="h1" style="position:absolute;left:0;right:0;top:948px;text-align:center;font-size:170px;color:#fff">STOCK REPORT</div>'
            f'<div class="kick" style="position:absolute;left:0;right:0;top:1150px;text-align:center;font-size:20px;color:{OR}">RISERS &amp; FALLERS · {C.esc(mv["label"])}</div>')
    return frame(body, OR, "", label, glow=False)


def ss_stock(mv, D, label):
    def col(rows, up, x):
        c = GREEN if up else RED
        out = (f'<div style="position:absolute;left:{x}px;top:300px;width:466px;border:2px solid {C._rgba(c, .7)};border-radius:18px;'
               f'background:linear-gradient(180deg,{C._rgba(c, .10)},rgba(255,255,255,.02));box-shadow:0 0 30px {C._rgba(c, .15)}">'
               f'<div style="display:flex;align-items:center;justify-content:space-between;padding:22px 26px;border-bottom:1px solid rgba(255,255,255,.12)">'
               f'<div class="h1" style="font-size:52px;color:{c}">{"▲ RISERS" if up else "▼ FALLERS"}</div><div class="kick" style="font-size:14px;color:#9aa0a8">TAR RANK</div></div>')
        for r in rows:
            out += (f'<div style="display:flex;align-items:center;gap:16px;height:142px;padding:0 22px;border-bottom:1px solid rgba(255,255,255,.08)">'
                    f'{mark(r["id"], D, 92)}<div style="flex:1;min-width:0"><div class="h1" style="font-size:{min(40, C.fit(r["name"].upper(), 240, k=.45))}px">{E(r["name"].upper())}</div>'
                    f'<div class="kick" style="font-size:14px;color:#c9ccd0;margin-top:8px">NO. {r["from"]} → NO. {r["to"]}</div></div>'
                    f'<div class="h1" style="font-size:52px;color:{c}">{"+" if up else "−"}{abs(r["chg"])}</div></div>')
        return out + "</div>"
    body = (f'<div class="h1" style="position:absolute;left:52px;top:132px;font-size:118px">STOCK REPORT</div>'
            f'<div class="kick" style="position:absolute;left:56px;top:256px;font-size:18px;color:{OR}">TAR RANK MOVERS · {C.esc(mv["label"])}</div>'
            + col(mv["up"], True, 52) + col(mv["down"], False, 562))
    return frame(body, OR, "SLEEPERS & STOCK REPORT", label)


def ss_method(D, label, L):
    s = (L.get("record") or {}).get("sleeper") or {}
    rows = [("LUCK SCORE", "Points per 100 possessions of shooting and close-game luck baked into a team's results"),
            ("BELOW −2.5", "Sleeper: better than its record. Opponents shooting hot, close losses, cold shooting"),
            ("STOCK REPORT", "Moves in TAR rank, our rating with that luck stripped out, over the window shown"),
            ("TAR", "True Adjusted Rating: points per 100 possessions better than an average D-I team")]
    y, out = 300, []
    for k, v in rows:
        val = "\u22122.5" if "BELOW" in k else ""
        out.append(f'<div class="row" style="top:{y}px;height:128px"><div class="k" style="max-width:{640 if val else 960}px">{E(k)}<small>{E(v)}</small></div>'
                   f'<div class="v" style="font-size:64px;color:{GREEN}">{val}</div></div>')
        y += 140
    tr = (f'<div class="kick" style="position:absolute;left:52px;top:{y + 40}px;font-size:18px;color:{OR}">OUR TRACK RECORD · GRADED VS. THE MARKET LINE</div>'
          f'<div style="position:absolute;left:52px;width:480px;top:{y + 80}px;border:1px solid rgba(255,255,255,.1);border-top:6px solid {GREEN};padding:22px 26px">'
          f'<div class="h1" style="font-size:72px">{s.get("hit", 0)}–{s.get("miss", 0)}</div><div class="kick" style="font-size:15px;color:#9aa0a8;margin-top:10px">SLEEPER CALLS VS. TOP OPPONENTS</div></div>') if strong(s) else (
          f'<div style="position:absolute;left:52px;right:52px;top:{y + 50}px;font-family:Anton;font-size:46px;color:#fff;line-height:1.1;text-transform:uppercase">'
          f'Every call is logged before tip <span style="color:{OR}">and graded after the final.</span></div>')
    body = f'<div class="h1" style="position:absolute;left:52px;top:140px;font-size:110px">HOW WE FLAG THEM</div>' + "".join(out) + tr
    return frame(body, OR, "SLEEPERS & STOCK REPORT", label)


def ss_caption(sl, mv, L):
    def who(t):
        return f"{t['name']} ({rec(t)}, TAR No. {t['rank']}{', AP No. ' + str(t['ap']) if t['ap'] else ''})"
    s0 = sl[0]
    up, dn = mv["up"], mv["down"]
    win = "this week" if mv["label"] == "LAST 7 DAYS" else f"since {dt.date.fromisoformat(mv['since']).strftime('%b %-d')}"
    lines = ["Sleepers & the Stock Report. Who the numbers say you're underrating, and who's moving.", "",
             "SLEEPERS: " + "; ".join(who(t) for t in sl), "",
             f"{s0['name']} is the one we keep coming back to. {SG.explain(s0, 1)[0]}. Results like that don't usually last.", "",
             f"STOCK UP {win}: " + "; ".join(f"{r['name']} +{r['chg']} to No. {r['to']}" for r in up[:3]) + ".",
             f"STOCK DOWN: " + "; ".join(f"{r['name']} {r['chg']} to No. {r['to']}" for r in dn[:3]) + ".", ""]
    s = (L.get("record") or {}).get("sleeper") or {}
    if strong(s):
        lines += [f"Every sleeper call gets graded against the line. So far: {s['hit']}-{s['miss']}.", ""]
    lines += ["Who are we sleeping on? Tell us below.", "", "Full ratings for all 365 teams at cbbquant.com",
              "", "#CollegeBasketball #CBB #MarchMadness #CBBQuant"]
    return "\n".join(lines) + "\n"


STOCK_HOOKS = ["WHO'S HOT. WHO'S NOT.", "STOCK UP. STOCK DOWN.", "BUY OR SELL?", "THE MARKET MOVED"]


def stock_results(D, mv, date):
    """The verified final behind each move: risers' best win, fallers' worst loss (archived box scores, window only)."""
    import gzip
    em = json.load(open(os.path.join(ROOT, "data", "espn_map.json")))["map"]
    d0, d1 = mv["since"].replace("-", ""), date.replace("-", "")
    games = {}
    for f in sorted(glob.glob(os.path.join(ROOT, "data", "games", "*", "*.json.gz"))):
        k = os.path.basename(f)[:8]
        if not (d0 <= k <= d1):                            # the window's first day counts: snapshots are pregame
            continue
        G = json.load(gzip.open(f))                                 # finals only (in-progress games are counted in "pending")
        for g in G.get("games", []):
            if len(g.get("teams", [])) != 2:
                continue
            a, b = g["teams"]; ta, tb = em.get(str(a["id"])), em.get(str(b["id"]))
            if ta and tb and a.get("pts") is not None:
                for me, op in ((a, b), (b, a)):
                    t, o = em[str(me["id"])], em[str(op["id"])]
                    games.setdefault(t, []).append({"k": k, "opp": o, "pf": int(me["pts"]), "pa": int(op["pts"]), "home": me.get("ha") == "home", "neutral": g.get("neutral")})
    def orank(x):
        return (D.teams.get(x["opp"]) or {}).get("rank0") or 400
    def line(x):
        r = orank(x); nm = D.team(x["opp"])["name"] if x["opp"] in D.teams else x["opp"]
        verb = "Beat" if x["pf"] > x["pa"] else "Lost to"
        return f"{verb} {'No. ' + str(r) + ' ' if r <= 100 else ''}{nm} {max(x['pf'], x['pa'])}-{min(x['pf'], x['pa'])}"
    for r in mv["up"]:
        w = [x for x in games.get(r["id"], []) if x["pf"] > x["pa"]]
        r["result"] = line(min(w, key=lambda x: (orank(x), -(x["pf"] - x["pa"])))) if w else None
    for r in mv["down"]:
        l = [x for x in games.get(r["id"], []) if x["pf"] < x["pa"]]
        r["result"] = line(max(l, key=lambda x: (orank(x), x["pa"] - x["pf"]))) if l else None
    for r in mv["up"] + mv["down"]:                        # no qualifying game: the latest result in the window, if any
        if not r["result"] and games.get(r["id"]):
            r["result"] = line(max(games[r["id"]], key=lambda x: x["k"]))
    return mv


def st_cover(mv, D, label, hook):
    u, d = mv["up"][0], mv["down"][0]
    def side(r, up, x):
        c = GREEN if up else RED
        return (f'<div style="position:absolute;left:{x}px;top:470px;width:440px;text-align:center">'
                f'<div style="height:230px;display:grid;place-items:center">{mark(r["id"], D, 200)}</div>'
                f'<div style="display:flex;justify-content:center;align-items:center;gap:10px;margin-top:6px">'
                f'<span style="font-size:70px;line-height:1;color:{c}">{"▲" if up else "▼"}</span><span class="h1" style="font-size:128px;line-height:1;color:{c}">{abs(r["chg"])}</span></div>'
                f'<div class="h1" style="font-size:44px;color:#fff;margin-top:14px">{E(r["name"].upper())}</div>'
                f'<div style="font-family:Inter,system-ui,sans-serif;font-size:28px;font-weight:700;color:#e6e8ea;margin-top:6px;letter-spacing:.02em">No. {r["from"]} <span style="color:{c}">→</span> No. {r["to"]}</div>'
                + (f'<div style="font-family:Inter,system-ui,sans-serif;font-size:26px;font-weight:700;color:#fff;margin-top:22px;padding:12px 16px;'
                   f'border:1px solid {C._rgba(c, .55)};background:{C._rgba(c, .12)};border-radius:12px">{E(r["result"])}</div>' if r.get("result") else "")
                + '</div>')
    words = hook.split(". ")
    title = (f'<span style="color:{GREEN}">{E(words[0])}.</span><br><span style="color:{RED}">{E(words[1])}</span>' if len(words) == 2
             else E(hook))
    body = (f'<div style="position:absolute;left:0;top:0;bottom:0;width:540px;background:linear-gradient(180deg,{C._rgba(GREEN, .16)},transparent 75%)"></div>'
            f'<div style="position:absolute;right:0;top:0;bottom:0;width:540px;background:linear-gradient(180deg,{C._rgba(RED, .16)},transparent 75%)"></div>'
            f'<div class="kick" style="position:absolute;left:0;right:0;top:140px;text-align:center;font-size:20px;color:{OR}">THE STOCK REPORT · {C.esc(mv["label"])}</div>'
            f'<div class="h1" style="position:absolute;left:40px;right:40px;top:180px;text-align:center;font-size:{124 if len(words) == 2 else 150}px;line-height:.98">{title}</div>'
            + side(u, True, 50) + side(d, False, 590) +
            f'<div style="position:absolute;left:539px;top:500px;width:2px;height:380px;background:rgba(255,255,255,.18)"></div>'
            f'<div class="kick" style="position:absolute;left:0;right:0;top:1100px;text-align:center;font-size:24px;color:#fff">SWIPE FOR ALL 10 MOVERS →</div>')
    return frame(body, OR, "", label, glow=False)


def st_list(rows, up, D, label):
    c = GREEN if up else RED
    out = (f'<div class="h1" style="position:absolute;left:52px;top:128px;font-size:120px;color:{c}">{"▲ STOCK UP" if up else "▼ STOCK DOWN"}</div>'
           f'<div class="kick" style="position:absolute;left:56px;top:258px;font-size:18px;color:#c9ccd0">TAR RANK MOVE · {C.esc(label[1])}</div>')
    y = 300
    for r in rows:
        out += (f'<div style="position:absolute;left:52px;right:52px;top:{y}px;height:150px;display:flex;align-items:center;gap:26px;padding:0 28px;'
                f'border:1px solid rgba(255,255,255,.08);border-left:6px solid {c};background:linear-gradient(90deg,{C._rgba(c, .10)},rgba(255,255,255,.02))">'
                f'{mark(r["id"], D, 104)}<div style="flex:1;min-width:0"><div class="h1" style="font-size:{min(56, C.fit(r["name"].upper(), 560, k=.45))}px">{E(r["name"].upper())}</div>'
                f'<div style="font-family:Inter,system-ui,sans-serif;font-size:23px;color:#e6e8ea;margin-top:6px;font-weight:700">{E(r.get("result") or "")}</div>'
                f'<div class="kick" style="font-size:14px;color:#9aa0a8;margin-top:6px">NO. {r["from"]} → NO. {r["to"]} · {r.get("w", "")}-{r.get("l", "")}</div></div>'
                f'<div class="h1" style="font-size:84px;color:{c}">{"+" if up else "−"}{abs(r["chg"])}</div></div>')
        y += 166
    return frame(out, c, "THE STOCK REPORT", label[0])


def st_caption(mv, hook):
    up, dn = mv["up"], mv["down"]
    win = "this week" if mv["label"] == "LAST 7 DAYS" else f"since {dt.date.fromisoformat(mv['since']).strftime('%b %-d')}"
    def ln(r, sign):
        return f"{r['name']} {sign}{abs(r['chg'])} (No. {r['from']} → No. {r['to']})" + (f": {r['result']}" if r.get("result") else "")
    lead = {"WHO'S HOT. WHO'S NOT.": "Who's hot, who's not.", "STOCK UP. STOCK DOWN.": "Stock up, stock down.",
            "BUY OR SELL?": "Buy or sell?", "THE MARKET MOVED": "The market moved."}.get(hook, hook.capitalize())
    lines = [f"{lead} The biggest movers in our TAR rankings {win}.", "",
             f"📈 {up[0]['name']} is the big winner, up {up[0]['chg']} spots to No. {up[0]['to']}." + (f" {up[0]['result']}." if up[0].get("result") else ""),
             f"📉 {dn[0]['name']} took the biggest hit, down {abs(dn[0]['chg'])} to No. {dn[0]['to']}." + (f" {dn[0]['result']}." if dn[0].get("result") else ""), "",
             "STOCK UP", *["▲ " + ln(r, "+") for r in up], "", "STOCK DOWN", *["▼ " + ln(r, "−") for r in dn], "",
             f"Buying or selling {up[0]['name']}? Tell us below 👇", "", "Full ratings for all 365 teams at cbbquant.com", "",
             "#CollegeBasketball #CBB #MarchMadness #CBBQuant"]
    return "\n".join(lines) + "\n"


def make_ss(date, force=False):
    """THE STOCK REPORT carousel (twice weekly): biggest TAR rank risers and fallers with the result behind each move.
    Replaces Sleepers & Frauds on social (owner, Dec 5 2026)."""
    D = DL.Data(date)
    mv = stock_movers(D, date)
    if not mv:
        print("STOCK REPORT skipped: no movement window yet"); return None
    mv = stock_results(D, mv, date)
    d = dt.date.fromisoformat(date)
    hook = STOCK_HOOKS[d.toordinal() % len(STOCK_HOOKS)]
    label = d.strftime("%B %-d, %Y")
    slides = [st_cover(mv, D, label, hook), st_list(mv["up"], True, D, (label, mv["label"])), st_list(mv["down"], False, D, (label, mv["label"]))]
    c = {"series": "THE STOCK REPORT", "teams": [mv["up"][0]["id"], mv["down"][0]["id"]], "why": "twice-weekly series", "score": 70,
         "evidence": {"movement_since": mv["since"], "rankings": "data/rankings/teams"}}
    pa = dt.datetime.combine(d, dt.time(11, 47), CT).astimezone(UTC)
    if pa < dt.datetime.now(UTC) + dt.timedelta(minutes=15):
        pa = dt.datetime.now(UTC) + dt.timedelta(minutes=30)
    return package(c, D, date, slides, st_caption(mv, hook), "feature", pa.isoformat(), (pa + dt.timedelta(hours=10)).isoformat(),
                   {"stock": mv, "hook": hook}, name=f"stock-report-{date}")


SF_DAYS = (6, 2)            # Sunday and Wednesday (about twice a week); skipped when the data doesn't support an edition


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    a = sp.add_parser("sf"); a.add_argument("--date", required=True); a.add_argument("--force", action="store_true")
    b = sp.add_parser("verdicts"); b.add_argument("--date", required=True); b.add_argument("--max", type=int, default=2)
    v = sp.add_parser("verdict"); v.add_argument("--date", required=True); v.add_argument("--game", required=True)
    v.add_argument("--publish-at"); v.add_argument("--force", action="store_true")
    x = ap.parse_args()
    if x.cmd == "sf":
        if x.force or dt.date.fromisoformat(x.date).weekday() in SF_DAYS:
            make_sf(x.date, x.force)
        else:
            print("not an UNDERVALUED VS OVERVALUED day")
    elif x.cmd == "verdicts":
        verdicts(x.date, x.max)
    else:
        make_verdict(x.date, x.game, x.publish_at, x.force)


if __name__ == "__main__":
    main()
