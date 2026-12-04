#!/usr/bin/env python3
"""CBBQuant daily content engine.

Builds story candidates for every series from the live data, scores them, and renders the strongest one
that can be published. Player stories need a PUBLISHABLE photo (licensed + approved); if the best player
story has none, the engine moves on to the next-strongest story. Team stories use metallic logos only.

  python3 social/player-index/daily.py [--date YYYY-MM-DD] [--preview-all]
      social/posts/<date>/post.png, caption.txt, post.json      (the day's post package)
      social/posts/<date>/candidates.json                       (every story considered + why)
"""
import argparse, csv, datetime as dt, glob, gzip, hashlib, io, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import render as R
import concepts as C
import produce as PR

ROOT = R.ROOT
POSTS = os.path.join(ROOT, "social", "posts")
SERIES = ["POWER RANKINGS", "ON A HEATER", "RISERS", "FALLERS", "UNDER THE RADAR", "PLAYER OF THE NIGHT",
          "UPSET WATCH", "STATEMENT WIN", "THE QUANT PICK", "THE ARCHIVES"]
PI = ["aid", "name", "tid", "starter", "min", "pts", "fgm", "fga", "tpm", "tpa", "ftm", "fta", "orb", "drb", "ast", "tov", "stl", "blk", "pf"]


# ------------------------------------------------------------------ data
class Data:
    def __init__(self, date):
        self.date = date
        self.d = json.load(open(os.path.join(ROOT, "data.json")))
        self.teams = {t["id"]: t for t in self.d["teams"]}
        P = json.load(open(os.path.join(ROOT, "players.json")))
        K = P["keys"]
        self.players = [dict(zip(K, r)) for r in P["rows"]]
        self.by_aid = {str(p["pid"]).split(":")[-1]: p for p in self.players}
        self.games = []                                   # recent archived days, newest first
        for f in sorted(glob.glob(os.path.join(ROOT, "data", "games", "*", "*.json.gz")))[-14:][::-1]:
            try:
                self.games.append(json.load(gzip.open(f)))
            except Exception:
                pass
        self.M = json.load(open(os.path.join(ROOT, "assets", "logos", "manifest.json")))

    def team(self, tid):
        t = self.teams.get(tid, {"id": tid, "name": tid, "color": "#888888"})
        return t

    def player_card(self, p):
        t = self.team(p["t"])
        return {"pid": p["pid"], "name": p["n"], "team": t["name"], "tid": p["t"], "color": t.get("color") or "#888888",
                "ptar": p.get("ptar"), "rk": p.get("rk")}


def photo_ok(pid, production=True):
    pid = str(pid).split(":")[-1]
    full = os.path.exists(os.path.join(HERE, "photos", pid + "-full.jpg"))
    return full and (PR.publishable(pid) if production else True)


# ------------------------------------------------------------------ story candidates
def s_power(D):
    wd = dt.date.fromisoformat(D.date).weekday()
    top = sorted((p for p in D.players if p.get("rk")), key=lambda p: p["rk"])[:5]
    return [{"series": "POWER RANKINGS", "score": 92 if wd == 0 else 35, "kind": "featured",
             "hero": top[0]["pid"], "why": "weekly flagship (Mondays)" if wd == 0 else "evergreen fallback"}]


def game_score(r):
    g = dict(zip(PI, r))
    return (g["pts"] + .4 * g["fgm"] - .7 * g["fga"] - .4 * (g["fta"] - g["ftm"]) + .7 * g["orb"] + .3 * g["drb"]
            + g["stl"] + .7 * g["ast"] + .7 * g["blk"] - .4 * g["pf"] - g["tov"]), g


def s_potn(D):
    if not D.games:
        return []
    day = D.games[0]
    best = []
    for gm in day.get("games", []):
        for r in gm.get("players", []):
            if len(r) < len(PI) or not r[4]:
                continue
            gs, g = game_score(r)
            p = D.by_aid.get(str(g["aid"]))
            if p:
                best.append((gs, g, p))
    best.sort(key=lambda x: -x[0])
    out = []
    for gs, g, p in best[:6]:
        out.append({"series": "PLAYER OF THE NIGHT", "score": min(98, 40 + gs * 1.6), "kind": "player", "hero": p["pid"],
                    "player": D.player_card(p), "date": day["date"],
                    "stats": [(int(g["pts"]), "PTS"), (int(g["orb"] + g["drb"]), "REB"), (int(g["ast"]), "AST"),
                              (f'{int(g["fgm"])}-{int(g["fga"])}', "FG")],
                    "line": f'{int(g["pts"])} points on {int(g["fgm"])}-of-{int(g["fga"])} shooting', "why": f"game score {gs:.1f}"})
    return out


