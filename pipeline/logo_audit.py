#!/usr/bin/env python3
"""Logo library audit and repair, for all Division I teams.

  python3 pipeline/logo_audit.py audit                 measure every logo -> reports/logo_audit.json (+ printed summary)
  python3 pipeline/logo_audit.py hires [--only id,..]  (network) re-render each licensed logo at high resolution, trimmed
                                                     to its visible artwork -> assets/logos/<id>-hi.png (long side 768)
  python3 pipeline/logo_audit.py find                  (network) SUGGEST licensed Commons logos for teams that have none
                                                     (never applied automatically: filenames proved unreliable, e.g. a
                                                     conference logo "in Hawai'i colors"; apply a confirmed one with
                                                     pipeline/logo_override.py)

Measures, never edits, the artwork: visible bounding box (transparent padding excluded), aspect, effective resolution,
dominant colour (tone) and contrast on the dark background. The manifest gets "trim_aspect", "tone", "hires" fields
that the templates use to size logos by their visible area and to keep dark marks visible.
Same licence gate as pipeline/logos.py (public domain / CC only). Placeholders are never shown as if they were logos.
"""
import argparse, io, json, os, re, sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
OUT = os.path.join(ROOT, "assets", "logos")
HI = 768


def lum(rgb):
    def f(c):
        c = c / 255
        return c / 12.92 if c <= .03928 else ((c + .055) / 1.055) ** 2.4
    r, g, b = rgb
    return .2126 * f(r) + .7152 * f(g) + .0722 * f(b)


def contrast(a, b):
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + .05) / (lb + .05)


