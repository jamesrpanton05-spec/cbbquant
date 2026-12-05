#!/usr/bin/env python3
"""CBBQuant player media catalog: standardized headshots + action shots, chosen by content type, checked before use.

  python3 media.py process [--pids ...]     analyze every original (face + pose landmarks), classify headshot/action,
                                             score quality, build the standardized headshot, update the catalog
  python3 media.py discover [--top 100 --budget 40]
                                             find openly licensed photos (Wikimedia Commons, Openverse) for upcoming
                                             players; identity from the photo's own metadata (full name), never faces
  python3 media.py qc --pids a,b,c          visual QC for a set of portraits (alignment, scale, matte, resolution, rights)
  python3 media.py dashboard                media-coverage.html (site) + social/media/coverage.json
  python3 media.py test-render --pids ...   alignment test sheet with guide lines -> social/media/test/alignment-test.png

Standard headshot (photos/std/<pid>.png, 800x1000, transparent): eyes level at y=400 and centred at x=400, eye-to-chin
distance 170 px. Scale comes from facial landmarks (not the photo's size or hair), so every player lands at the same eye
line and face size; the body keeps its natural proportions (one uniform scale, never stretched). Pixels of the face
are never generated or altered: only background removal, uniform scaling, placement and a fade on the photo's own
bottom crop.
"""
import argparse, datetime as dt, glob, io, json, os, sys, urllib.request
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
PHOTOS = os.path.join(HERE, "photos")
STD = os.path.join(PHOTOS, "std")
ACT = os.path.join(PHOTOS, "action")
MDIR = os.path.join(ROOT, "social", "media")
CAT = os.path.join(MDIR, "catalog.json")
SEASON = "2026-27"
SW, SH, EYE_X, EYE_Y, EYE_CHIN = 800, 1000, 400, 400, 170
MODELS = {"face": "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task",
          "pose": "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task"}
FREE = ("cc0", "pdm", "by", "by-sa")
UA = {"User-Agent": "CBBQuantMedia/1.0 (https://cbbquant.com)"}


def jl(p, d):
    try:
        return json.load(open(p))
    except Exception:
        return d


def save_cat(c):
    os.makedirs(MDIR, exist_ok=True)
    json.dump(c, open(CAT, "w"), indent=1, sort_keys=True)


# ------------------------------------------------------------------ landmarks
_DET = {}


def _model(kind):
    d = os.path.expanduser("~/.cache/cbbquant-models"); os.makedirs(d, exist_ok=True)
    p = os.path.join(d, os.path.basename(MODELS[kind]))
    if not os.path.exists(p):
        urllib.request.urlretrieve(MODELS[kind], p)
    return p


def _detectors():
    if not _DET:
        import mediapipe as mp
        from mediapipe.tasks import python as mpt
        from mediapipe.tasks.python import vision as V
        _DET["mp"] = mp
        _DET["face"] = V.FaceLandmarker.create_from_options(V.FaceLandmarkerOptions(base_options=mpt.BaseOptions(model_asset_path=_model("face")), num_faces=4))
        _DET["pose"] = V.PoseLandmarker.create_from_options(V.PoseLandmarkerOptions(base_options=mpt.BaseOptions(model_asset_path=_model("pose")), num_poses=3))
    return _DET