def s_heater(D):
    lines = {}
    for day in D.games[:10]:
        for gm in day.get("games", []):
            for r in gm.get("players", []):
                if len(r) >= len(PI) and r[4]:
                    g = dict(zip(PI, r)); lines.setdefault(str(g["aid"]), []).append(g)
    out = []
    for aid, gl in lines.items():
        p = D.by_aid.get(aid)
        if not p or len(gl) < 3 or not p.get("ppg"):
            continue
        last = gl[:3]
        avg = sum(g["pts"] for g in last) / 3
        delta = avg - float(p["ppg"])
        if delta >= 7 and avg >= 18:
            out.append({"series": "ON A HEATER", "score": min(95, 45 + delta * 3), "kind": "player", "hero": p["pid"],
                        "player": D.player_card(p),
                        "stats": [(f"{avg:.1f}", "PPG LAST 3"), (f"+{delta:.1f}", "VS SEASON"),
                                  (f'{sum(g["tpm"] for g in last)}', "3PM LAST 3")],
                        "line": f"averaging {avg:.1f} over his last three", "why": f"+{delta:.1f} ppg over season average"})
    return sorted(out, key=lambda x: -x["score"])[:5]


def s_radar(D):
    out = []
    for p in sorted((p for p in D.players if p.get("rk") and p["rk"] <= 60), key=lambda p: p["rk"]):
        t = D.team(p["t"])
        trk = t.get("rank0") or 0
        if trk and trk > 110:
            out.append({"series": "UNDER THE RADAR", "score": 55 + (60 - p["rk"]) * .5, "kind": "player", "hero": p["pid"],
                        "player": D.player_card(p),
                        "stats": [(f'#{p["rk"]}', "PLAYER RANK"), (f'{p["ptar"]:.1f}', "RATING"), (f'#{trk}', "TEAM RANK")],
                        "line": f'a top-{p["rk"]} player on the No. {trk} team', "why": f"player #{p['rk']} on team #{trk}"})
    return out[:5]


def s_movers(D):
    snaps = sorted(glob.glob(os.path.join(ROOT, "snapshots", "players", "*.csv.gz")))
    today = dt.date.fromisoformat(D.date)
    old = [f for f in snaps if (today - dt.date.fromisoformat(os.path.basename(f)[:10])).days >= 6]
    if not old:
        return []
    rows = list(csv.DictReader(io.TextIOWrapper(gzip.open(old[-1]))))
    was = {r["pid"]: int(r["rk"]) for r in rows if r.get("rk", "").isdigit()}
    mv = []
    for p in D.players:
        if p.get("rk") and p["pid"] in was:
            mv.append((was[p["pid"]] - p["rk"], p))
    out = []
    for d, p in sorted(mv, key=lambda x: -x[0])[:3]:
        if d >= 15 and p["rk"] <= 100:
            out.append({"series": "RISERS", "score": min(90, 40 + d * .8), "kind": "player", "hero": p["pid"], "player": D.player_card(p),
                        "stats": [(f'#{p["rk"]}', "NOW"), (f'▲{d}', "SPOTS"), (f'{p["ptar"]:.1f}', "RATING")], "line": f"up {d} spots in a week", "why": f"+{d} ranks"})
    for d, p in sorted(mv, key=lambda x: x[0])[:3]:
        if d <= -15 and was[p["pid"]] <= 50:
            out.append({"series": "FALLERS", "score": min(80, 35 + -d * .7), "kind": "player", "hero": p["pid"], "player": D.player_card(p),
                        "stats": [(f'#{p["rk"]}', "NOW"), (f'▼{-d}', "SPOTS"), (f'{p["ptar"]:.1f}', "RATING")], "line": f"down {-d} spots in a week", "why": f"{d} ranks"})
    return out


def s_upset(D):
    out = []
    for g in D.d.get("games", []):
        a, b = D.team(g["a"]), D.team(g["b"])
        wp = g.get("wp")
        if wp is None:
            continue
        dog, fav, pd = (b, a, wp) if wp < .5 else (a, b, 1 - wp)          # slate: wp, m, vs are from team B's side
        frk = fav.get("rank0") or 999
        if .28 <= pd <= .45 and frk <= 60:
            out.append({"series": "UPSET WATCH", "score": 40 + (pd - .28) * 100 + national(a, b), "kind": "matchup",
                        "teams": [dog["id"], fav["id"]], "big": f"{pd * 100:.0f}%", "big_label": f"{dog['name'].upper()} WIN PROBABILITY",
                        "sub": f"No. {frk} {fav['name']} on upset alert · {g.get('time', '')}", "why": f"dog {pd:.0%} vs #{frk}"})
    return sorted(out, key=lambda x: -x["score"])[:3]


EDGE_FLAG = 8.0      # model vs market gaps this large are flagged for human validation


def national(t1, t2):
    """How nationally relevant a matchup is (0..30): driven by the better team, boosted when both are good."""
    r1, r2 = sorted([(t1.get("rank0") or 999), (t2.get("rank0") or 999)])
    return max(0, 150 - r1) * .13 + max(0, 150 - r2) * .07


