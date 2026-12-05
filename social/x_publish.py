"""X (Twitter) publishing adapter. Inactive until the owner adds X API credentials as repository secrets:
X_API_KEY, X_API_SECRET, X_ACCESS_TOKEN, X_ACCESS_SECRET (an X developer app with write access).

Same safeguards as Instagram: kill switch (social/config.json x.kill_switch / instagram.kill_switch), duplicate
prevention (social/posts/x_published.json), per-day limit, and a publication history.

    python3 social/x_publish.py post <post dir>     # posts x.png + x.txt from a rendered folder
"""
import base64, hashlib, hmac, json, os, sys, time, urllib.parse, uuid
import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HIST = os.path.join(ROOT, "social", "posts", "x_published.json")
KEYS = ("X_API_KEY", "X_API_SECRET", "X_ACCESS_TOKEN", "X_ACCESS_SECRET")


def creds():
    v = [os.environ.get(k) for k in KEYS]
    return v if all(v) else None


def oauth_header(method, url, params, c):
    ck, cs, tk, ts = c
    oa = {"oauth_consumer_key": ck, "oauth_nonce": uuid.uuid4().hex, "oauth_signature_method": "HMAC-SHA1",
          "oauth_timestamp": str(int(time.time())), "oauth_token": tk, "oauth_version": "1.0"}
    allp = {**params, **oa}
    q = "&".join(f"{urllib.parse.quote(k, '')}={urllib.parse.quote(str(v), '')}" for k, v in sorted(allp.items()))
    base = "&".join(urllib.parse.quote(x, "") for x in (method, url, q))
    key = f"{urllib.parse.quote(cs, '')}&{urllib.parse.quote(ts, '')}"
    oa["oauth_signature"] = base64.b64encode(hmac.new(key.encode(), base.encode(), hashlib.sha1).digest()).decode()
    return "OAuth " + ", ".join(f'{k}="{urllib.parse.quote(v, "")}"' for k, v in sorted(oa.items()))


def post(folder):
    cfg = json.load(open(os.path.join(ROOT, "social", "config.json")))
    x = cfg.get("x") or {}
    if x.get("kill_switch") or (cfg.get("instagram") or {}).get("kill_switch"):
        return {"skipped": "kill switch on"}
    if not x.get("enabled"):
        return {"skipped": "X publishing not enabled in social/config.json"}
    c = creds()
    if not c:
        return {"skipped": "no X credentials configured"}
    hist = json.load(open(HIST)) if os.path.exists(HIST) else {}
    key = os.path.relpath(folder, ROOT)
    if key in hist:
        return {"skipped": "already posted", "url": hist[key].get("url")}
    today = time.strftime("%Y-%m-%d")
    if sum(1 for v in hist.values() if v.get("at", "").startswith(today)) >= x.get("max_per_day", 8):
        return {"skipped": "daily limit reached"}
    text = open(os.path.join(folder, "x.txt")).read().strip()
    up = "https://upload.twitter.com/1.1/media/upload.json"
    img = open(os.path.join(folder, "x.png"), "rb").read()
    r = requests.post(up, headers={"Authorization": oauth_header("POST", up, {}, c)}, files={"media": img}, timeout=60)
    r.raise_for_status()
    mid = r.json()["media_id_string"]
    tw = "https://api.twitter.com/2/tweets"
    r = requests.post(tw, headers={"Authorization": oauth_header("POST", tw, {}, c), "Content-Type": "application/json"},
                      json={"text": text, "media": {"media_ids": [mid]}}, timeout=60)
    r.raise_for_status()
    tid = r.json()["data"]["id"]
    hist[key] = {"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "id": tid, "url": f"https://x.com/i/web/status/{tid}"}
    json.dump(hist, open(HIST, "w"), indent=1)
    return hist[key]


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "post":
        print(json.dumps(post(sys.argv[2])))