def analyze(rgb):
    """Main face (largest, nearest centre) and its body: eye centre, chin, forehead, face width, shoulders, wrists.
    All coordinates in pixels of `rgb`. None if no face is found."""
    D = _detectors(); mp = D["mp"]
    arr = np.ascontiguousarray(np.asarray(rgb.convert("RGB")))
    H, W = arr.shape[:2]
    fr = D["face"].detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=arr))
    if not fr.face_landmarks:
        return None
    def pt(L, i):
        return np.array([L[i].x * W, L[i].y * H])
    faces = []
    for L in fr.face_landmarks:
        le, re = (pt(L, 33) + pt(L, 133)) / 2, (pt(L, 263) + pt(L, 362)) / 2
        eye, chin, top = (le + re) / 2, pt(L, 152), pt(L, 10)
        size = np.linalg.norm(chin - eye)
        faces.append({"eye": eye, "chin": chin, "top": top, "le": le, "re": re, "nose": pt(L, 1),
                      "face_w": float(np.linalg.norm(pt(L, 234) - pt(L, 454))), "size": float(size),
                      "roll": float(np.degrees(np.arctan2(re[1] - le[1], re[0] - le[0])))})
    f = max(faces, key=lambda f: f["size"] - .15 * abs(f["eye"][0] - W / 2))
    out = {k: (v.tolist() if isinstance(v, np.ndarray) else v) for k, v in f.items()}
    out.update({"W": W, "H": H, "faces": len(faces)})
    pr = D["pose"].detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=arr))
    if pr.pose_landmarks:                                  # body whose nose is closest to the main face
        best = min(pr.pose_landmarks, key=lambda L: np.linalg.norm(np.array([L[0].x * W, L[0].y * H]) - f["nose"]))
        sh = [(best[i].x * W, best[i].y * H, best[i].visibility) for i in (11, 12)]
        wr = [(best[i].x * W, best[i].y * H, best[i].visibility) for i in (15, 16)]
        out["shoulders"] = sh; out["wrists"] = wr
    # sharpness on the face region (variance of a Laplacian)
    g = np.asarray(rgb.convert("L"), dtype=np.float32)
    x0, x1 = int(max(0, f["eye"][0] - f["size"] * 1.4)), int(min(W, f["eye"][0] + f["size"] * 1.4))
    y0, y1 = int(max(0, f["top"][1])), int(min(H, f["chin"][1]))
    c = g[y0:y1, x0:x1]
    if c.size > 100:
        lap = -4 * c[1:-1, 1:-1] + c[:-2, 1:-1] + c[2:, 1:-1] + c[1:-1, :-2] + c[1:-1, 2:]
        out["sharp"] = float(lap.var())
    return out


def classify(an):
    """headshot: posed portrait (face large in frame, shoulders below, hands down); otherwise action."""
    face_h = (an["chin"][1] - an["top"][1]) / an["H"]
    hands_up = any(v > .5 and y < an["chin"][1] for x, y, v in an.get("wrists", []))
    return "headshot" if face_h >= .16 and not hands_up else "action"


def quality(an, kind):
    """0-100: face resolution, sharpness, face fully visible and upright, one clear subject."""
    s = 0
    s += min(40, an["size"] / (90 if kind == "headshot" else 45) * 40)            # eye-to-chin pixels
    s += min(25, (an.get("sharp", 0) / 150) * 25)
    s += 15 if abs(an.get("roll", 0)) < 12 else 5
    s += 10 if an["faces"] == 1 or kind == "action" else 4
    s += 10 if an.get("shoulders") and all(v > .5 for _, _, v in an["shoulders"]) else 3
    return int(round(min(100, s)))


# ------------------------------------------------------------------ standardized headshot
def _on_gray(rgba):
    bg = Image.new("RGB", rgba.size, (128, 128, 128)); bg.paste(rgba, (0, 0), rgba); return bg


def standardize(pid, src=None):
    """Transparent cutout (photos/<pid>.png, or a provider's transparent headshot) -> photos/std/<pid>.png on the
    standard grid + its measurements."""
    src = src or os.path.join(PHOTOS, f"{pid}.png")
    if not os.path.exists(src):
        return None
    im = Image.open(src).convert("RGBA")
    an = analyze(_on_gray(im))
    if not an:
        return {"ok": False, "reason": "no face found"}
    ex, ey = an["eye"]; k = EYE_CHIN / max(1.0, an["chin"][1] - ey)
    sm = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)
    a = np.asarray(sm.getchannel("A"), dtype=np.float32)
    n = max(1, int(sm.height * .16)); t = np.linspace(0, 1, n)
    rows = np.nonzero(a.max(1) > 20)[0]
    if len(rows):                                        # soften only the photo's own bottom crop
        b = rows.max(); r = np.ones(sm.height, np.float32); s0 = max(0, b - n + 1)
        r[s0:b + 1] = 1 - (t[-(b + 1 - s0):]) ** 2 * (3 - 2 * t[-(b + 1 - s0):]); a = a * r[:, None]
    sm.putalpha(Image.fromarray(a.astype("uint8")))
    can = Image.new("RGBA", (SW, SH), (0, 0, 0, 0))
    can.paste(sm, (int(round(EYE_X - ex * k)), int(round(EYE_Y - ey * k))), sm)
    os.makedirs(STD, exist_ok=True)
    can.save(os.path.join(STD, f"{pid}.png"), optimize=True)
    al = np.asarray(can.getchannel("A")) > 60
    hair_top = int(np.nonzero(al.any(1))[0].min()) if al.any() else EYE_Y
    sh = an.get("shoulders") or []
    sh_y = float(np.mean([y for _, y, v in sh if v > .3])) * k + (EYE_Y - ey * k) if any(v > .3 for _, _, v in sh) else None
    sh_w = abs(sh[0][0] - sh[1][0]) * k if len(sh) == 2 and all(v > .3 for _, _, v in sh) else None
    return {"ok": True, "scale": round(k, 3), "upscale": round(k, 2), "hair_top": hair_top, "shoulder_y": None if sh_y is None else round(sh_y), "shoulder_w": None if sh_w is None else round(sh_w),
            "face_w": round(an["face_w"] * k), "roll": round(an["roll"], 1), "quality": quality(an, "headshot"),
            "matte": matte_check(can)}


