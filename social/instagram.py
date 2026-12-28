#!/usr/bin/env python3
"""Publish a CBBQuant post package to Instagram via Meta's official Instagram Graph API (content publishing).

  python3 social/instagram.py publish --date YYYY-MM-DD [--approved-by NAME] [--dry-run]
  python3 social/instagram.py check            # verify credentials / account without posting

Safety:
  * kill switch: social/config.json instagram.kill_switch=true  OR  repo variable PUBLISHING_KILL_SWITCH=1
  * approval: unless instagram.auto_publish=true, a post is published only with --approved-by (set by the
    approval workflow when you add the 'approved' label to the post's GitHub issue)
  * duplicates: social/posts/published.json ledger (same date or same image hash is never posted twice)
  * only packages in social/posts/<date>/ are publishable; those are produced exclusively from
    licensed/approved photos (private previews are never in that folder)
Credentials (GitHub secrets): IG_USER_ID, IG_ACCESS_TOKEN (long-lived token with instagram_content_publish).
The image must be publicly reachable: it is served from https://cbbquant.com/social/posts/<date>/post.png.
"""
import argparse, hashlib, json, os, sys, time, urllib.parse, urllib.request

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
POSTS = os.path.join(ROOT, "social", "posts")
LEDGER = os.path.join(POSTS, "published.json")
CFG = os.path.join(ROOT, "social", "config.json")
API = "https://graph.facebook.com/v21.0"
IG_API = "https://graph.instagram.com/v21.0"
SITE = os.environ.get("PUBLIC_BASE_URL", "https://cbbquant.com")


def cfg():
    try:
        return json.load(open(CFG)).get("instagram", {})
    except Exception:
        return {}


def ig_user_id(tok):
    """IG_USER_ID secret, or discovered from the token's Facebook Page (so only the token is required)."""
    if os.environ.get("IG_USER_ID"):
        return os.environ["IG_USER_ID"]
    try:  # the account ID is public, so it can live in config
        cid = json.load(open(os.path.join(os.path.dirname(__file__), "config.json")))["instagram"].get("ig_user_id")
        if cid:
            return cid
    except Exception:
        pass
    if not tok:
        return None
    if tok.startswith("IG"):
        return call("GET", "me", {"fields": "user_id,username", "access_token": tok}).get("user_id")
    for pg in call("GET", "me/accounts", {"fields": "name,instagram_business_account", "access_token": tok}).get("data", []):
        iba = (pg.get("instagram_business_account") or {}).get("id")
        if iba:
            return iba
    # Unified-login system-user tokens may be scoped to the Instagram account only (no Page):
    # the granted account IDs are listed in the token's granular scopes.
    try:
        d = call("GET", "debug_token", {"input_token": tok, "access_token": tok}).get("data", {})
        for s in d.get("granular_scopes", []):
            if s.get("scope") in ("instagram_content_publish", "instagram_basic") and s.get("target_ids"):
                return s["target_ids"][0]
    except Exception:
        pass
    return None


def ledger():
    try:
        return json.load(open(LEDGER))
    except Exception:
        return []


API_NEW = "https://graph.facebook.com/v25.0"      # Audio API and Reels with licensed music


def call(method, path, params, tries=3, base=None):
    data = urllib.parse.urlencode(params).encode()
    tok = str(params.get("access_token", ""))
    base = base or (IG_API if tok.startswith("IG") else API)   # Instagram-login tokens (IGAA...) live on graph.instagram.com
    url = f"{base}/{path}" + ("" if method == "POST" else "?" + data.decode())
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, data=data if method == "POST" else None, method=method)
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            body = e.read().decode(errors="replace")
            last = f"HTTP {e.code}: {body[:400]}"
            if e.code in (400, 401, 403):         # auth / validation errors are not retried
                break
        except Exception as e:
            last = str(e)
        time.sleep(4 * (i + 1))
    raise RuntimeError(last)


