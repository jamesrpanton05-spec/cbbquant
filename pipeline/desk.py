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
PRIORITY = {"THE QUANT PICK": 1.0, "WE TOLD YOU": 1.0, "VERDICT": .95, "THE STOCK REPORT": .9, "RIVALRY FILES": .85, "POWER RANKINGS": .9, "PLAYER POWER RANKINGS": .9,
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


SITE = "https://cbbquant.com"


def share_page(x):
    """A static page per story so a shared link previews with the story's own graphic (Open Graph / X cards)."""
    import html as H
    slug = re.sub(r"[^a-z0-9]+", "-", x["id"].lower()).strip("-")
    img = SITE + (x["wide"] or x["slides"][0])
    t, d = H.escape(x["headline"]), H.escape(x["dek"] or x["headline"])
    body = "".join(f'<img src="{H.escape(s_)}" alt="" style="width:100%;max-width:540px;display:block;margin:12px 0;border-radius:10px">' for s_ in x["slides"])
    page = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{t} | CBBQuant</title><meta name="description" content="{d}"><link rel="canonical" href="{SITE}/news/d/{slug}/">
<meta property="og:type" content="article"><meta property="og:site_name" content="CBBQuant"><meta property="og:title" content="{t}">
<meta property="og:description" content="{d}"><meta property="og:image" content="{img}"><meta property="og:url" content="{SITE}/news/d/{slug}/">
<meta name="twitter:card" content="summary_large_image"><meta name="twitter:site" content="@cbbquant"><meta name="twitter:title" content="{t}">
<meta name="twitter:description" content="{d}"><meta name="twitter:image" content="{img}"><link rel="icon" href="/assets/logo-96.png">
<style>body{{margin:0;background:#07090c;color:#e6edf3;font:16px/1.5 Inter,system-ui,sans-serif}}main{{max-width:620px;margin:0 auto;padding:24px 18px}}a{{color:#ff7a1a}}.k{{color:#ff7a1a;font-size:12px;font-weight:800;letter-spacing:.14em}}</style></head>
<body><main><div class="k"><a href="/" style="text-decoration:none">CBBQUANT</a> · {H.escape(x["series"] or "")}</div><h1 style="font-size:28px;line-height:1.15">{t}</h1><p style="color:#9aa6b2">{H.escape(x["dek"] or "")}</p>{body}
<p><a href="/">More on cbbquant.com →</a>{f' · <a href="{H.escape(x["permalink"])}">View on Instagram</a>' if x.get("permalink") else ""}</p></main></body></html>"""
    d_ = os.path.join(ROOT, "news", "d", slug)
    os.makedirs(d_, exist_ok=True)
    open(os.path.join(d_, "index.html"), "w").write(page)
    return f"/news/d/{slug}/"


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
    for x in out[:40]:
        x["url"] = share_page(x)
    os.makedirs(os.path.join(ROOT, "data", "news"), exist_ok=True)
    obj = {"built": now.isoformat(timespec="seconds"), "items": out[:40]}
    json.dump(obj, open(os.path.join(ROOT, "data", "news", "desk.json"), "w"), indent=0)
    return obj


if __name__ == "__main__":
    o = build()
    print(len(o["items"]), "desk items")
    for x in o["items"][:6]:
        print(x["ts"][:16], x["series"], "|", x["headline"], "|", bool(x["wide"]))