def matte_check(rgba):
    """Leftover backdrop: share of bright, low-saturation pixels in the outer edge band of the matte."""
    from scipy import ndimage
    A = np.asarray(rgba).astype(int)
    a = A[..., 3] > 60
    band = a & ~ndimage.binary_erosion(a, iterations=4)
    if band.sum() == 0:
        return {"halo": 0.0}
    rgb = A[..., :3][band]
    bright = (rgb.min(1) > 205) & (rgb.max(1) - rgb.min(1) < 20)
    return {"halo": round(float(bright.mean()), 3)}


# ------------------------------------------------------------------ catalog
def players():
    P = json.load(open(os.path.join(ROOT, "players.json")))
    rows = [dict(zip(P["keys"], r)) for r in P["rows"]]
    return {str(r["pid"]).split(":")[-1]: r for r in rows}


def rights(pid, file=None):
    allc = jl(os.path.join(PHOTOS, "credits.json"), {})
    if file and f"{pid}:{os.path.basename(file)}" in allc:          # discovered, openly licensed photo
        c = allc[f"{pid}:{os.path.basename(file)}"]
        return {"license": c["license"], "credit": c.get("credit", ""), "source": c.get("source_page", ""), "publishable": bool(c.get("publishable", True))}
    cr = allc.get(pid, {})
    ap = jl(os.path.join(PHOTOS, "approved.json"), {}).get(pid, {})
    lic = (cr.get("license") or ap.get("license") or "").strip()
    return {"license": lic, "credit": cr.get("credit") or ap.get("credit") or "", "source": cr.get("source_page") or ap.get("source_page") or "",
            "publishable": bool(lic) and not lic.upper().startswith("UNSPECIFIED") and ap.get("approved_by_owner", bool(lic))}