def s_pick(D):
    out = []
    for g in D.d.get("games", []):
        if g.get("vs") is None or g.get("m") is None:
            continue
        edge = g["m"] + g["vs"]                     # slate is from B's side: model margin for B minus market margin for B
        if abs(edge) < 2.5:
            continue
        a, b = D.team(g["a"]), D.team(g["b"])
        side, line = (b, g["vs"]) if edge > 0 else (a, -g["vs"])
        win, by = (b, g["m"]) if g["m"] > 0 else (a, -g["m"])
        flag = abs(edge) >= EDGE_FLAG
        tt = g.get("tt")
        proj = {g["a"]: round((tt - g["m"]) / 2), g["b"]: round((tt + g["m"]) / 2)} if tt else {}
        wp = {g["b"]: g.get("wp"), g["a"]: 1 - g["wp"]} if g.get("wp") is not None else {}
        score = 38 + min(abs(edge), 8) * 4 + national(a, b) - (15 if flag else 0)
        out.append({"series": "THE QUANT PICK", "score": score, "kind": "pick", "teams": [g["a"], g["b"]],
                    "winner": win["id"], "win_by": round(by, 1), "pick": side["id"], "line": round(line, 1), "edge": round(abs(edge), 1),
                    "proj": proj, "wp": wp, "time": g.get("time", ""), "validate": flag,
                    "big": f"{side['name'].upper()} {line:+.1f}", "big_label": f"MODEL EDGE {abs(edge):.1f} PTS",
                    "sub": f"Projected: {win['name']} by {by:.1f} · Market: {(b if g['vs'] < 0 else a)['name']} by {abs(g['vs']):.1f}",
                    "why": f"edge {edge:+.1f}, national {national(a, b):.0f}" + (" · FLAGGED FOR VALIDATION" if flag else "")})
    return sorted(out, key=lambda x: -x["score"])[:3]


def s_statement(D):
    if not D.games:
        return []
    yday = dt.date.fromisoformat(D.games[0]["date"]).strftime("%b %-d, %Y")
    out = []
    for g in D.d.get("ledger", []):
        if g.get("d") != yday or g.get("m") is None:
            continue
        a, b = D.team(g["a"]), D.team(g["b"])
        act_b = g["bs"] - g["as"]                    # ledger margins are from B's side
        resid = act_b - g["m"]
        win, lose = (b, a) if act_b > 0 else (a, b)
        surprise = resid if act_b > 0 else -resid
        lrk = lose.get("rank0") or 999
        if surprise >= 10 and lrk <= 100:
            ws, ls_ = (g["bs"], g["as"]) if act_b > 0 else (g["as"], g["bs"])
            out.append({"series": "STATEMENT WIN", "score": min(94, 40 + surprise * 2 + (100 - lrk) * .2), "kind": "matchup",
                        "teams": [win["id"], lose["id"]], "big": f"{ws}–{ls_}", "big_label": "FINAL",
                        "sub": f"{win['name']} beat the model by {surprise:.0f} vs No. {lrk} {lose['name']}", "why": f"beat expectation by {surprise:.1f}"})
    return sorted(out, key=lambda x: -x["score"])[:2]


def s_archives(D):
    h = json.load(open(os.path.join(ROOT, "history.json")))
    cols = h["cols"]; rows = [dict(zip(cols, r)) for r in h["rows"] if r[cols.index("rd")] == 6]
    if not rows:
        return []
    doy = dt.date.fromisoformat(D.date).toordinal()
    r = sorted(rows, key=lambda r: r["y"])[doy % len(rows)]
    tid = next((t["id"] for t in D.teams.values() if C.split(t["name"])[1].lower() == r["team"].lower() or t["name"].lower() == r["team"].lower()), None)
    return [{"series": "THE ARCHIVES", "score": 22, "kind": "matchup", "teams": [tid] if tid else [], "big": str(r["y"]),
             "big_label": f"{r['team'].upper()} · NATIONAL CHAMPIONS", "sub": f"{r['w']}-{r['l']} · Off {r['O']:.1f} · Def {r['D']:.1f} (per 100)",
             "why": "evergreen history"}]


def candidates(D):
    out = []
    for fn in (s_power, s_potn, s_heater, s_radar, s_movers, s_upset, s_pick, s_statement, s_archives):
        try:
            out += fn(D)
        except Exception as e:
            print(f"warning: {fn.__name__} failed: {e}", file=sys.stderr)
    return sorted(out, key=lambda c: -c["score"])


def choose(cands, production=True, recent=()):
    """Strongest story that can actually be published: player stories need a publishable photo; avoid repeating a series two days running."""
    for c in cands:
        if c["series"] in recent:
            c["skip"] = "series used yesterday"; continue
        if c["kind"] in ("player", "featured") and not photo_ok(c["hero"], production):
            c["skip"] = "no publishable photo"; continue
        return c
    return None


# ------------------------------------------------------------------ rendering (Featured Five visual language)
def _hero_img(pid, height):
    from PIL import Image
    f = os.path.join(HERE, "photos", str(pid).split(":")[-1] + "-full.jpg")
    iw, ih = Image.open(f).size
    h = C.W * ih / iw
    lift = int(min(40, max(0, h - height)))
    return f'<img class="hp" src="{C.b64(f, "image/jpeg")}" style="width:{C.W}px;height:{h:.0f}px;top:{-lift}px">'


