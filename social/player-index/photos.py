#!/usr/bin/env python3
"""Player photo manager for the CBBQuant Power Rankings graphic.

  status   [--n 5] [--suggest]   which ranked players need a photo; --suggest looks up freely
                                 licensed candidates (Wikipedia infobox -> Wikimedia Commons, license checked)
  import   --pid ID --src URL|PATH --license TEXT --credit TEXT --source-page URL [--keep-bg]
                                 downloads an image YOU are authorized to use, removes the background
                                 (rembg), trims, saves photos/<ID>.png and records the credit.

Nothing is ever imported automatically: `status --suggest` only lists candidates with their license;
an image enters the graphic only through an explicit `import` (or the "Import player photo" workflow,
which requires confirming usage rights).
"""
import argparse, io, json, os, re, sys, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
PHOTOS = os.path.join(HERE, "photos")
CREDITS = os.path.join(PHOTOS, "credits.json")
REPORT = os.path.join(ROOT, "reports", "player-photos.md")
UA = {"User-Agent": "CBBQuantPhotoTool/1.0 (https://cbbquant.com; business@cbbquant.com)"}
FREE = re.compile(r"(public domain|pd-|cc0|cc[ -]by(?:[ -]sa)?\b|creative commons attribution)", re.I)


def get(url, binary=False):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=40) as r:
        b = r.read()
    return b if binary else json.loads(b.decode())


def ranked(n):
    P = json.load(open(os.path.join(ROOT, "players.json")))
    D = {t["id"]: t["name"] for t in json.load(open(os.path.join(ROOT, "data.json")))["teams"]}
    K = P["keys"]
    rows = sorted((dict(zip(K, r)) for r in P["rows"] if r[K.index("rk")]), key=lambda r: r["rk"])[:n]
    return [{"rk": r["rk"], "pid": str(r["pid"]).split(":")[-1], "name": r["n"], "team": D.get(r["t"], r["t"])} for r in rows]


def has_photo(pid):
    return any(os.path.exists(os.path.join(PHOTOS, pid + e)) for e in (".png", ".webp"))


def credits():
    try:
        return json.load(open(CREDITS))
    except Exception:
        return {}


def commons_candidate(name, team=""):
    """Wikipedia infobox image for the player's article (verified to be a basketball player), with Commons license.
    Tries "<name> (basketball)" first so namesakes (e.g. a racing driver) are never matched."""
    for title in (f"{name} (basketball)", name):
        q = urllib.parse.urlencode({"action": "query", "titles": title, "prop": "pageimages|description|categories",
                                    "piprop": "name", "cllimit": 50, "redirects": 1, "format": "json"})
        pages = get("https://en.wikipedia.org/w/api.php?" + q).get("query", {}).get("pages", {})
        for pg in pages.values():
            if "missing" in pg:
                continue
            desc = (pg.get("description") or "").lower()
            cats = " ".join(c.get("title", "") for c in pg.get("categories", [])).lower()
            if "basketball" not in desc and "basketball" not in cats:
                continue                      # namesake: not our player
            f = pg.get("pageimage")
            if not f:
                return {"none": True, "article": pg.get("title"), "note": "Wikipedia article has no photo"}
            q2 = urllib.parse.urlencode({"action": "query", "titles": "File:" + f, "prop": "imageinfo",
                                         "iiprop": "url|extmetadata|size", "format": "json"})
            for ip in get("https://commons.wikimedia.org/w/api.php?" + q2).get("query", {}).get("pages", {}).values():
                ii = (ip.get("imageinfo") or [{}])[0]
                em = ii.get("extmetadata", {})
                lic = (em.get("LicenseShortName", {}) or {}).get("value", "")
                artist = re.sub("<[^>]+>", "", (em.get("Artist", {}) or {}).get("value", "")).strip()
                cap = re.sub("<[^>]+>", "", (em.get("ImageDescription", {}) or {}).get("value", "")).strip()
                when = re.sub("<[^>]+>", "", (em.get("DateTimeOriginal", {}) or {}).get("value", "")).strip()[:10]
                words = [w for w in re.findall(r"[a-z]+", team.lower()) if len(w) > 2 and w not in ("st", "state", "the", "university")]
                hay = (cap + " " + f).lower()
                uni = "current team" if words and any(w in hay for w in words) else "check uniform: may show a previous team"
                if ii.get("url"):
                    return {"file": "File:" + f, "image_url": ii["url"].split("?")[0], "source_page": ii.get("descriptionurl"),
                            "license": lic, "free": bool(FREE.search(lic)), "artist": artist, "description": cap[:200],
                            "date": when, "uniform": uni, "article": pg.get("title"), "size": f'{ii.get("width")}x{ii.get("height")}'}
    return None


