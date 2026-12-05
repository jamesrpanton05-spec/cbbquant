#!/usr/bin/env python3
"""Centralized licensed image feeds for the player media catalog (adapter layer).

Sportradar Images API v3 (the feed behind many broadcast/media graphics):
  NCAA men's basketball headshots from College Pressbox (transparent PNG, media-day style) and USA TODAY (Imagn),
  plus in-game action shots, every asset tagged with Sportradar player/team IDs.
  Manifest:  https://api.sportradar.com/ncaamb-images-{t|p}3/{provider}/headshots/players/{year}/manifest.json
  Action:    https://api.sportradar.com/ncaamb-images-{t|p}3/{provider}/actionshots/events/{yyyy}/{mm}/{dd}/manifest.json
  Image:     https://api.sportradar.com/ncaamb-images-{t|p}3/{provider}{href}      (302 redirect to the CDN)

Activated by the SPORTRADAR_IMAGES_KEY secret (+ SPORTRADAR_ACCESS=t|p). Rights rule, enforced here:
  trial key (t)      -> cataloged for evaluation and private previews only, NEVER publishable
  production key (p) -> publishable, with the manifest's mandatory copyright credit stored per image
No key -> the adapter reports "not configured" and the catalog keeps working with the other sources.

Players are matched to our ESPN-based IDs by normalized full name + school (each provider asset carries the
player's name and team); every match is stored with the provider's player ID so later runs match by ID.

  python3 providers.py status
  python3 providers.py sync [--budget 300] [--days 3]
"""
import argparse, datetime as dt, json, os, re, sys, time, unicodedata, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
MDIR = os.path.join(ROOT, "social", "media")
IDMAP = os.path.join(MDIR, "idmap.json")
STATE = os.path.join(MDIR, "providers.json")
PHOTOS = os.path.join(HERE, "photos")
BASE = "https://api.sportradar.com"
HEADSHOT_PROVIDERS = ["collegepressbox_premium", "usat"]
ACTION_PROVIDERS = ["usat", "getty"]


def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\b(jr|sr|ii|iii|iv)\b\.?", "", s)
    return re.sub(r"[^a-z]", "", s)


def jl(p, d):
    try:
        return json.load(open(p))
    except Exception:
        return d


class Sportradar:
    def __init__(self):
        self.key = os.environ.get("SPORTRADAR_IMAGES_KEY", "").strip()
        self.level = (os.environ.get("SPORTRADAR_ACCESS") or "t").strip()[:1].lower()
        self.calls = 0
        self.last = 0.0

    @property
    def configured(self):
        return bool(self.key)

    @property
    def publishable(self):
        return self.level == "p"

    def _get(self, path, binary=False):
        wait = 1.05 - (time.time() - self.last)             # trial: 1 query per second
        if wait > 0:
            time.sleep(wait)
        self.last = time.time(); self.calls += 1
        sep = "&" if "?" in path else "?"
        req = urllib.request.Request(f"{BASE}{path}{sep}api_key={self.key}", headers={"User-Agent": "CBBQuant/1.0"})
        with urllib.request.urlopen(req, timeout=60) as r:          # follows the 302 to the image CDN
            b = r.read()
        return b if binary else json.loads(b)

    def league(self, provider):
        return f"/ncaamb-images-{self.level}3/{provider}"

    def headshots(self, provider, year):
        return self._get(f"{self.league(provider)}/headshots/players/{year}/manifest.json")

    def actions(self, provider, day):
        return self._get(f"{self.league(provider)}/actionshots/events/{day:%Y/%m/%d}/manifest.json")

    def image(self, provider, href):
        return self._get(f"{self.league(provider)}{href}", binary=True)


def assets(manifest):
    """Normalize a v3 manifest (JSON) into [{id, title, copyright, links, players:[{id,name,team}]}]."""
    out = []
    for a in manifest.get("assetlist", manifest.get("assets", [])) or []:
        refs = a.get("refs") or a.get("references") or []
        players = [{"id": r.get("sportradar_id") or r.get("id"), "name": r.get("name"), "team": r.get("team_name") or r.get("market")}
                   for r in refs if (r.get("type") or "").lower() in ("profile", "player")]
        if not players and a.get("player_id"):
            players = [{"id": a["player_id"], "name": a.get("title"), "team": None}]
        out.append({"id": a.get("id"), "title": a.get("title"), "description": a.get("description"), "copyright": a.get("copyright"),
                    "posed": a.get("posed"), "links": a.get("links") or [], "players": players, "created": a.get("created")})
    return out


def best_link(links, prefer=("original.png", "original.jpg", "h1000-max-resize.jpg")):
    for p in prefer:
        for l in links:
            if (l.get("href") or "").endswith(p):
                return l
    return max(links, key=lambda l: int(l.get("width") or 0)) if links else None


