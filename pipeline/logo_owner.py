#!/usr/bin/env python3
"""Install a logo the owner supplied (e.g. a primary athletic mark sent in chat), or revert a team to "no logo".

  python3 pipeline/logo_owner.py install --team gonzaga --file /path/to/logo.png [--scale 3]
  python3 pipeline/logo_owner.py revert --team hampton --reason "wrong image (hotel chain)"

install: removes a plain white/near-white background (only the area connected to the image border, so white inside the
mark such as eyes and teeth stays), trims to the visible artwork, writes <id>-hi.png and the 256/64 canvases, and
records the source in the manifest and overrides (so automated refreshes never replace it).
"""
import argparse, json, os
import numpy as np
from PIL import Image, ImageFilter

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
OUT = os.path.join(ROOT, "assets", "logos")


def key_white(path):
    from scipy import ndimage
    src = Image.open(path).convert("RGBA")
    im = np.asarray(src).astype(int)
    if (im[..., 3] < 250).mean() > .05:                   # already transparent
        return src
    rgb = im[..., :3]
    white = rgb.min(2) > 228
    lab, _ = ndimage.label(white)
    edge = set(np.unique(np.r_[lab[0], lab[-1], lab[:, 0], lab[:, -1]])) - {0}
    bg = np.isin(lab, list(edge))
    a = Image.fromarray(((~bg) * 255).astype("uint8")).filter(ImageFilter.GaussianBlur(.6))
    out = Image.fromarray(rgb.astype("uint8")).convert("RGBA")
    out.putalpha(a)
    return out


def tone(im):
    from collections import Counter
    px = [(r, g, b) for r, g, b, a in im.resize((64, max(1, int(64 * im.height / im.width)))).getdata() if a > 200]
    q = Counter((r // 32, g // 32, b // 32) for r, g, b in px).most_common(1)[0][0]
    cl = [p for p in px if (p[0] // 32, p[1] // 32, p[2] // 32) == q]
    return "#%02x%02x%02x" % tuple(int(sum(c[i] for c in cl) / len(cl)) for i in range(3))


def install(tid, path, scale=None):
    im = key_white(path)
    im = im.crop(im.getchannel("A").getbbox())
    k = scale or max(1, min(4, 750 / max(im.size)))
    hi = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
    hi.save(os.path.join(OUT, f"{tid}-hi.png"))
    for px in (256, 64):
        c = Image.new("RGBA", (px, px), (0, 0, 0, 0))
        f = px * .92 / max(im.size)
        r = im.resize((max(1, round(im.width * f)), max(1, round(im.height * f))), Image.LANCZOS)
        c.alpha_composite(r, ((px - r.width) // 2, (px - r.height) // 2))
        c.save(os.path.join(OUT, f"{tid}-{px}.png")); c.save(os.path.join(OUT, f"{tid}-{px}.webp"), quality=92)
    m = json.load(open(os.path.join(OUT, "manifest.json")))
    e = m.setdefault(tid, {})
    e.update({"status": "ok", "file": "owner-supplied primary mark", "source": "supplied by site owner", "license": "Supplied by site owner",
              "licenseUrl": "", "artist": "", "attributionRequired": False, "aspect": round(im.width / im.height, 3),
              "trim_aspect": round(im.width / im.height, 3), "tone": tone(im), "contrast": 4.5, "dark": False, "hires": True})
    e.pop("reason", None)
    json.dump(m, open(os.path.join(OUT, "manifest.json"), "w"), indent=1)
    ov = json.load(open(os.path.join(OUT, "overrides.json")))
    ov[tid] = "owner-supplied"
    json.dump(ov, open(os.path.join(OUT, "overrides.json"), "w"), indent=1)
    return {"team": tid, "visible": im.size, "hi": hi.size, "tone": e["tone"]}


def revert(tid, reason):
    m = json.load(open(os.path.join(OUT, "manifest.json")))
    e = m.get(tid) or {}
    m[tid] = {"status": "none", "team": e.get("team"), "wikidata": e.get("wikidata"), "program": e.get("program"),
              "reason": reason, "rejected_file": e.get("file")}
    json.dump(m, open(os.path.join(OUT, "manifest.json"), "w"), indent=1)
    for suf in ("-hi.png", "-256.png", "-256.webp", "-64.png", "-64.webp"):
        p = os.path.join(OUT, tid + suf)
        if os.path.exists(p):
            os.remove(p)
    ov = json.load(open(os.path.join(OUT, "overrides.json")))
    ov[tid] = "rejected: " + reason                      # automated refreshes must not re-apply the wrong file
    json.dump(ov, open(os.path.join(OUT, "overrides.json"), "w"), indent=1)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    i = sp.add_parser("install"); i.add_argument("--team", required=True); i.add_argument("--file", required=True); i.add_argument("--scale", type=float)
    r = sp.add_parser("revert"); r.add_argument("--team", required=True); r.add_argument("--reason", required=True)
    a = ap.parse_args()
    print(install(a.team, a.file, a.scale) if a.cmd == "install" else revert(a.team, a.reason) or f"reverted {a.team}")
