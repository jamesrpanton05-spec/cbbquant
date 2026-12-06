"""ERA VS ERA: the historical-matchup franchise.

Two posts per matchup:
  1. DEBATE (day 1): the two team-seasons side by side, with record, dominance over their era, offense and defense
     and how their season ended. No result. "Who wins?"
  2. REVEAL (next day): the simulation from the same model the website runs (data/history/era), with the projected
     score, and the win probability only when the model's release gate has passed. It links to cbbquant.com/era.

Only seasons published in data/history/era/index.json are used (pre-2002 seasons stay off until era_policy allows).
Cross-era captions always state the dominance-translation assumption. No player photography is used: we have no
licensed historical photos, so the visual identity is logos, season stamps and an era-coloured motif.
"""
import datetime as dt, glob, json, math, os, sys

sys.path.insert(0, os.path.dirname(__file__))
import concepts as C
import daily as DL

ROOT = DL.ROOT
ERA = os.path.join(ROOT, "data", "history", "era")
SERIES = "ERA VS ERA"
ACC = "#e0b25a"

# Debates people actually have. Each needs both seasons on the site; anything else is skipped.
CANDIDATES = [
    (("kentucky", 2012), ("memphis", 2008)), (("kansas", 2008), ("north-carolina", 2009)),
    (("kentucky", 2015), ("virginia", 2019)), (("illinois", 2005), ("illinois", 2024)),
    (("uconn", 2024), ("florida", 2025)), (("kentucky", 2015), ("duke", 2025)), (("villanova", 2018), ("uconn", 2024)),
    (("gonzaga", 2021), ("kentucky", 2015)), (("north-carolina", 2009), ("villanova", 2018)), (("duke", 2015), ("duke", 2025)),
    (("florida", 2007), ("uconn", 2024)), (("houston", 2025), ("virginia", 2019)), (("kansas", 2008), ("kansas", 2022)),
    (("louisville", 2013), ("baylor", 2021)), (("ohio-state", 2007), ("purdue", 2024)), (("duke", 2010), ("villanova", 2016)),
    (("north-carolina", 2005), ("north-carolina", 2017)), (("michigan-state", 2009), ("michigan-state", 2019)),
    (("gonzaga", 2017), ("gonzaga", 2021)), (("wisconsin", 2015), ("purdue", 2024)),
]


def idx():
    return json.load(open(os.path.join(ERA, "index.json")))


def team(slug, season):
    S = json.load(open(os.path.join(ERA, f"{season}.json")))
    t = next((x for x in S["teams"] if x.get("s") == slug), None)
    return t, S


def phi(x):
    return .5 * (1 + math.erf(x / math.sqrt(2)))


def project(a, b, env="ref"):
    """Identical arithmetic to era/index.html project()."""
    I = idx()
    ta, Sa = team(*a); tb, Sb = team(*b)
    E = Sa["env"] if env == "a" else Sb["env"] if env == "b" else I["reference"]
    m = (E["top_mean"] + ta["z"] * E["top_sd"]) - (E["top_mean"] + tb["z"] * E["top_sd"])
    pA = E["ppg"] + (E["o_mean"] + ta["oz"] * E["o_sd"]) - (E["d_mean"] + tb["dz"] * E["d_sd"])
    pB = E["ppg"] + (E["o_mean"] + tb["oz"] * E["o_sd"]) - (E["d_mean"] + ta["dz"] * E["d_sd"])
    tot = pA + pB
    se = math.hypot(ta["se"] / Sa["env"]["top_sd"] * E["top_sd"], tb["se"] / Sb["env"]["top_sd"] * E["top_sd"])
    k = I.get("prob_scale", 1)
    p = phi(k * m / E["game_sd"])
    ser = sum(c * p ** 4 * (1 - p) ** j for j, c in enumerate((1, 4, 10, 20)))
    ok = bool((I.get("validation") or {}).get("gate_passed"))
    import scorefmt
    iA, iB = scorefmt.final_scores(tot / 2 + m / 2, tot / 2 - m / 2, "a")
    return {"ta": ta, "tb": tb, "Sa": Sa, "Sb": Sb, "m": m, "sA": tot / 2 + m / 2, "sB": tot / 2 - m / 2, "iA": iA, "iB": iB, "se": se,
            "p": p, "lo": phi(k * (m - 1.2816 * se) / E["game_sd"]), "hi": phi(k * (m + 1.2816 * se) / E["game_sd"]),
            "series": ser, "validated": ok}


def ssn(y):
    return f"{y - 1}-{str(y)[2:]}"


def ending(t):
    if t.get("ch"):
        return "NATIONAL CHAMPION"
    n = t.get("nc")
    if n is None:
        return "NO NCAA TOURNAMENT"
    return f"{n} NCAA TOURNAMENT WIN{'' if n == 1 else 'S'}"