def ours():
    """Our players: normalized name -> list of (pid, team name)."""
    P = json.load(open(os.path.join(ROOT, "players.json")))
    teams = {t["id"]: t["name"] for t in json.load(open(os.path.join(ROOT, "data.json")))["teams"]}
    idx = {}
    for r in P["rows"]:
        d = dict(zip(P["keys"], r))
        idx.setdefault(norm(d["n"]), []).append((str(d["pid"]).split(":")[-1], teams.get(d["t"], d["t"]), d.get("rk") or 99999))
    return idx


def match(pl, idx, idmap):
    if pl.get("id") and pl["id"] in idmap.get("sportradar", {}):
        return idmap["sportradar"][pl["id"]]
    c = idx.get(norm(pl.get("name")), [])
    if len(c) > 1 and pl.get("team"):
        c = [x for x in c if norm(pl["team"]).startswith(norm(x[1])[:5]) or norm(x[1]).startswith(norm(pl["team"])[:5])]
    if len(c) == 1:
        idmap.setdefault("sportradar", {})[pl["id"]] = c[0][0]
        return c[0][0]
    return None                                     # ambiguous or unknown: never guess


def sync(budget=300, days=3, top=500):
    sr = Sportradar()
    st = jl(STATE, {})
    st["sportradar"] = {"configured": sr.configured, "access": sr.level if sr.configured else None, "checked": dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes")}
    if not sr.configured:
        json.dump(st, open(STATE, "w"), indent=1)
        return {"ok": True, "note": "Sportradar not configured (add SPORTRADAR_IMAGES_KEY); nothing fetched"}
    idx, idmap = ours(), jl(IDMAP, {})
    cr = jl(os.path.join(PHOTOS, "credits.json"), {})
    year = dt.date.today().year if dt.date.today().month >= 7 else dt.date.today().year - 1
    got, report = 0, {}
    jobs = [("headshot", p, None) for p in HEADSHOT_PROVIDERS] + [("action", p, dt.date.today() - dt.timedelta(days=i)) for p in ACTION_PROVIDERS for i in range(days)]
    for kind, prov, day in jobs:
        if sr.calls >= budget:
            break
        try:
            man = sr.headshots(prov, year) if kind == "headshot" else sr.actions(prov, day)
        except Exception as e:
            report[f"{kind}:{prov}:{day or year}"] = f"unavailable ({str(e)[:80]})"; continue
        items = assets(man)
        report[f"{kind}:{prov}:{day or year}"] = len(items)
        # top-ranked players first
        def prio(a):
            ranks = [min((x[2] for x in idx.get(norm(p.get("name")), [])), default=99999) for p in a["players"]]
            return min(ranks or [99999])
        for a in sorted(items, key=prio):
            if sr.calls >= budget or prio(a) > top:
                break
            if kind == "action" and len(a["players"]) != 1:
                continue                                   # one clearly identified player per action photo
            pids = [match(p, idx, idmap) for p in a["players"]]
            pid = pids[0] if pids and pids[0] else None
            if not pid:
                continue
            link = best_link(a["links"])
            if not link:
                continue
            tag = f"{pid}-{'sr' if kind == 'headshot' else 'sa'}-{a['id'][:8]}"
            dest = os.path.join(PHOTOS, "action" if kind == "action" else "", f"{tag}.{'png' if link['href'].endswith('.png') else 'jpg'}")
            if os.path.exists(dest):
                continue
            try:
                blob = sr.image(prov, link["href"])
            except Exception:
                continue
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            open(dest, "wb").write(blob)
            cr[f"{pid}:{os.path.basename(dest)}"] = {
                "license": f"Sportradar Images API ({prov}), {'production licence' if sr.publishable else 'TRIAL - evaluation only'}",
                "credit": a.get("copyright") or prov, "source_page": f"sportradar:{prov}:{a['id']}", "publishable": sr.publishable,
                "provider_player_id": a["players"][0].get("id"), "season": f"{year}-{str(year + 1)[2:]}", "kind": kind}
            got += 1
    json.dump(cr, open(os.path.join(PHOTOS, "credits.json"), "w"), indent=1, sort_keys=True)
    os.makedirs(MDIR, exist_ok=True)
    json.dump(idmap, open(IDMAP, "w"), indent=1, sort_keys=True)
    st["sportradar"].update({"calls": sr.calls, "downloaded": got, "manifests": report})
    json.dump(st, open(STATE, "w"), indent=1)
    return {"ok": True, "downloaded": got, "calls": sr.calls, "manifests": report, "publishable": sr.publishable}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("status")
    s = sp.add_parser("sync"); s.add_argument("--budget", type=int, default=300); s.add_argument("--days", type=int, default=3)
    a = ap.parse_args()
    if a.cmd == "status":
        print(json.dumps({"sportradar": {"configured": Sportradar().configured, "access": Sportradar().level}}))
    else:
        print(json.dumps(sync(a.budget, a.days)))
