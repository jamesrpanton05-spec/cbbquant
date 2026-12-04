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
SITE = os.environ.get("PUBLIC_BASE_URL", "https://cbbquant.com")


def cfg():
    try:
        return json.load(open(CFG)).get("instagram", {})
    except Exception:
        return {}


def ledger():
    try:
        return json.load(open(LEDGER))
    except Exception:
        return []


def call(method, path, params, tries=3):
    data = urllib.parse.urlencode(params).encode()
    url = f"{API}/{path}" + ("" if method == "POST" else "?" + data.decode())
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
    pkg = os.path.join(POSTS, date)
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
    if any(x.get("date") == date or x.get("sha256") == sha for x in led):
        return {"ok": False, "error": "already published (duplicate prevented)"}
    b = blocked()
    if b:
        return {"ok": False, "error": b}
    if not cfg().get("auto_publish") and not approved_by:
        return {"ok": False, "error": "approval required (auto_publish is off)"}
    if meta.get("validate") and not approved_by:
        return {"ok": False, "error": "flagged for validation (unusually large model vs. market gap): needs explicit approval"}
    caption = open(os.path.join(pkg, "caption.txt")).read()
    urls = [f"{SITE}/social/posts/{date}/{n}" for n in names]
    image_url = urls[0]
    uid, tok = os.environ.get("IG_USER_ID"), os.environ.get("IG_ACCESS_TOKEN")
    if dry:
        return {"ok": True, "dry_run": True, "type": "carousel" if len(urls) > 1 else "image", "image_urls": urls,
                "caption_chars": len(caption), "series": meta["series"]}
    if not uid or not tok:
        return {"ok": False, "error": "Instagram not connected: add IG_USER_ID and IG_ACCESS_TOKEN repository secrets"}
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
    rec = {"date": date, "sha256": sha, "series": meta["series"], "ig_media_id": pub.get("id"), "slides": len(urls),
           "approved_by": approved_by or "auto", "published_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    led.append(rec)
    json.dump(led, open(LEDGER, "w"), indent=1)
    meta["status"] = "published"; meta["ig_media_id"] = pub.get("id")
    json.dump(meta, open(meta_p, "w"), indent=1)
    return {"ok": True, **rec}


def check():
    uid, tok = os.environ.get("IG_USER_ID"), os.environ.get("IG_ACCESS_TOKEN")
    if not uid or not tok:
        return {"ok": False, "error": "IG_USER_ID / IG_ACCESS_TOKEN not set"}
    r = call("GET", uid, {"fields": "username,media_count", "access_token": tok})
    return {"ok": True, **r}


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("publish"); p.add_argument("--date", required=True); p.add_argument("--approved-by"); p.add_argument("--dry-run", action="store_true")
    sp.add_parser("check")
    a = ap.parse_args()
    try:
        res = publish(a.date, a.approved_by, a.dry_run) if a.cmd == "publish" else check()
    except Exception as e:
        res = {"ok": False, "error": str(e)[:500]}
    print(json.dumps(res))
    if os.environ.get("GITHUB_OUTPUT"):
        open(os.environ["GITHUB_OUTPUT"], "a").write(f"ok={'1' if res.get('ok') else '0'}\nresult={json.dumps(res)}\n")
    sys.exit(0 if res.get("ok") else 2)


if __name__ == "__main__":
    main()
