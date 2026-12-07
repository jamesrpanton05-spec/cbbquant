#!/usr/bin/env python3
"""CBBQuant's sound: licensed music for automated Reels, chosen to fit the content.

  python3 social/music.py probe                         (needs IG token) is the Audio API available? search the seed tracks
  python3 social/music.py pick --series "STATEMENT WIN" [--post-id ID]     what a post would get (dry)
  python3 social/music.py add "Title" "Artist" --mood aggressive          log a track you chose by hand (teaches the picker)

How it works (Meta Instagram Audio API, Instagram API with Facebook Login, Business or Creator account):
  * Music can only be attached to REELS through the API. Image and carousel posts cannot carry music; so a series listed
    in config music.reel_series is published as a Reel: its slides as a vertical slideshow, with a licensed track.
  * Tracks come ONLY from Instagram's own catalog (GET /ig_audio, music authorised for third-party use), attached by
    audio_id. Nothing is ever downloaded or uploaded as audio by us.
  * Mood follows the content (aggressive for statement wins, swagger for rankings, intense for marquee previews,
    highlight-edit energy for player posts, clean instrumentals for charts). The owner's own picks seed each mood;
    a track isn't reused within the last REPEAT_GAP Reels; engagement on our Reels re-weights tracks over time.
  * Music never blocks a post: no Audio API, no match, or a Reel failure -> the post publishes as its normal carousel.
"""
import argparse, datetime as dt, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
DIR = os.path.join(HERE, "music")
REPEAT_GAP = 10

# the owner's selections (Dec 2026), each with the moods it fits
SEED = [
    {"title": "MELTDOWN", "artist": "Travis Scott", "feat": "Drake", "moods": ["aggressive", "intense"]},
    {"title": "fukumean", "artist": "Gunna", "moods": ["swagger", "highlight"]},
    {"title": "back to the moon", "artist": "Gunna", "moods": ["swagger", "instrumental"]},
    {"title": "Nonstop", "artist": "Drake", "moods": ["swagger", "aggressive"]},
    {"title": "Jimmy Cooks", "artist": "Drake", "feat": "21 Savage", "moods": ["aggressive", "highlight"]},
    {"title": "FE!N", "artist": "Travis Scott", "feat": "Playboi Carti", "moods": ["aggressive", "intense", "highlight"]},
    {"title": "Stick", "artist": "Dreamville", "moods": ["intense", "swagger"]},
]
# catalog searches per mood when the seeds are unavailable or used recently (authorised catalog only)
MOOD_SEARCH = {"aggressive": ["Travis Scott", "21 Savage", "hype rap"], "swagger": ["Gunna", "Drake", "Future"],
               "intense": ["Travis Scott", "dramatic trap", "Playboi Carti"], "highlight": ["basketball", "Lil Baby", "NBA YoungBoy"],
               "instrumental": ["instrumental hip hop", "trap instrumental", "lofi hip hop"]}
SERIES_MOOD = [
    (r"STATEMENT|UPSET ALERT|WE TOLD YOU|SAW IT COMING|SLEPT ON|TAKE THEM SERIOUSLY|NUMBERS DON|OVERVALUED WATCH$|BREAKING|RIDICULOUS|WHAT A NIGHT", "aggressive"),
    (r"CBBQUANT 30|CBBQUANT 25|POWER 25|CBBQUANT 40|POWER|STOCK|UNDERVALUED VS OVERVALUED|CONTENDERS|RANKINGS", "swagger"),
    (r"SLEEPER WATCH|OVERVALUED WATCH|UPSET WATCH|QUANT PICK|WATCHLIST|TOP GAMES|GAME OF THE DAY|PREVIEW", "intense"),
    (r"PLAYER|PERFORMER|POTN|HEATER|REMEMBER THE NAME|ANOTHER LEVEL", "highlight"),
    (r"OFFENSE VS|EFFICIENCY|LANDSCAPE|CHART|MODEL|MARKET|REPORT", "instrumental"),
]


def j(p, d):
    try:
        return json.load(open(p))
    except Exception:
        return d


def cfg():
    return (j(os.path.join(ROOT, "social", "config.json"), {}).get("music") or {})


def mood_for(series):
    s = (series or "").upper()
    for pat, m in SERIES_MOOD:
        if re.search(pat, s):
            return m
    return "swagger"


def library():
    own = j(os.path.join(DIR, "owner.json"), [])
    seen, out = set(), []
    for t in own + SEED:
        k = (t["title"].lower(), t["artist"].lower())
        if k not in seen:
            seen.add(k); out.append(t)
    return out


def history():
    return j(os.path.join(DIR, "history.json"), [])


def candidates(series, post_id=None):
    """Tracks for this post's mood, best first: owner picks, learned engagement, nothing used in the last REPEAT_GAP."""
    mood = mood_for(series)
    recent = [h["title"].lower() for h in history()[-REPEAT_GAP:]]
    w = (j(os.path.join(HERE, "insights.json"), {}).get("music") or {})
    lib = [t for t in library() if mood in t.get("moods", []) and t["title"].lower() not in recent]
    salt = sum(map(ord, post_id or series or ""))           # rotate ties so the same track doesn't always lead
    lib.sort(key=lambda t: (-(w.get(t["title"], {}).get("weight", 1.0)), -(t.get("owner", False)), (salt + len(t["title"])) % 7))
    return mood, lib