BASE_CSS = f"""
.hero{{position:absolute;left:0;top:0;width:1080px;overflow:hidden;background:#0a0b0e}}
.hp{{position:absolute;left:0;filter:contrast(1.07) saturate(.92) brightness(.97)}}
.hg{{position:absolute;inset:0;background:linear-gradient(90deg,rgba(8,9,12,.88) 0%,rgba(8,9,12,.5) 32%,rgba(8,9,12,0) 55%),
   linear-gradient(180deg,rgba(8,9,12,.45) 0%,rgba(8,9,12,0) 18%,rgba(8,9,12,0) 50%,rgba(8,9,12,.92) 90%,#08090c 100%)}}
.brand{{position:absolute;left:44px;top:38px;display:flex;align-items:center;gap:12px;z-index:5}}
.brand img{{width:48px;height:48px}}
.brand span{{font-family:DMSans;font-weight:800;font-size:21px;letter-spacing:5px;color:#fff}}.brand span i{{font-style:normal;color:{C.ORANGE}}}
.series{{position:absolute;left:44px;top:110px;z-index:5;font-family:Anton;font-size:84px;line-height:.9;color:#fff;text-shadow:0 6px 26px rgba(0,0,0,.6);max-width:560px}}
.series small{{display:block;font-family:DMSans;font-weight:800;font-size:19px;letter-spacing:5px;color:{C.ORANGE};margin-top:14px}}
.who{{position:absolute;left:44px;z-index:5;text-shadow:0 4px 22px rgba(0,0,0,.7)}}
.who .fn{{font-family:DMSans;font-weight:800;font-size:38px;letter-spacing:6px;color:#fff}}
.who .ln{{font-family:Anton;line-height:.9;color:#fff;text-transform:uppercase;white-space:nowrap}}
.who .sc{{display:flex;align-items:center;gap:14px;margin-top:14px;font-family:DMSans;font-weight:800;font-size:19px;letter-spacing:4px;color:#e9e9e9;text-transform:uppercase}}
.lg{{display:inline-grid;place-items:center;flex:none}}
.lg img{{max-width:100%;max-height:100%;object-fit:contain;filter:drop-shadow(0 -1px 0 rgba(255,255,255,.35)) drop-shadow(0 2px 0 rgba(0,0,0,.55)) drop-shadow(0 6px 9px rgba(0,0,0,.5)) contrast(1.05)}}
.lg.rim img{{filter:drop-shadow(0 0 1.2px rgba(240,240,240,.85)) drop-shadow(0 -1px 0 rgba(255,255,255,.35)) drop-shadow(0 2px 0 rgba(0,0,0,.55)) drop-shadow(0 6px 9px rgba(0,0,0,.5))}}
.stats{{position:absolute;left:44px;right:44px;display:grid;border-top:2px solid {C.ORANGE}}}
.stat{{padding:26px 0 0;border-right:1px solid rgba(255,255,255,.12);text-align:center}}.stat:last-child{{border-right:0}}
.stat b{{display:block;font-family:Anton;font-weight:400;font-size:96px;line-height:.95;color:#fff}}
.stat b.o{{color:{C.ORANGE}}}
.stat span{{font-family:DMSans;font-weight:800;font-size:16px;letter-spacing:4px;color:#9aa0a8}}
.line{{position:absolute;left:44px;right:44px;font-family:DMSans;font-weight:700;font-size:24px;color:#d7d9dc;letter-spacing:.3px}}
.foot{{position:absolute;left:44px;right:44px;bottom:24px;display:flex;justify-content:space-between;align-items:center}}
.foot .u{{font-family:DMSans;font-weight:800;font-size:21px;letter-spacing:2px;color:#fff}}.foot .u i{{font-style:normal;color:{C.ORANGE}}}
.foot .d{{font-family:DMSans;font-weight:700;font-size:15px;letter-spacing:4px;color:#9aa0a8}}
.mu{{position:absolute;left:0;right:0;top:300px;display:flex;justify-content:center;align-items:center;gap:70px}}
.mu .tm{{display:flex;flex-direction:column;align-items:center;gap:18px;width:330px;text-align:center}}
.mu .tm div{{font-family:Anton;font-size:46px;color:#fff;line-height:1;text-transform:uppercase}}
.mu .lg{{width:300px !important;height:230px !important}}
.mono{{display:grid;place-items:center;width:230px;height:230px;font-family:Anton;font-size:150px;line-height:1;text-shadow:0 8px 20px rgba(0,0,0,.5)}}
.mu .vs{{font-family:DMSans;font-weight:800;font-size:22px;letter-spacing:6px;color:#9aa0a8}}
.bignum{{position:absolute;left:44px;right:44px;top:820px;height:220px;display:flex;flex-direction:column;justify-content:flex-end;align-items:center;text-align:center}}
.bignum b{{display:block;font-family:Anton;font-weight:400;font-size:150px;line-height:.95;color:{C.ORANGE}}}
.bignum span{{font-family:DMSans;font-weight:800;font-size:20px;letter-spacing:5px;color:#e9e9e9}}
.sub{{position:absolute;left:60px;right:60px;top:1110px;text-align:center;font-family:DMSans;font-weight:700;font-size:24px;color:#c9ccd0;line-height:1.4}}
"""