def process(pids=None):
    """Analyze every original we hold, classify, standardize headshots, register action shots."""
    cat, P = jl(CAT, {}), players()
    teams = {t["id"]: t["name"] for t in json.load(open(os.path.join(ROOT, "data.json")))["teams"]}
    files = sorted(glob.glob(os.path.join(PHOTOS, "*-full.jpg")))
    ap = jl(os.path.join(PHOTOS, "approved.json"), {})
    for pid, e in ap.items():                               # owner-approved alternates (e.g. action shots)
        for alt in e.get("alternates", []):
            files.append(os.path.join(PHOTOS, alt["file"]))
    files += sorted(glob.glob(os.path.join(ACT, "*.jpg"))) + sorted(glob.glob(os.path.join(PHOTOS, "*-h[0-9].jpg"))) + sorted(glob.glob(os.path.join(PHOTOS, "*-sr-*.png")))
    out = []
    for f in files:
        base = os.path.basename(f)
        pid = base.split("-")[0].split(".")[0]
        if pids and pid not in pids:
            continue
        p = P.get(pid, {})
        e = cat.setdefault(pid, {"pid": pid, "name": p.get("n"), "team": teams.get(p.get("t"), p.get("t")), "season": SEASON,
                                 "headshots": [], "actions": [], "uses": {}})
        e["name"] = p.get("n") or e.get("name"); e["team"] = teams.get(p.get("t"), e.get("team"))
        try:
            an = analyze(Image.open(f))
        except Exception as ex:
            print(f"{base}: analyze failed {ex}"); continue
        if not an and ("-action" in base or os.path.dirname(f) == ACT):
            # action photos often hide the face (dunks, drives): keep them on resolution alone, flagged face_visible=False
            w, h = Image.open(f).size
            rec = {"file": os.path.relpath(f, HERE), "kind": "action", "subtype": subtype_of(f), "quality": int(min(100, 35 + min(w, h) / 30)), "w": w, "h": h,
                   "face_visible": False, "updated": dt.date.today().isoformat(), **rights(pid, f)}
            e["actions"] = [x for x in e["actions"] if x["file"] != rec["file"]] + [rec]
            e["primary_action"] = e["actions"][0]["file"]; e["updated"] = rec["updated"]
            print(f"{base}: action (face not visible) q={rec['quality']}"); continue
        if not an:
            print(f"{base}: no face found, skipped"); continue
        kind = "action" if ("-action" in base or os.path.dirname(f) == ACT) else classify(an)
        rec = {"file": os.path.relpath(f, HERE), "kind": kind, "subtype": subtype_of(f) if kind == "action" else None, "quality": quality(an, kind), "w": an["W"], "h": an["H"],
               "eye_chin_px": round(an["size"]), "updated": dt.date.today().isoformat(), **rights(pid, f)}
        side = e["headshots" if kind == "headshot" else "actions"]
        side[:] = [x for x in side if x["file"] != rec["file"]] + [rec]
        side.sort(key=lambda x: (-x["publishable"], -x["quality"]))
        transparent = f.endswith(".png") and Image.open(f).mode in ("RGBA", "LA")
        best = e["headshots"][0]["file"] == rec["file"] if e["headshots"] else False
        if kind == "headshot" and transparent and best:
            st = standardize(pid, f)                        # provider's transparent headshot: no background removal needed
        elif kind == "headshot" and os.path.exists(os.path.join(PHOTOS, f"{pid}.png")):
            st = standardize(pid)
        else:
            st = None
        if st is not None:
            if st and st.get("ok"):
                e["std"] = {"file": f"photos/std/{pid}.png", **st, "updated": dt.date.today().isoformat()}
        e["primary_headshot"] = e["headshots"][0]["file"] if e["headshots"] else None
        e["backup_headshot"] = e["headshots"][1]["file"] if len(e["headshots"]) > 1 else None
        e["primary_action"] = e["actions"][0]["file"] if e["actions"] else None
        e["updated"] = dt.date.today().isoformat()
        out.append((pid, base, kind, rec["quality"]))
        print(f"{base}: {kind} q={rec['quality']} eye-chin={rec['eye_chin_px']}px")
    save_cat(cat)
    return out


# ------------------------------------------------------------------ selection
PURPOSE = {"rankings": "headshot", "leaderboard": "headshot", "comparison": "headshot", "no1": "action",
           "player_of_week": "action", "game": "action", "postgame": "action", "history": "season"}


SUBTYPES = ("dunk", "shooting", "dribbling", "defense", "celebration")


def subtype_of(path):
    """Action subtype from the file name the owner gives it (e.g. 5174954-action-dunk.jpg). Never guessed."""
    b = os.path.basename(path).lower()
    return next((t for t in SUBTYPES if t in b), None)


EVENT_PHOTO = {"scoring": ("shooting", "dunk"), "shooting": ("shooting",), "triple_double": ("dribbling", "celebration", "shooting"),
               "breakout": ("celebration", "dunk", "shooting"), "comeback": ("celebration",), "upset": ("celebration",),
               "ranked_loss": ("celebration",), "blowout": ("dunk", "celebration"), "called_upset": ("celebration",)}


def select_for_event(pid, event_type, season="2026-27"):
    """Best authorized photo for a detected event: a matching action subtype, else the standardized headshot.
    Returns {"file", "kind", "subtype", "archival", "credit", "license"} or None (graphic falls back to logos/stats).
    'archival' is True when the photo is from an earlier season, so captions can say 'file photo'."""
    e = jl(CAT, {}).get(str(pid).split(":")[-1])
    if not e:
        return None
    acts = [x for x in e.get("actions", []) if x.get("publishable")]
    for want in EVENT_PHOTO.get(event_type, ()):
        for x in sorted(acts, key=lambda x: -x["quality"]):
            if (x.get("subtype") or subtype_of(x["file"])) == want:
                return {"file": os.path.join(HERE, x["file"]), "kind": "action", "subtype": want, "archival": e.get("season") != season,
                        "credit": x.get("credit"), "license": x.get("license")}
    hs = [x for x in e.get("headshots", []) if x.get("publishable")]
    if e.get("std") and hs:
        return {"file": os.path.join(HERE, e["std"]["file"]), "kind": "headshot", "subtype": None, "archival": e.get("season") != season,
                "credit": hs[0].get("credit"), "license": hs[0].get("license")}
    return None


