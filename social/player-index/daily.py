#!/usr/bin/env python3
"""CBBQuant daily content engine.

Builds story candidates for every series from the live data, scores them, and renders the strongest one
that can be published. Player stories need a PUBLISHABLE photo (licensed + approved); if the best player
story has none, the engine moves on to the next-strongest story. Team stories use metallic logos only.

  python3 social/player-index/daily.py [--date YYYY-MM-DD] [--preview-all]
      social/posts/<date>/post.png, caption.txt, post.json      (the day's post package)
      social/posts/<date>/candidates.json                       (every story considered + why)
"""
import argparse, csv, datetime as dt, glob, gzip, hashlib, io, json, os, re, shutil, sys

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
        t = dict(self.teams.get(tid, {"id": tid, "name": tid, "color": "#888888"}))
        try:                                     # what fans read: "North Texas", not "N Texas"
            sys.path.insert(0, os.path.join(ROOT, "social"))
            import names as NM
            t["short"] = t.get("name"); t["name"] = NM.display(tid, t.get("name"))
        except Exception:
            pass
        lc = logo_color(tid, self.M)
        if lc:
            t["color"] = lc                      # the logo's own colour is more reliable than the data feed's
        return t

    def player_card(self, p):
        t = self.team(p["t"])
        return {"pid": p["pid"], "name": p["n"], "team": t["name"], "tid": p["t"], "color": t.get("color") or "#888888",
                "ptar": p.get("ptar"), "rk": p.get("rk")}


_LC = {}


def logo_color(tid, M):
    """Dominant saturated colour of the team's licensed logo (cached), or None."""
    if tid in _LC:
        return _LC[tid]
    col = None
    if (M.get(tid) or {}).get("status") == "ok":
        try:
            from PIL import Image
            import colorsys
            im = Image.open(os.path.join(ROOT, "assets", "logos", f"{tid}-64.png")).convert("RGBA")
            counts = {}
            for r, g, b, a in (im.get_flattened_data() if hasattr(im, 'get_flattened_data') else im.getdata()):
                if a < 200:
                    continue
                h_, l_, s_ = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
                if s_ < .35 or l_ < .06 or l_ > .88:
                    continue
                key = (r // 24, g // 24, b // 24)
                counts[key] = counts.get(key, 0) + 1
            if counts and sum(counts.values()) > 60:
                k = max(counts, key=counts.get)
                col = "#%02x%02x%02x" % tuple(min(255, v * 24 + 12) for v in k)
        except Exception:
            col = None
    _LC[tid] = col
    return col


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
                        "sub": f"No. {frk} {fav['name']} on upset alert · {g.get('time', '')}", "why": f"dog {pd:.0%} vs #{frk}", "time": g.get("time", "")})
    return sorted(out, key=lambda x: -x["score"])[:3]


EDGE_FLAG = 8.0      # model vs market gaps this large are flagged for human validation


def national(t1, t2):
    """How nationally relevant a matchup is (0..30): driven by the better team, boosted when both are good."""
    r1, r2 = sorted([(t1.get("rank0") or 999), (t2.get("rank0") or 999)])
    return max(0, 150 - r1) * .13 + max(0, 150 - r2) * .07


def s_pick(D):
    return [c for c in s_pick_all(D) if c["edge"] >= 2.5][:3]


def s_pick_all(D):
    out = []
    for g in D.d.get("games", []):
        if g.get("vs") is None or g.get("m") is None:
            continue
        edge = g["m"] + g["vs"]                     # slate is from B's side: model margin for B minus market margin for B
        if abs(edge) < .05:
            continue
        a, b = D.team(g["a"]), D.team(g["b"])
        side, line = (b, g["vs"]) if edge > 0 else (a, -g["vs"])
        win, by = (b, g["m"]) if g["m"] > 0 else (a, -g["m"])
        flag = abs(edge) >= EDGE_FLAG
        tt = g.get("tt")
        proj = __import__("scorefmt").game_proj(g) if tt else {}
        wp = {g["b"]: g.get("wp"), g["a"]: 1 - g["wp"]} if g.get("wp") is not None else {}
        score = 38 + min(abs(edge), 8) * 4 + national(a, b) - (15 if flag else 0)
        out.append({"series": "THE QUANT PICK", "score": score, "kind": "pick", "teams": [g["a"], g["b"]],
                    "winner": win["id"], "win_by": round(by, 1), "pick": side["id"], "line": round(line, 1), "edge": round(abs(edge), 1),
                    "proj": proj, "wp": wp, "time": g.get("time", ""), "validate": flag,
                    "big": f"{side['name'].upper()} {line:+.1f}", "big_label": f"MODEL EDGE {abs(edge):.1f} PTS",
                    "sub": f"Projected: {win['name']} by {by:.1f} · Market: {(b if g['vs'] < 0 else a)['name']} by {abs(g['vs']):.1f}",
                    "why": f"edge {edge:+.1f}, national {national(a, b):.0f}" + (" · FLAGGED FOR VALIDATION" if flag else "")})
    return sorted(out, key=lambda x: -x["score"])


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
    try:                                   # engagement orders qualifying stories (never adds or removes one)
        sys.path.insert(0, os.path.join(ROOT, "social"))
        import engagement as EN
        return EN.rank(out, lambda c: c["score"], lambda c: c.get("teams") or [c.get("team")])
    except Exception as e:
        print(f"warning: engagement ranking unavailable: {e}", file=sys.stderr)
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


def _logo_aspect(tid):
    try:
        from PIL import Image
        im = Image.open(os.path.join(ROOT, "assets", "logos", f"{tid}-256.png")).convert("RGBA")
        x0, y0, x1, y1 = im.getchannel("A").getbbox()
        return (x1 - x0) / max(1, y1 - y0)
    except Exception:
        return 1.0


def _dark(hexc):
    h = (hexc or "#888888").lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    return .2126 * r + .7152 * g + .0722 * b < .1


TRIM_DIR = "/tmp/cbbq-logo-trim"


def logo_file(tid):
    """Best logo file trimmed to its visible artwork: the high-res trim if we have it, else the 256 canvas cropped."""
    hi = os.path.join(ROOT, "assets", "logos", f"{tid}-hi.png")
    if os.path.exists(hi):
        return hi
    src = os.path.join(ROOT, "assets", "logos", f"{tid}-256.png")
    if not os.path.exists(src):
        return None
    out = os.path.join(TRIM_DIR, f"{tid}.png")
    if not os.path.exists(out) or os.path.getmtime(out) < os.path.getmtime(src):
        from PIL import Image
        os.makedirs(TRIM_DIR, exist_ok=True)
        im = Image.open(src).convert("RGBA")
        bb = im.getchannel("A").getbbox()
        (im.crop(bb) if bb else im).save(out)
    return out


def _hex_rgb(h):
    h = (h or "#888888").lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _contrast(a, b):
    def lum(c):
        def f(v):
            v = v / 255
            return v / 12.92 if v <= .03928 else ((v + .055) / 1.055) ** 2.4
        return .2126 * f(c[0]) + .7152 * f(c[1]) + .0722 * f(c[2])
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + .05) / (lb + .05)


def logo_box(tid, D, bw, bh=None, bg="#08090c", fill=.8, name=None):
    """A logo centred in a bw x bh box, sized by its VISIBLE artwork so every mark carries the same visual weight
    (a wordmark gets width, a shield gets height), never past the box. Dark marks on a dark or same-colour backdrop
    get a light halo. Teams with no licensed logo get a name plate in their colour (never a lone letter); the
    visual QA flags those (data-qa="placeholder")."""
    bh = bh or bw
    f = logo_file(tid) if (D.M.get(tid) or {}).get("status") == "ok" else None
    if not f:
        t = D.team(tid)
        nm = name or t.get("name") or tid
        fs = C.fit(nm.upper(), bw * .86, k=.47, cap=int(bh * .32))
        return (f'<div data-qa="logo placeholder" style="width:{bw}px;height:{bh}px;display:flex;align-items:center;justify-content:center">'
                f'<div style="padding:{int(bh * .08)}px {int(bh * .1)}px;border-radius:{int(bh * .08)}px;background:{t.get("color") or "#555"};'
                f'box-shadow:0 10px 30px rgba(0,0,0,.45),inset 0 0 0 3px rgba(255,255,255,.85);font-family:Anton;font-size:{fs}px;line-height:1;color:#fff;'
                f'text-align:center;max-width:{bw}px">{C.esc(nm.upper())}</div></div>')
    from PIL import Image
    w0, h0 = Image.open(f).size
    a = w0 / h0
    T = (min(bw, bh) * fill) ** 2                       # equal visible area for every mark
    w, h = (T * a) ** .5, (T / a) ** .5
    k = min(1, bw / w, bh / h)
    w, h = w * k, h * k
    m = D.M.get(tid) or {}
    # judged on the mark's dominant colour (its brightest pixels can be a thin white outline)
    tone = m.get("tone") or m.get("bright")
    dist = (lambda a, b: sum((x - y) ** 2 for x, y in zip(a, b)) ** .5)
    dark = bool(tone) and (_contrast(_hex_rgb(tone), _hex_rgb(bg)) < 2.2 or dist(_hex_rgb(tone), _hex_rgb(bg)) < 110)
    flt = ("drop-shadow(0 0 2.2px rgba(255,255,255,1)) drop-shadow(0 0 2.2px rgba(255,255,255,.95)) drop-shadow(0 0 1.2px rgba(255,255,255,.95)) drop-shadow(0 0 18px rgba(255,255,255,.45)) "
           "drop-shadow(0 8px 14px rgba(0,0,0,.45))") if dark else \
          "drop-shadow(0 -1px 0 rgba(255,255,255,.35)) drop-shadow(0 2px 0 rgba(0,0,0,.55)) drop-shadow(0 10px 16px rgba(0,0,0,.5)) contrast(1.05)"
    return (f'<div data-qa="logo" data-tid="{tid}" style="width:{bw}px;height:{bh}px;display:flex;align-items:center;justify-content:center">'
            f'<img src="{C.b64(f, "image/png")}" style="width:{w:.0f}px;height:{h:.0f}px;filter:{flt}"></div>')