SIZES = {"feed": (1080, 1350), "story": (1080, 1920), "x": (1600, 900)}
PICK_CSS = f"""
.bgp{{position:absolute;inset:0}}
.brand{{position:absolute;display:flex;align-items:center;gap:12px;z-index:5}}
.brand img{{width:46px;height:46px}}
.brand span{{font-family:DMSans;font-weight:800;font-size:20px;letter-spacing:5px;color:#fff}}.brand span i{{font-style:normal;color:{C.ORANGE}}}
.ttl{{font-family:Anton;color:#fff;line-height:.9}}
.vsr{{display:flex;align-items:flex-start;justify-content:space-between}}
.tm{{display:flex;flex-direction:column;align-items:center;text-align:center}}
.tm .nm{{font-family:Anton;color:#fff;text-transform:uppercase;line-height:1;margin-top:14px}}
.tm .pr{{font-family:DMSans;font-weight:800;letter-spacing:3px;color:#9aa0a8;margin-top:10px}}
.tm .pr b{{color:#fff}}
.mid{{font-family:DMSans;font-weight:800;letter-spacing:6px;color:#9aa0a8;align-self:center}}
.lg{{display:inline-grid;place-items:center;flex:none}}
.lg img{{max-width:100%;max-height:100%;object-fit:contain;filter:drop-shadow(0 -1px 0 rgba(255,255,255,.35)) drop-shadow(0 2px 0 rgba(0,0,0,.55)) drop-shadow(0 8px 12px rgba(0,0,0,.5)) contrast(1.05)}}
.lg.rim img{{filter:drop-shadow(0 0 1.2px rgba(240,240,240,.85)) drop-shadow(0 -1px 0 rgba(255,255,255,.35)) drop-shadow(0 2px 0 rgba(0,0,0,.55)) drop-shadow(0 8px 12px rgba(0,0,0,.5))}}
.mono{{display:grid;place-items:center;font-family:Anton;line-height:1}}
.blk{{position:relative;padding-left:26px}}
.blk::before{{content:"";position:absolute;left:0;top:4px;bottom:4px;width:8px;background:var(--c)}}
.blk .k{{font-family:DMSans;font-weight:800;letter-spacing:5px;color:var(--kc,#9aa0a8)}}
.blk .v{{font-family:Anton;line-height:.95;color:var(--vc,#fff);text-transform:uppercase;white-space:nowrap}}
.edge{{display:flex;align-items:baseline;gap:16px}}
.edge .k{{font-family:DMSans;font-weight:800;letter-spacing:5px;color:#9aa0a8}}
.edge .v{{font-family:Anton;color:#fff}}
.disc{{font-family:DMSans;font-weight:600;color:#7d838b;letter-spacing:.3px}}
.foot{{position:absolute;display:flex;justify-content:space-between;align-items:center}}
.foot .u{{font-family:DMSans;font-weight:800;letter-spacing:2px;color:#fff}}.foot .u i{{font-style:normal;color:{C.ORANGE}}}
.foot .d{{font-family:DMSans;font-weight:700;letter-spacing:4px;color:#9aa0a8}}
"""


def _mark(t, D, size):
    if (D.M.get(t["id"]) or {}).get("status") == "ok":
        return C._logo({"tid": t["id"]}, size, D.M)
    ini = "".join(w[0] for w in t["name"].replace("-", " ").split()[:3]).upper()
    return f'<span class="mono" style="width:{size}px;height:{size}px;font-size:{int(size * .62)}px;color:{t.get("color") or "#ccc"}">{C.esc(ini)}</span>'


