#!/usr/bin/env python3
"""Team logo assets from licensed sources only.

For each Division I team: ESPN's team list gives the program's full name ("Illinois Fighting Illini"); Wikidata finds that
athletic program and its logo property (P154), which always points to a file on Wikimedia Commons. The Commons file's
license is checked and recorded; only public-domain and Creative Commons files are used, with attribution kept in
assets/logos/manifest.json and shown on the site's credits panel. Files are rasterized at fixed sizes WITHOUT altering
the artwork (no recoloring or effects): transparent margins trimmed, then fitted into a square canvas preserving aspect.
All visual depth on the site is applied with CSS at display time.

Teams with no licensed logo are listed in reports/logos.md and keep the site's existing team-color mark."""
import io, json, os, re, subprocess, sys, time, urllib.parse

sys.path.insert(0, os.path.dirname(__file__))
from lib import http, log, norm, read_json
import espn

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT = os.path.join(ROOT, "assets", "logos")
WD = "https://www.wikidata.org/w/api.php"
CM = "https://commons.wikimedia.org/w/api.php"
# Wikimedia asks automated clients to identify themselves with contact details
WUA = {"User-Agent": "CBBQuantLogoPipeline/1.0 (https://cbbquant.com; logo attribution pipeline)"}
OK_LIC = re.compile(r"^(public domain|pd|cc0|cc[ -]by(-sa)?[ -]?\d|cc by(-sa)? \d)", re.I)
SIZES = (64, 256)


def wget(url, params):
    time.sleep(0.15)
    return http("GET", url, headers=WUA, params=dict(params, format="json"), label=url.split("//")[1].split("/")[0])


def find_program(full_name, school):
    """Wikidata item for the athletic program (or the men's basketball team) that has a logo (P154)."""
    cands = []
    for q in (full_name, f"{full_name} men's basketball", school + " athletics"):
        r = wget(WD, {"action": "wbsearchentities", "search": q, "language": "en", "type": "item", "limit": 6})
        cands += [x["id"] for x in r.get("search", [])]
    cands = list(dict.fromkeys(cands))[:12]
    if not cands:
        return None
    ents = wget(WD, {"action": "wbgetentities", "ids": "|".join(cands), "props": "claims|labels|descriptions", "languages": "en"}).get("entities", {})
    best = None
    for qid in cands:
        e = ents.get(qid, {})
        logo = [c["mainsnak"].get("datavalue", {}).get("value") for c in e.get("claims", {}).get("P154", []) if c.get("rank") != "deprecated"]
        logo = [x for x in logo if x]
        if not logo:
            continue
        label = (e.get("labels", {}).get("en") or {}).get("value", "")
        desc = (e.get("descriptions", {}).get("en") or {}).get("value", "").lower()
        score = 0
        if norm(label) == norm(full_name):
            score += 10
        elif norm(label) == norm(full_name + " men's basketball"):
            score += 8
        elif norm(full_name) in norm(label):
            score += 4
        if any(w in desc for w in ("athletic", "sports team", "intercollegiate", "basketball", "teams of")):
            score += 3
        if "women" in label.lower() or "women" in desc:
            score -= 20
        if any(w in desc for w in ("football", "baseball", "hockey", "soccer")) and "basketball" not in desc and "athletic" not in desc:
            score -= 5
        if score >= 7 and (not best or score > best[0]):
            best = (score, qid, label, logo[0])
    return best


def commons_info(fname):
    r = wget(CM, {"action": "query", "titles": "File:" + fname, "prop": "imageinfo", "iiprop": "url|extmetadata|mime|size"})
    page = next(iter(r["query"]["pages"].values()))
    ii = (page.get("imageinfo") or [None])[0]
    if not ii:
        return None
    md = ii.get("extmetadata", {})
    val = lambda k: re.sub(r"<[^>]+>", "", (md.get(k) or {}).get("value", "")).strip()
    return {"url": ii["url"], "mime": ii.get("mime"), "page": ii.get("descriptionurl"), "license": val("LicenseShortName"),
            "licenseUrl": val("LicenseUrl"), "artist": val("Artist")[:120], "attributionRequired": val("AttributionRequired").lower() == "true",
            "usageTerms": val("UsageTerms")[:160]}