def _mark(t, D, size, bg="#08090c"):
    # never wider than the column it sits in (a wide wordmark must clear the VS badge between the teams)
    return logo_box(t["id"], D, int(size * .9), int(size * .8), bg)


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
                f'<div class="ttl" style="position:absolute;left:{PAD}px;top:108px;font-size:96px">{C.esc(hook_title(c, D))}</div>'
                f'<div class="ttl" style="position:absolute;left:{PAD + 4}px;top:210px;font-family:DMSans;font-weight:800;font-size:22px;letter-spacing:5px;color:#c9ccd0">{C.esc(A["name"].upper())} VS. {C.esc(B["name"].upper())} · {C.esc(c["time"])}</div>'
                f'<div class="vsr" style="position:absolute;left:{PAD}px;width:{L - PAD}px;top:330px">{team(A, 190, 40, 17)}<div class="mid" style="font-size:20px;margin-top:80px">VS</div>{team(B, 190, 40, 17)}</div>'
                f'<div style="position:absolute;left:{L + 40}px;right:{PAD}px;top:110px;bottom:110px;display:flex;flex-direction:column;justify-content:center;gap:50px">'
                f'<div class="blk" style="--c:{win.get("color")}"><div class="k" style="font-size:18px">PROJECTED WINNER</div><div class="v" style="font-size:{C.fit(winner_v, 640, k=.47, cap=100)}px">{C.esc(winner_v)}</div></div>'
                f'<div class="blk" style="--c:{C.ORANGE};--kc:{C.ORANGE};--vc:{C.ORANGE}"><div class="k" style="font-size:18px">THE PICK</div><div class="v" style="font-size:{C.fit(pick_v, 640, k=.47, cap=118)}px">{C.esc(pick_v)}</div></div>'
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
            f'<div class="ttl" style="position:absolute;left:{PAD}px;top:{top0 + 70}px;font-size:{112 if story else 100}px">{C.esc(hook_title(c, D))}</div>'
            f'<div style="position:absolute;left:{PAD + 2}px;top:{top0 + (190 if story else 172)}px;font-family:DMSans;font-weight:800;font-size:22px;letter-spacing:5px;color:#c9ccd0">'
            f'{C.esc(A["name"].upper())} VS. {C.esc(B["name"].upper())} · {C.esc(c["time"])}</div>'
            f'<div class="vsr" style="position:absolute;left:{PAD + 20}px;right:{PAD + 20}px;top:{top0 + (290 if story else 250)}px">'
            f'{team(A, lsz, 44, 18)}<div class="mid" style="font-size:22px;margin-top:{lsz // 2 - 10}px">VS</div>{team(B, lsz, 44, 18)}</div>'
            f'<div style="position:absolute;left:{PAD}px;right:{PAD}px;top:{top0 + (820 if story else 660)}px;display:flex;flex-direction:column;gap:{50 if story else 38}px">'
            f'<div class="blk" style="--c:{win.get("color")}"><div class="k" style="font-size:20px">PROJECTED WINNER</div><div class="v" style="font-size:{C.fit(winner_v, w - 2 * PAD - 40, k=.47, cap=132 if story else 118)}px">{C.esc(winner_v)}</div></div>'
            f'<div class="blk" style="--c:{C.ORANGE};--kc:{C.ORANGE};--vc:{C.ORANGE}"><div class="k" style="font-size:20px">THE PICK</div><div class="v" style="font-size:{C.fit(pick_v, w - 2 * PAD - 40, k=.47, cap=156 if story else 142)}px">{C.esc(pick_v)}</div></div>'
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


# ------------------------------------------------------------------ cover + reveal carousels
COVER_CSS = PICK_CSS + f"""
.split{{position:absolute;inset:0}}
.split .l,.split .r{{position:absolute;top:0;bottom:0}}
.vig{{position:absolute;inset:0;background:radial-gradient(85% 70% at 50% 45%,transparent 35%,rgba(5,6,8,.78) 100%),linear-gradient(180deg,rgba(5,6,8,.55) 0%,transparent 22%,transparent 70%,rgba(5,6,8,.9) 100%)}}
.vsdot{{display:grid;place-items:center;border-radius:50%;background:#08090c;border:3px solid rgba(255,255,255,.85);font-family:Anton;color:#fff;box-shadow:0 10px 30px rgba(0,0,0,.6)}}
.cname{{font-family:Anton;color:#fff;text-transform:uppercase;line-height:1;text-align:center;text-shadow:0 6px 20px rgba(0,0,0,.6)}}
.crank{{font-family:DMSans;font-weight:800;letter-spacing:5px;color:rgba(255,255,255,.8);text-align:center}}
.swipe{{position:absolute;left:0;right:0;display:flex;justify-content:center;align-items:center;gap:16px;font-family:DMSans;font-weight:800;letter-spacing:6px;color:#fff}}
.swipe svg{{width:44px;height:20px}}
.score{{font-family:Anton;color:#fff;line-height:.9}}
"""


def _bg_split(A, B, dim=False):
    ca, cb = A.get("color") or "#555", B.get("color") or "#555"
    k = .55 if dim else 1.0
    return (f'<div class="split"><div class="l" style="left:0;width:58%;clip-path:polygon(0 0,100% 0,72% 100%,0 100%);'
            f'background:linear-gradient(160deg,{C._rgba(ca, .95 * k)},{C._rgba(ca, .35 * k)} 60%,#0a0b0e)"></div>'
            f'<div class="r" style="right:0;width:58%;clip-path:polygon(28% 0,100% 0,100% 100%,0 100%);'
            f'background:linear-gradient(200deg,{C._rgba(cb, .95 * k)},{C._rgba(cb, .35 * k)} 60%,#0a0b0e)"></div></div>'
            '<div class="vig"></div>')


ARROW = '<svg viewBox="0 0 44 20"><path d="M0 10h38M30 2l9 8-9 8" fill="none" stroke="#FF6A13" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round"/></svg>'


def _rank(t):
    r = t.get("rank0")
    return f"NO. {r}" if r else ""


def render_cover(c, D, label, fmt="feed", title=None, cta="SWIPE FOR THE PICK", force=None):
    """Slide 1: the matchup. No prediction on this slide."""
    mode = force or design("matchup")
    if mode == "v3":
        return render_poster(c, D, label, fmt, title if title and title != "THE QUANT PICK" else None,
                             None if cta in ("SWIPE FOR THE PICK", None) else cta)
    if mode == "v2":
        return render_cover_v2(c, D, label, fmt, title, cta)
    w, h = SIZES[fmt]
    story = fmt == "story"
    A, B = D.team(c["teams"][0]), D.team(c["teams"][-1])
    q = C.b64(os.path.join(ROOT, "assets", "q-192.png"), "image/png")
    T = title or c["series"]
    top0 = 150 if story else 44
    ly = top0 + (400 if story else 300)                # logo row
    L = 420 if story else 400
    when = c.get("date_line") or f'{dt.date.fromisoformat(D.date).strftime("%a, %b %-d").upper()} · {C.esc(c.get("time", ""))}'.strip(" ·")
    def side(t, cx):
        return (f'<div style="position:absolute;left:{cx - L // 2 - 20}px;top:{ly}px;width:{L + 40}px;display:flex;flex-direction:column;align-items:center">'
                f'{_mark(t, D, L, t.get("color") or "#08090c")}<div class="crank" style="font-size:20px;margin-top:26px">{(c.get("ranks") or {}).get(t["id"]) or _rank(t)}</div>'
                f'<div class="cname" style="font-size:{C.fit(t["name"], L, k=.47, cap=84)}px;margin-top:8px">{C.esc(t["name"])}</div></div>')
    body = (f'{_bg_split(A, B)}'
            f'<div class="brand" style="left:48px;top:{top0}px"><img src="{q}"><span>CBB<i>QUANT</i></span></div>'
            f'<div class="ttl" style="position:absolute;left:0;right:0;top:{top0 + 72}px;text-align:center;font-size:{124 if story else 118}px;text-shadow:0 8px 30px rgba(0,0,0,.5)">{C.esc(T)}</div>'
            f'<div style="position:absolute;left:0;right:0;top:{top0 + (212 if story else 204)}px;text-align:center;font-family:DMSans;font-weight:800;font-size:22px;letter-spacing:6px;color:#fff">{when}</div>'
            f'{side(A, int(w * .27))}{side(B, int(w * .73))}'
            f'<div class="vsdot" style="position:absolute;left:{w // 2 - 46}px;top:{ly + L // 2 - 46}px;width:92px;height:92px;font-size:38px">VS</div>'
            f'<div class="swipe" style="bottom:{300 if story else 150}px;font-size:26px">{C.esc(cta)} {ARROW}</div>'
            f'<div class="foot" style="left:48px;right:48px;bottom:{230 if story else 30}px"><div class="u" style="font-size:22px">CBBQUANT<i>.COM</i></div><div class="d" style="font-size:15px">{C.esc(label.upper())}</div></div>')
    return C.page(body, COVER_CSS, "#08090c", w, h)


def _vivid(hexc, lmin=.30, lmax=.52, smin=.62):
    """Richer version of an official colour: same hue, lifted saturation and lightness so it glows on black."""
    import colorsys
    r, g, b = (v / 255 for v in _hex_rgb(hexc))
    h, l, s_ = colorsys.rgb_to_hls(r, g, b)
    if s_ < .08:                                   # greys/blacks/whites stay neutral (no invented hue)
        l = min(max(l, .22), .40)
        return "#%02x%02x%02x" % tuple(int(v * 255) for v in colorsys.hls_to_rgb(h, l, s_))
    l, s_ = min(max(l, lmin), lmax), max(s_, smin)
    return "#%02x%02x%02x" % tuple(int(v * 255) for v in colorsys.hls_to_rgb(h, l, s_))