def render_pick(c, D, label, fmt="feed"):
    w, h = SIZES[fmt]
    A, B = D.team(c["teams"][0]), D.team(c["teams"][1])
    win, pick = D.team(c["winner"]), D.team(c["pick"])
    q = C.b64(os.path.join(ROOT, "assets", "q-192.png"), "image/png")
    glow = (f"radial-gradient(55% 40% at 22% 30%,{C._rgba(A.get('color'), .30)},transparent 70%),"
            f"radial-gradient(55% 40% at 78% 30%,{C._rgba(B.get('color'), .30)},transparent 70%),"
            "radial-gradient(90% 70% at 50% 35%,#191c23,#08090c 75%)")
    def team(t, lsz, nsz, psz):
        pr = c["proj"].get(t["id"]); wp = c["wp"].get(t["id"])
        meta = " · ".join(x for x in [f"PROJ <b>{pr}</b>" if pr is not None else "", f"WIN <b>{wp * 100:.0f}%</b>" if wp is not None else ""] if x)
        return (f'<div class="tm" style="width:{lsz + 80}px">{_mark(t, D, lsz)}<div class="nm" style="font-size:{nsz}px">{C.esc(t["name"])}</div>'
                f'<div class="pr" style="font-size:{psz}px">{meta}</div></div>')
    winner_v = f'{win["name"]} by {c["win_by"]:.1f}'
    pick_v = f'{pick["name"]} {c["line"]:+.1f}'
    disc = "Model projection vs. market line. Not a guarantee."
    if fmt == "x":
        L, PAD = 820, 56
        body = (f'<div class="bgp" style="background:{glow}"></div>'
                f'<div class="brand" style="left:{PAD}px;top:40px"><img src="{q}"><span>CBB<i>QUANT</i></span></div>'
                f'<div class="ttl" style="position:absolute;left:{PAD}px;top:108px;font-size:96px">THE QUANT PICK</div>'
                f'<div class="ttl" style="position:absolute;left:{PAD + 4}px;top:210px;font-family:DMSans;font-weight:800;font-size:22px;letter-spacing:5px;color:#c9ccd0">{C.esc(A["name"].upper())} VS. {C.esc(B["name"].upper())} · {C.esc(c["time"])}</div>'
                f'<div class="vsr" style="position:absolute;left:{PAD}px;width:{L - PAD}px;top:330px">{team(A, 190, 40, 17)}<div class="mid" style="font-size:20px;margin-top:80px">VS</div>{team(B, 190, 40, 17)}</div>'
                f'<div style="position:absolute;left:{L + 40}px;right:{PAD}px;top:110px;bottom:110px;display:flex;flex-direction:column;justify-content:center;gap:50px">'
                f'<div class="blk" style="--c:{win.get("color")}"><div class="k" style="font-size:18px">PROJECTED WINNER</div><div class="v" style="font-size:{C.fit(winner_v, 640, k=.47, cap=100)}px">{C.esc(winner_v)}</div></div>'
                f'<div class="blk" style="--c:{C.ORANGE};--kc:{C.ORANGE};--vc:{C.ORANGE}"><div class="k" style="font-size:18px">THE QUANT PICK</div><div class="v" style="font-size:{C.fit(pick_v, 640, k=.47, cap=118)}px">{C.esc(pick_v)}</div></div>'
                f'<div class="edge"><span class="k" style="font-size:18px">MODEL EDGE</span><span class="v" style="font-size:60px">{c["edge"]:.1f} PTS</span></div>'
                f'<div class="disc" style="font-size:17px;margin-top:-18px">{disc}</div></div>'
                f'<div class="foot" style="left:{PAD}px;right:{PAD}px;bottom:30px"><div class="u" style="font-size:22px">CBBQUANT<i>.COM</i></div><div class="d" style="font-size:15px">{C.esc(label.upper())}</div></div>')
        return C.page(body, PICK_CSS, "#08090c", w, h)
    story = fmt == "story"
    PAD = 60 if story else 48
    top0 = 150 if story else 40                     # story: keep clear of Instagram's top UI
    lsz = 230 if story else 200
    body = (f'<div class="bgp" style="background:{glow}"></div>'
            f'<div class="brand" style="left:{PAD}px;top:{top0}px"><img src="{q}"><span>CBB<i>QUANT</i></span></div>'
            f'<div class="ttl" style="position:absolute;left:{PAD}px;top:{top0 + 70}px;font-size:{112 if story else 100}px">THE QUANT PICK</div>'
            f'<div style="position:absolute;left:{PAD + 2}px;top:{top0 + (190 if story else 172)}px;font-family:DMSans;font-weight:800;font-size:22px;letter-spacing:5px;color:#c9ccd0">'
            f'{C.esc(A["name"].upper())} VS. {C.esc(B["name"].upper())} · {C.esc(c["time"])}</div>'
            f'<div class="vsr" style="position:absolute;left:{PAD + 20}px;right:{PAD + 20}px;top:{top0 + (290 if story else 250)}px">'
            f'{team(A, lsz, 44, 18)}<div class="mid" style="font-size:22px;margin-top:{lsz // 2 - 10}px">VS</div>{team(B, lsz, 44, 18)}</div>'
            f'<div style="position:absolute;left:{PAD}px;right:{PAD}px;top:{top0 + (820 if story else 660)}px;display:flex;flex-direction:column;gap:{50 if story else 38}px">'
            f'<div class="blk" style="--c:{win.get("color")}"><div class="k" style="font-size:20px">PROJECTED WINNER</div><div class="v" style="font-size:{C.fit(winner_v, w - 2 * PAD - 40, k=.47, cap=132 if story else 118)}px">{C.esc(winner_v)}</div></div>'
            f'<div class="blk" style="--c:{C.ORANGE};--kc:{C.ORANGE};--vc:{C.ORANGE}"><div class="k" style="font-size:20px">THE QUANT PICK</div><div class="v" style="font-size:{C.fit(pick_v, w - 2 * PAD - 40, k=.47, cap=156 if story else 142)}px">{C.esc(pick_v)}</div></div>'
            f'<div class="edge" style="padding-left:26px"><span class="k" style="font-size:20px">MODEL EDGE</span><span class="v" style="font-size:68px">{c["edge"]:.1f} PTS</span></div>'
            f'<div class="disc" style="font-size:19px;padding-left:26px;margin-top:-14px">{disc}</div></div>'
            f'<div class="foot" style="left:{PAD}px;right:{PAD}px;bottom:{230 if story else 26}px"><div class="u" style="font-size:22px">CBBQUANT<i>.COM</i></div><div class="d" style="font-size:15px">{C.esc(label.upper())}</div></div>')
    return C.page(body, PICK_CSS, "#08090c", w, h)