RAW = os.environ.get("RAW_BASE_URL", f"https://raw.githubusercontent.com/{os.environ.get('GITHUB_REPOSITORY', 'jamesrpanton05-spec/cbbquant')}/main")
FALLBACK_AFTER_MIN = int(os.environ.get("IMAGE_FALLBACK_AFTER_MIN", "30"))


def served_mismatch(pkg, pid_, names, base, sha):
    """None when every slide at base matches the package byte-for-byte, else a short description of the first miss."""
    import urllib.request
    for n in names:
        u = f"{base}/social/posts/{pid_}/{n}"
        try:
            with urllib.request.urlopen(urllib.request.Request(u + f"?v={sha[:8]}", headers={"Cache-Control": "no-cache"}), timeout=20) as r_:
                live = hashlib.sha256(r_.read()).hexdigest()
        except Exception as e:
            live = f"unreachable ({str(e)[:60]})"
        if live != hashlib.sha256(open(os.path.join(pkg, n), "rb").read()).hexdigest():
            return f"{n} at {base.split('//')[-1].split('/')[0]} does not match the package yet: {live[:24]}"
    return None


def public_url(pkg, pid_, name):
    """Site URL for one file, or the verified raw-host URL when the site does not serve it yet."""
    if not served_mismatch(pkg, pid_, [name], SITE, "story"):
        return f"{SITE}/social/posts/{pid_}/{name}"
    if not served_mismatch(pkg, pid_, [name], RAW, "story"):
        return f"{RAW}/social/posts/{pid_}/{name}"
    return f"{SITE}/social/posts/{pid_}/{name}"


def blocked():
    c = cfg()
    if c.get("kill_switch") or os.environ.get("PUBLISHING_KILL_SWITCH", "").strip() in ("1", "true", "yes"):
        return "kill switch is ON"
    if c.get("enabled") is False:
        return "instagram publishing disabled in config"
    return None


def retired(series):
    """Reason this series may never publish again (config.json retired_series), or None."""
    try:
        r = json.load(open(os.path.join(ROOT, "social", "config.json"))).get("retired_series") or {}
    except Exception:
        return None
    return r.get(series) if series != "_note" else None


