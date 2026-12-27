"""Regenerate scheduled pick graphics when the market line moves.

    python3 social/regen.py check [--date D]      # list posts whose line moved (no rendering; cheap)
    python3 social/regen.py run   [--date D]      # re-render them on the latest line, re-validate, re-hash

A pick graphic states a line. If the market moves >= MOVE points before the post goes out, the post is rebuilt from the
current data (same headline, same slot) instead of being held. Because Instagram pulls images from cbbquant.com, a
regenerated post is pushed back REDEPLOY_MIN minutes so the new images are live first; instagram.publish() also
refuses to post when the served images differ from the files on disk.
"""
import argparse, datetime as dt, glob, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "social"))
sys.path.insert(0, os.path.join(ROOT, "social", "player-index"))
import validate_pick as VP

MOVE = 1.0
REDEPLOY_MIN = 25
MAX_REGEN = 6            # passes, 5 minutes apart
UTC = dt.timezone.utc


def candidates(date, now=None):
    now = now or dt.datetime.now(UTC)
    try:
        pub = {x["id"] for x in json.load(open(os.path.join(ROOT, "social", "posts", "published.json")))}
    except Exception:
        pub = set()
    out = []
    for mp in sorted(glob.glob(os.path.join(ROOT, "social", "posts", date, "*", "post.json"))):
        m = json.load(open(mp))
        pk = (m.get("facts") or {}).get("pick") or {}
        if m["id"] in pub or m.get("status") not in ("scheduled", "held") or pk.get("line") is None:
            continue
        if m.get("stale_after") and dt.datetime.fromisoformat(m["stale_after"]) <= now:
            continue
        a, b = m["teams"][0], m["teams"][1]
        ln = VP.latest_line(date, a, b)
        if not ln:
            continue
        now_line = ln["spread_b"] if pk.get("side") == b else -ln["spread_b"]
        if abs(now_line - pk["line"]) >= MOVE:
            out.append({"post": mp, "id": m["id"], "was": pk["line"], "now": now_line, "src": f"{ln['prov']} {ln['t']}"})
    return out


def _valid_png(path):
    try:
        from PIL import Image
        if os.path.getsize(path) < 10000:
            return False
        with Image.open(path) as im:
            im.verify()
        return True
    except Exception:
        return False


def regenerate(date, item, now=None):
    """Fail-safe: the original package is backed up first; if the re-render leaves any slide missing, empty or
    unreadable, the original files are restored and the post is held (never published on a stale line, never left
    with broken images that would block site deploys)."""
    import shutil, tempfile
    pkg = os.path.dirname(item["post"])
    bak = tempfile.mkdtemp(prefix="regen-")
    for f in os.listdir(pkg):
        shutil.copy2(os.path.join(pkg, f), bak)
    try:
        r = _regenerate(date, item, now)
        m = json.load(open(item["post"]))
        if r.get("result") == "regenerated":
            bad = [f for f in m.get("slides", []) + m.get("story", []) if not _valid_png(os.path.join(pkg, f))]
            if bad:
                raise RuntimeError(f"re-render produced invalid images: {bad[:4]}")
        return r
    except Exception as e:
        for f in os.listdir(pkg):
            os.remove(os.path.join(pkg, f))
        for f in os.listdir(bak):
            shutil.copy2(os.path.join(bak, f), pkg)
        m = json.load(open(item["post"]))
        # Transient trouble (renderer or browser not installed yet, timeout) is retried on the next pass. The old line can
        # not go out meanwhile: instagram.publish() refuses any graphic whose line has moved.
        m["regen_attempts"] = m.get("regen_attempts", 0) + 1
        if m["regen_attempts"] < MAX_REGEN:
            m["last_wait"] = f"re-render attempt {m['regen_attempts']} failed, retrying: {str(e)[:200]}"
            json.dump(m, open(item["post"], "w"), indent=1)
            return {"id": m["id"], "result": f"retry {m['regen_attempts']}/{MAX_REGEN}", "error": str(e)[:300]}
        m["status"] = "held"
        m["review_reason"] = f"line moved {item['was']:+.1f} -> {item['now']:+.1f} ({item['src']}) and the re-render failed: {str(e)[:200]}"
        json.dump(m, open(item["post"], "w"), indent=1)
        return {"id": m["id"], "result": "held (re-render failed, original restored)", "error": str(e)[:300]}
    finally:
        shutil.rmtree(bak, ignore_errors=True)


def _regenerate(date, item, now=None):
    import daily as DL
    import editorial as ED
    now = now or dt.datetime.now(UTC)
    old = json.load(open(item["post"]))
    D = DL.Data(date)
    a, b = old["teams"][0], old["teams"][1]
    g = next(x for x in D.d["games"] if x["a"] == a and x["b"] == b)
    ln = VP.latest_line(date, a, b)
    g["vs"] = ln["spread_b"]                                   # the graphic is rebuilt on the current line
    c = next((x for x in DL.s_pick_all(D) if x["teams"][:2] == [a, b]), None)
    if c is None:                                             # line now equals the model: no pick to make
        old["status"] = "skipped"; old["skip_reason"] = f"line moved to the model's number ({item['src']}): no edge left"
        json.dump(old, open(item["post"], "w"), indent=1)
        return {"id": old["id"], "result": "skipped (no edge)"}
    c.update(hook=old.get("hook") or DL.hook_title(c, D), tipoff_utc=old.get("tipoff_utc"),
             publish_at=old.get("publish_at"), stale_after=old.get("stale_after"))
    meta = ED.package(D, c, date, old.get("kind", "pregame"))
    if meta["id"] != old["id"]:
        raise RuntimeError(f"regenerated id {meta['id']} != {old['id']}")
    pa = max(dt.datetime.fromisoformat(old["publish_at"]), now + dt.timedelta(minutes=REDEPLOY_MIN))
    meta["publish_at"] = pa.isoformat()
    meta["regenerated"] = (old.get("regenerated") or []) + [{"at": now.isoformat(timespec="seconds"), "line_was": item["was"],
                                                            "line_now": item["now"], "source": item["src"]}]
    json.dump(meta, open(item["post"], "w"), indent=1)
    return {"id": meta["id"], "result": "regenerated", "line": f"{item['was']:+.1f} -> {item['now']:+.1f}",
            "validate": meta.get("validate"), "publish_at": meta["publish_at"]}


if __name__ == "__main__":
    from zoneinfo import ZoneInfo
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["check", "run"])
    ap.add_argument("--date", default=dt.datetime.now(ZoneInfo("America/Chicago")).date().isoformat())
    x = ap.parse_args()
    items = candidates(x.date)
    if x.cmd == "check":
        print(json.dumps(items, indent=1))
        if os.environ.get("GITHUB_OUTPUT"):
            open(os.environ["GITHUB_OUTPUT"], "a").write(f"n={len(items)}\n")
        print(f"n={len(items)}")
    else:
        for it in items:
            try:
                print(json.dumps(regenerate(x.date, it)))
            except Exception as e:
                print(json.dumps({"id": it["id"], "result": "error", "error": str(e)[:300]}))