def framed(feed_png, fmt):
    """Story / X versions for the other series: the full feed design on a softly extended background."""
    w, h = SIZES[fmt]
    img = C.b64(feed_png, "image/png")
    if fmt == "story":
        inner = f'<img src="{img}" style="position:absolute;left:0;top:{(h - 1350) // 2}px;width:1080px;height:1350px">'
    else:
        fw = int(900 * 1080 / 1350)
        inner = f'<img src="{img}" style="position:absolute;left:{(w - fw) // 2}px;top:0;width:{fw}px;height:900px">'
    body = (f'<img src="{img}" style="position:absolute;inset:-60px;width:calc(100% + 120px);height:calc(100% + 120px);object-fit:cover;filter:blur(40px) brightness(.45)">'
            f'{inner}')
    return C.page(body, "", "#08090c", w, h)


def _brand():
    return f'<div class="brand"><img src="{C.b64(os.path.join(ROOT, "assets", "q-192.png"), "image/png")}"><span>CBB<i>QUANT</i></span></div>'


def _foot(label):
    return f'<div class="foot"><div class="u">CBBQUANT<i>.COM</i></div><div class="d">{C.esc(label.upper())}</div></div>'


def render_player(c, D, label):
    p = c["player"]
    HERO = 800
    fn, ln = C.split(p["name"])
    stats = c["stats"]
    st = "".join(f'<div class="stat"><b class="{"o" if i == 0 else ""}">{C.esc(v)}</b><span>{C.esc(k)}</span></div>' for i, (v, k) in enumerate(stats))
    body = (f'<div class="hero" style="height:{HERO}px">{_hero_img(p["pid"], HERO)}<div class="hg"></div></div>{_brand()}'
            f'<div class="series">{C.esc(c["series"])}<small>{C.esc(c.get("kicker", "CBBQUANT ANALYTICS"))}</small></div>'
            f'<div class="who" style="bottom:{1350 - HERO + 26}px"><div class="fn">{C.esc(fn.upper())}</div>'
            f'<div class="ln" style="font-size:{C.fit(ln, 600, k=.46, cap=150)}px">{C.esc(ln)}</div>'
            f'<div class="sc">{C._logo(p, 56, D.M)}{C.esc(p["team"])}</div></div>'
            f'<div class="stats" style="top:{HERO + 20}px;grid-template-columns:repeat({len(stats)},1fr)">{st}</div>'
            f'<div class="line" style="top:{HERO + 230}px">{C.esc(c.get("line", ""))}</div>{_foot(label)}')
    return C.page(body, BASE_CSS, "#08090c")


def render_matchup(c, D, label):
    tms = [D.team(t) for t in c.get("teams", []) if t]
    glow = ",".join(f"radial-gradient(60% 45% at {x}% 32%,{C._rgba(t.get('color'), .35)},transparent 70%)" for t, x in zip(tms, (28, 72)))
    def mark(t):
        if (D.M.get(t["id"]) or {}).get("status") == "ok":
            return C._logo({"tid": t["id"]}, 230, D.M)
        ini = "".join(w[0] for w in t["name"].replace("-", " ").split()[:3]).upper()
        return (f'<span class="mono" style="color:{t.get("color") or "#ccc"};-webkit-text-stroke:2px rgba(255,255,255,.25)">{C.esc(ini)}</span>')
    side = "".join(f'<div class="tm">{mark(t)}<div>{C.esc(t["name"])}</div></div>'
                   + ('<div class="vs">VS</div>' if i == 0 and len(tms) > 1 else "") for i, t in enumerate(tms))
    body = (f'<div style="position:absolute;inset:0;background:{glow or "none"},radial-gradient(80% 60% at 50% 30%,#1a1d24,#08090c 75%)"></div>{_brand()}'
            f'<div class="series" style="max-width:none">{C.esc(c["series"])}<small>{C.esc(c.get("kicker", "CBBQUANT ANALYTICS"))}</small></div>'
            f'<div class="mu">{side}</div>'
            f'<div class="bignum"><b style="font-size:{C.fit(c["big"], 980, k=.47, cap=150)}px">{C.esc(c["big"])}</b><span>{C.esc(c["big_label"])}</span></div>'
            f'<div class="sub">{C.esc(c.get("sub", ""))}</div>{_foot(label)}')
    return C.page(body, BASE_CSS, "#08090c")