def publish(date, approved_by=None, dry=False):
    """date may be a legacy 'YYYY-MM-DD' package or a post id 'YYYY-MM-DD/<slug>'."""
    pid_ = date
    pkg = os.path.join(POSTS, pid_)
    meta_p = os.path.join(pkg, "post.json")
    if not os.path.exists(meta_p):
        return {"ok": False, "error": f"no post package for {date}"}
    meta = json.load(open(meta_p))
    if retired(meta.get("series")):
        return {"ok": False, "stale": True, "skipped": f"retired design: {retired(meta.get('series'))}", "error": "retired design: not published"}
    names = meta.get("slides") or ["post.png"]
    h = hashlib.sha256()
    for n in names:
        h.update(open(os.path.join(pkg, n), "rb").read())
    sha = h.hexdigest()
    if sha != meta.get("sha256"):
        return {"ok": False, "error": "image changed after the package was created; re-run the daily job"}
    led = ledger()
    if any(x.get("id", x.get("date")) == pid_ or x.get("sha256") == sha for x in led):
        return {"ok": False, "error": "already published (duplicate prevented)"}
    import datetime as _dt
    now = _dt.datetime.now(_dt.timezone.utc)
    if meta.get("stale_after") and now >= _dt.datetime.fromisoformat(meta["stale_after"]):
        return {"ok": False, "error": "stale: past its stale_after time (e.g. game already tipped off)", "stale": True}
    b = blocked()
    if b:
        return {"ok": False, "error": b}
    if not cfg().get("auto_publish") and not approved_by:
        return {"ok": False, "error": "approval required (auto_publish is off)"}
    if meta.get("validate") and not approved_by:
        return {"ok": False, "error": "flagged for validation (unusually large model vs. market gap): needs explicit approval"}
    pk = (meta.get("facts") or {}).get("pick") or {}
    if pk.get("line") is not None and len(meta.get("teams") or []) >= 2:   # the line on the graphic must still be the line
        try:
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            import validate_pick as VP
            a_, b_ = meta["teams"][0], meta["teams"][1]
            ln = VP.latest_line(meta.get("date", pid_[:10]), a_, b_)
            if ln:
                now_line = ln["spread_b"] if pk.get("side") == b_ else -ln["spread_b"]
                if abs(now_line - pk["line"]) >= 1.0:
                    return {"ok": False, "waiting": True,
                            "error": f"line moved: graphic says {pk['line']:+.1f}, market now {now_line:+.1f} ({ln['prov']} {ln['t']}); regenerating"}
        except Exception as e:
            print(f"line recheck skipped: {str(e)[:120]}")
    caption = open(os.path.join(pkg, "caption.txt")).read()
    urls = [f"{SITE}/social/posts/{pid_}/{n}" for n in names]
    host_note = None
    if not dry and os.environ.get("SKIP_SERVED_CHECK") != "1":   # Instagram pulls these URLs: they must be today's files
        bad = served_mismatch(pkg, pid_, names, SITE, sha)
        if bad:
            # Safeguard (Dec 24 2026): a stuck site deploy must never hold Instagram hostage. After a grace period the
            # same files are served from the repository's public raw host, verified byte-for-byte first.
            import datetime as _d2
            late = meta.get("publish_at") and _d2.datetime.now(_d2.timezone.utc) - _d2.datetime.fromisoformat(meta["publish_at"]) >= _d2.timedelta(minutes=FALLBACK_AFTER_MIN)
            if late and not served_mismatch(pkg, pid_, names, RAW, sha):
                urls = [f"{RAW}/social/posts/{pid_}/{n}" for n in names]
                host_note = f"served from {RAW} (cbbquant.com deploy pending: {bad})"
            else:
                return {"ok": False, "waiting": True, "error": f"{bad} (deploy pending)" + ("" if late else f"; raw-host fallback after {FALLBACK_AFTER_MIN} min")}
    try:                                   # fact check against fresh data before anything leaves the building
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import guard
        g = guard.check(meta, now)
    except Exception as e:
        g = {"ok": True, "action": "publish", "reasons": [], "warnings": [f"fact check crashed: {str(e)[:200]}"]}
    if host_note:
        g.setdefault("warnings", []).append(host_note)
    if g["action"] == "skip":
        return {"ok": False, "stale": True, "skipped": "; ".join(g["reasons"]), "error": "skipped: " + "; ".join(g["reasons"])}
    if g["action"] == "hold":
        return {"ok": False, "held": True, "alert": True, "error": "held by fact check: " + "; ".join(g["reasons"])}
    # copy desk: headline/question/hashtag/mention/venue edit, recorded for growth learning (social/copydesk.py)
    copy = {}
    try:
        import copydesk as CD
        caption, copy = CD.finalize(caption, meta, record=not dry)
        if not dry:
            meta["copy"] = copy
            json.dump(meta, open(meta_p, "w"), indent=1)
    except Exception as e:
        print(f"copy desk skipped: {str(e)[:160]}")
    loc_id = copy.get("location_id") if cfg().get("location_tags", True) else None
    tok = os.environ.get("IG_ACCESS_TOKEN")
    if dry:
        return {"ok": True, "dry_run": True, "type": "carousel" if len(urls) > 1 else "image", "image_urls": urls,
                "caption_chars": len(caption), "series": meta["series"], "fact_check": g, "caption": caption,
                "copy": {k: v for k, v in copy.items() if k != "caption"}, "location_id": loc_id}
    if not tok:
        return {"ok": False, "error": "Instagram not connected: add the IG_ACCESS_TOKEN repository secret (see social/INSTAGRAM_SETUP.md)"}
    uid = ig_user_id(tok)
    if not uid:
        return {"ok": False, "error": "token works but no Instagram professional account is linked to its Facebook Page"}

    # duplicate protection that does not depend on our own log: is this caption already on the account?
    found = find_on_instagram(tok, uid, caption, meta.get("attempt"))
    if found:
        return record(meta, meta_p, sha, len(urls), approved_by, found, tok, reconciled=True, warnings=g["warnings"])

    for u in urls:   # make sure every public image is live before handing the URLs to Meta
        try:
            urllib.request.urlopen(urllib.request.Request(u, method="HEAD"), timeout=30)
        except Exception as e:
            return {"ok": False, "error": f"image not publicly reachable yet ({u}: {e}); retry after the site deploys"}

    def wait(cid):
        for _ in range(24):
            st = call("GET", cid, {"fields": "status_code", "access_token": tok}).get("status_code")
            if st in ("FINISHED", "PUBLISHED"):
                return True
            if st in ("ERROR", "EXPIRED"):
                return False
            time.sleep(5)
        return False

    # Reels with licensed music (series in config music.reel_series). Any failure falls back to the carousel below.
    reel = reel_attempt(meta, pkg, pid_, urls, caption, tok, uid, wait)
    if reel and reel.get("published"):
        return record(meta, meta_p, sha, 0, approved_by, reel["published"], tok, warnings=list(g["warnings"]) + reel.get("notes", []), music=reel.get("music"))
    if reel and reel.get("notes"):
        g["warnings"] = list(g["warnings"]) + reel["notes"]
    def container(params):
        """Parent container; a verified location_id is attached when we have one, and dropped (never guessed) if Meta
        rejects it."""
        if loc_id:
            try:
                return call("POST", f"{uid}/media", dict(params, location_id=loc_id), tries=1)["id"]
            except Exception as e:
                print(f"location tag rejected ({str(e)[:120]}); publishing without it")
        return call("POST", f"{uid}/media", params)["id"]
    if len(urls) == 1:
        cid = container({"image_url": urls[0], "caption": caption, "access_token": tok})
    else:          # carousel: one item container per slide, then the carousel container
        kids = []
        for u in urls:
            k = call("POST", f"{uid}/media", {"image_url": u, "is_carousel_item": "true", "access_token": tok})["id"]
            if not wait(k):
                return {"ok": False, "error": f"Instagram rejected carousel item {u}"}
            kids.append(k)
        cid = container({"media_type": "CAROUSEL", "children": ",".join(kids), "caption": caption, "access_token": tok})
    if not wait(cid):
        return {"ok": False, "error": "Instagram rejected the media container"}
    # journal the attempt BEFORE publishing: if the response is lost, the next run reconciles instead of re-posting
    meta["attempt"] = {"container": cid, "at": now.isoformat()}
    json.dump(meta, open(meta_p, "w"), indent=1)
    try:
        pub_id = call("POST", f"{uid}/media_publish", {"creation_id": cid, "access_token": tok}, tries=1)["id"]
    except Exception as e:
        for _ in range(3):           # the publish may have gone through even though the response failed
            time.sleep(10)
            found = find_on_instagram(tok, uid, caption, meta["attempt"])
            if found:
                return record(meta, meta_p, sha, len(urls), approved_by, found, tok, reconciled=True, warnings=g["warnings"])
        return {"ok": False, "error": f"media_publish failed: {str(e)[:300]}"}
    return record(meta, meta_p, sha, len(urls), approved_by, pub_id, tok, warnings=g["warnings"])