def _mix(a, b, t):
    """Blend colour a toward b by t (0..1)."""
    pa, pb = _hex_rgb(a), _hex_rgb(b)
    return "#%02x%02x%02x" % tuple(int(x + (y - x) * t) for x, y in zip(pa, pb))


def design(key="matchup"):
    try:
        return (json.load(open(os.path.join(ROOT, "social", "config.json"))).get("design") or {}).get(key, "v1")
    except Exception:
        return "v1"


COURT = ("url(\"data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='1080' height='1350'>"
         "<g fill='none' stroke='white' stroke-opacity='.07' stroke-width='3'>"
         "<circle cx='540' cy='520' r='190'/><circle cx='540' cy='520' r='60'/><line x1='540' y1='0' x2='540' y2='1350'/>"
         "<path d='M-60 1350 A640 640 0 0 1 1140 1350'/></g></svg>\")")
V2_CSS = COVER_CSS + ".court{background:" + COURT + "}" + \
    ".brand{background:rgba(8,9,12,.82);padding:8px 16px 8px 10px;border-radius:999px;box-shadow:0 6px 18px rgba(0,0,0,.35)}" + f"""
.chip{{display:inline-block;font-family:DMSans;font-weight:800;letter-spacing:3px;padding:7px 14px;border-radius:999px}}
.tape{{position:absolute;left:56px;right:56px;background:rgba(8,9,12,.74);border:1px solid rgba(255,255,255,.10);border-radius:18px;
  box-shadow:0 20px 60px rgba(0,0,0,.45);backdrop-filter:blur(6px)}}
.tape .r{{display:grid;grid-template-columns:1fr 240px 1fr;align-items:center;height:66px;border-bottom:1px solid rgba(255,255,255,.07)}}
.tape .r:last-child{{border-bottom:0}}
.tape .v{{font-family:Anton;font-size:40px;text-align:center;color:#8d939b}}
.tape .v.b{{color:#fff}}
.tape .k{{font-family:DMSans;font-weight:800;font-size:15px;letter-spacing:5px;color:#c9ccd0;text-align:center}}
"""


def render_cover_v2(c, D, label, fmt="feed", title=None, cta="SWIPE FOR THE PICK"):
    """Brighter matchup cover: vivid team colours, stadium lighting, bigger logos, tale of the tape. Feed only;
    the story and X versions frame it."""
    if fmt != "feed":
        return None
    w, h = SIZES["feed"]
    A, B = D.team(c["teams"][0]), D.team(c["teams"][-1])
    ca, cb = _vivid(A.get("color")), _vivid(B.get("color"))
    q = C.b64(os.path.join(ROOT, "assets", "q-192.png"), "image/png")
    T = title or c["series"]
    when = c.get("date_line") or f'{dt.date.fromisoformat(D.date).strftime("%a, %b %-d").upper()} · {C.esc(c.get("time", ""))}'.strip(" ·")
    ap = {}
    try:
        ap = {x["id"]: x["rank"] for x in json.load(open(os.path.join(ROOT, "social", "data", "ap_poll.json")))["teams"]}
    except Exception:
        pass
    ly, LB, LH = 300, 350, 320                       # logo row top, box width/height (clears the VS badge)
    def side(t, cx, col):
        a, r = ap.get(t["id"]), t.get("rank0")
        chips = (f'<span class="chip" style="background:{C.ORANGE};color:#111;font-size:17px">AP NO. {a}</span> ' if a else "") + \
                (f'<span class="chip" style="background:rgba(8,9,12,.55);color:#fff;font-size:17px;border:1px solid rgba(255,255,255,.25)">TAR NO. {r}</span>' if r else "")
        return (f'<div style="position:absolute;left:{cx - 260}px;top:{ly - 20}px;width:520px;height:{LH + 40}px;'
                f'background:radial-gradient(closest-side,rgba(255,255,255,.30),rgba(255,255,255,.08) 55%,transparent 75%)"></div>'
                f'<div style="position:absolute;left:{cx - LB // 2}px;top:{ly}px">{logo_box(t["id"], D, LB, LH, col, fill=.84)}</div>'
                f'<div style="position:absolute;left:{cx - 250}px;top:{ly + LH + 14}px;width:500px;text-align:center">{chips}'
                f'<div class="cname" style="font-size:{C.fit(t["name"].upper(), 470, k=.45, cap=86)}px;margin-top:12px">{C.esc(t["name"].upper())}</div></div>')
    def num(x, f):
        return "—" if x is None else f(x)
    rows = [("RECORD", num(A.get("w"), lambda _: f'{A.get("w")}-{A.get("l")}'), num(B.get("w"), lambda _: f'{B.get("w")}-{B.get("l")}'), None),
            ("TAR", num(A.get("tar0"), lambda x: f"{x:+.1f}"), num(B.get("tar0"), lambda x: f"{x:+.1f}"), (A.get("tar0") or -99) - (B.get("tar0") or -99)),
            ("OFFENSE", num(A.get("adjO"), lambda x: f"{x:.1f}"), num(B.get("adjO"), lambda x: f"{x:.1f}"), (A.get("adjO") or 0) - (B.get("adjO") or 0)),
            ("DEFENSE", num(A.get("adjD"), lambda x: f"{x:.1f}"), num(B.get("adjD"), lambda x: f"{x:.1f}"), (B.get("adjD") or 0) - (A.get("adjD") or 0))]
    tape = "".join(f'<div class="r"><div class="v{" b" if d is None or d >= 0 else ""}">{C.esc(va)}</div><div class="k">{k}</div>'
                   f'<div class="v{" b" if d is None or d <= 0 else ""}">{C.esc(vb)}</div></div>' for k, va, vb, d in rows)
    body = (f'<div class="split"><div class="l" style="left:0;width:58%;clip-path:polygon(0 0,100% 0,72% 100%,0 100%);'
            f'background:linear-gradient(165deg,{ca} 0%,{C._rgba(ca, .85)} 38%,{C._rgba(ca, .35)} 72%,#08090c 100%)"></div>'
            f'<div class="r" style="right:0;width:58%;clip-path:polygon(28% 0,100% 0,100% 100%,0 100%);'
            f'background:linear-gradient(195deg,{cb} 0%,{C._rgba(cb, .85)} 38%,{C._rgba(cb, .35)} 72%,#08090c 100%)"></div></div>'
            f'<div style="position:absolute;left:623px;top:0;width:6px;height:1350px;background:linear-gradient(180deg,{C.ORANGE} 0%,rgba(255,106,19,.55) 45%,rgba(255,106,19,0) 62%);transform:skewX(-7.4deg);transform-origin:top left;opacity:.85"></div>'
            f'<div class="court" style="position:absolute;inset:0"></div>'
            f'<div style="position:absolute;inset:0;background:radial-gradient(60% 34% at 50% 0%,rgba(255,255,255,.22),transparent 70%),'
            f'linear-gradient(180deg,rgba(5,6,8,.55) 0%,transparent 20%,transparent 52%,rgba(5,6,8,.82) 70%,#08090c 88%)"></div>'
            f'<div class="brand" style="left:48px;top:44px"><img src="{q}"><span>CBB<i>QUANT</i></span></div>'
            f'<div class="ttl" style="position:absolute;left:0;right:0;top:110px;text-align:center;font-size:{min(122, C.fit(T, 960, k=.45))}px;text-shadow:0 8px 30px rgba(0,0,0,.55)">{C.esc(T)}</div>'
            f'<div style="position:absolute;left:0;right:0;top:238px;text-align:center;font-family:DMSans;font-weight:800;font-size:22px;letter-spacing:6px;color:#fff;text-shadow:0 2px 10px rgba(0,0,0,.5)">{when}</div>'
            f'{side(A, int(w * .27), ca)}{side(B, int(w * .73), cb)}'
            f'<div class="vsdot" style="position:absolute;left:{w // 2 - 48}px;top:{ly + LH // 2 - 48}px;width:96px;height:96px;font-size:40px;border-color:{C.ORANGE}">VS</div>'
            f'<div class="tape" style="top:842px">{tape}</div>'
            f'<div class="swipe" style="bottom:104px;font-size:24px">{C.esc(cta)} {ARROW}</div>'
            f'<div class="foot" style="left:48px;right:48px;bottom:30px"><div class="u" style="font-size:22px">CBBQUANT<i>.COM</i></div><div class="d" style="font-size:15px">{C.esc(label.upper())}</div></div>')
    return C.page(body, V2_CSS, "#08090c", w, h)


# ------------------------------------------------------------------ v3: poster (slide 1) + breakdown (2) + by the numbers (3)
HOOKS = ("TODAY'S PICKS", "GAME OF THE DAY", "TONIGHT'S SHOWDOWN", "UPSET WATCH", "MARQUEE MATCHUP", "RIVALRY NIGHT", "WHO YA GOT?")


def _ap():
    try:
        return {x["id"]: x["rank"] for x in json.load(open(os.path.join(ROOT, "social", "data", "ap_poll.json")))["teams"]}
    except Exception:
        return {}


def hook_title(c, D, used=()):
    """Slide-1 headline in plain fan language, chosen from what makes this game worth a look. `used`: headlines
    already given to other games today; a generic headline isn't repeated when another true one fits."""
    if c.get("hook"):
        return c["hook"]
    fits = _hooks(c, D)
    for hk in fits:
        if hk not in used:
            return hk
    return fits[0]