def select(pid, purpose, date=None, mark=True):
    """Best publishable photo for the content type; rotates action shots so the same one isn't reused when an
    alternative exists. Returns {"kind", "file", "std"} or None (template uses its typography fallback)."""
    cat = jl(CAT, {})
    e = cat.get(str(pid).split(":")[-1])
    if not e:
        return None
    want = PURPOSE.get(purpose, "headshot")
    if want == "season":
        want = "headshot"                                     # only current-season photos are catalogued so far
    pool = [x for x in e.get("actions" if want == "action" else "headshots", []) if x.get("publishable")]
    if not pool:
        return None
    if want == "action":
        uses = e.setdefault("uses", {})
        pool.sort(key=lambda x: (uses.get(x["file"], "0000"), -x["quality"]))
        pick = pool[0]
        if mark:
            uses[pick["file"]] = date or dt.date.today().isoformat(); save_cat(cat)
        return {"kind": "action", "file": os.path.join(HERE, pick["file"])}
    return {"kind": "headshot", "file": os.path.join(HERE, pool[0]["file"]),
            "std": os.path.join(HERE, e["std"]["file"]) if e.get("std") else None, "std_meta": e.get("std")}


# ------------------------------------------------------------------ QC
def qc(pids, target_eye_chin=65):
    """Pre-publish checks for a set of portraits used together, at the size they will actually be shown
    (eye-to-chin `target_eye_chin` px on the graphic). Returns (ok, problems)."""
    cat = jl(CAT, {})
    probs = []
    st = []
    for pid in pids:
        e = cat.get(str(pid).split(":")[-1]) or {}
        s = e.get("std")
        r = rights(str(pid).split(":")[-1])
        if not r["publishable"]:
            probs.append((pid, "no verified publication permission")); continue
        if not s:
            probs.append((pid, "no standardized headshot")); continue
        eff = target_eye_chin / (EYE_CHIN / s["scale"])            # source eye-chin px -> on-graphic px
        if eff > 1.8:
            probs.append((pid, f"low resolution for this size (enlarged {eff:.1f}x)"))
        if s["matte"]["halo"] > .12:
            probs.append((pid, f"background residue on edges ({s['matte']['halo']:.0%})"))
        if abs(s.get("roll", 0)) > 14:
            probs.append((pid, f"head tilted {s['roll']} degrees"))
        if s.get("quality", 0) < 45:
            probs.append((pid, f"quality score {s['quality']}"))
        st.append(s)
    if len(st) >= 2:
        fw = [s["face_w"] for s in st]
        if max(fw) / max(1, min(fw)) > 1.35:
            probs.append(("set", f"face widths vary {min(fw)}-{max(fw)} px"))
        sw = [s["shoulder_w"] for s in st if s.get("shoulder_w")]
        if len(sw) >= 2 and max(sw) / max(1, min(sw)) > 1.45:
            probs.append(("set", f"shoulder widths vary {min(sw)}-{max(sw)} px (players would look mismatched in size)"))
        sy = [s["shoulder_y"] for s in st if s.get("shoulder_y")]
        if len(sy) >= 2 and max(sy) - min(sy) > 90:
            probs.append(("set", f"shoulder lines differ by {max(sy) - min(sy)} px"))
    return (not probs), probs


# ------------------------------------------------------------------ discovery (openly licensed only)
def _get(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=40) as r:
        return r.read()


def openverse(name, team):
    """Openverse (WordPress/Creative Commons index of Flickr, Wikimedia and more). Commercial-use licences only.
    Identity rule: the photo's own title/tags/description must contain the player's full name."""
    import urllib.parse
    q = urllib.parse.urlencode({"q": f'"{name}" basketball', "license_type": "commercial", "page_size": 20})
    try:
        d = json.loads(_get(f"https://api.openverse.org/v1/images/?{q}"))
    except Exception as e:
        print(f"openverse {name}: {e}"); return []
    out = []
    for r in d.get("results", []):
        text = " ".join([r.get("title") or ""] + [t.get("name", "") for t in r.get("tags") or []]).lower()
        if name.lower() not in text or (r.get("license") or "").lower() not in FREE:
            continue
        if (r.get("width") or 0) < 800:
            continue
        out.append({"url": r["url"], "license": f"CC {r['license'].upper()} {r.get('license_version') or ''}".strip().replace("CC CC0", "CC0").replace("CC PDM", "Public domain"),
                    "credit": r.get("creator") or "", "source": r.get("foreign_landing_url") or r.get("url"), "title": r.get("title"),
                    "team_match": team.lower().split()[0] in text})
    return out