def publish_story(pid_):
    """Companion Story for a feed post that just went out (story-1.png, 9:16). Best effort: a failure here never
    affects the feed post. The Graph API publishes Story images only; interactive stickers (polls, quizzes) are not
    available through the API, so Stories carry the question in the artwork and captions ask for replies."""
    pkg = os.path.join(POSTS, pid_)
    meta_p = os.path.join(pkg, "post.json")
    meta = json.load(open(meta_p))
    st = (meta.get("story") or [None])[0]
    tok = os.environ.get("IG_ACCESS_TOKEN")
    try:
        uid = ig_user_id(tok)
    except Exception:
        uid = None
    why = ("no story asset" if not st or not os.path.exists(os.path.join(pkg, st)) else "no token" if not tok
           else "no account id" if not uid else "already posted" if meta.get("story_id") else None)
    if why:
        return {"ok": None, "skipped": why}
    url = public_url(pkg, pid_, st)
    try:
        cid = call("POST", f"{uid}/media", {"media_type": "STORIES", "image_url": url, "access_token": tok})["id"]
        for _ in range(24):
            s_ = call("GET", cid, {"fields": "status_code", "access_token": tok}).get("status_code")
            if s_ in ("FINISHED", "PUBLISHED"):
                break
            if s_ in ("ERROR", "EXPIRED"):
                return {"ok": False, "error": f"story container {s_}"}
            time.sleep(5)
        sid = call("POST", f"{uid}/media_publish", {"creation_id": cid, "access_token": tok}, tries=1)["id"]
        meta = json.load(open(meta_p))
        meta["story_id"] = sid
        json.dump(meta, open(meta_p, "w"), indent=1)
        return {"ok": True, "story_id": sid}
    except Exception as e:
        try:
            meta = json.load(open(meta_p)); meta["story_tries"] = meta.get("story_tries", 0) + 1
            meta["story_error"] = str(e)[:200]; json.dump(meta, open(meta_p, "w"), indent=1)
        except Exception:
            pass
        return {"ok": False, "error": str(e)[:200]}