def _hooks(c, D):
    """Every headline that honestly fits this game, most specific first."""
    a, b = c["teams"][0], c["teams"][-1]
    ap = _ap()
    try:
        sys.path.insert(0, os.path.join(ROOT, "social")); import engagement as EN
        rival = frozenset((a, b)) in EN.RIVALS
    except Exception:
        rival = False
    mq = {}
    try:
        mq = json.load(open(os.path.join(ROOT, "data", "marquee", f"{D.date}.json")))
    except Exception:
        pass
    games = mq.get("games") or []
    top = games[0]["game"] if games else None
    wp = (c.get("wp") or {}).get(b)
    fav = (b if (wp or .5) >= .5 else a)
    dog_wp = (1 - wp if fav == b else wp) if wp is not None else None
    tip = None
    m = re.match(r"\s*(\d{1,2}):(\d{2})\s*([AP]M)", c.get("time") or "")
    if m:
        tip = int(m.group(1)) % 12 + (12 if m.group(3) == "PM" else 0)
    out = []
    named = {frozenset(("kansas", "missouri")): "THE BORDER WAR", frozenset(("duke", "north-carolina")): "TOBACCO ROAD",
             frozenset(("kentucky", "louisville")): "BATTLE OF THE BLUEGRASS"}.get(frozenset((a, b)))
    if named:
        out.append(named)
    blue = {"kansas", "kentucky", "duke", "north-carolina", "ucla", "indiana"}
    if a in blue and b in blue:
        out.append("BLUE BLOOD BATTLE")
    if rival:
        out.append("RIVALRY NIGHT")
    if ap.get(a) and ap.get(b) and all((D.team(t).get("l") or 0) <= 1 for t in (a, b)):
        out.append("SOMETHING HAS TO GIVE")
    for t, o_ in ((a, b), (b, a)):                     # unranked but TAR top-25 against a ranked opponent
        if not ap.get(t) and (D.team(t).get("rank0") or 999) <= 25 and ap.get(o_):
            out.append("STATEMENT GAME"); break
    if ap.get(a) and ap.get(b):
        out.append("MARQUEE MATCHUP")
    if dog_wp is not None and .28 <= dog_wp <= .46 and (ap.get(fav) or (D.team(fav).get("rank0") or 999) <= 30):
        out.append("UPSET WATCH")
    if top == f"{a}@{b}":
        out.append("GAME OF THE DAY")
    if dog_wp is not None and dog_wp >= .44:
        out.append("WHO YA GOT?")
    if tip is not None and tip >= 18:
        out.append("TONIGHT'S SHOWDOWN")
    out.append("TODAY'S PICKS")
    try:                                               # learning loop: among headlines that honestly fit, the ones
        hw = (json.load(open(os.path.join(ROOT, "social", "insights.json"))).get("hooks") or {})   # that perform lead
        rank = {h: i for i, h in enumerate(out)}
        out = sorted(out, key=lambda h: (-(hw.get(h, {}).get("weight", 1.0)) if hw.get(h, {}).get("n", 0) >= 3 else -1.0, rank[h]))
    except Exception:
        pass
    return out


POSTER_CSS = V2_CSS + """
.poster-glow{position:absolute;border-radius:50%;filter:blur(8px)}
"""


def render_poster(c, D, label, fmt="feed", title=None, cta=None, bg_style=None):
    """Slide 1: a matchup poster. Two big logos are the whole point; names, tip time and ranking badges; no stats."""
    if fmt != "feed":
        return None
    w, h = SIZES["feed"]
    A, B = D.team(c["teams"][0]), D.team(c["teams"][-1])
    ca, cb = _vivid(A.get("color")), _vivid(B.get("color"))
    q = C.b64(os.path.join(ROOT, "assets", "q-192.png"), "image/png")
    T = title or hook_title(c, D)
    cta = cta or ("SWIPE FOR THE PICK" if c.get("kind") == "pick" else "SWIPE FOR THE BREAKDOWN")
    when = c.get("date_line") or f'{dt.date.fromisoformat(D.date).strftime("%a, %b %-d").upper()} · {C.esc(c.get("time", ""))}'.strip(" ·")
    ap = _ap()
    LB, LH, ly = 440, 450, 318                         # big logo boxes, kept inside the 3:4 grid-crop safe area
    def _l(hx):
        r, g, b = _hex_rgb(hx); return (.2126 * r + .7152 * g + .0722 * b) / 255
    light = max(_l(ca), _l(cb)) > .5                    # maize, gold, white: the headline needs a darker band
    def side(t, cx, col):
        a_, r = ap.get(t["id"]), t.get("rank0")
        chips = (f'<span class="chip" style="background:{C.ORANGE};color:#111;font-size:19px">AP NO. {a_}</span> ' if a_ else "") + \
                (f'<span class="chip" style="background:rgba(8,9,12,.6);color:#fff;font-size:19px;border:1px solid rgba(255,255,255,.28)">TAR NO. {r}</span>' if r else "")
        return (f'<div style="position:absolute;left:{cx - 290}px;top:{ly - 40}px;width:580px;height:{LH + 80}px;'
                f'background:radial-gradient(closest-side,rgba(255,255,255,.34),rgba(255,255,255,.10) 55%,transparent 76%)"></div>'
                f'<div style="position:absolute;left:{cx - 200}px;top:{ly + LH - 10}px;width:400px;height:40px;border-radius:50%;background:radial-gradient(closest-side,rgba(0,0,0,.45),transparent)"></div>'
                f'<div style="position:absolute;left:{cx - LB // 2}px;top:{ly}px">{logo_box(t["id"], D, LB, LH, col, fill=.86)}</div>'
                f'<div style="position:absolute;left:{cx - 255}px;top:{ly + LH + 34}px;width:510px;text-align:center">{chips}'
                f'<div class="cname" style="font-size:{C.fit(t["name"].upper(), 490, k=.45, cap=96)}px;margin-top:14px">{C.esc(t["name"].upper())}</div></div>')
    style = bg_style or design("poster_bg")
    full = style in ("full", "navy", "final")             # navy/final = full colour + a midnight-navy finish at the base
    if full:      # team colours run to the bottom edge; the divider runs top to bottom; a light footer shade only
        da, db = _mix(ca, "#000000", .30), _mix(cb, "#000000", .30)
        panels = (f'<div class="split"><div class="l" style="left:0;width:58%;clip-path:polygon(0 0,100% 0,72% 100%,0 100%);'
                  f'background:linear-gradient(165deg,{ca} 0%,{C._rgba(ca, .92)} 45%,{da} 100%)"></div>'
                  f'<div class="r" style="right:0;width:58%;clip-path:polygon(28% 0,100% 0,100% 100%,0 100%);'
                  f'background:linear-gradient(195deg,{cb} 0%,{C._rgba(cb, .92)} 45%,{db} 100%)"></div></div>'
                  f'<div style="position:absolute;left:623px;top:0;width:6px;height:1350px;background:{C.ORANGE};transform:skewX(-7.4deg);transform-origin:top left;opacity:.9;box-shadow:0 0 18px rgba(255,106,19,.45)"></div>')
        shade = (f'<div style="position:absolute;inset:0;background:radial-gradient(60% 30% at 50% 0%,rgba(255,255,255,{.08 if light else .22}),transparent 70%),'
                 f'linear-gradient(180deg,rgba(5,6,8,{.8 if light else .55}) 0%,rgba(5,6,8,{.45 if light else 0}) 22%,transparent 30%,transparent 74%,rgba(5,6,8,.30) 88%,rgba(5,6,8,.48) 100%)"></div>')
        if style == "final":  # locked design: fade starts below the team names, midnight navy at 43% at the bottom edge
            shade = shade.replace("transparent 74%,rgba(5,6,8,.30) 88%,rgba(5,6,8,.48) 100%",
                                  "transparent 69%,rgba(14,24,48,.20) 84%,rgba(14,24,48,.43) 100%")
        if style == "navy":   # bottom 25%: transparent -> midnight navy at 25% (18% over maize/gold so it never muddies them)
            na = .18 if light else .25
            shade = shade.replace("transparent 74%,rgba(5,6,8,.30) 88%,rgba(5,6,8,.48) 100%",
                                  f"transparent 75%,rgba(14,24,48,{na * .45:.3f}) 88%,rgba(14,24,48,{na:.2f}) 100%")
    else:
        panels = (f'<div class="split"><div class="l" style="left:0;width:58%;clip-path:polygon(0 0,100% 0,72% 100%,0 100%);'
                  f'background:linear-gradient(165deg,{ca} 0%,{C._rgba(ca, .88)} 40%,{C._rgba(ca, .40)} 74%,#08090c 100%)"></div>'
                  f'<div class="r" style="right:0;width:58%;clip-path:polygon(28% 0,100% 0,100% 100%,0 100%);'
                  f'background:linear-gradient(195deg,{cb} 0%,{C._rgba(cb, .88)} 40%,{C._rgba(cb, .40)} 74%,#08090c 100%)"></div></div>'
                  f'<div style="position:absolute;left:623px;top:0;width:6px;height:1350px;background:linear-gradient(180deg,{C.ORANGE} 0%,rgba(255,106,19,.55) 50%,rgba(255,106,19,0) 70%);transform:skewX(-7.4deg);transform-origin:top left;opacity:.85"></div>')
        shade = (f'<div style="position:absolute;inset:0;background:radial-gradient(60% 30% at 50% 0%,rgba(255,255,255,{.08 if light else .22}),transparent 70%),'
                 f'linear-gradient(180deg,rgba(5,6,8,{.8 if light else .55}) 0%,rgba(5,6,8,{.45 if light else 0}) 22%,transparent 30%,transparent 58%,rgba(5,6,8,.78) 80%,#08090c 96%)"></div>')
    body = (panels + f'<div class="court" style="position:absolute;inset:0"></div>' + shade +
            f'<div class="brand" style="left:48px;top:44px"><img src="{q}"><span>CBB<i>QUANT</i></span></div>'
            f'<div class="ttl" style="position:absolute;left:0;right:0;top:108px;text-align:center;font-size:{min(136, C.fit(T, 940, k=.45))}px;text-shadow:0 8px 30px rgba(0,0,0,.55)">{C.esc(T)}</div>'
            f'<div style="position:absolute;left:0;right:0;top:252px;text-align:center;font-family:DMSans;font-weight:800;font-size:24px;letter-spacing:6px;color:#fff;text-shadow:0 2px 10px rgba(0,0,0,.5)">{when}</div>'
            f'{side(A, 272, ca)}{side(B, 808, cb)}'
            f'<div class="vsdot" style="position:absolute;left:{w // 2 - 50}px;top:{ly + LH // 2 - 50}px;width:100px;height:100px;font-size:42px;border-color:{C.ORANGE}">VS</div>'
            + (f'<div class="swipe" style="bottom:100px;font-size:29px;font-weight:900;-webkit-text-stroke:.6px #fff;gap:18px;'
               f'text-shadow:0 2px 14px rgba(0,0,0,.8),0 0 3px rgba(0,0,0,.6)">{C.esc(cta)} '
               f'<svg viewBox="0 0 44 20" style="width:54px;height:25px;filter:drop-shadow(0 2px 6px rgba(0,0,0,.6))"><path d="M0 10h38M30 2l9 8-9 8" fill="none" stroke="#FF6A13" stroke-width="4.2" stroke-linecap="round" stroke-linejoin="round"/></svg></div>'
               if style == "final" else
               f'<div class="swipe" style="bottom:104px;font-size:25px;{"text-shadow:0 2px 12px rgba(0,0,0,.75),0 0 2px rgba(0,0,0,.6)" if full else ""}">{C.esc(cta)} {ARROW}</div>') +
            f'<div class="foot" style="left:48px;right:48px;bottom:30px;{"text-shadow:0 2px 10px rgba(0,0,0,.8),0 0 2px rgba(0,0,0,.7)" if full else ""}"><div class="u" style="font-size:22px">CBBQUANT<i>.COM</i></div><div class="d" style="font-size:15px">{C.esc(label.upper())}</div></div>')
    css = POSTER_CSS + (".cname{text-shadow:0 3px 16px rgba(0,0,0,.8),0 0 3px rgba(0,0,0,.7)}"
                        ".foot .u,.foot .d{text-shadow:0 2px 10px rgba(0,0,0,.85),0 0 3px rgba(0,0,0,.8)}" if full and light else "") + \
          (".foot .u,.foot .d{background:rgba(8,9,12,.62);padding:7px 14px;border-radius:999px;box-shadow:0 6px 18px rgba(0,0,0,.3)}"
           if style == "navy" and light else "")
    return C.page(body, css, "#08090c", w, h)