def done_keys():
    """Matchups already debated (published or scheduled), with their debate post's date."""
    out = {}
    for mp in glob.glob(os.path.join(ROOT, "social", "posts", "*", "*", "post.json")):
        try:
            m = json.load(open(mp))
        except Exception:
            continue
        f = m.get("facts") or {}
        if m.get("series") == SERIES and f.get("matchup"):
            out.setdefault(f["matchup"], {})[f.get("stage")] = m
    return out


def mkey(a, b):
    return f"{a[0]}:{a[1]}|{b[0]}:{b[1]}"


def next_matchup():
    I = idx()
    have = {s["season"] for s in I["seasons"]}
    used = done_keys()
    for a, b in CANDIDATES:
        if a[1] in have and b[1] in have and mkey(a, b) not in used:
            ta, _ = team(*a); tb, _ = team(*b)
            if ta and tb:
                return a, b
    return None


def _logo(D, slug, s):
    return DL.logo_box(slug, D, s, s, "#0d0f13")


def _side(D, t, S, x):
    era_col = ACC if S["season"] < 2010 else "#9fb4c8"
    return (f'<div style="position:absolute;left:{x}px;top:360px;width:460px;text-align:center">'
            f'<div style="display:inline-block;padding:6px 16px;border:2px solid {era_col};border-radius:8px;font-family:DMSans;font-weight:800;'
            f'font-size:22px;letter-spacing:4px;color:{era_col}">{ssn(S["season"])}</div>'
            f'<div style="margin:22px auto 0;width:230px">{_logo(D, t["s"], 230)}</div>'
            f'<div style="font-family:Anton;font-size:{min(64, C.fit(t["n"].upper(), 440, k=.47))}px;color:#fff;margin-top:14px;line-height:1">{C.esc(t["n"].upper())}</div>'
            f'<div style="font-family:DMSans;font-weight:700;font-size:20px;color:#c9ccd0;margin-top:10px">{t["w"]}-{t["l"]} VS D-I · {ending(t)}</div></div>')


def _rows(ta, tb, top):
    rows = [("DOMINANCE OVER THEIR ERA", ta["z"], tb["z"]), ("OFFENSE VS. CONTEMPORARIES", ta["oz"], tb["oz"]),
            ("DEFENSE VS. CONTEMPORARIES", ta["dz"], tb["dz"])]
    h = ""
    for i, (n, a, b) in enumerate(rows):
        h += (f'<div style="position:absolute;left:56px;right:56px;top:{top + i * 78}px;display:flex;align-items:center;justify-content:space-between;'
              f'border-top:1px solid #23272e;padding-top:16px">'
              f'<div style="font-family:Anton;font-size:44px;width:180px;color:{ACC if a > b else "#fff"}">{a:+.2f}</div>'
              f'<div style="font-family:DMSans;font-weight:800;font-size:18px;letter-spacing:3px;color:#9aa0a8;text-align:center">{n}</div>'
              f'<div style="font-family:Anton;font-size:44px;width:180px;text-align:right;color:{ACC if b > a else "#fff"}">{b:+.2f}</div></div>')
    return h


def _motif():
    return (f'<div style="position:absolute;inset:0;background:radial-gradient(70% 45% at 50% 32%,{C._rgba(ACC, .16)},transparent 70%)"></div>'
            f'<div style="position:absolute;inset:0;background-image:radial-gradient(rgba(255,240,210,.045) 1px,transparent 1.2px);background-size:5px 5px"></div>'
            f'<div style="position:absolute;left:50%;top:330px;bottom:430px;width:2px;background:linear-gradient({ACC},transparent)"></div>')


def _shell(title, sub, body, label):
    import franchise as FR
    FR.STYLE.setdefault(SERIES, {"accent": ACC, "motif": "none", "kicker": "ANY TWO TEAMS. ANY TWO SEASONS."})
    return FR.shell(SERIES, title, sub, _motif() + body, label)


def enabled():
    try:
        return json.load(open(os.path.join(ROOT, "social", "config.json")))["templates"].get(SERIES) == "auto"
    except Exception:
        return False