CANDS = os.path.join(PHOTOS, "candidates.json")
APPROVED = os.path.join(PHOTOS, "approved.json")


def rj(p, d):
    try:
        return json.load(open(p))
    except Exception:
        return d


def cmd_status(a):
    """Writes reports/player-photos.md listing ONLY ranked players who still need a photo (plus any free-license candidate)."""
    top = ranked(a.n)
    missing = [p for p in top if not has_photo(p["pid"])]
    cands = rj(CANDS, {})
    if a.suggest:
        for p in missing:
            try:
                c = commons_candidate(p["name"], p["team"])
            except Exception as e:
                c = {"error": str(e)[:120]}
            cands[p["pid"]] = dict(c or {"none": True}, name=p["name"], team=p["team"])
        os.makedirs(PHOTOS, exist_ok=True)
        json.dump(cands, open(CANDS, "w"), indent=1, sort_keys=True)
    if not missing:
        lines = [f"# Player photos: nothing needed", "", f"All top-{a.n} players have approved photos."]
    else:
        lines = [f"# Player photos needed ({len(missing)})", "",
                 "Approve each with the **Approve player photo** workflow (Actions tab -> Run workflow). "
                 "With a free-license candidate, entering just the player ID is enough.", ""]
        for p in missing:
            c = cands.get(p["pid"], {})
            lines.append(f'### No. {p["rk"]} {p["name"]} ({p["team"]}) · player ID `{p["pid"]}`')
            if c.get("image_url"):
                lines.append(f'- Candidate: {c["file"]} · **{c["license"]}** ({"free license" if c.get("free") else "NOT free: needs permission"}) · by {c.get("artist") or "unknown"} · {c.get("size")}')
                lines.append(f'- Uniform: {c.get("uniform")} · taken {c.get("date") or "unknown"} · from Wikipedia article "{c.get("article")}"')
                lines.append(f'- Source page: {c.get("source_page")}')
                lines.append(f'- Image: {c["image_url"]}')
                if c.get("description"):
                    lines.append(f'- Caption: {c["description"]}')
            else:
                if c.get("note"):
                    lines.append(f'- {c["note"]} ("{c.get("article")}").')
                lines.append("- No freely licensed photo found. Options: ask the school's sports information office for a game photo "
                             "(most grant permission for editorial use with credit), use your own photo, or license one from Imagn/AP/Getty. "
                             "Then run the workflow with the image URL, license and source page.")
            lines.append("")
    os.makedirs(os.path.dirname(REPORT), exist_ok=True)
    open(REPORT, "w").write("\n".join(lines) + "\n")
    print("\n".join(lines))
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        open(os.environ["GITHUB_STEP_SUMMARY"], "a").write("\n".join(lines) + "\n")
    if os.environ.get("GITHUB_OUTPUT"):
        open(os.environ["GITHUB_OUTPUT"], "a").write(f"missing={len(missing)}\n")
    return 0


def cmd_approve(a):
    """Record an approval. Without --src, uses the cached free-license candidate for the player."""
    ap = rj(APPROVED, {})
    if a.src:
        if not (a.license and a.source_page):
            sys.exit("--license and --source-page are required with --src")
        rec = {"image": a.src, "license": a.license, "credit": a.credit or "", "source_page": a.source_page}
    else:
        c = rj(CANDS, {}).get(a.pid) or {}
        if not c.get("image_url"):
            sys.exit(f"no cached candidate for {a.pid}; run status --suggest or pass --src/--license/--source-page")
        if not c.get("free"):
            sys.exit(f"candidate for {a.pid} is '{c.get('license')}', not a free license; approve it with --src and your permission details")
        rec = {"image": c["image_url"], "license": c["license"], "credit": c.get("artist", ""), "source_page": c.get("source_page", "")}
    rec["approved_by_owner"] = True
    ap[a.pid] = rec
    json.dump(ap, open(APPROVED, "w"), indent=1, sort_keys=True)
    print(f"approved {a.pid}: {rec['image']}")