def rasterize(blob, mime, tid):
    """Exact artwork, no recoloring: render (SVG) or load (PNG), trim transparent margin, fit into square canvases."""
    from PIL import Image
    if "svg" in (mime or ""):
        src = os.path.join("/tmp", f"logo-{tid}.svg")
        open(src, "wb").write(blob)
        png = subprocess.run(["rsvg-convert", "-w", "1024", "--keep-aspect-ratio", src], capture_output=True, check=True).stdout
        im = Image.open(io.BytesIO(png)).convert("RGBA")
    else:
        im = Image.open(io.BytesIO(blob)).convert("RGBA")
    bbox = im.getchannel("A").getbbox()
    if not bbox:
        raise ValueError("image is fully transparent")
    im = im.crop(bbox)
    out = {}
    for s in SIZES:
        pad = max(1, round(s * 0.04))
        box = s - 2 * pad
        w, h = im.size
        k = min(box / w, box / h)
        r = im.resize((max(1, round(w * k)), max(1, round(h * k))), Image.LANCZOS)
        canvas = Image.new("RGBA", (s, s), (0, 0, 0, 0))
        canvas.paste(r, ((s - r.width) // 2, (s - r.height) // 2), r)
        for ext, kw in (("webp", {"lossless": True, "quality": 100, "method": 6}), ("png", {"optimize": True})):
            p = os.path.join(OUT, f"{tid}-{s}.{ext}")
            canvas.save(p, ext.upper(), **kw)
        out[s] = (r.width, r.height)
    return out


def contrast_on_dark(tid):
    """Measures (never changes) the artwork: WCAG contrast of its most visible opaque pixels against the site's #0b0f14 background."""
    from PIL import Image
    im = Image.open(os.path.join(OUT, f"{tid}-64.png")).convert("RGBA")
    def lum(c):
        c = c / 255; return c / 12.92 if c <= .03928 else ((c + .055) / 1.055) ** 2.4
    ls = sorted(.2126 * lum(r) + .7152 * lum(g) + .0722 * lum(b) for r, g, b, a in im.getdata() if a > 200)
    if not ls:
        return 1.0
    hi = ls[int(len(ls) * .9)]
    bg = .2126 * lum(11) + .7152 * lum(15) + .0722 * lum(20)
    return round((hi + .05) / (bg + .05), 2)


def main():
    os.makedirs(OUT, exist_ok=True)
    data = read_json(os.path.join(ROOT, "data.json"))
    our = {t["name"]: t["id"] for t in data["teams"]}
    teams = espn.espn_teams()
    mapping, unmatched, _ = espn.match_teams(list(our), teams)
    man = read_json(os.path.join(OUT, "manifest.json"), {}) or {}
    rows, missing = [], []
    for t in teams:
        if t["id"] not in mapping:
            continue
        name = mapping[t["id"]]; tid = our[name]
        prev = man.get(tid)
        if prev and prev.get("status") == "ok" and os.path.exists(os.path.join(OUT, f"{tid}-256.webp")) and "--refresh" not in sys.argv:
            continue
        if tid in read_json(os.path.join(OUT, "overrides.json"), {}):
            continue                     # a mark chosen on purpose (pipeline/logo_override.py) is never replaced by the default
        full, school = t.get("displayName") or name, t.get("location") or name
        try:
            hit = find_program(full, school)
            if not hit:
                man[tid] = {"status": "none", "team": name, "reason": "no logo on Wikidata/Commons"}; missing.append((name, "no logo on Wikidata/Commons")); continue
            _, qid, label, fname = hit
            info = commons_info(fname)
            if not info:
                man[tid] = {"status": "none", "team": name, "reason": "Commons file missing"}; missing.append((name, "Commons file missing")); continue
            if not OK_LIC.search(info["license"] or ""):
                man[tid] = {"status": "unlicensed", "team": name, "file": fname, "license": info["license"], "reason": "license not public domain or Creative Commons"}
                missing.append((name, f"license: {info['license'] or 'unknown'}")); continue
            blob = http("GET", info["url"], headers=WUA, expect="bytes", label="commons file")
            dims = rasterize(blob, info["mime"], tid)
            man[tid] = {"status": "ok", "team": name, "wikidata": qid, "program": label, "file": fname, "source": info["page"], "license": info["license"],
                        "licenseUrl": info["licenseUrl"], "artist": info["artist"], "attributionRequired": info["attributionRequired"],
                        "aspect": round(dims[256][0] / dims[256][1], 3)}
            rows.append(name)
        except Exception as e:
            man[tid] = {"status": "error", "team": name, "reason": str(e)[:160]}; missing.append((name, f"error: {e}"[:120]))
    for tid, v in man.items():
        if v.get("status") == "ok" and os.path.exists(os.path.join(OUT, f"{tid}-64.png")):
            v["contrast"] = contrast_on_dark(tid); v["dark"] = v["contrast"] < 3.0
    with open(os.path.join(OUT, "manifest.json"), "w") as f:
        json.dump(dict(sorted(man.items())), f, indent=0)
    ok = sum(1 for v in man.values() if v.get("status") == "ok")
    lines = [f"# Team logo coverage", "", f"{ok} of {len(our)} teams have a logo from a source licensed for reuse (public domain or Creative Commons on Wikimedia Commons).",
             "Logos are displayed unmodified to identify teams; CSS adds depth at display time. Teams below keep the team-color mark.", "",
             "## Not covered (needs a licensed source or the school's permission)"]
    for tid, v in sorted(man.items(), key=lambda x: x[1].get("team", "")):
        if v.get("status") != "ok":
            lines.append(f"- {v.get('team')}: {v.get('reason')}{(' — ' + v['license']) if v.get('license') else ''}")
    lines += ["", "## Licenses in use"]
    lic = {}
    for v in man.values():
        if v.get("status") == "ok":
            lic[v["license"]] = lic.get(v["license"], 0) + 1
    lines += [f"- {k}: {n}" for k, n in sorted(lic.items(), key=lambda x: -x[1])]
    os.makedirs(os.path.join(ROOT, "reports"), exist_ok=True)
    open(os.path.join(ROOT, "reports", "logos.md"), "w").write("\n".join(lines) + "\n")
    log(f"logos: {ok} ok of {len(our)}; new this run {len(rows)}; not covered {len(our) - ok}")


if __name__ == "__main__":
    main()