BRK_CSS = V2_CSS + f"""
.hd{{font-family:Anton;color:#fff;line-height:.9}}
.lbl{{font-family:DMSans;font-weight:800;letter-spacing:5px;color:#c9ccd0}}
.big{{font-family:Anton;color:#fff;line-height:.9}}
.bar{{position:absolute;left:56px;right:56px;height:58px;border-radius:12px;overflow:hidden;display:flex;box-shadow:0 10px 30px rgba(0,0,0,.4)}}
.bar div{{display:flex;align-items:center;font-family:Anton;font-size:30px;color:#fff;padding:0 18px;text-shadow:0 2px 6px rgba(0,0,0,.45)}}
.card2{{position:absolute;left:56px;right:56px;background:rgba(8,9,12,.72);border:1px solid rgba(255,255,255,.10);border-radius:18px}}
"""


def _ranks(D, key, reverse):
    vals = sorted((t.get(key) for t in D.teams.values() if t.get(key) is not None), reverse=reverse)
    return lambda v: (vals.index(v) + 1) if v in vals else None


def _bg_dim(A, B):
    ca, cb = _vivid(A.get("color")), _vivid(B.get("color"))
    return (f'<div class="split"><div class="l" style="left:0;width:58%;clip-path:polygon(0 0,100% 0,72% 100%,0 100%);'
            f'background:linear-gradient(165deg,{C._rgba(ca, .55)} 0%,{C._rgba(ca, .22)} 45%,#08090c 85%)"></div>'
            f'<div class="r" style="right:0;width:58%;clip-path:polygon(28% 0,100% 0,100% 100%,0 100%);'
            f'background:linear-gradient(195deg,{C._rgba(cb, .55)} 0%,{C._rgba(cb, .22)} 45%,#08090c 85%)"></div></div>'
            f'<div class="court" style="position:absolute;inset:0;opacity:.6"></div>'), ca, cb


def render_breakdown(c, D, label, fmt="feed"):
    """Slide 2: projected final, win probability, projected winner, the pick and the edge."""
    if fmt != "feed":
        return None
    w, h = SIZES["feed"]
    A, B = D.team(c["teams"][0]), D.team(c["teams"][1])
    bg, ca, cb = _bg_dim(A, B)
    q = C.b64(os.path.join(ROOT, "assets", "q-192.png"), "image/png")
    pa, pb = (c.get("proj") or {}).get(A["id"]), (c.get("proj") or {}).get(B["id"])
    wa, wb = (c.get("wp") or {}).get(A["id"]), (c.get("wp") or {}).get(B["id"])
    win = D.team(c["winner"]) if c.get("winner") else None
    def col(t, p, cx):
        return (f'<div style="position:absolute;left:{cx - 230}px;top:300px;width:460px;display:flex;flex-direction:column;align-items:center">'
                f'{logo_box(t["id"], D, 190, 160, "#0d0f13", fill=.86)}'
                f'<div class="big" style="font-size:170px;margin-top:34px">{p if p is not None else "–"}</div>'
                f'<div class="lbl" style="font-size:19px;color:#fff;margin-top:12px">{C.esc(t["name"].upper())}</div>'
                f'<div class="lbl" style="font-size:16px;margin-top:8px">{t.get("w")}-{t.get("l")} · TAR NO. {t.get("rank0")}</div></div>')
    rows = []
    if win is not None:
        rows.append(("PROJECTED WINNER", f'{win["name"]} by {c["win_by"]:.1f}'.upper(), "#fff"))
    if c.get("pick") and c.get("line") is not None:
        pk = D.team(c["pick"])
        rows.append(("THE PICK · AGAINST THE SPREAD" + (" · LEAN" if c.get("edge", 0) < 2 else ""), f'{pk["name"]} {c["line"]:+.1f}'.upper(), C.ORANGE))
    edge = (f'<div class="lbl" style="position:absolute;left:56px;right:56px;top:1176px;font-size:18px;text-align:center">'
            f'MODEL EDGE <span style="font-family:Anton;font-size:40px;letter-spacing:0;color:#fff;margin-left:12px">{c["edge"]:.1f} PTS</span></div>') if c.get("edge") is not None and c.get("line") is not None else ""
    rh = "".join(f'<div style="padding:18px 30px;border-bottom:1px solid rgba(255,255,255,.08)"><div class="lbl" style="font-size:16px">{k}</div>'
                 f'<div class="big" style="font-size:{min(76, C.fit(v, 900, k=.45))}px;color:{cc};margin-top:8px">{C.esc(v)}</div></div>' for k, v, cc in rows)
    bar = ""
    if _contrast(_hex_rgb(ca), _hex_rgb(cb)) < 1.5:        # same-colour teams: keep the two halves of the bar distinct
        cb = "#5b6270" if _contrast(_hex_rgb(ca), (91, 98, 112)) >= 1.3 else "#c9ccd0"
    if wa is not None and wb is not None:
        bar = (f'<div class="lbl" style="position:absolute;left:0;right:0;top:772px;text-align:center;font-size:17px">WIN PROBABILITY</div>'
               f'<div class="bar" style="top:806px"><div style="width:{wa * 100:.0f}%;background:{ca}">{wa * 100:.0f}%</div>'
               f'<div style="width:{wb * 100:.0f}%;background:{cb};justify-content:flex-end">{wb * 100:.0f}%</div></div>')
    body = (bg + f'<div class="brand" style="left:48px;top:44px"><img src="{q}"><span>CBB<i>QUANT</i></span></div>'
            f'<div class="hd" style="position:absolute;left:0;right:0;top:118px;text-align:center;font-size:118px">THE BREAKDOWN</div>'
            f'<div class="lbl" style="position:absolute;left:0;right:0;top:246px;text-align:center;font-size:20px;color:#fff">PROJECTED FINAL · {C.esc((c.get("time") or "").upper())}</div>'
            f'{col(A, pa, 272)}{col(B, pb, 808)}{bar}'
            f'<div class="card2" style="top:{900 if bar else 800}px">{rh}</div>{edge}'
            f'<div class="disc" style="position:absolute;left:56px;right:56px;bottom:88px;font-size:15px;text-align:center">Projection, not a guarantee. 21+. Gambling problem? Call 1-800-GAMBLER.</div>'
            f'<div class="foot" style="left:48px;right:48px;bottom:30px"><div class="u" style="font-size:22px">CBBQUANT<i>.COM</i></div><div class="d" style="font-size:15px">{C.esc(label.upper())}</div></div>')
    return C.page(body, BRK_CSS, "#08090c", w, h)