def discover(top=100, budget=40):
    """Look ahead: the top `top` players by rank, least recently checked first. Downloads only free-licence photos
    whose metadata names the player, analyses them, keeps those with a clear face and decent quality."""
    import photos as PH
    cat, P = jl(CAT, {}), players()
    ranked = sorted([p for p in P.values() if p.get("rk")], key=lambda p: p["rk"])[:top]
    teams = {t["id"]: t["name"] for t in json.load(open(os.path.join(ROOT, "data.json")))["teams"]}
    log = jl(os.path.join(MDIR, "discovery.json"), {})
    ranked.sort(key=lambda p: log.get(str(p["pid"]).split(":")[-1], {}).get("checked", "0000"))
    n = 0
    for p in ranked[:budget]:
        pid = str(p["pid"]).split(":")[-1]; team = teams.get(p["t"], p["t"])
        found = openverse(p["n"], team)
        c = PH.commons_candidate(p["n"], team) if hasattr(PH, "commons_candidate") else None
        if c and c.get("free") and c.get("image_url"):
            found.append({"url": c["image_url"], "license": c["license"], "credit": c.get("artist", ""), "source": c.get("source_page", ""),
                          "title": "Wikimedia Commons", "team_match": not c.get("uniform") or c.get("uniform") == "current"})
        kept = 0
        for i, f in enumerate(found[:6]):
            try:
                blob = _get(f["url"])
                im = Image.open(io.BytesIO(blob)).convert("RGB")
            except Exception:
                continue
            an = analyze(im)
            if not an or an["size"] < 40:
                continue
            kind = classify(an)
            q = quality(an, kind)
            if q < 50 or not f["team_match"]:
                continue                                       # blurry, tiny, or possibly an old team's uniform
            os.makedirs(ACT, exist_ok=True)
            fn = os.path.join(ACT if kind == "action" else PHOTOS, f"{pid}-{'a' if kind == 'action' else 'h'}{i}.jpg")
            im.save(fn, quality=92)
            cr = jl(os.path.join(PHOTOS, "credits.json"), {})
            cr.setdefault(f"{pid}:{os.path.basename(fn)}", {"license": f["license"], "credit": f["credit"], "source_page": f["source"]})
            json.dump(cr, open(os.path.join(PHOTOS, "credits.json"), "w"), indent=1, sort_keys=True)
            kept += 1; n += 1
        log[pid] = {"checked": dt.date.today().isoformat(), "found": len(found), "kept": kept, "name": p["n"]}
    os.makedirs(MDIR, exist_ok=True)
    json.dump(log, open(os.path.join(MDIR, "discovery.json"), "w"), indent=1, sort_keys=True)
    return n


def test_candidates(top=100, want=4):
    """For the alignment test only: openly licensed headshots of other ranked players (any season/uniform),
    standardized into social/media/test/std/. Never added to the catalog or used in a post."""
    from rembg import remove, new_session
    sess = new_session("isnet-general-use")
    P = players()
    ranked = sorted([p for p in P.values() if p.get("rk")], key=lambda p: p["rk"])[5:top]
    teams = {t["id"]: t["name"] for t in json.load(open(os.path.join(ROOT, "data.json")))["teams"]}
    d = os.path.join(MDIR, "test"); os.makedirs(os.path.join(d, "std"), exist_ok=True)
    got = []
    for p in ranked:
        if len(got) >= want:
            break
        for f in openverse(p["n"], teams.get(p["t"], p["t"]))[:4]:
            try:
                im = Image.open(io.BytesIO(_get(f["url"]))).convert("RGB")
            except Exception:
                continue
            an = analyze(im)
            if not an or classify(an) != "headshot" and an["size"] < 60:
                continue
            pid = str(p["pid"]).split(":")[-1]
            cut = remove(im, session=sess)
            cut = cut.crop(cut.getchannel("A").point(lambda v: 255 if v > 20 else 0).getbbox())
            a2 = analyze(_on_gray(cut))
            if not a2:
                continue
            ex, ey = a2["eye"]; k = EYE_CHIN / max(1.0, a2["chin"][1] - ey)
            sm = cut.resize((max(1, round(cut.width * k)), max(1, round(cut.height * k))), Image.LANCZOS)
            can = Image.new("RGBA", (SW, SH), (0, 0, 0, 0)); can.paste(sm, (int(EYE_X - ex * k), int(EYE_Y - ey * k)), sm)
            can.save(os.path.join(d, "std", f"{pid}.png"))
            got.append({"pid": pid, "name": p["n"], "license": f["license"], "credit": f["credit"], "source": f["source"], "scale": round(k, 3)})
            print("test candidate", p["n"], f["license"], f["source"]); break
    json.dump(got, open(os.path.join(d, "candidates.json"), "w"), indent=1)
    return got


