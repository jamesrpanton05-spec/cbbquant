"""RIVALRY FILES: head-to-head history ahead of big matchups (data/h2h, built by pipeline/h2h.py from ESPN).

    python3 social/player-index/rivalry.py pairs                 # today's rivalry / blue-blood / named matchups
    python3 social/player-index/rivalry.py render kansas missouri --date D --out /tmp/x.png
    python3 social/player-index/rivalry.py plan --date D          # package Rivalry Files for today's qualifying games

Every number on the graphic comes from the cached ESPN meetings file, labelled with its coverage ("since 2002-03").
"""
import argparse, datetime as dt, json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import concepts as C
import daily as DL
import franchise as FR

ROOT = DL.ROOT
NAMED = {frozenset(("kansas", "missouri")): "THE BORDER WAR", frozenset(("duke", "north-carolina")): "TOBACCO ROAD",
         frozenset(("kentucky", "louisville")): "BATTLE OF THE BLUEGRASS"}
BLUE = {"kansas", "kentucky", "duke", "north-carolina", "ucla", "indiana"}


def qualifies(a, b):
    try:
        sys.path.insert(0, os.path.join(ROOT, "social")); import engagement as EN
        rival = frozenset((a, b)) in EN.RIVALS
    except Exception:
        rival = False
    return frozenset((a, b)) in NAMED or rival or (a in BLUE and b in BLUE)


def pairs(date=None):
    d = json.load(open(os.path.join(ROOT, "data.json")))
    return [f"{g['a']}@{g['b']}" for g in d.get("games", []) if qualifies(g["a"], g["b"])]


def load(a, b):
    for x, y in ((a, b), (b, a)):
        p = os.path.join(ROOT, "data", "h2h", f"{x}__{y}.json")
        if os.path.exists(p):
            return json.load(open(p))
    return None


def render(a, b, date):
    H = load(a, b)
    if not H or H["summary"]["games"] < 3:
        return None
    D = DL.Data(date)
    A, B_ = H["a"], H["b"]
    S = H["summary"]
    ta, tb = D.team(A), D.team(B_)
    col = FR.STYLE["RIVALRY FILES"]["accent"]
    ink = "#f3e6c8"
    title = NAMED.get(frozenset((A, B_)), f"{ta['name'].upper()} VS. {tb['name'].upper()}")
    rec = S["record"]
    lead = A if rec[A] >= rec[B_] else B_
    stk = S["streak"]
    # last 10 meetings strip (oldest -> newest), winner's logo + score
    l10 = S["last10"]
    cells = ""
    for i, m in enumerate(l10):
        wa = m["a_pts"] > m["b_pts"]
        w = A if wa else B_
        sc = f"{max(m['a_pts'], m['b_pts'])}-{min(m['a_pts'], m['b_pts'])}"
        x = 56 + i * 97
        cells += (f'<div style="position:absolute;left:{x}px;top:900px;width:88px;text-align:center">'
                  f'<div style="height:70px;display:grid;place-items:center">{DL.logo_box(w, D, 62, 62, "#1a130b")}</div>'
                  f'<div style="font-family:Anton;font-size:24px;color:{ink};margin-top:6px">{sc}</div>'
                  f'<div style="font-family:DMSans;font-weight:700;font-size:13px;color:#b9a27c;margin-top:2px">{m["date"][:4]}{" · POST" if m["post"] else ""}</div></div>')
    def big(t, x):
        return (f'<div style="position:absolute;left:{x}px;top:420px;width:440px;text-align:center">'
                f'<div style="height:190px;display:grid;place-items:center">{DL.logo_box(t, D, 170, 170, "#1a130b")}</div>'
                f'<div style="font-family:Anton;font-size:150px;line-height:1;color:{ink if t == lead else "#b9a27c"};margin-top:10px">{rec[t]}</div>'
                f'<div style="font-family:DMSans;font-weight:800;font-size:18px;letter-spacing:4px;color:#b9a27c;margin-top:6px">{C.esc(D.team(t)["name"].upper())} WINS</div></div>')
    facts = []
    if stk and stk["games"] > 1:
        facts.append(f"{D.team(stk['team'])['name']} has won the last {stk['games']}")
    bg = S["biggest"]
    for t in (A, B_):
        if bg.get(t):
            facts.append(f"{D.team(t)['name']}'s biggest win: {bg[t]['score']} ({bg[t]['date'][:4]})")
    if S["postseason"]:
        facts.append(f"{len(S['postseason'])} postseason meeting{'s' if len(S['postseason']) > 1 else ''}")
    body = (big(A, 56) + big(B_, 584) +
            f'<div style="position:absolute;left:470px;top:560px;width:140px;text-align:center;font-family:Anton;font-size:46px;color:{col}">–</div>'
            f'<div style="position:absolute;left:56px;right:56px;top:836px;font-family:DMSans;font-weight:800;font-size:18px;letter-spacing:5px;color:{col}">THE LAST {len(l10)} MEETINGS</div>'
            + cells +
            f'<div style="position:absolute;left:56px;right:56px;top:1048px;font-family:DMSans;font-weight:600;font-size:22px;line-height:1.5;color:{ink}">'
            + "<br>".join(C.esc(f) for f in facts[:3]) + '</div>'
            f'<div style="position:absolute;left:56px;right:56px;top:1196px;font-family:DMSans;font-weight:700;font-size:14px;letter-spacing:2px;color:#8f7a58">'
            f'HEAD-TO-HEAD SINCE {S["since"]} · {S["games"]} MEETINGS · SOURCE: ESPN</div>')
    last = l10[-1] if l10 else None
    lw = (A if last["a_pts"] > last["b_pts"] else B_) if last else None
    sub = f"{D.team(lead)['name']} leads {max(rec.values())}-{min(rec.values())} since {S['since']}." + \
          (f" {D.team(lw)['name']} won the last meeting, {max(last['a_pts'], last['b_pts'])}-{min(last['a_pts'], last['b_pts'])}." if last else "")
    label = dt.date.fromisoformat(date).strftime("%B %-d, %Y")
    html = FR.shell("RIVALRY FILES", title, sub, body, label)
    cap = [f"Rivalry Files: {title.title()}.", "", sub, ""] + [f"• {f}" for f in facts] + \
          ["", f"Every meeting since {S['since']} (source: ESPN).", "Who takes this one? Full TAR projection at cbbquant.com",
           "", f"#{ta['name'].replace(' ', '')} #{tb['name'].replace(' ', '')} #CollegeBasketball #CBB #CBBQuant"]
    return sub, html, {"h2h": f"data/h2h/{A}__{B_}.json", "record": rec, "since": S["since"]}, cap