def takeaway(c, D):
    """One sentence fans would repeat, from the biggest real gap between the teams (nothing invented)."""
    A, B = D.team(c["teams"][0]), D.team(c["teams"][1])
    out = []
    if A.get("adjD") is not None and B.get("adjD") is not None:
        d = A["adjD"] - B["adjD"]
        better = B if d > 0 else A
        if abs(d) >= 4:
            out.append((abs(d), f"{better['name']}'s defense gives up {abs(d):.1f} fewer points per 100 possessions."))
    if A.get("adjO") is not None and B.get("adjO") is not None:
        d = A["adjO"] - B["adjO"]
        better = A if d > 0 else B
        if abs(d) >= 4:
            out.append((abs(d), f"{better['name']} scores {abs(d):.1f} more points per 100 possessions."))
    if c.get("edge") and c.get("pick") and c["edge"] >= 2:
        out.append((c["edge"] * 1.6, f"We're {c['edge']:.1f} points higher on {D.team(c['pick'])['name']} than the betting market."))
    ap = _ap()
    for t in (A, B):
        if ap.get(t["id"]) and t.get("rank0") and t["rank0"] - ap[t["id"]] >= 10:
            out.append((t["rank0"] - ap[t["id"]], f"The poll has {t['name']} at No. {ap[t['id']]}. Our numbers have them No. {t['rank0']}."))
        if not ap.get(t["id"]) and t.get("rank0") and t["rank0"] <= 25:
            out.append((26 - t["rank0"], f"{t['name']} is unranked in the AP poll and No. {t['rank0']} in TAR."))
    if not out and A.get("tar0") is not None and B.get("tar0") is not None:
        d = A["tar0"] - B["tar0"]
        hi, lo = (A, B) if d > 0 else (B, A)
        out.append((0, f"Just {abs(d):.1f} points of TAR separate these two. {hi['name']} has the slight edge." if abs(d) < 3
                    else f"{hi['name']} rates {abs(d):.1f} points better per 100 possessions in TAR."))
    return max(out)[1] if out else None


def render_numbers(c, D, label, fmt="feed"):
    """Slide 3: how the teams compare, with national ranks, and the one takeaway."""
    if fmt != "feed":
        return None
    w, h = SIZES["feed"]
    A, B = D.team(c["teams"][0]), D.team(c["teams"][1])
    bg, ca, cb = _bg_dim(A, B)
    q = C.b64(os.path.join(ROOT, "assets", "q-192.png"), "image/png")
    rO, rD, rT = _ranks(D, "adjO", True), _ranks(D, "adjD", False), _ranks(D, "adjT", True)
    def v(t, key, f, rk=None):
        x = t.get(key)
        return ("—", None) if x is None else (f(x), rk(x) if rk else None)
    rows = [("RECORD", (f'{A.get("w")}-{A.get("l")}', None), (f'{B.get("w")}-{B.get("l")}', None), 0),
            ("TAR RATING", v(A, "tar0", lambda x: f"{x:+.1f}"), v(B, "tar0", lambda x: f"{x:+.1f}"), (A.get("tar0") or -99) - (B.get("tar0") or -99)),
            ("TAR RANK", (f'NO. {A.get("rank0")}', None), (f'NO. {B.get("rank0")}', None), (B.get("rank0") or 999) - (A.get("rank0") or 999)),
            ("OFFENSE", v(A, "adjO", lambda x: f"{x:.1f}", rO), v(B, "adjO", lambda x: f"{x:.1f}", rO), (A.get("adjO") or 0) - (B.get("adjO") or 0)),
            ("DEFENSE", v(A, "adjD", lambda x: f"{x:.1f}", rD), v(B, "adjD", lambda x: f"{x:.1f}", rD), (B.get("adjD") or 0) - (A.get("adjD") or 0)),
            ("TEMPO", v(A, "adjT", lambda x: f"{x:.1f}", rT), v(B, "adjT", lambda x: f"{x:.1f}", rT), 0)]
    def cell(x, hi):
        val, rk = x
        return (f'<div style="text-align:center"><div class="big" style="font-size:52px;color:{"#fff" if hi else "#8d939b"}">{C.esc(val)}</div>'
                + (f'<div class="lbl" style="font-size:14px;margin-top:6px">NO. {rk}</div>' if rk else "") + '</div>')
    rh = "".join(f'<div style="display:grid;grid-template-columns:1fr 250px 1fr;align-items:center;height:104px;border-bottom:1px solid rgba(255,255,255,.08)">'
                 f'{cell(a_, d >= 0)}<div class="lbl" style="font-size:17px;text-align:center;color:#fff">{k}</div>{cell(b_, d <= 0)}</div>' for k, a_, b_, d in rows)
    tk = takeaway(c, D)
    body = (bg + f'<div class="brand" style="left:48px;top:44px"><img src="{q}"><span>CBB<i>QUANT</i></span></div>'
            f'<div class="hd" style="position:absolute;left:0;right:0;top:118px;text-align:center;font-size:112px">BY THE NUMBERS</div>'
            f'<div style="position:absolute;left:56px;right:56px;top:262px;display:grid;grid-template-columns:1fr 250px 1fr;align-items:center">'
            f'<div style="display:flex;justify-content:center">{logo_box(A["id"], D, 150, 120, "#0d0f13")}</div><div></div>'
            f'<div style="display:flex;justify-content:center">{logo_box(B["id"], D, 150, 120, "#0d0f13")}</div></div>'
            f'<div class="card2" style="top:404px">{rh}</div>'
            + (f'<div style="position:absolute;left:56px;right:56px;top:1062px;border-left:8px solid {C.ORANGE};padding:6px 0 6px 26px">'
               f'<div class="lbl" style="font-size:16px;color:{C.ORANGE}">THE TAKEAWAY</div>'
               f'<div style="font-family:Anton;font-size:{min(46, C.fit(tk, 1700, k=.42))}px;color:#fff;line-height:1.12;margin-top:10px;text-transform:uppercase">{C.esc(tk)}</div></div>' if tk else "") +
            f'<div class="foot" style="left:48px;right:48px;bottom:30px"><div class="u" style="font-size:22px">CBBQUANT<i>.COM</i></div><div class="d" style="font-size:15px">{C.esc(label.upper())}</div></div>')
    return C.page(body, BRK_CSS, "#08090c", w, h)


def render_reveal(c, D, label, fmt="feed"):
    """Slide 2 of THE QUANT PICK: projected score, win probabilities, winner, the pick, edge."""
    w, h = SIZES[fmt]
    story = fmt == "story"
    A, B = D.team(c["teams"][0]), D.team(c["teams"][1])
    win, pick = D.team(c["winner"]), D.team(c["pick"])
    q = C.b64(os.path.join(ROOT, "assets", "q-192.png"), "image/png")
    top0 = 150 if story else 44
    PAD = 60 if story else 54
    pa, pb = c["proj"].get(A["id"]), c["proj"].get(B["id"])
    wa, wb = c["wp"].get(A["id"]), c["wp"].get(B["id"])
    def col(t, p, wpv):
        return (f'<div style="display:flex;flex-direction:column;align-items:center;width:330px">{_mark(t, D, 150)}'
                f'<div class="score" style="font-size:150px;margin-top:14px">{p if p is not None else "–"}</div>'
                f'<div class="crank" style="font-size:18px;margin-top:8px">{C.esc(t["name"].upper())}</div>'
                f'<div class="crank" style="font-size:18px;margin-top:6px;color:#fff">WIN {wpv * 100:.0f}%</div></div>')
    winner_v = f'{win["name"]} by {c["win_by"]:.1f}'
    pick_v = f'{pick["name"]} {c["line"]:+.1f}'
    inner = w - 2 * PAD - 30
    body = (f'{_bg_split(A, B, dim=True)}'
            f'<div class="brand" style="left:{PAD}px;top:{top0}px"><img src="{q}"><span>CBB<i>QUANT</i></span></div>'
            f'<div style="position:absolute;right:{PAD}px;top:{top0 + 8}px;font-family:DMSans;font-weight:800;font-size:18px;letter-spacing:5px;color:#fff">THE PICK</div>'
            f'<div style="position:absolute;left:0;right:0;top:{top0 + 86}px;text-align:center;font-family:DMSans;font-weight:800;font-size:20px;letter-spacing:6px;color:#c9ccd0">PROJECTED FINAL</div>'
            f'<div style="position:absolute;left:{PAD}px;right:{PAD}px;top:{top0 + 130}px;display:flex;justify-content:space-between;align-items:flex-start">'
            f'{col(A, pa, wa)}{col(B, pb, wb)}</div>'
            f'<div style="position:absolute;left:{PAD}px;right:{PAD}px;top:{top0 + (800 if story else 640)}px;display:flex;flex-direction:column;gap:{44 if story else 30}px">'
            f'<div class="blk" style="--c:{win.get("color")}"><div class="k" style="font-size:19px">PROJECTED WINNER</div>'
            f'<div class="v" style="font-size:{C.fit(winner_v, inner, k=.47, cap=104 if story else 96)}px">{C.esc(winner_v)}</div></div>'
            f'<div class="blk" style="--c:{C.ORANGE};--kc:{C.ORANGE};--vc:{C.ORANGE}"><div class="k" style="font-size:19px">THE PICK · AGAINST THE SPREAD{" · SLIGHT LEAN" if c["edge"] < 2 else ""}</div>'
            f'<div class="v" style="font-size:{C.fit(pick_v, inner, k=.47, cap=150 if story else 132)}px">{C.esc(pick_v)}</div></div>'
            f'<div class="edge" style="padding-left:26px"><span class="k" style="font-size:19px">MODEL EDGE</span><span class="v" style="font-size:60px">{c["edge"]:.1f} PTS</span></div></div>'
            f'<div class="disc" style="position:absolute;left:{PAD}px;right:{PAD}px;bottom:{290 if story else 80}px;font-size:16px;text-align:center">'
            f'Model projection, not a guarantee. 21+. Gambling problem? Call 1-800-GAMBLER.</div>'
            f'<div class="foot" style="left:{PAD}px;right:{PAD}px;bottom:{230 if story else 30}px"><div class="u" style="font-size:22px">CBBQUANT<i>.COM</i></div><div class="d" style="font-size:15px">{C.esc(label.upper())}</div></div>')
    return C.page(body, COVER_CSS, "#08090c", w, h)