def render_story(c, D, label):
    if c["kind"] == "featured":
        top, *_ = R.load(5)
        return C.featured_five(top, label)
    if c["kind"] == "pick":
        return render_pick(c, D, label)
    return render_player(c, D, label) if c["kind"] == "player" else render_matchup(c, D, label)


def caption(c, D, label):
    tag = "#CollegeBasketball #MarchMadness #CBB #CBBQuant"
    if c["kind"] == "featured":
        top, *_ = R.load(5)
        body = [f"CBBQuant Power Rankings: the top 5 players in college basketball ({label})", ""] + \
               [f'{p["rk"]}. {p["name"]}, {p["team"]}: {p["ptar"]:.1f}' for p in top]
    elif c["kind"] == "player":
        p = c["player"]
        body = [f'{c["series"].title()}: {p["name"]} ({p["team"]}), {c.get("line", "")}.', "",
                " · ".join(f"{v} {k}" for v, k in c["stats"])]
    elif c["kind"] == "pick":
        A, B = D.team(c["teams"][0]), D.team(c["teams"][1]); win, pk = D.team(c["winner"]), D.team(c["pick"])
        body = [f'The Quant Pick: {A["name"]} vs. {B["name"]} ({c["time"]})', "",
                f'Projected winner: {win["name"]} by {c["win_by"]:.1f}',
                f'The Quant Pick: {pk["name"]} {c["line"]:+.1f} (model edge {c["edge"]:.1f} pts)', "",
                "Model projection vs. the market line, not a guarantee. Please bet responsibly."]
    else:
        body = [f'{c["series"].title()}: {c.get("sub", "")}', "", f'{c["big"]} ({c["big_label"].title()})']
    cr = PR.PH.credits()
    pid = str(c.get("hero", "")).split(":")[-1]
    credit = [f'Photo: {cr[pid].get("credit") or "photo"} ({cr[pid]["license"]})'] if pid in cr and c["kind"] != "matchup" else []
    return "\n".join(body + ["", "Data: CBBQuant analytics · cbbquant.com"] + credit + ["", tag]) + "\n"


def shoot(html, png, w=1080, h=1350):
    from playwright.sync_api import sync_playwright
    tmp = png + ".html"
    open(tmp, "w").write(html)
    with sync_playwright() as pw:
        b = pw.chromium.launch(); pg = b.new_page(viewport={"width": w, "height": h})
        pg.goto("file://" + tmp); pg.wait_for_timeout(500); pg.locator("#cv").screenshot(path=png); b.close()
    os.remove(tmp)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=dt.date.today().isoformat())
    ap.add_argument("--preview-all", action="store_true", help="also render the top candidate of every series (private previews)")
    a = ap.parse_args()
    D = Data(a.date)
    label = dt.date.fromisoformat(a.date).strftime("%B %-d, %Y")
    cands = candidates(D)
    y = (dt.date.fromisoformat(a.date) - dt.timedelta(days=1)).isoformat()
    prev = os.path.join(POSTS, y, "post.json")
    recent = {json.load(open(prev))["series"]} if os.path.exists(prev) else set()
    pick = choose(cands, production=True, recent=recent)
    out = os.path.join(POSTS, a.date); os.makedirs(out, exist_ok=True)
    json.dump([{k: v for k, v in c.items() if k != "player"} | ({"player": c["player"]["name"]} if "player" in c else {}) for c in cands],
              open(os.path.join(out, "candidates.json"), "w"), indent=1, default=str)
    if a.preview_all:
        pv = os.path.join(HERE, "out", "daily-previews", a.date); os.makedirs(pv, exist_ok=True)
        seen = set()
        for c in cands:
            if c["series"] in seen:
                continue
            if c["kind"] in ("player", "featured") and not photo_ok(c["hero"], production=False):
                continue
            seen.add(c["series"])
            shoot(render_story(c, D, label), os.path.join(pv, c["series"].lower().replace(" ", "-") + ".png"))
        print("previews:", sorted(seen))
    if not pick:
        print(json.dumps({"date": a.date, "post": None, "reason": "no publishable story"})); return
    png = os.path.join(out, "post.png")
    shoot(render_story(pick, D, label), png)
    for fmt in ("story", "x"):                      # Instagram Story + X versions of the same post
        w, h = SIZES[fmt]
        html = render_pick(pick, D, label, fmt) if pick["kind"] == "pick" else framed(png, fmt)
        shoot(html, os.path.join(out, f"{fmt}.png"), w, h)
    cap = caption(pick, D, label)
    open(os.path.join(out, "caption.txt"), "w").write(cap)
    meta = {"date": a.date, "series": pick["series"], "score": round(pick["score"], 1), "why": pick.get("why"),
            "hero": pick.get("hero"), "teams": pick.get("teams"), "sha256": hashlib.sha256(open(png, "rb").read()).hexdigest(),
            "validate": bool(pick.get("validate")), "status": "awaiting_approval"}
    json.dump(meta, open(os.path.join(out, "post.json"), "w"), indent=1)
    print(json.dumps(meta))


if __name__ == "__main__":
    main()