def debate(D, label, date):
    if not enabled():
        return None
    mu = next_matchup()
    if not mu:
        return None
    a, b = mu
    ta, Sa = team(*a); tb, Sb = team(*b)
    body = (_side(D, ta, Sa, 56) + _side(D, tb, Sb, 564) +
            f'<div style="position:absolute;left:0;right:0;top:500px;text-align:center;font-family:Anton;font-size:72px;color:{ACC}">VS</div>' +
            _rows(ta, tb, 905) +
            f'<div style="position:absolute;left:56px;right:56px;top:1180px;font-family:DMSans;font-weight:700;font-size:20px;color:#9aa0a8;text-align:center">'
            f'NEUTRAL COURT · SIMULATION RESULT TOMORROW</div>')
    nm = lambda t, S: f"{ssn(S['season'])} {t['n']}"
    sub = f"{nm(ta, Sa)} or {nm(tb, Sb)}? Make your pick. We'll run the simulation tomorrow."
    html = _shell("WHO WINS?", sub, body, label)
    cap = [f"ERA VS ERA: {nm(ta, Sa)} vs. {nm(tb, Sb)}. Neutral court. Who wins?", "",
           f"• {nm(ta, Sa)}: {ta['w']}-{ta['l']} vs D-I before the tournament, {ending(ta).lower()}. {ta['z']:+.2f} SD above that season's top 100.",
           f"• {nm(tb, Sb)}: {tb['w']}-{tb['l']} vs D-I before the tournament, {ending(tb).lower()}. {tb['z']:+.2f} SD above that season's top 100.", "",
           "Drop your pick and the score 👇 We'll post the simulation tomorrow.", "", "Run any matchup yourself: cbbquant.com/era"]
    return sub, html, {"matchup": mkey(a, b), "stage": "debate", "debate": True, "strength": .85,
                       "a": list(a), "b": list(b)}, cap


def reveal(D, label, a, b):
    P = project(a, b)
    ta, tb, Sa, Sb = P["ta"], P["tb"], P["Sa"], P["Sb"]
    fav, dog = (ta, tb) if P["m"] >= 0 else (tb, ta)
    fS = Sa if fav is ta else Sb
    cross = Sa["season"] != Sb["season"]
    big = (f'<div style="position:absolute;left:56px;right:56px;top:880px;text-align:center;font-family:Anton;font-size:150px;color:#fff;line-height:1">'
           f'{P["iA"]}<span style="color:{ACC}"> – </span>{P["iB"]}</div>')
    if P["validated"]:
        pf = max(P["p"], 1 - P["p"])
        line = f'{fav["n"].upper()} WINS {pf * 100:.0f}% OF SIMULATIONS · BEST OF 7: {max(P["series"], 1 - P["series"]) * 100:.0f}%'
    else:
        line = f'{fav["n"].upper()} BY {abs(P["m"]):.1f} · WIN PROBABILITY PENDING VALIDATION'
    body = (_side(D, ta, Sa, 56) + _side(D, tb, Sb, 564) + big +
            f'<div style="position:absolute;left:56px;right:56px;top:1060px;text-align:center;font-family:DMSans;font-weight:800;font-size:24px;letter-spacing:2px;color:{ACC}">{C.esc(line)}</div>'
            f'<div style="position:absolute;left:56px;right:56px;top:1110px;text-align:center;font-family:DMSans;font-weight:600;font-size:18px;color:#9aa0a8">'
            f'{"PROJECTED ON A MODERN NEUTRAL COURT. ASSUMES EACH TEAM'S DOMINANCE OVER ITS ERA CARRIES OVER." if cross else "PROJECTED ON A NEUTRAL COURT."}</div>')
    nm = lambda t, S: f"{ssn(S['season'])} {t['n']}"
    title = "THE SIMULATION" if abs(P["m"]) >= 1.5 else "TOO CLOSE TO CALL"
    sub = f"{nm(fav, fS)} by {abs(P['m']):.1f} in our projection." if abs(P["m"]) >= .5 else "A coin flip."
    html = _shell(title, sub, body, label)
    cap = [f"ERA VS ERA, the result: {nm(ta, Sa)} {P['iA']}, {nm(tb, Sb)} {P['iB']} (projected).", ""]
    if P["validated"]:
        cap += [f"{fav['n']} wins {max(P['p'], 1 - P['p']) * 100:.0f}% of simulated games (rating-uncertainty range "
                f"{min(P['lo'], P['hi']) * 100:.0f}-{max(P['lo'], P['hi']) * 100:.0f}% for {ta['n']}) and {max(P['series'], 1 - P['series']) * 100:.0f}% of best-of-seven series."]
    if cross:
        cap += ["", "How: every season is rated by the same scores-based model, and each team is measured against its own era's top 100. "
                "This assumes that dominance carries across eras, which can't be tested."]
    cap += ["", "Agree? Run it yourself, any two teams: cbbquant.com/era"]
    return sub, html, {"matchup": mkey(a, b), "stage": "reveal", "a": list(a), "b": list(b), "margin": round(P["m"], 2),
                       "p": round(P["p"], 3) if P["validated"] else None, "strength": .9}, cap


def pending_reveal(date):
    """A debate posted (or scheduled) on an earlier day whose reveal does not exist yet."""
    if not enabled():
        return None
    for k, st in done_keys().items():
        d = st.get("debate")
        if d and "reveal" not in st and d.get("date", date) < date and d.get("status") in ("published", "scheduled"):
            return d
    return None