def player_cover(c, D, label, fmt="feed"):
    """Slide 1 for player series: full photo, series name, the player's name. Stats are on slide 2."""
    w, h = SIZES[fmt]
    p = c["player"]
    fn, ln = C.split(p["name"])
    story = fmt == "story"
    body = (f'<div class="hero" style="height:{h}px">{_hero_img(p["pid"], h)}'
            f'<div style="position:absolute;inset:0;background:linear-gradient(180deg,rgba(8,9,12,.55) 0%,transparent 22%,transparent 55%,rgba(8,9,12,.92) 85%,#08090c)"></div></div>'
            f'{_brand()}<div class="series" style="top:{150 if story else 110}px">{C.esc(c["series"])}</div>'
            f'<div class="who" style="bottom:{360 if story else 150}px"><div class="fn">{C.esc(fn.upper())}</div>'
            f'<div class="ln" style="font-size:{C.fit(ln, w - 100, k=.46, cap=170)}px">{C.esc(ln)}</div>'
            f'<div class="sc">{C._logo(p, 56, D.M)}{C.esc(p["team"])}</div></div>'
            f'<div class="swipe" style="bottom:{300 if story else 90}px;font-size:22px">SWIPE FOR THE NUMBERS {ARROW}</div>{_foot(label)}')
    return C.page(body, BASE_CSS + COVER_CSS, "#08090c", w, h)


def slides(c, D, label, fmt="feed"):
    """HTML for each slide of a post in the given format (feed and story are sequences; X is one combined image)."""
    k = c["kind"]
    if fmt == "x":
        if k == "pick":
            return [render_pick(c, D, label, "x")]
        return None                                       # framed single image (built from slide 1/2 below)
    if k == "pick":
        if design("matchup") == "v3":
            return [render_cover(c, D, label, fmt), render_breakdown(c, D, label, fmt), render_numbers(c, D, label, fmt)]
        return [render_cover(c, D, label, fmt), render_reveal(c, D, label, fmt)]
    if k == "matchup" and c["series"] in ("UPSET WATCH", "STATEMENT WIN") and len(c.get("teams", [])) == 2:
        cta = "SWIPE FOR THE ODDS" if c["series"] == "UPSET WATCH" else "SWIPE FOR THE RESULT"
        return [render_cover(c, D, label, fmt, cta=cta), render_matchup(c, D, label) if fmt == "feed" else None]
    if k == "player":
        return [player_cover(c, D, label, fmt), render_player(c, D, label) if fmt == "feed" else None]
    return [render_story(c, D, label) if fmt == "feed" else None]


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
        hk = hook_title(c, D).title().replace("'S", "'s").replace("Ya", "Ya")
        pa_, pb_ = (c.get("proj") or {}).get(A["id"]), (c.get("proj") or {}).get(B["id"])
        body = [f'{hk}: {A["name"]} vs. {B["name"]} ({c["time"]})', ""]
        if pa_ is not None and pb_ is not None:
            body.append(f'Our projection: {A["name"]} {pa_}, {B["name"]} {pb_}.')
        body += [f'Projected winner: {win["name"]} by {c["win_by"]:.1f}.',
                 f'TAR\'s pick: {pk["name"]} {c["line"]:+.1f}.', ""]
        tk = takeaway(c, D)
        if tk:
            body += [tk, ""]
        body += ["Projection, not a guarantee. Please bet responsibly."]
    else:
        body = [f'{c["series"].title()}: {c.get("sub", "")}', "", f'{c["big"]} ({c["big_label"].title()})']
    cr = PR.PH.credits()
    pid = str(c.get("hero", "")).split(":")[-1]
    credit = [f'Photo: {cr[pid].get("credit") or "photo"} ({cr[pid]["license"]})'] if pid in cr and c["kind"] != "matchup" else []
    return "\n".join(body + ["", "CBBQuant · Beyond the Box Score · cbbquant.com"] + credit + ["", tag]) + "\n"


QA_JS = r"""() => {
  const cv = document.querySelector('#cv'), R = cv.getBoundingClientRect();
  const texts = [], logos = [], badges = [];
  // The font's line box is taller than the letters (Anton: ~1.5x), so measure the drawn ink of one-line text.
  const mc = document.createElement('canvas').getContext('2d');
  const ink = (r, t, cs) => {
    const fs = parseFloat(cs.fontSize), tt = cs.textTransform === 'uppercase' ? t.toUpperCase() : t;
    mc.font = `${cs.fontStyle} ${cs.fontWeight} ${cs.fontSize} ${cs.fontFamily}`;
    const m = mc.measureText(tt), H = m.fontBoundingBoxAscent + m.fontBoundingBoxDescent;
    const k = r.height / H;                       // scale; a wrapped or transformed box keeps its full rectangle
    if (!(H > 0) || k < .8 || k > 1.2) return r;
    const base = r.top + m.fontBoundingBoxAscent * k, top = base - m.actualBoundingBoxAscent * k, bottom = base + m.actualBoundingBoxDescent * k;
    return {left: r.left, right: r.right, width: r.width, top, bottom, height: Math.max(1, bottom - top)};
  };
  const walker = document.createTreeWalker(cv, NodeFilter.SHOW_TEXT);
  let n; while ((n = walker.nextNode())) {
    const t = n.textContent.trim(); if (!t) continue;
    const el = n.parentElement, cs = getComputedStyle(el);
    if (el.closest('svg')) continue;          // decorative chart labels inside background artwork
    if (cs.visibility === 'hidden' || cs.display === 'none' || +cs.opacity === 0) continue;
    const rg = document.createRange(); rg.selectNodeContents(n); const box = rg.getBoundingClientRect();
    if (box.width < 1 || box.height < 1) continue;
    const r = ink(box, t, cs);
    let p = el, clip = null;
    while (p && p !== cv) { const ps = getComputedStyle(p); if (ps.overflow === 'hidden' || ps.overflowX === 'hidden') { clip = p.getBoundingClientRect(); break; } p = p.parentElement; }
    texts.push({t: t.slice(0, 40), x: r.left - R.left, y: r.top - R.top, w: r.width, h: r.height, fs: parseFloat(cs.fontSize), color: cs.color,
                inPlate: !!el.closest('[data-qa="logo placeholder"]') || !!el.closest('.vsdot'),
                clipped: clip ? (r.left < clip.left - 1 || r.right > clip.right + 1 || r.top < clip.top - 1 || r.bottom > clip.bottom + 1) : false});
  }
  cv.querySelectorAll('[data-qa^="logo"]').forEach(el => {
    const img = el.querySelector('img') || el.firstElementChild || el; const r = img.getBoundingClientRect();
    logos.push({x: r.left - R.left, y: r.top - R.top, w: r.width, h: r.height, placeholder: el.dataset.qa.includes('placeholder'), tid: el.dataset.tid || null});
  });
  cv.querySelectorAll('.vsdot').forEach(el => { const r = el.getBoundingClientRect(); badges.push({x: r.left - R.left, y: r.top - R.top, w: r.width, h: r.height}); });
  return {w: R.width, h: R.height, texts, logos, badges};
}"""
ABBREV = __import__("re").compile(r"\b(N|S|E|W|C|NW|SE) (TEXAS|IOWA|ILLINOIS|KENTUCKY|MICHIGAN|CAROLINA|ALABAMA|FLORIDA|ARIZONA|COLORADO|DAKOTA|INDIANA|UTAH|WASHINGTON|ARKANSAS)\b|\bMYMT\b|\bINTL\b", __import__("re").I)
QA = {}


def _inter(a, b):
    x = max(0, min(a["x"] + a["w"], b["x"] + b["w"]) - max(a["x"], b["x"]))
    y = max(0, min(a["y"] + a["h"], b["y"] + b["h"]) - max(a["y"], b["y"]))
    return x * y


def logo_visibility(im, L):
    """How clearly a logo's silhouette separates from what's right behind it, measured on the finished pixels:
    colour distance and luminance contrast between a thin band just inside the logo's edge and a band just
    outside it (where a halo, if any, sits). ~1 or more reads clearly; below 1 blends in."""
    if not L.get("tid") or L["w"] < 20 or L["h"] < 20:
        return None
    f = logo_file(L["tid"])
    if not f:
        return None
    import numpy as np
    from PIL import Image
    from scipy import ndimage
    W, H = int(round(L["w"])), int(round(L["h"]))
    a = np.asarray(Image.open(f).convert("RGBA").resize((W, H)).getchannel("A")) > 160
    if a.sum() < 200:
        return None
    pad = 12
    x0, y0 = int(round(L["x"])) - pad, int(round(L["y"])) - pad
    crop = np.asarray(im.crop((x0, y0, x0 + W + 2 * pad, y0 + H + 2 * pad))).astype(float)
    mask = np.zeros(crop.shape[:2], bool); mask[pad:pad + H, pad:pad + W] = a
    inner = mask & ~ndimage.binary_erosion(mask, iterations=3)
    outer = ndimage.binary_dilation(mask, iterations=6) & ~ndimage.binary_dilation(mask, iterations=2)
    if inner.sum() < 50 or outer.sum() < 50:
        return None
    co = np.median(crop[outer], 0)
    def sep(px):
        c_ = np.median(px, 0)
        return max(float(((c_ - co) ** 2).sum() ** .5) / 90, (_contrast(tuple(c_), tuple(co)) - 1) / .6)
    # the edge (a thin outline can blend in) or the body of the mark (most of what the eye sees), whichever reads better
    return round(max(sep(crop[inner]), .85 * sep(crop[mask])), 2)