def cmd_import_approved(a):
    """Download + cut out every approved photo that is not cached yet. Cached photos are reused forever."""
    n = 0
    for pid, r in rj(APPROVED, {}).items():
        if has_photo(pid) and not a.refresh:
            continue
        ns = argparse.Namespace(pid=pid, src=r["image"], license=r["license"], credit=r.get("credit", ""), source_page=r["source_page"], keep_bg=r.get("keep_bg", False))
        cmd_import(ns); n += 1
    print(f"imported {n} approved photo(s)")


def cutout(img_bytes, keep_bg):
    from PIL import Image
    im = Image.open(io.BytesIO(img_bytes))
    im.load()
    if keep_bg or (im.mode in ("RGBA", "LA") and im.getchannel("A").getextrema()[0] < 250):
        out = im.convert("RGBA")
    else:
        try:
            from rembg import remove
        except ImportError:
            sys.exit("rembg is not installed: pip install 'rembg[cpu]' (the Import player photo workflow installs it), "
                     "or supply a PNG that already has a transparent background.")
        out = remove(im.convert("RGB"))
    a = out.getchannel("A")
    bbox = a.point(lambda v: 255 if v > 16 else 0).getbbox()
    if not bbox:
        sys.exit("background removal left nothing; use a different photo")
    out = out.crop(bbox)
    if out.height > 1800:
        out = out.resize((round(out.width * 1800 / out.height), 1800), Image.LANCZOS)
    if out.height < 500:
        print(f"warning: cutout is only {out.width}x{out.height}px; it will look soft on the graphic", file=sys.stderr)
    return out


def cmd_selftest(a):
    """Synthetic (non-photo) image on a plain background -> must come back with a transparent background."""
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (600, 800), (235, 235, 230)); d = ImageDraw.Draw(im)
    d.ellipse([220, 60, 380, 220], fill=(40, 60, 160)); d.rounded_rectangle([170, 240, 430, 760], 60, fill=(200, 30, 50))
    b = io.BytesIO(); im.save(b, "JPEG"); out = cutout(b.getvalue(), False)
    a_ = out.getchannel("A"); corner = a_.getpixel((0, 0)); center = a_.getpixel((out.width // 2, out.height // 2))
    print(f"selftest cutout {out.size} corner-alpha={corner} center-alpha={center}")
    if not (corner < 40 and center > 200):
        sys.exit("background removal self-test FAILED")


def cmd_import(a):
    if not a.license or not a.source_page:
        sys.exit("--license and --source-page are required so every published photo is traceable")
    src = a.src
    blob = get(src, binary=True) if re.match(r"https?://", src) else open(src, "rb").read()
    out = cutout(blob, a.keep_bg)
    os.makedirs(PHOTOS, exist_ok=True)
    out.save(os.path.join(PHOTOS, f"{a.pid}.png"), optimize=True)
    cr = credits()
    cr[a.pid] = {"license": a.license, "credit": a.credit or "", "source_page": a.source_page, "image": src if src.startswith("http") else "",
                 "size": f"{out.width}x{out.height}"}
    json.dump(cr, open(CREDITS, "w"), indent=1, sort_keys=True)
    print(f"saved photos/{a.pid}.png ({out.width}x{out.height}); credit recorded")


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("status"); s.add_argument("--n", type=int, default=5); s.add_argument("--suggest", action="store_true")
    i = sp.add_parser("import")
    for k in ("--pid", "--src"):
        i.add_argument(k, required=True)
    i.add_argument("--license", required=True); i.add_argument("--credit", default=""); i.add_argument("--source-page", required=True)
    i.add_argument("--keep-bg", action="store_true")
    v = sp.add_parser("approve"); v.add_argument("--pid", required=True); v.add_argument("--src"); v.add_argument("--license")
    v.add_argument("--credit", default=""); v.add_argument("--source-page")
    sp.add_parser("selftest")
    m = sp.add_parser("import-approved"); m.add_argument("--refresh", action="store_true")
    a = ap.parse_args()
    if a.cmd == "selftest":
        return cmd_selftest(a)
    if a.cmd == "approve":
        return cmd_approve(a)
    if a.cmd == "import-approved":
        return cmd_import_approved(a)
    if a.cmd == "status":
        sys.exit(cmd_status(a))
    cmd_import(a)


if __name__ == "__main__":
    main()