def plan(date, now=None):
    """Morning Rivalry Files for today's qualifying games that have head-to-head data (max 2)."""
    import editorial as ED
    from zoneinfo import ZoneInfo
    CT, UTC = ZoneInfo("America/Chicago"), dt.timezone.utc
    now = now or dt.datetime.now(UTC)
    d0 = dt.date.fromisoformat(date)
    made = []
    for p in pairs(date)[:2]:
        a, b = p.split("@")
        r = render(a, b, date)
        if not r:
            continue
        sub, html, facts, cap = r
        name = ED.slug(f"rivalry-files-{a}-{b}")
        out = os.path.join(ROOT, "social", "posts", date, name)
        if os.path.exists(os.path.join(out, "post.json")):
            continue
        os.makedirs(out, exist_ok=True)
        DL.shoot(html, os.path.join(out, "post-1.png"))
        sw, sh_ = DL.SIZES["story"]; xw, xh = DL.SIZES["x"]
        DL.shoot(DL.framed(os.path.join(out, "post-1.png"), "story"), os.path.join(out, "story-1.png"), sw, sh_)
        DL.shoot(DL.framed(os.path.join(out, "post-1.png"), "x"), os.path.join(out, "x.png"), xw, xh)
        open(os.path.join(out, "caption.txt"), "w").write("\n".join(cap) + "\n")
        open(os.path.join(out, "x.txt"), "w").write(f"{sub}\n\nRivalry Files → cbbquant.com"[:270])
        qa = DL.qa_summary(out, ["post-1.png"])
        at = max(dt.datetime.combine(d0, dt.time(9, 11), CT).astimezone(UTC), now + dt.timedelta(minutes=30))
        meta = {"id": f"{date}/{name}", "date": date, "series": "RIVALRY FILES", "kind": "feature", "teams": [a, b], "visual_qa": qa,
                "why": f"rivalry history: {sub}", "score": 70, "slides": ["post-1.png"], "story": ["story-1.png"],
                "tipoff_utc": None, "publish_at": at.isoformat(), "stale_after": (at + dt.timedelta(hours=10)).isoformat(),
                "validate": not qa["ok"], "review_reason": None if qa["ok"] else "visual QA: " + "; ".join(qa["errors"][:3]),
                "sha256": DL.slides_sha(out, ["post-1.png"]), "status": "scheduled", "facts": facts}
        import closing as CL; CL.attach(out, meta)
        json.dump(meta, open(os.path.join(out, "post.json"), "w"), indent=1)
        made.append(meta)
        print(json.dumps({k: meta[k] for k in ("id", "series", "publish_at", "validate")}))
    return made


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["pairs", "render", "plan"])
    ap.add_argument("a", nargs="?"); ap.add_argument("b", nargs="?")
    ap.add_argument("--date", default=dt.date.today().isoformat())
    ap.add_argument("--out", default="/tmp/rivalry.png")
    x = ap.parse_args()
    if x.cmd == "pairs":
        print(",".join(pairs(x.date)))
    elif x.cmd == "render":
        r = render(x.a, x.b, x.date)
        if not r:
            print("no head-to-head data"); sys.exit(1)
        DL.shoot(r[1], x.out); print(r[0]); print(DL.QA.get(x.out))
    else:
        plan(x.date)