# ------------------------------------------------------------------ dashboard
def _srs():
    s = jl(os.path.join(MDIR, "providers.json"), {}).get("sportradar", {})
    if not s.get("configured"):
        return "not connected"
    return f"{'production' if s.get('access') == 'p' else 'trial (previews only)'}, {s.get('downloaded', 0)} new last run"


def dashboard(top=500):
    cat, P = jl(CAT, {}), players()
    teams = {t["id"]: t["name"] for t in json.load(open(os.path.join(ROOT, "data.json")))["teams"]}
    ranked = sorted([p for p in P.values() if p.get("rk")], key=lambda p: p["rk"])[:top]
    rows, cnt = [], {"both": 0, "headshot": 0, "action": 0, "none": 0}
    for p in ranked:
        pid = str(p["pid"]).split(":")[-1]; e = cat.get(pid, {})
        h = any(x.get("publishable") for x in e.get("headshots", []))
        a = any(x.get("publishable") for x in e.get("actions", []))
        k = "both" if h and a else "headshot" if h else "action" if a else "none"; cnt[k] += 1
        rows.append((p["rk"], p["n"], teams.get(p["t"], p["t"]), h, a, (e.get("std") or {}).get("quality")))
    json.dump({"updated": dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes"), "top": top, "counts": cnt,
               "missing_top25": [r[1] for r in rows[:25] if not r[3]]}, open(os.path.join(MDIR, "coverage.json"), "w"), indent=1)
    def tick(b):
        return '<span class="y">●</span>' if b else '<span class="n">○</span>'
    tr = "".join(f"<tr><td>{r[0]}</td><td>{r[1]}</td><td>{r[2]}</td><td>{tick(r[3])}</td><td>{tick(r[4])}</td><td>{r[5] or ''}</td></tr>" for r in rows)
    html = f"""<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>CBBQuant · Media coverage</title><meta name="robots" content="noindex">
<style>body{{margin:0;background:#0b0f14;color:#e6e8eb;font:15px/1.4 Inter,system-ui,sans-serif}}main{{max-width:980px;margin:auto;padding:28px 18px}}
h1{{font-size:26px;margin:0 0 4px}}.m{{color:#8b98a8}}.k{{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin:18px 0}}
.k div{{background:#121821;border-radius:12px;padding:14px}}.k b{{display:block;font-size:28px}}table{{width:100%;border-collapse:collapse}}
td,th{{padding:7px 8px;border-bottom:1px solid #1e2733;text-align:left}}th{{color:#8b98a8;font-weight:600;position:sticky;top:0;background:#0b0f14}}
.y{{color:#2fd27a}}.n{{color:#ff5c5c}}</style></head><body><main><h1>Player media coverage</h1>
<div class="m">Top {top} players by CBBQuant rating · publishable photos only · updated {dt.date.today():%b %-d, %Y}</div>
<div class="m">Sources: Wikimedia Commons + Openverse (daily) · owner uploads · Sportradar Images API: {_srs()}</div>
<div class="k"><div><b>{cnt['both']}</b>headshot + action</div><div><b>{cnt['headshot']}</b>headshot only</div><div><b>{cnt['action']}</b>action only</div><div><b>{cnt['none']}</b>missing both</div></div>
<table><tr><th>#</th><th>Player</th><th>School</th><th>Headshot</th><th>Action</th><th>Quality</th></tr>{tr}</table></main></body></html>"""
    open(os.path.join(ROOT, "media-coverage.html"), "w").write(html)
    return cnt