def reel_attempt(meta, pkg, pid_, urls, caption, tok, uid, wait):
    """Publish as a Reel with a licensed track when the series is set up for it. Returns {"published": media_id,
    "music": ...} on success, {"notes": [...]} when it fell back (the caller then posts the carousel), or None."""
    mc = (cfg().get("music") or json.load(open(os.path.join(ROOT, "social", "config.json"))).get("music") or {})
    if not mc.get("enabled") or meta.get("series") not in (mc.get("reel_series") or []) or not os.path.exists(os.path.join(pkg, "reel.mp4")):
        return None
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import music
        trk = music.pick(tok, uid, meta["series"], meta["id"])
    except Exception as e:
        return {"notes": [f"music unavailable ({str(e)[:120]}): posted as a carousel"]}
    if not trk:
        return {"notes": ["no licensed track matched: posted as a carousel"]}
    vurl = f"{SITE}/social/posts/{pid_}/reel.mp4"
    try:
        urllib.request.urlopen(urllib.request.Request(vurl, method="HEAD"), timeout=30)
        cid = call("POST", f"{uid}/media", {"media_type": "REELS", "video_url": vurl, "caption": caption, "share_to_feed": "true",
                                             "cover_url": urls[0], "access_token": tok,
                                             **({"location_id": (meta.get("copy") or {}).get("location_id")} if (meta.get("copy") or {}).get("location_id") else {}),
                                             "audio_configuration": json.dumps({"audio_id": trk["audio_id"], "audio_volume": 100, "video_volume": 1})},
                   base=API_NEW)["id"]
        ok = False
        for _ in range(4):                    # video processing takes longer than images
            if wait(cid):
                ok = True; break
        if not ok:
            return {"notes": [f"Reel with '{trk['title']}' was rejected while processing: posted as a carousel"]}
        meta["attempt"] = {"container": cid, "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        json.dump(meta, open(os.path.join(pkg, "post.json"), "w"), indent=1)
        mid = call("POST", f"{uid}/media_publish", {"creation_id": cid, "access_token": tok}, tries=1, base=API_NEW)["id"]
        music.log_use(meta["id"], meta["series"], trk)
        return {"published": mid, "music": trk}
    except Exception as e:
        found = find_on_instagram(tok, uid, caption, meta.get("attempt"))
        if found:
            return {"published": found, "music": trk}
        meta.pop("attempt", None)
        return {"notes": [f"Reel failed ({str(e)[:160]}): posted as a carousel"]}


def find_on_instagram(tok, uid, caption, attempt=None):
    """Media id if this post is already live on the account (journalled container published, or identical caption
    among the latest posts). Never raises: on API trouble returns None and the normal path continues."""
    try:
        if attempt and attempt.get("container"):
            st = call("GET", attempt["container"], {"fields": "status_code", "access_token": tok}).get("status_code")
            if st != "PUBLISHED":
                attempt = None
        recent = call("GET", f"{uid}/media", {"fields": "id,caption,timestamp", "limit": 25, "access_token": tok}).get("data", [])
        for m in recent:
            if (m.get("caption") or "").strip() == caption.strip():
                return m["id"]
    except Exception:
        pass
    return None


def verify(tok, media_id, n):
    """Read the post back from Instagram: permalink, type and slide count."""
    info = {}
    for i in range(4):
        try:
            info = call("GET", media_id, {"fields": "permalink,media_type,timestamp,children{id}", "access_token": tok})
            if info.get("permalink"):
                break
        except Exception:
            pass
        time.sleep(5 * (i + 1))
    kids = len((info.get("children") or {}).get("data", []))
    ok = bool(info.get("permalink")) and ((n == 0 and info.get("media_type") in ("VIDEO", "REELS")) or (n == 1 and info.get("media_type") == "IMAGE")
                                          or (n > 1 and info.get("media_type") == "CAROUSEL_ALBUM" and kids == n))
    return ok, info


def record(meta, meta_p, sha, n, approved_by, media_id, tok, reconciled=False, warnings=(), music=None):
    ok, info = verify(tok, media_id, n)
    rec = {"id": meta["id"], "date": meta.get("date", meta["id"][:10]), "sha256": sha, "series": meta["series"], "kind": meta.get("kind"),
           "format": meta.get("format"), "debate": bool((meta.get("facts") or {}).get("debate")),
           "ig_media_id": media_id, "permalink": info.get("permalink"), "slides": n or len(meta.get("slides") or []), "verified": ok,
           "format": "reel" if n == 0 else "carousel" if n > 1 else "image", "music": music,
           "approved_by": approved_by or "auto", "published_at": info.get("timestamp") or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "scheduled_for": meta.get("publish_at"), "tipoff_utc": meta.get("tipoff_utc")}
    if reconciled:
        rec["reconciled"] = True
    if warnings:
        rec["warnings"] = list(warnings)
    led = ledger()
    if not any(x.get("ig_media_id") == media_id for x in led):
        led.append(rec)
        json.dump(led, open(LEDGER, "w"), indent=1)
    meta["status"] = "published"; meta["published_at"] = rec["published_at"]; meta["ig_media_id"] = media_id; meta["permalink"] = rec["permalink"]; meta["verified"] = ok
    meta.pop("attempt", None)
    json.dump(meta, open(meta_p, "w"), indent=1)
    out = {"ok": True, **rec}
    if not ok:
        out["alert"] = True
        out["error"] = f"published but could not verify it on Instagram (type {info.get('media_type')}, permalink {info.get('permalink')})"
    return out


def run_due(dry=False, limit=2):
    """Publish every scheduled post whose time has come, earliest deadline first. At most `limit` per run for
    spacing, except posts within 45 minutes of their deadline, which always go. Skipped/stale posts are marked
    silently; held posts and repeated failures are flagged for an alert."""
    import datetime as _dt, glob
    now = _dt.datetime.now(_dt.timezone.utc)
    out, done = [], 0
    if not dry and not os.environ.get("IG_ACCESS_TOKEN"):
        return {"ok": True, "results": [], "note": "Instagram not connected yet; posts stay scheduled"}
    b = blocked()
    if b:
        return {"ok": True, "results": [], "note": b}
    due = []
    for mp in glob.glob(os.path.join(POSTS, "*", "*", "post.json")):
        m = json.load(open(mp))
        if m.get("status") != "scheduled" or not m.get("publish_at"):
            continue
        if _dt.datetime.fromisoformat(m["publish_at"]) > now:
            continue
        due.append((m.get("stale_after") or "9999", mp, m))
    # pace: a daily maximum and a minimum gap between posts (posts at their deadline still go out)
    pace = (json.load(open(os.path.join(ROOT, "social", "config.json"))).get("instagram") or {})
    cap, gap = pace.get("max_per_day", 8), pace.get("min_gap_minutes", 40)
    from zoneinfo import ZoneInfo
    CTZ = ZoneInfo("America/Chicago")
    if now.astimezone(CTZ).weekday() == 5:
        cap = pace.get("max_per_day_saturday", cap)
    cap = (pace.get("cap_overrides") or {}).get(now.astimezone(CTZ).date().isoformat(), cap)   # owner-approved one-day exceptions
    try:
        led = json.load(open(os.path.join(POSTS, "published.json")))
    except Exception:
        led = []
    times = []
    for x in led:
        try:
            times.append(_dt.datetime.fromisoformat(x["published_at"]))
        except Exception:
            pass
    today_n = sum(t.astimezone(CTZ).date() == now.astimezone(CTZ).date() for t in times)
    last = max(times) if times else None
    for deadline, mp, m in sorted(due, key=lambda x: x[0]):
        if not m.get("validate"):
            # game previews inside 3h of their deadline outrank spacing: a preview is worthless after tip
            win = _dt.timedelta(hours=3) if m.get("kind") == "pregame" else _dt.timedelta(minutes=45)
            near = deadline != "9999" and _dt.datetime.fromisoformat(deadline) - now < win
            if today_n + done >= cap and not dry:
                out.append({"id": m["id"], "skipped": f"daily cap {cap} reached"}); continue
            if not near and last and (now - last) < _dt.timedelta(minutes=gap) and not dry:
                out.append({"id": m["id"], "waiting": f"spacing: last post {int((now - last).total_seconds() // 60)} min ago"}); continue
        if m.get("validate"):
            if deadline != "9999" and _dt.datetime.fromisoformat(deadline) <= now and not dry:
                m["status"] = "stale"; m["skip_reason"] = "flagged post was not approved before tipoff"
                json.dump(m, open(mp, "w"), indent=1)
            out.append({"id": m["id"], "skipped": "flagged: waiting for approval"}); continue
        urgent = deadline != "9999" and _dt.datetime.fromisoformat(deadline) - now < _dt.timedelta(minutes=45)
        if done >= limit and not urgent:
            continue
        try:
            r = publish(m["id"], approved_by=None, dry=dry)
        except Exception as e:
            r = {"ok": False, "error": str(e)[:400]}
        if dry:
            out.append({"id": m["id"], **r}); continue
        m = json.load(open(mp))           # publish() may have updated it
        if r.get("ok"):
            done += 1; last = now
            if cfg().get("stories", True):
                try:
                    r["story"] = publish_story(m["id"])
                except Exception as e:
                    r["story"] = {"ok": False, "error": str(e)[:160]}
        elif r.get("stale"):
            m["status"] = "skipped" if r.get("skipped") else "stale"
            if r.get("skipped"):
                m["skip_reason"] = r["skipped"]
            else:                          # never lose a post without saying why
                m["skip_reason"] = "publishing window closed" + (f"; last blocker: {m['last_wait']}" if m.get("last_wait") else "; the publisher was not running or the daily cap or spacing kept it waiting")
            if m.get("failures"):          # it ran out of time after failing: that one you should hear about
                m["status"] = "missed"; r["alert"] = True
        elif r.get("waiting"):            # regeneration / deploy in progress: not a failure unless time runs out
            m["last_wait"] = r.get("error")
            if deadline != "9999" and _dt.datetime.fromisoformat(deadline) - now < _dt.timedelta(minutes=30):
                r["alert"] = True
        elif r.get("held"):
            m["status"] = "held"; m["hold_reason"] = r.get("error")
        else:
            m["failures"] = m.get("failures", 0) + 1
            m["last_error"] = r.get("error")
            if m["failures"] >= 2:
                r["alert"] = True          # one blip is retried quietly; a second failure is worth knowing about
            if m["failures"] >= 6:
                m["status"] = "failed"
        if not r.get("ok"):
            json.dump(m, open(mp, "w"), indent=1)
        out.append({"id": m["id"], **r})
    # Story backfill: feed posts from the last 8 hours whose companion Story never went out (one retry per pass,
    # three tries max; pregame Stories only until tip-off). Never blocks or alerts.
    if not dry and cfg().get("stories", True):
        try:
            pub = {x["id"]: x.get("published_at") for x in json.load(open(os.path.join(POSTS, "published.json")))}
        except Exception:
            pub = {}
        for mp in glob.glob(os.path.join(POSTS, "*", "*", "post.json")):
            try:
                m = json.load(open(mp))
                if m.get("status") != "published" or m.get("story_id") or not m.get("story") or m.get("story_tries", 0) >= 3:
                    continue
                pa = m.get("published_at") or pub.get(m.get("id")) or ""
                pa = _dt.datetime.strptime(pa[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=_dt.timezone.utc) if pa else None
                tip = m.get("tipoff_utc")
                if not pa or now - pa > _dt.timedelta(hours=8) or (tip and _dt.datetime.fromisoformat(tip) < now):
                    continue
                out.append({"id": m["id"], "story_backfill": publish_story(m["id"])})
                break
            except Exception as e:
                out.append({"id": mp, "story_backfill": {"ok": False, "error": str(e)[:160]}})
    return {"ok": not any(x.get("alert") for x in out), "results": out}


def token_status():
    """Validity and days until the access token expires. Uses the app credentials when present, otherwise asks Meta
    about the token with the token itself. expires_in_days None = never expires."""
    tok, app, sec = os.environ.get("IG_ACCESS_TOKEN"), os.environ.get("META_APP_ID"), os.environ.get("META_APP_SECRET")
    if not tok:
        return {"ok": False, "error": "IG_ACCESS_TOKEN not set"}
    try:
        d = call("GET", "debug_token", {"input_token": tok, "access_token": f"{app}|{sec}" if app and sec else tok}).get("data", {})
    except Exception as e:
        try:      # debug_token unavailable for this token type: a successful account read still proves it works
            return {"ok": True, "valid": bool(check().get("ok")), "expires_in_days": None, "note": f"expiry unknown ({str(e)[:120]})"}
        except Exception as e2:
            return {"ok": False, "error": f"token check failed: {str(e2)[:200]}"}
    if not d.get("is_valid"):
        return {"ok": False, "valid": False, "error": "token is invalid or revoked: " + str((d.get("error") or {}).get("message", ""))[:200]}
    def days(ts):
        return None if not ts else round((ts - time.time()) / 86400, 1)
    exp, dax = days(d.get("expires_at")), days(d.get("data_access_expires_at"))
    soonest = min([x for x in (exp, dax) if x is not None], default=None)
    return {"ok": True, "valid": True, "expires_in_days": soonest, "token_expires_in_days": exp, "data_access_expires_in_days": dax,
            "type": d.get("type"), "scopes": d.get("scopes")}


def check():
    tok = os.environ.get("IG_ACCESS_TOKEN")
    if not tok:
        return {"ok": False, "error": "IG_ACCESS_TOKEN not set"}
    uid = ig_user_id(tok)
    if not uid:
        return {"ok": False, "error": "no Instagram professional account linked to this token's Facebook Page"}
    r = call("GET", uid, {"fields": "username,media_count", "access_token": tok})
    return {"ok": True, "ig_user_id": uid, **r}


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("publish"); p.add_argument("--date", required=True); p.add_argument("--approved-by"); p.add_argument("--dry-run", action="store_true")
    sp.add_parser("check")
    sp.add_parser("token")
    r_ = sp.add_parser("run-due"); r_.add_argument("--dry-run", action="store_true"); r_.add_argument("--limit", type=int, default=2)
    a = ap.parse_args()
    try:
        res = (publish(a.date, a.approved_by, a.dry_run) if a.cmd == "publish" else check() if a.cmd == "check"
               else token_status() if a.cmd == "token" else run_due(a.dry_run, a.limit))
    except Exception as e:
        res = {"ok": False, "error": str(e)[:500]}
    print(json.dumps(res))
    if os.environ.get("GITHUB_OUTPUT"):
        open(os.environ["GITHUB_OUTPUT"], "a").write(f"ok={'1' if res.get('ok') else '0'}\nresult={json.dumps(res)}\n")
    sys.exit(0 if res.get("ok") else 2)


if __name__ == "__main__":
    main()
