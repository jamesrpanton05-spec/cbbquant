"""Data Desk feed: the website shows the same graphics we publish to Instagram and X.

Reads social/posts/<date>/<id>/ packages that have actually been PUBLISHED (so the site never shows a pick before the
social post, and both use the same data snapshot), and writes data/news/desk.json:
  headline / dek       first lines of the published caption (no emoji, no hashtags)
  wide                 x.png (1600x900): the site's hero and card image, built for landscape
  slides               the carousel images (portrait 1080x1350), shown in the story viewer
  permalink            the Instagram post
Packages whose visual QA failed (e.g. a missing logo) are withheld here too.

    python3 pipeline/desk.py
"""
import datetime as dt, glob, json, os, re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿️‍]+")
PRIORITY = {"THE QUANT PICK": 1.0, "WE TOLD YOU": 1.0, "VERDICT": .95, "THE STOCK REPORT": .9, "RIVALRY FILES": .85, "POWER RANKINGS": .9,
            "VALUATION GAP": .8, "THE REGRESSION REPORT": .8, "CONTENDER INDEX": .8, "ERA VS ERA": .85}
LABEL = {"pregame": "Preview", "postgame": "Postgame", "feature": "Analysis", "pick": "Preview", "recap": "Postgame"}


def clean(t):
    t = EMOJI.sub("", t).strip()
    return re.sub(r"\s+", " ", t)


def caption_parts(cap):
    paras = [p.strip() for p in cap.split("\n\n") if p.strip() and not p.strip().startswith("#")]
    paras = [clean(p) for p in paras if not re.match(r"^(cbbquant\.com|Full .* at cbbquant\.com)", p.strip(), re.I)]
    head = paras[0] if paras else ""
    if len(head) > 140:
        m = re.match(r"(.{40,140}?[.!?])\s", head)
        head = m.group(1) if m else head[:137] + "…"
    dek = paras[1] if len(paras) > 1 else ""
    if len(dek) > 220:
        m = re.match(r"(.{60,220}?[.!?])\s", dek)
        dek = m.group(1) if m else dek[:217] + "…"
    return head, dek


def build(days=14):
    pub = {}
    try:
        for x in json.load(open(os.path.join(ROOT, "social", "posts", "published.json"))):
            pub[x["id"]] = x
    except Exception:
        pass
    now = dt.datetime.now(dt.timezone.utc)
    out = []
    for mp in glob.glob(os.path.join(ROOT, "social", "posts", "*", "*", "post.json")):
        try:
            m = json.load(open(mp))
        except Exception:
            continue
        rec = pub.get(m.get("id"))
        if m.get("status") != "published" and not rec:
            continue
        ts = (rec or {}).get("published_at") or m.get("published_at")
        if not ts:
            continue
        t = dt.datetime.strptime(ts[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=dt.timezone.utc)
        if (now - t).days > days:
            continue
        if (m.get("visual_qa") or {}).get("ok") is False:
            continue
        d = os.path.dirname(mp)
        rel = "/" + os.path.relpath(d, ROOT)
        cap = open(os.path.join(d, "caption.txt")).read() if os.path.exists(os.path.join(d, "caption.txt")) else ""
        head, dek = caption_parts(cap)
        if not head:
            continue
        slides = [s for s in (m.get("slides") or []) if os.path.exists(os.path.join(d, s))]
        out.append({"id": m["id"], "series": m.get("series"), "label": LABEL.get(m.get("kind"), "Analysis"), "headline": head, "dek": dek,
                    "wide": f"{rel}/x.png" if os.path.exists(os.path.join(d, "x.png")) else None,
                    "slides": [f"{rel}/{s}" for s in slides], "teams": m.get("teams") or [], "ts": t.isoformat(timespec="seconds"),
                    "tipoff": m.get("tipoff_utc"), "permalink": (rec or {}).get("permalink") or m.get("permalink"),
                    "weight": PRIORITY.get(m.get("series"), .7)})
    out.sort(key=lambda x: x["ts"], reverse=True)
    os.makedirs(os.path.join(ROOT, "data", "news"), exist_ok=True)
    obj = {"built": now.isoformat(timespec="seconds"), "items": out[:40]}
    json.dump(obj, open(os.path.join(ROOT, "data", "news", "desk.json"), "w"), indent=0)
    return obj


if __name__ == "__main__":
    o = build()
    print(len(o["items"]), "desk items")
    for x in o["items"][:6]:
        print(x["ts"][:16], x["series"], "|", x["headline"], "|", bool(x["wide"]))