# ------------------------------------------------------------------ test render
def test_render(pids, out=None):
    """Alignment test: each standardized headshot in an identical column, with the eye line, chin line and centre
    marked, plus the QC verdict. Proves alignment comes from landmarks, not per-graphic tweaks."""
    import daily as DL, concepts as C
    cat, P = jl(CAT, {}), players()
    cols = ""
    cw, ph = 200, 300
    k = 70 / EYE_CHIN
    extra = {c["pid"]: c for c in jl(os.path.join(MDIR, "test", "candidates.json"), [])}
    for pid in list(pids) + [x for x in extra if x not in pids]:
        e = cat.get(pid); p = P.get(pid, {})
        if (not e or not e.get("std")) and pid in extra:
            e = {"std": {"file": os.path.relpath(os.path.join(MDIR, "test", "std", f"{pid}.png"), HERE), "quality": "test",
                         "scale": extra[pid]["scale"], "matte": {"halo": 0}}}
        if not e or not e.get("std"):
            continue
        img = C.b64(os.path.join(HERE, e["std"]["file"]), "image/png")
        w, h = SW * k, SH * k
        x0, y0 = cw / 2 - EYE_X * k, 120 - EYE_Y * k
        cols += (f'<div style="position:relative;width:{cw}px;height:{ph}px;overflow:hidden;background:#15181e;border-top:4px solid {C.ORANGE}">'
                 f'<img src="{img}" style="position:absolute;left:{x0:.1f}px;top:{y0:.1f}px;width:{w:.1f}px;height:{h:.1f}px">'
                 f'<div style="position:absolute;left:0;right:0;top:120px;border-top:1px dashed #2fd27a"></div>'
                 f'<div style="position:absolute;left:0;right:0;top:190px;border-top:1px dashed #ff4d4d"></div>'
                 f'<div style="position:absolute;top:0;bottom:0;left:{cw / 2}px;border-left:1px dashed rgba(255,255,255,.4)"></div>'
                 f'<div style="position:absolute;left:8px;bottom:8px;font-family:DMSans;font-weight:800;font-size:12px;color:#fff">{C.esc((p.get("n") or pid).upper())}<br>'
                 f'<span style="color:#9aa0a8">q{e["std"]["quality"]} · source {EYE_CHIN / e["std"]["scale"]:.0f}px · halo {e["std"]["matte"]["halo"]:.0%}</span></div></div>')
    ok, probs = qc(pids)
    body = (f'<div style="position:absolute;inset:0;background:#0b0d11"></div>'
            f'<div style="position:absolute;left:30px;top:24px;font-family:Anton;font-size:44px;color:#fff">HEADSHOT ALIGNMENT TEST</div>'
            f'<div style="position:absolute;left:30px;top:82px;font-family:DMSans;font-weight:700;font-size:15px;color:#9aa0a8">green = eye line · red = chin line · white = face centre · same scale for all, from facial landmarks</div>'
            f'<div style="position:absolute;left:30px;top:120px;display:flex;gap:12px">{cols}</div>'
            f'<div style="position:absolute;left:30px;top:440px;font-family:DMSans;font-weight:700;font-size:15px;color:{"#2fd27a" if ok else "#ff9b3d"}">QC: {"pass" if ok else "; ".join(f"{a}: {b}" for a, b in probs)}</div>')
    w = 60 + cols.count('class="col') * 0 + (cols.count("dashed #2fd27a")) * 212
    out = out or os.path.join(MDIR, "test", "alignment-test.png")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    DL.shoot(C.page(body, "", "#0b0d11", w, 500), out, w, 500)
    return out, ok, probs


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest="cmd", required=True)
    p_ = sp.add_parser("process"); p_.add_argument("--pids", nargs="*")
    d_ = sp.add_parser("discover"); d_.add_argument("--top", type=int, default=100); d_.add_argument("--budget", type=int, default=40)
    q_ = sp.add_parser("qc"); q_.add_argument("--pids", required=True)
    sp.add_parser("dashboard")
    t_ = sp.add_parser("test-render"); t_.add_argument("--pids", nargs="+", required=True)
    sp.add_parser("test-candidates")
    a = ap.parse_args()
    if a.cmd == "process":
        process(a.pids)
    elif a.cmd == "discover":
        print("kept", discover(a.top, a.budget))
    elif a.cmd == "qc":
        print(qc(a.pids.split(",")))
    elif a.cmd == "dashboard":
        print(dashboard())
    elif a.cmd == "test-candidates":
        print(test_candidates())
    else:
        print(test_render(a.pids))
