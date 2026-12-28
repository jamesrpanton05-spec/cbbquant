#!/usr/bin/env python3
"""Player photo manager for the Player Power Rankings and the other player graphics.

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
                when = re.sub("<[^>]+>", "", (em.get("DateTimeOriginal", {}) or {}).get("value", "")).strip()[:24]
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
PROC = 7                                   # version of the cutout processing, recorded with each photo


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
    if getattr(a, "focus", None):
        rec["focus"] = a.focus
    rec["approved_by_owner"] = True
    ap[a.pid] = rec
    json.dump(ap, open(APPROVED, "w"), indent=1, sort_keys=True)
    print(f"approved {a.pid}: {rec['image']}")


def cmd_import_approved(a):
    """Download + cut out every approved photo that is not cached yet (one at a time: the models need the memory). Cached photos are reused forever."""
    from concurrent.futures import ThreadPoolExecutor
    jobs = []
    for pid, r in rj(APPROVED, {}).items():
        if has_photo(pid) and not a.refresh:          # cached cutouts are permanent
            continue
        f = r.get("focus")
        jobs.append(argparse.Namespace(pid=pid, src=r["image"], license=r["license"], credit=r.get("credit", ""), source_page=r["source_page"],
                                       keep_bg=r.get("keep_bg", False), focus=tuple(float(v) / 100 for v in f.split(",")) if f else None))
    if not jobs:
        print("imported 0 approved photo(s)"); return
    if any(not j.keep_bg for j in jobs):
        # Load the libraries and the model once, before the threads, so they never race to import them or download the model.
        # (Dec 2026: this step failed every Monday because our own coverage.py hid the Python package "coverage" that
        # rembg's dependency numba looks for. It is now game_coverage.py; never name a module here after a package.)
        import numpy, scipy.ndimage  # noqa: F401
        from PIL import Image, ImageFilter, ImageOps  # noqa: F401
        _rembg().remove(Image.new("RGB", (64, 64), "white"), only_mask=True)
    def run(ns):
        try:
            cmd_import(ns); return None
        except (Exception, SystemExit) as e:           # one bad photo must not stop the others
            return f"{ns.pid}: {type(e).__name__}: {str(e)[:200]}"
    with ThreadPoolExecutor(max_workers=1) as ex:
        errs = [e for e in ex.map(run, jobs) if e]
    for e in errs:
        print("import failed:", e, file=sys.stderr)
        print(f"::warning::photo import failed: {e}")
    print(f"imported {len(jobs) - len(errs)} of {len(jobs)} approved photo(s)")
    if len(errs) == len(jobs):
        sys.exit("every photo import failed")


def cmd_pending(a):
    """Prints 1 if any approved photo still needs processing (lets the workflow skip heavy installs)."""
    print(1 if any(not has_photo(pid) for pid in rj(APPROVED, {})) else 0)


def _rembg():
    try:
        import rembg
        return rembg
    except ImportError:
        sys.exit("rembg is not installed: pip install 'rembg[cpu]' scipy (the workflows install it), "
                 "or supply a PNG that already has a transparent background.")


def refine(rgb, _sz, sess, coarse, fg):
    """Second pass at ~2x resolution: the player's box is split into 3 overlapping bands; each band is segmented
    with positive points on the player and negative points on anyone else, then the bands are merged."""
    import numpy as np
    from PIL import Image
    import rembg
    H, W = coarse.shape
    ys, xs = np.nonzero(coarse)
    if not len(ys):
        return coarse.astype(np.float32)
    x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
    padx, pady = int((x1 - x0) * .08), int((y1 - y0) * .04)
    x0, x1, y0, y1 = max(0, x0 - padx), min(W - 1, x1 + padx), max(0, y0 - pady), min(H - 1, y1 + pady)
    try:
        from scipy import ndimage
        far = ndimage.distance_transform_edt(~coarse) > max(W, H) * .02
    except ImportError:
        far = ~coarse
    other = fg & far                                   # matte pixels clearly not on our player
    out = np.zeros((H, W), dtype=np.float32)
    h = y1 - y0; bands = [(y0 + h * a, y0 + h * b) for a, b in ((0, .42), (.29, .71), (.58, 1.0))]
    for by0, by1 in bands:
        by0, by1 = int(by0), int(by1)
        crop = rgb.crop((x0, by0, x1 + 1, by1 + 1)); cw, ch = crop.size
        sc = min(1.0, 1024 / max(cw, ch))
        cs = crop.resize((max(1, round(cw * sc)), max(1, round(ch * sc))), Image.LANCZOS) if sc < 1 else crop
        cm, om = coarse[by0:by1 + 1, x0:x1 + 1], other[by0:by1 + 1, x0:x1 + 1]
        prm = []
        cy, cx = np.nonzero(cm)
        if len(cy) < 50:
            continue
        for f in (.2, .5, .8):                         # medial points of the player in this band
            yy = int(np.quantile(cy, f)); row = np.nonzero(cm[yy])[0]
            if len(row):
                prm.append({"type": "point", "data": [int(np.median(row) * sc), int(yy * sc)], "label": 1})
        oy, ox = np.nonzero(om)
        if len(oy):
            for k in np.linspace(0, len(oy) - 1, num=min(3, len(oy))).astype(int):
                prm.append({"type": "point", "data": [int(ox[k] * sc), int(oy[k] * sc)], "label": 0})
        m = rembg.remove(cs, session=sess, only_mask=True, sam_prompt=prm)
        m = np.asarray(m.convert("L").resize((cw, ch), Image.BILINEAR), dtype=np.float32) / 255.0
        # keep it only if it agrees with the coarse mask (guards against SAM picking something else)
        inter = ((m > .5) & cm).sum() / max(1, cm.sum())
        if inter < .7:
            m = cm.astype(np.float32)
        out[by0:by1 + 1, x0:x1 + 1] = np.maximum(out[by0:by1 + 1, x0:x1 + 1], (m > .5).astype(np.float32))
    return out


def isolate(im, focus=None):
    """Alpha matte of ONLY the main player: SAM segments the person under the focus point (default: image centre),
    the general matte gives clean edges, and only the largest connected region is kept (drops teammates/defenders)."""
    import numpy as np
    from PIL import Image, ImageFilter
    rembg = _rembg()
    from PIL import ImageOps
    rgb = ImageOps.exif_transpose(im).convert("RGB")
    W, H = rgb.size
    base = np.asarray(rembg.remove(rgb, only_mask=True).convert("L"), dtype=np.float32) / 255.0
    fx, fy = focus or (0.5, 0.42)
    px, py = int(W * fx), int(H * fy)
    ys, xs = np.nonzero(base > .5)
    if len(xs):                       # snap the focus point onto the nearest foreground pixel
        k = np.argmin((xs - px) ** 2 + (ys - py) ** 2); px, py = int(xs[k]), int(ys[k])
    subj = None
    try:
        sess = rembg.new_session("sam")
        sc = min(1.0, 1024 / max(W, H))                       # SAM works at <=1024px: prompt in that space
        small = rgb.resize((max(1, round(W * sc)), max(1, round(H * sc))), Image.LANCZOS) if sc < 1 else rgb
        fg = base > .5
        cols = fg[:, max(0, px - 2):px + 3].any(axis=1)
        rows = np.nonzero(cols)[0]
        top, bot = (rows.min(), rows.max()) if len(rows) else (0, H - 1)
        def on(y):                                            # nearest foreground pixel in this row, near the column
            xs_ = np.nonzero(fg[y])[0]
            return (int(xs_[np.argmin(abs(xs_ - px))]), y) if len(xs_) else None
        levels = [top + (bot - top) * f for f in (.12, .3, .45, .6, .78)]
        pts = [q for q in (on(int(y)) for y in levels) if q]
        trials = [pts, pts[1:4], [(px, py)], pts[:3]]
        base_cover = fg.mean()
        best, log = None, []
        for t in trials:
            if not t:
                continue
            prm = [{"type": "point", "data": [int(x * sc), int(y * sc)], "label": 1} for x, y in t]
            m = rembg.remove(small, session=sess, only_mask=True, sam_prompt=prm)
            m = np.asarray(m.convert("L").resize((W, H), Image.BILINEAR), dtype=np.float32) / 255.0
            mm = (m > .5)
            cover = mm.mean(); overlap = (mm & fg).sum() / max(1, mm.sum())
            log.append(f"{len(t)}pts cover={cover:.3f} overlap={overlap:.2f}")
            # one whole player: big part of the matte, mostly inside it, but not everyone in it
            if overlap > .8 and .2 * base_cover < cover < .97 * base_cover and (best is None or cover > best[0]):
                best = (cover, m)
        print(f"isolate: img={W}x{H} base_cover={base_cover:.2f} trials: " + "; ".join(log), file=sys.stderr)
        if best:
            coarse = best[1] > .5
            fine = refine(rgb, small.size, sess, coarse, fg)
            r = max(3, int(min(W, H) * .003)) | 1            # small margin so hair/fingers keep the matte's soft edge
            subj = np.asarray(Image.fromarray((fine * 255).astype("uint8")).filter(ImageFilter.MaxFilter(r))
                              .filter(ImageFilter.GaussianBlur(r / 2)), dtype=np.float32) / 255.0
        else:
            print("warning: no SAM mask isolated a single player; using general matte only", file=sys.stderr)
            if os.environ.get("STRICT_ISOLATION"):
                sys.exit("subject isolation failed; set a focus point for this photo")
    except SystemExit:
        raise
    except Exception as e:
        print(f"warning: subject isolation unavailable ({str(e)[:160]}); using general matte only", file=sys.stderr)
    alpha = base if subj is None else np.minimum(base, subj)
    try:
        from scipy import ndimage
        solid = alpha > .35
        lab, n = ndimage.label(solid)
        if n > 1:
            sizes = ndimage.sum(np.ones_like(lab), lab, range(1, n + 1))
            keep = lab[py, px] or (int(np.argmax(sizes)) + 1)
            region = ndimage.binary_dilation(lab == keep, iterations=2)
            alpha = alpha * region                              # drops detached fragments (other players, logos)
        alpha[alpha < .12] = 0                                  # no faint haze from removed areas
    except ImportError:
        pass
    out = rgb.convert("RGBA")
    out.putalpha(Image.fromarray((alpha * 255).clip(0, 255).astype("uint8")))
    return out


def cutout(img_bytes, keep_bg, focus=None):
    from PIL import Image
    im = Image.open(io.BytesIO(img_bytes))
    im.load()
    if keep_bg or (im.mode in ("RGBA", "LA") and im.getchannel("A").getextrema()[0] < 250):
        out = im.convert("RGBA")
    else:
        out = isolate(im, focus)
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
    """Synthetic (non-photo) scene: a centred figure with a second figure overlapping behind it.
    The cutout must keep the centred figure and drop both the background and the second figure."""
    from PIL import Image, ImageDraw
    k = 3   # real photos are ~2700x3200; test at that scale
    im = Image.new("RGB", (900 * k, 1000 * k), (232, 232, 226)); d = ImageDraw.Draw(im)
    S = lambda b: [v * k for v in b]
    d.ellipse(S([600, 120, 740, 260]), fill=(30, 30, 30)); d.rounded_rectangle(S([560, 270, 800, 900]), 50 * k, fill=(25, 25, 60))      # behind
    d.ellipse(S([370, 80, 530, 240]), fill=(200, 150, 120)); d.rounded_rectangle(S([320, 250, 580, 960]), 60 * k, fill=(235, 235, 240))  # main
    d.rectangle(S([340, 300, 560, 380]), fill=(200, 30, 50))
    b = io.BytesIO(); im.save(b, "JPEG", quality=95)
    out = isolate(Image.open(io.BytesIO(b.getvalue())), None)
    A = out.getchannel("A")
    main_c, behind, bg = A.getpixel((450 * k, 600 * k)), A.getpixel((740 * k, 600 * k)), A.getpixel((60 * k, 60 * k))
    print(f"selftest: main={main_c} second-figure={behind} background={bg}")
    if not (main_c > 200 and bg < 40):
        sys.exit("background removal self-test FAILED")
    if behind > 60:
        sys.exit("subject isolation self-test FAILED (second figure kept)")


import threading
_LOCK = threading.Lock()


def save_original(pid, blob):
    """Full, uncut original (EXIF-corrected, max 2400px, proportions unchanged) for full-bleed photo layouts."""
    from PIL import Image, ImageOps
    im = ImageOps.exif_transpose(Image.open(io.BytesIO(blob))).convert("RGB")
    im.thumbnail((2400, 2400), Image.LANCZOS)
    os.makedirs(PHOTOS, exist_ok=True)
    im.save(os.path.join(PHOTOS, f"{pid}-full.jpg"), quality=90, optimize=True)
    return im.size


def cmd_originals(a):
    """Fetch the full original for approved photos that don't have one cached yet (no background removal)."""
    n = 0
    for pid, r in rj(APPROVED, {}).items():
        if os.path.exists(os.path.join(PHOTOS, f"{pid}-full.jpg")):
            continue
        src = r["image"]
        blob = get(src, binary=True) if re.match(r"https?://", src) else open(src, "rb").read()
        print(f"original {pid}: {save_original(pid, blob)}"); n += 1
    print(f"cached {n} original(s)")


def cmd_import(a):
    if not a.license or not a.source_page:
        sys.exit("--license and --source-page are required so every published photo is traceable")
    src = a.src
    blob = get(src, binary=True) if re.match(r"https?://", src) else open(src, "rb").read()
    save_original(a.pid, blob)
    out = cutout(blob, a.keep_bg, getattr(a, 'focus', None))
    os.makedirs(PHOTOS, exist_ok=True)
    out.save(os.path.join(PHOTOS, f"{a.pid}.png"), optimize=True)
    with _LOCK:
      cr = credits()
      cr[a.pid] = {"license": a.license, "credit": a.credit or "", "source_page": a.source_page, "image": src if src.startswith("http") else "",
                 "size": f"{out.width}x{out.height}", "proc": PROC}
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
    v.add_argument("--focus", help="point on the player as 'x,y' percent of the image, e.g. 48,40 (default: centre)")
    sp.add_parser("selftest")
    sp.add_parser("pending")
    sp.add_parser("originals")
    m = sp.add_parser("import-approved"); m.add_argument("--refresh", action="store_true")
    a = ap.parse_args()
    if a.cmd == "originals":
        return cmd_originals(a)
    if a.cmd == "pending":
        return cmd_pending(a)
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