def _search(tok, uid, q):
    sys.path.insert(0, HERE)
    import instagram as IG
    r = IG.call("GET", "ig_audio", {"audio_type": "music", "user_id": uid, "search_query": q, "access_token": tok}, tries=1, base=IG.API_NEW)
    return r.get("audio") or r.get("data") or []


def _norm(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def resolve(tok, uid, track):
    """audio_id for a track in Instagram's licensed catalog (cached 7 days), or None if it isn't available to us."""
    cache = j(os.path.join(DIR, "catalog.json"), {})
    key = f"{track['title']}|{track['artist']}"
    c = cache.get(key)
    if c and (dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(c["checked"])).days < 7:
        return c.get("audio_id") and c
    hit = None
    try:
        for a in _search(tok, uid, f"{track['title']} {track['artist']}") + _search(tok, uid, track["title"]):
            ti, ar = _norm(a.get("title")), _norm(a.get("display_artist"))
            if ti and (_norm(track["title"]) == ti or _norm(track["title"]) in ti) and (_norm(track["artist"]) in ar or ar in _norm(track["artist"] + (track.get("feat") or ""))):
                hit = {"audio_id": a["audio_id"], "title": a.get("title"), "artist": a.get("display_artist")}
                break
    except Exception as e:
        print(f"music: search failed for {key}: {str(e)[:120]}", file=sys.stderr)
        return None
    cache[key] = dict(hit or {}, checked=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"))
    os.makedirs(DIR, exist_ok=True)
    json.dump(cache, open(os.path.join(DIR, "catalog.json"), "w"), indent=1)
    return hit


def pick(tok, uid, series, post_id=None):
    """The track for a post, or None (the post then goes out without music, as a carousel)."""
    mood, lib = candidates(series, post_id)
    for t in lib:
        r = resolve(tok, uid, t)
        if r:
            return dict(r, mood=mood, source="owner library")
    recent = {h["title"].lower() for h in history()[-REPEAT_GAP:]}
    for q in MOOD_SEARCH.get(mood, []):                  # authorised catalog, by mood
        try:
            for a in _search(tok, uid, q):
                if a.get("audio_id") and (a.get("title") or "").lower() not in recent:
                    return {"audio_id": a["audio_id"], "title": a.get("title"), "artist": a.get("display_artist"), "mood": mood, "source": f"catalog search '{q}'"}
        except Exception:
            break
    return None


def log_use(post_id, series, track):
    h = history()
    h.append({"post": post_id, "series": series, "title": track.get("title"), "artist": track.get("artist"), "mood": track.get("mood"),
              "at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")})
    os.makedirs(DIR, exist_ok=True)
    json.dump(h[-200:], open(os.path.join(DIR, "history.json"), "w"), indent=1)


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("probe")
    p = sp.add_parser("pick"); p.add_argument("--series", required=True); p.add_argument("--post-id")
    a = sp.add_parser("add"); a.add_argument("title"); a.add_argument("artist"); a.add_argument("--mood", action="append", required=True)
    x = ap.parse_args()
    if x.cmd == "add":
        own = j(os.path.join(DIR, "owner.json"), [])
        own.append({"title": x.title, "artist": x.artist, "moods": x.mood, "owner": True, "added": dt.date.today().isoformat()})
        os.makedirs(DIR, exist_ok=True); json.dump(own, open(os.path.join(DIR, "owner.json"), "w"), indent=1)
        print(f"added {x.title} - {x.artist} for {', '.join(x.mood)}"); return
    mood, lib = candidates(x.series if x.cmd == "pick" else "STATEMENT WIN", getattr(x, "post_id", None))
    if x.cmd == "pick" and not os.environ.get("IG_ACCESS_TOKEN"):
        print(json.dumps({"mood": mood, "candidates": [f"{t['title']} - {t['artist']}" for t in lib]}, indent=1)); return
    sys.path.insert(0, HERE)
    import instagram as IG
    tok = os.environ["IG_ACCESS_TOKEN"]; uid = IG.ig_user_id(tok)
    if x.cmd == "pick":
        print(json.dumps(pick(tok, uid, x.series, x.post_id), indent=1)); return
    out = {"account": uid, "audio_api": None, "seeds": {}}
    try:
        r = _search(tok, uid, "Drake")
        out["audio_api"] = f"available ({len(r)} results for 'Drake')"
    except Exception as e:
        out["audio_api"] = f"unavailable: {str(e)[:300]}"
    if out["audio_api"].startswith("available"):
        for t in library():
            raw = []
            for q in (f"{t['title']} {t['artist']}", t["title"]):
                try:
                    raw += [f"{a.get('title')} | {a.get('display_artist')} | {a.get('audio_id')}" for a in _search(tok, uid, q)[:6]]
                except Exception as e:
                    raw.append(f"error: {str(e)[:120]}")
            out["seeds"][f"{t['title']} - {t['artist']}"] = {"match": resolve(tok, uid, t), "catalog_results": raw}
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