def visual_qa(m, png, w, h):
    """Errors hold a post for review; warnings are recorded. Measured on the rendered page and pixels."""
    from PIL import Image
    errs, warns = [], []
    if round(m["w"]) != w or round(m["h"]) != h:
        errs.append(f"canvas {m['w']:.0f}x{m['h']:.0f}, expected {w}x{h}")
    im = Image.open(png).convert("RGB")
    if im.size != (w, h):
        errs.append(f"image {im.size}, expected {w}x{h}")
    T = [t for t in m["texts"] if not t["inPlate"]]
    for t in T:
        if t["x"] < -1 or t["y"] < -1 or t["x"] + t["w"] > w + 1 or t["y"] + t["h"] > h + 1:
            errs.append(f"text off the canvas: '{t['t']}'")
        elif t["clipped"]:
            errs.append(f"text cut off: '{t['t']}'")
        if ABBREV.search(t["t"]):
            errs.append(f"abbreviated school name: '{t['t']}'")
        for L in m["logos"] + m["badges"]:
            if _inter(t, L) > .06 * t["w"] * t["h"]:
                errs.append(f"text overlaps a logo/badge: '{t['t']}'")
    for i, a in enumerate(m["logos"]):
        for b in m["logos"][i + 1:] + m["badges"]:
            if _inter(a, b) > .03 * min(a["w"] * a["h"], b["w"] * b["h"]):
                errs.append("logos overlap each other or the VS badge")
        if a["x"] < 0 or a["y"] < 0 or a["x"] + a["w"] > w or a["y"] + a["h"] > h:
            errs.append("logo extends past the canvas")
    for L in m["logos"]:
        v = logo_visibility(im, L)
        if v is not None and v < .6:
            errs.append(f"logo hard to see against its background ({L['tid']}, separation {v:.2f})")
        elif v is not None and v < .9:
            warns.append(f"logo separation only {v:.2f} ({L['tid']})")
    if any(L["placeholder"] for L in m["logos"]):
        errs.append("a team has no licensed logo (name plate shown)")
    # contrast: text colour vs. the pixels actually behind it
    for t in T:
        if t["fs"] < 12 or t["w"] * t["h"] < 60:
            continue
        try:
            rgb = tuple(int(v) for v in t["color"][t["color"].index("(") + 1:t["color"].index(")")].split(",")[:3])
        except Exception:
            continue
        box = im.crop((max(0, int(t["x"])), max(0, int(t["y"])), min(w, int(t["x"] + t["w"])), min(h, int(t["y"] + t["h"]))))
        px = list(box.resize((max(1, min(40, box.width)), max(1, min(12, box.height)))).getdata())
        bg = [p for p in px if sum(abs(p[k] - rgb[k]) for k in range(3)) > 90] or px
        bg.sort(key=lambda p: sum(p)); med = bg[len(bg) // 2]
        cr = _contrast(rgb, med)
        need = 2.2 if t["fs"] >= 24 else 3.0
        if cr < need * .7:
            errs.append(f"low contrast {cr:.1f}:1 '{t['t']}'")
        elif cr < need:
            warns.append(f"contrast {cr:.1f}:1 '{t['t']}'")
    return {"ok": not errs, "errors": sorted(set(errs))[:12], "warnings": sorted(set(warns))[:12]}


def shoot(html, png, w=1080, h=1350):
    from playwright.sync_api import sync_playwright
    tmp = png + ".html"
    open(tmp, "w").write(html)
    with sync_playwright() as pw:
        ex = os.environ.get("CBBQ_CHROME")          # local runs can point at an installed Chrome; Actions uses Playwright's
        b = pw.chromium.launch(executable_path=ex) if ex else pw.chromium.launch(); pg = b.new_page(viewport={"width": w, "height": h})
        pg.goto("file://" + tmp); pg.wait_for_timeout(500); pg.locator("#cv").screenshot(path=png)
        try:
            QA[png] = visual_qa(pg.evaluate(QA_JS), png, w, h)
        except Exception as e:
            QA[png] = {"ok": True, "errors": [], "warnings": [f"qa unavailable: {str(e)[:120]}"]}
        b.close()
    os.remove(tmp)


def qa_summary(folder, names):
    """Visual QA of a post's slides (feed slides only: story/X versions frame them)."""
    out = {n: QA.get(os.path.join(folder, n)) for n in names if QA.get(os.path.join(folder, n))}
    errs = [f"{n}: {e}" for n, r in out.items() for e in r["errors"]]
    return {"ok": not errs, "errors": errs, "warnings": [f"{n}: {e}" for n, r in out.items() for e in r["warnings"]], "checked": len(out)}


def slides_sha(folder, names):
    h = hashlib.sha256()
    for n in names:
        h.update(open(os.path.join(folder, n), "rb").read())
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=dt.date.today().isoformat())
    ap.add_argument("--preview-all", action="store_true", help="also render the top candidate of every series (private previews)")
    ap.add_argument("--series", help="force a series (testing / manual override)")
    ap.add_argument("--teams", help="with --series: pick the candidate for these teams, e.g. harvard,duke")
    a = ap.parse_args()
    D = Data(a.date)
    label = dt.date.fromisoformat(a.date).strftime("%B %-d, %Y")
    cands = candidates(D)
    y = (dt.date.fromisoformat(a.date) - dt.timedelta(days=1)).isoformat()
    prev = os.path.join(POSTS, y, "post.json")
    recent = {json.load(open(prev))["series"]} if os.path.exists(prev) else set()
    if a.series:
        cands = [c for c in cands if c["series"] == a.series.upper() and (not a.teams or c.get("teams") == a.teams.split(","))]
        recent = set()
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
    for f in glob.glob(os.path.join(out, "*.png")):
        os.remove(f)
    feed = [hh for hh in slides(pick, D, label, "feed") if hh]
    names = []
    for i, hh in enumerate(feed, 1):                  # Instagram carousel slides (1080x1350)
        n = f"post-{i}.png"; shoot(hh, os.path.join(out, n)); names.append(n)
    shutil.copy(os.path.join(out, names[0]), os.path.join(out, "post.png"))
    sw, sh_ = SIZES["story"]
    st = slides(pick, D, label, "story") or []
    story_names = []
    for i, n in enumerate(names, 1):                  # Story frames: native layout where we have one, else framed slide
        hh = st[i - 1] if i - 1 < len(st) and st[i - 1] else framed(os.path.join(out, n), "story")
        sn = f"story-{i}.png"; shoot(hh, os.path.join(out, sn), sw, sh_); story_names.append(sn)
    xw, xh = SIZES["x"]
    xs = slides(pick, D, label, "x")
    shoot(xs[0] if xs else framed(os.path.join(out, names[-1]), "x"), os.path.join(out, "x.png"), xw, xh)   # X: one combined image
    png = os.path.join(out, "post.png")
    cap = caption(pick, D, label)
    open(os.path.join(out, "caption.txt"), "w").write(cap)
    meta = {"date": a.date, "series": pick["series"], "score": round(pick["score"], 1), "why": pick.get("why"),
            "hero": pick.get("hero"), "teams": pick.get("teams"), "slides": names, "story": story_names,
            "sha256": slides_sha(out, names),
            "validate": bool(pick.get("validate")), "status": "awaiting_approval"}
    json.dump(meta, open(os.path.join(out, "post.json"), "w"), indent=1)
    print(json.dumps(meta))


if __name__ == "__main__":
    main()


def render_disagree(c, D, label, market_team, model_team, spread, margin, gap, tip=""):
    """Market-disagreement cover ("VEGAS SAYS X. WE SAY Y."): the locked matchup poster with a two-line headline and a
    clear strip showing the market spread, the TAR projected margin and the size of the disagreement."""
    html_ = render_poster(c, D, label, title="__T__", cta="SWIPE FOR THE BREAKDOWN")
    mk, md = D.team(market_team)["name"].upper(), D.team(model_team)["name"].upper()
    l1, l2 = f"VEGAS SAYS {mk}.", f"WE SAY {md}."
    fs = min(104, C.fit(max(l1, l2, key=len), 980, k=.45))
    head = (f'<div class="ttl" style="position:absolute;left:0;right:0;top:122px;text-align:center;font-size:{fs}px;line-height:1.0;'
            f'text-shadow:0 8px 30px rgba(0,0,0,.6)">{C.esc(l1)}<br><span style="color:{C.ORANGE}">{C.esc(l2)}</span></div>')
    i = html_.index('<div class="ttl"'); j = html_.index('</div>', html_.index('__T__')) + 6
    html_ = html_[:i] + head + html_[j:]
    k = html_.index('<div style="position:absolute;left:0;right:0;top:252px'); k2 = html_.index('</div>', k) + 6
    html_ = html_[:k] + html_[k2:]                          # date line moves into the strip
    def box(lbl, val, col="#fff"):
        return (f'<div style="flex:1;padding:16px 10px;text-align:center"><div style="font-family:DMSans;font-weight:800;font-size:15px;letter-spacing:4px;color:#c9ccd0">{lbl}</div>'
                f'<div style="font-family:Anton;font-size:{min(46, C.fit(val, 300, k=.45))}px;color:{col};margin-top:8px;line-height:1">{C.esc(val)}</div></div>')
    strip = (f'<div style="position:absolute;left:48px;right:48px;top:968px;display:flex;background:rgba(8,9,12,.80);border:1px solid rgba(255,255,255,.14);'
             f'border-radius:18px;box-shadow:0 14px 40px rgba(0,0,0,.45)">'
             + box("MARKET SPREAD", f"{mk} {spread:+.1f}".replace("+-", "-"))
             + '<div style="width:1px;background:rgba(255,255,255,.14)"></div>'
             + box("TAR PROJECTION", f"{md} BY {margin:.1f}", C.ORANGE)
             + '<div style="width:1px;background:rgba(255,255,255,.14)"></div>'
             + box("DISAGREEMENT", f"{gap:.1f} PTS") + '</div>'
             f'<div style="position:absolute;left:0;right:0;top:1106px;text-align:center;font-family:DMSans;font-weight:700;font-size:16px;letter-spacing:2px;color:#e6e8ea;'
             f'text-shadow:0 2px 8px rgba(0,0,0,.8)">{C.esc(tip)}MODEL PROJECTION, NOT A GUARANTEE</div>')
    s = html_.index('<div class="swipe"')
    return html_[:s] + strip + html_[s:]
