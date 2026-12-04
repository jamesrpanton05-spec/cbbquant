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


def call(method, path, params, tries=3):
    data = urllib.parse.urlencode(params).encode()
    tok = str(params.get("access_token", ""))
    base = IG_API if tok.startswith("IG") else API   # Instagram-login tokens (IGAA...) live on graph.instagram.com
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


def blocked():
    c = cfg()
    if c.get("kill_switch") or os.environ.get("PUBLISHING_KILL_SWITCH", "").strip() in ("1", "true", "yes"):
        return "kill switch is ON"
    if c.get("enabled") is False:
        return "instagram publishing disabled in config"
    return None


def publish(date, approved_by=None, dry=False):
    """date may be a legacy 'YYYY-MM-DD' package or a post id 'YYYY-MM-DD/<slug>'."""
    pid_ = date
    pkg = os.path.join(POSTS, pid_)
    meta_p = os.path.join(pkg, "post.json")
    if not os.path.exists(meta_p):
        return {"ok": False, "error": f"no post package for {date}"}
    meta = json.load(open(meta_p))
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
    caption = open(os.path.join(pkg, "caption.txt")).read()
    urls = [f"{SITE}/social/posts/{pid_}/{n}" for n in names]
    image_url = urls[0]
    tok = os.environ.get("IG_ACCESS_TOKEN")
    if dry:
        return {"ok": True, "dry_run": True, "type": "carousel" if len(urls) > 1 else "image", "image_urls": urls,
                "caption_chars": len(caption), "series": meta["series"]}
    if not tok:
        return {"ok": False, "error": "Instagram not connected: add the IG_ACCESS_TOKEN repository secret (see social/INSTAGRAM_SETUP.md)"}
    uid = ig_user_id(tok)
    if not uid:
        return {"ok": False, "error": "token works but no Instagram professional account is linked to its Facebook Page"}
    for u in urls:   # make sure every public image is live before handing the URLs to Meta
        try:
            urllib.request.urlopen(urllib.request.Request(u, method="HEAD"), timeout=30)
        except Exception as e:
            return {"ok": False, "error": f"image not publicly reachable yet ({u}: {e}); retry after the site deploys"}

    def wait(cid):
        for _ in range(24):
            st = call("GET", cid, {"fields": "status_code", "access_token": tok}).get("status_code")
            if st == "FINISHED":
                return True
            if st == "ERROR":
                return False
            time.sleep(5)
        return False

    if len(urls) == 1:
        cid = call("POST", f"{uid}/media", {"image_url": urls[0], "caption": caption, "access_token": tok})["id"]
    else:          # carousel: one item container per slide, then the carousel container
        kids = []
        for u in urls:
            k = call("POST", f"{uid}/media", {"image_url": u, "is_carousel_item": "true", "access_token": tok})["id"]
            if not wait(k):
                return {"ok": False, "error": f"Instagram rejected carousel item {u}"}
            kids.append(k)
        cid = call("POST", f"{uid}/media", {"media_type": "CAROUSEL", "children": ",".join(kids), "caption": caption, "access_token": tok})["id"]
    if not wait(cid):
        return {"ok": False, "error": "Instagram rejected the media container"}
    pub = call("POST", f"{uid}/media_publish", {"creation_id": cid, "access_token": tok})
    link = None
    try:
        link = call("GET", pub["id"], {"fields": "permalink", "access_token": tok}).get("permalink")
    except Exception:
        pass
    rec = {"id": pid_, "date": meta.get("date", pid_[:10]), "sha256": sha, "series": meta["series"], "ig_media_id": pub.get("id"),
           "permalink": link, "slides": len(urls),
           "approved_by": approved_by or "auto", "published_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    led.append(rec)
    json.dump(led, open(LEDGER, "w"), indent=1)
    meta["status"] = "published"; meta["ig_media_id"] = pub.get("id"); meta["permalink"] = link
    json.dump(meta, open(meta_p, "w"), indent=1)
    return {"ok": True, **rec}


def run_due(dry=False, limit=2):
    """Publish every scheduled post whose publish_at has passed: oldest first, at most `limit` per run (spacing),
    skipping flagged posts (they need the approval label) and marking stale ones."""
    import datetime as _dt, glob
    now = _dt.datetime.now(_dt.timezone.utc)
    out, done = [], 0
    if not dry and not os.environ.get("IG_ACCESS_TOKEN"):
        return {"ok": True, "results": [], "note": "Instagram not connected yet; posts stay scheduled"}
    b = blocked()
    if b:
        return {"ok": True, "results": [], "note": b}
    for mp in sorted(glob.glob(os.path.join(POSTS, "*", "*", "post.json"))):
        m = json.load(open(mp))
        if m.get("status") not in ("scheduled",) or not m.get("publish_at"):
            continue
        if _dt.datetime.fromisoformat(m["publish_at"]) > now:
            continue
        if m.get("validate"):
            out.append({"id": m["id"], "skipped": "flagged: waiting for approval"}); continue
        if done >= limit:
            break
        r = publish(m["id"], approved_by=None, dry=dry)
        if r.get("stale"):
            m["status"] = "stale"; json.dump(m, open(mp, "w"), indent=1)
        elif not r.get("ok") and not dry:
            m["failures"] = m.get("failures", 0) + 1
            if m["failures"] >= 3:
                m["status"] = "failed"
            json.dump(m, open(mp, "w"), indent=1)
        out.append({"id": m["id"], **r}); done += 1 if r.get("ok") else 0
    return {"ok": all(x.get("ok", True) or x.get("stale") or x.get("skipped") for x in out), "results": out}


def token_status():
    """Days until the access token expires (needs META_APP_ID + META_APP_SECRET); None = never/unknown."""
    tok, app, sec = os.environ.get("IG_ACCESS_TOKEN"), os.environ.get("META_APP_ID"), os.environ.get("META_APP_SECRET")
    if not tok:
        return {"ok": False, "error": "IG_ACCESS_TOKEN not set"}
    if not (app and sec):
        return {"ok": True, "expires_in_days": None, "note": "add META_APP_ID/META_APP_SECRET to monitor expiry"}
    d = call("GET", "debug_token", {"input_token": tok, "access_token": f"{app}|{sec}"}).get("data", {})
    if not d.get("is_valid"):
        return {"ok": False, "error": "token is invalid or revoked"}
    exp = d.get("expires_at") or 0
    days = None if exp == 0 else round((exp - time.time()) / 86400, 1)
    return {"ok": True, "expires_in_days": days, "scopes": d.get("scopes")}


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