def measure(tid):
    """Visible-artwork measurements from the best file we have."""
    from PIL import Image
    p = os.path.join(OUT, f"{tid}-hi.png")
    src = p if os.path.exists(p) else os.path.join(OUT, f"{tid}-256.png")
    if not os.path.exists(src):
        return None
    im = Image.open(src).convert("RGBA")
    bb = im.getchannel("A").getbbox()
    if not bb:
        return {"empty": True}
    crop = im.crop(bb)
    w, h = crop.size
    px = [(r, g, b) for r, g, b, a in crop.resize((min(64, w), min(64, h))).getdata() if a > 200]
    if not px:
        return {"empty": True}
    # dominant tone: mean of the most common colour cluster (coarse quantisation), plus the brightest 10%
    from collections import Counter
    q = Counter((r // 32, g // 32, b // 32) for r, g, b in px).most_common(1)[0][0]
    cl = [p for p in px if (p[0] // 32, p[1] // 32, p[2] // 32) == q]
    tone = tuple(int(sum(c[i] for c in cl) / len(cl)) for i in range(3))
    bright = sorted(px, key=lum)[int(len(px) * .9)]
    return {"src": os.path.basename(src), "visible_w": w, "visible_h": h, "trim_aspect": round(w / h, 3),
            "fill": round(len(px) / max(1, min(64, w) * min(64, h)), 2),
            "tone": "#%02x%02x%02x" % tone, "bright": "#%02x%02x%02x" % bright,
            "contrast_dark": round(contrast(bright, (8, 9, 12)), 2), "resolution_ok": max(w, h) >= 500}


def audit():
    m = json.load(open(os.path.join(OUT, "manifest.json")))
    d = json.load(open(os.path.join(ROOT, "data.json")))
    rows = []
    for t in d["teams"]:
        e = m.get(t["id"]) or {}
        r = {"id": t["id"], "name": t["name"], "status": e.get("status", "missing"), "source": e.get("file") or e.get("source")}
        if e.get("status") == "ok":
            r.update(measure(t["id"]) or {"missing_file": True})
            e.update({k: r[k] for k in ("trim_aspect", "tone", "bright", "contrast_dark") if k in r})
            e["hires"] = os.path.exists(os.path.join(OUT, f"{t['id']}-hi.png"))
        rows.append(r)
    json.dump(m, open(os.path.join(OUT, "manifest.json"), "w"), indent=1)
    ok = [r for r in rows if r["status"] == "ok"]
    summary = {"teams": len(rows), "with_logo": len(ok), "placeholder": [r["id"] for r in rows if r["status"] != "ok"],
               "low_res": [r["id"] for r in ok if not r.get("resolution_ok")],
               "dark_on_dark": [r["id"] for r in ok if r.get("contrast_dark", 9) < 3],
               "very_wide": [r["id"] for r in ok if r.get("trim_aspect", 1) > 2.6],
               "very_tall": [r["id"] for r in ok if r.get("trim_aspect", 1) < .55]}
    os.makedirs(os.path.join(ROOT, "reports"), exist_ok=True)
    json.dump({"summary": summary, "teams": rows}, open(os.path.join(ROOT, "reports", "logo_audit.json"), "w"), indent=0)
    return summary


def hires(only=None):
    """Re-render licensed logos large and trimmed (needs network: Commons)."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import logos as LG
    from lib import http
    from PIL import Image
    import subprocess
    m = json.load(open(os.path.join(OUT, "manifest.json")))
    done, failed = 0, []
    for tid, e in m.items():
        if e.get("status") != "ok" or (only and tid not in only):
            continue
        f = e.get("file") or ""
        try:
            if not f.lower().endswith((".svg", ".png", ".jpg", ".jpeg", ".gif", ".webp")) or e.get("source", "").startswith("supplied"):
                raise ValueError("no Commons source file")
            info = LG.commons_info(f)
            if not info or not LG.OK_LIC.search(info.get("license") or ""):
                raise ValueError(f"licence not usable: {info and info.get('license')}")
            blob = http("GET", info["url"], headers=LG.WUA, expect="bytes", label="commons file")
            if "svg" in (info.get("mime") or ""):
                src = f"/tmp/hi-{tid}.svg"; open(src, "wb").write(blob)
                png = subprocess.run(["rsvg-convert", "-w", "1600", "--keep-aspect-ratio", src], capture_output=True, check=True).stdout
                im = Image.open(io.BytesIO(png)).convert("RGBA")
            else:
                im = Image.open(io.BytesIO(blob)).convert("RGBA")
        except Exception as ex:
            # fall back to the best local file (owner-supplied marks, or a source we can't refetch): trimmed 256
            im = Image.open(os.path.join(OUT, f"{tid}-256.png")).convert("RGBA")
            failed.append(f"{tid}: {str(ex)[:80]}")
        bb = im.getchannel("A").getbbox()
        if not bb:
            continue
        im = im.crop(bb)
        k = min(1.0, HI / max(im.size))
        im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)
        im.save(os.path.join(OUT, f"{tid}-hi.png"), "PNG", optimize=True)
        done += 1
    return {"written": done, "fallback_local": failed}


def find(apply=False):
    """For teams without a logo: Commons search with several phrasings; accept only licensed files whose name clearly
    names the school (all distinctive words of the school or program name), so a wrong school can't slip in."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import logos as LG
    from lib import http
    m = json.load(open(os.path.join(OUT, "manifest.json")))
    out = {}
    stop = {"university", "of", "the", "state", "college", "at", "and", "st", "logo"}
    for tid, e in m.items():
        if e.get("status") == "ok":
            continue
        name = e.get("team") or tid
        prog = e.get("program") or name
        cands = []
        for q in (f"{prog} logo", f"{name} athletics logo", f"{name} wordmark", f"{name} logo"):
            try:
                d = http("GET", "https://commons.wikimedia.org/w/api.php", headers=LG.WUA, params={
                    "action": "query", "list": "search", "srnamespace": 6, "srsearch": q, "srlimit": 15, "format": "json"}, label="commons search")
            except Exception:
                continue
            for r in d.get("query", {}).get("search", []):
                f = r["title"].replace("File:", "")
                if f not in [c["file"] for c in cands]:
                    cands.append({"file": f})
        key = [w for w in re.findall(r"[a-z]+", name.lower().replace("'", "")) if w not in stop]
        good = []
        for c in cands:
            fl = c["file"].lower().replace("'", "").replace("_", " ")
            if not all(w in fl for w in key) or not re.search(r"logo|wordmark|athletic", fl) or re.search(r"seal|map|flag|stadium|arena|photo|jersey", fl):
                continue
            info = LG.commons_info(c["file"]) or {}
            if LG.OK_LIC.search(info.get("license") or ""):
                good.append({"file": c["file"], "license": info.get("license"), "svg": c["file"].lower().endswith(".svg")})
        good.sort(key=lambda g: (not g["svg"], len(g["file"])))
        out[tid] = good[:3]
        if apply and good and os.environ.get("CBBQ_LOGO_FIND_APPLY") == "yes-i-checked":
            r = os.system(f'python3 {os.path.join(ROOT, "pipeline", "logo_override.py")} apply --team {tid} --file "{good[0]["file"]}"')
            out[tid][0]["applied"] = r == 0
    json.dump(out, open(os.path.join(ROOT, "reports", "logo_find.json"), "w"), indent=1)
    return {k: v[0]["file"] if v else None for k, v in out.items()}


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("audit")
    h = sp.add_parser("hires"); h.add_argument("--only")
    f = sp.add_parser("find"); f.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    if a.cmd == "audit":
        s = audit()
        print(f"{s['with_logo']}/{s['teams']} teams have a licensed logo")
        for k in ("placeholder", "low_res", "dark_on_dark", "very_wide", "very_tall"):
            print(f"{k:13s} {len(s[k]):3d}  {', '.join(s[k][:12])}{' …' if len(s[k]) > 12 else ''}")
    elif a.cmd == "hires":
        print(json.dumps(hires(set(a.only.split(",")) if a.only else None), indent=1))
    else:
        print(json.dumps(find(a.apply), indent=1))


if __name__ == "__main__":
    main()
