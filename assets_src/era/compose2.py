"""Era vs Era cover, v2: conventional compositing of the owner-supplied cutouts on the supplied arena background.
No player is regenerated or retouched: each cutout is scaled, placed, colour-graded as a whole (contrast, definition,
saturation), rim-lit along its edge and shadowed. Every placement has its own composition."""
import sys
import numpy as np
from PIL import Image, ImageFilter, ImageChops

U = "assets_src/era/"
BG = U + "arena-background.png"
P = {"bird": U + "bird-indiana-state.png", "jordan": U + "jordan-north-carolina.png", "ham": U + "hamilton-uconn.png", "rose": U + "rose-memphis.png"}
FACE = {"bird": (.49, .45), "jordan": (.46, .17), "ham": (.48, .14), "rose": (.51, .15)}
# per-photo balance: older, flatter scans get a little more contrast and definition
TUNE = {"bird": dict(con=.34, sat=1.22, sharp=1.25), "jordan": dict(con=.26, sat=1.14, sharp=1.0),
        "ham": dict(con=.32, sat=1.2, sharp=1.2), "rose": dict(con=.24, sat=1.12, sharp=1.0)}
_cache = {}


def src(name):
    if name not in _cache:
        _cache[name] = Image.open(P[name]).convert("RGBA")
    return _cache[name]


def grade(im, con, sat, sharp):
    a = np.asarray(im).astype(np.float32) / 255
    rgb, al = a[..., :3], a[..., 3]
    m = al > .5
    lum = rgb @ np.array([.299, .587, .114], np.float32)
    lo, hi = np.percentile(lum[m], 1.5), np.percentile(lum[m], 99.2)
    rgb = np.clip((rgb - lo) / max(hi - lo, .2) * .96 + .02, 0, 1)            # gentle levels per photo
    lum = rgb @ np.array([.299, .587, .114], np.float32)
    mid = float(np.median(lum[m]))
    s = lambda x: 1 / (1 + np.exp(-(x - mid) * 6))
    curved = (s(lum) - s(0)) / (s(1) - s(0))
    nl = lum * (1 - con) + curved * con                                    # S-curve on luminance only
    rgb = rgb * (nl / np.maximum(lum, 1e-3))[..., None]
    g = rgb @ np.array([.299, .587, .114], np.float32)
    rgb = g[..., None] + (rgb - g[..., None]) * sat                        # jersey colours carry; skin stays natural at this size
    sh = np.clip(1 - g / .35, 0, 1)[..., None]                             # cool only the deepest shadows to sit in the arena
    rgb = rgb + sh * np.array([-.012, 0, .025], np.float32)
    out = Image.fromarray((np.dstack([np.clip(rgb, 0, 1), al]) * 255).astype(np.uint8), "RGBA")
    rgbim = out.convert("RGB")
    rgbim = rgbim.filter(ImageFilter.UnsharpMask(radius=22, percent=int(sharp * 45), threshold=2))   # clarity (local contrast)
    rgbim = rgbim.filter(ImageFilter.UnsharpMask(radius=6, percent=int(sharp * 30), threshold=2))
    rgbim = rgbim.filter(ImageFilter.UnsharpMask(radius=1.1, percent=int(sharp * 70), threshold=3))  # detail, no smoothing
    out = rgbim.convert("RGBA"); out.putalpha(im.getchannel("A")); return out


def rim(im, strength=.22, side=0.0):
    a = im.getchannel("A")
    edge = ImageChops.subtract(a, a.filter(ImageFilter.MinFilter(7))).filter(ImageFilter.GaussianBlur(2))
    e = np.asarray(edge).astype(np.float32) / 255
    h, w = e.shape
    ys = np.linspace(1, .15, h)[:, None]
    xs = np.ones((1, w)) if side == 0 else np.clip(np.linspace(0, 1, w)[None, :] if side > 0 else np.linspace(1, 0, w)[None, :], .25, 1)
    e = e * ys * xs * strength
    arr = np.asarray(im).astype(np.float32)
    arr[..., :3] = arr[..., :3] * (1 - e[..., None]) + np.array([205, 222, 242], np.float32) * e[..., None]
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGBA")


def layer(name, H, side):
    im = src(name); w = round(im.width * H / im.height)
    return rim(grade(im.resize((w, H), Image.LANCZOS), **TUNE[name]), side=side)


def background(W, H, ax=.5, ay=.62, zoom=1.0):
    bg = Image.open(BG).convert("RGB")
    s = max(W / bg.width, H / bg.height) * zoom
    bg = bg.resize((round(bg.width * s), round(bg.height * s)), Image.LANCZOS)
    x = round((bg.width - W) * ax); y = round((bg.height - H) * ay)
    out = bg.crop((x, y, x + W, y + H))
    # a touch more contrast in the arena so the jerseys pop against it
    a = np.asarray(out).astype(np.float32) / 255
    a = np.clip((a - .5) * 1.05 + .5, 0, 1)
    steel = np.array([.24, .36, .52], np.float32)
    a = a * .72 + steel * .28 * (.55 + a)                 # lift and tint toward steel blue
    a = np.clip(a ** .92, 0, 1)
    return Image.fromarray((a * 255).astype(np.uint8)).convert("RGBA")


def shadow(cv, lay, x, y, blur=22, off=(-14, 10), op=.6):
    a = lay.getchannel("A").filter(ImageFilter.GaussianBlur(blur))
    sh = Image.new("RGBA", lay.size, (3, 6, 11, 0)); sh.putalpha(a.point(lambda v: int(v * op)))
    paste(cv, sh, x + off[0], y + off[1])


def halo(cv, lay, x, y, op):
    a = lay.getchannel("A").filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.GaussianBlur(26))
    g = Image.new("RGBA", lay.size, (176, 205, 236, 0)); g.putalpha(a.point(lambda v: int(v * op)))
    paste(cv, g, x, y)


def paste(cv, lay, x, y):
    tmp = Image.new("RGBA", cv.size, (0, 0, 0, 0)); tmp.paste(lay, (x, y), lay); cv.alpha_composite(tmp)


def depth_haze(lay, amt):
    """players further back sit slightly in the haze (lower contrast, cooler), like a long lens"""
    if amt <= 0: return lay
    arr = np.asarray(lay).astype(np.float32)
    arr[..., :3] = arr[..., :3] * (1 - amt) + np.array([60, 74, 92], np.float32) * amt
    return Image.fromarray(arr.astype(np.uint8), "RGBA")


def floor_haze(cv, h_px, op=.85):
    W, H = cv.size
    g = np.clip((np.arange(H) - (H - h_px)) / h_px, 0, 1) ** 1.6 * op
    m = Image.new("RGBA", (W, H), (8, 12, 19, 0)); m.putalpha(Image.fromarray((np.repeat(g[:, None], W, 1) * 255).astype(np.uint8)))
    cv.alpha_composite(m)


def text_zone(cv, frac, op=.9):
    W, H = cv.size
    x = np.arange(W) / W
    g = np.clip(1 - x / frac, 0, 1) ** 1.25 * op
    m = Image.new("RGBA", (W, H), (6, 9, 14, 0)); m.putalpha(Image.fromarray((np.repeat(g[None, :], H, 0) * 255).astype(np.uint8)))
    cv.alpha_composite(m)


def vignette(cv, s=.32):
    W, H = cv.size
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    d = np.sqrt(((xx - W / 2) / (W / 2)) ** 2 + ((yy - H * .45) / (H * .75)) ** 2)
    v = np.clip((d - .65) / .7, 0, 1) * s
    m = Image.new("RGBA", (W, H), (4, 6, 10, 0)); m.putalpha(Image.fromarray((v * 255).astype(np.uint8))); cv.alpha_composite(m)


def compose(spec, out):
    W, H = spec["size"]
    cv = background(W, H, *spec.get("bg", (.5, .62, 1.0)))
    if spec.get("text"): text_zone(cv, spec["text"])
    for n, h, fx, top, side, haze in spec["players"]:          # listed back to front
        lay = depth_haze(layer(n, h, side), haze)
        if top + lay.height < H + 4 and spec.get("fade"):        # cutout ends inside the frame: dissolve its last few inches
            a = np.asarray(lay.getchannel("A")).astype(np.float32); f = spec["fade"]
            a *= np.clip((lay.height - np.arange(lay.height)) / f, 0, 1)[:, None]
            lay.putalpha(Image.fromarray(a.astype(np.uint8)))
        x = round(fx - FACE[n][0] * lay.width)
        halo(cv, lay, x, top, spec.get("halo", .42))
        shadow(cv, lay, x, top, op=.35)
        paste(cv, lay, x, top)
    floor_haze(cv, spec.get("floor", 90))
    vignette(cv)
    cv.convert("RGB").save(out, quality=95)
    return cv


# (name, image height, face x, top y, rim side, depth haze); listed back to front; bottoms run past the frame
SPECS = {
    # landing hero: wide, players in the right two-thirds, left third left dark for the HTML type
    "hero": {"size": (2400, 1000), "text": .33, "bg": (.5, .6, 1.0), "players": [
        ("rose", 925, 2065, 165, 1, 0), ("ham", 915, 1645, 160, 1, 0), ("bird", 985, 930, 45, -1, 0), ("jordan", 1090, 1310, 105, 0, 0)]},
    # mobile hero: tall; front pair Jordan/Rose, back pair Bird/Hamilton staggered higher
    "mobile": {"size": (1080, 1200), "bg": (.5, .55, 1.25), "floor": 300, "fade": 170, "players": [
        ("bird", 720, 165, 70, -1, .05), ("rose", 670, 835, 180, 1, .05), ("ham", 880, 625, 250, 1, 0), ("jordan", 1000, 405, 275, 0, 0)]},
    # Game Center tile art: no text, 3:2, all four with room
    "tile": {"size": (1500, 900), "bg": (.5, .6, 1.05), "players": [
        ("rose", 820, 1195, 150, 1, 0), ("ham", 790, 875, 145, 1, 0), ("bird", 870, 245, 40, -1, 0), ("jordan", 940, 575, 75, 0, 0)]},
    # homepage banner art: very wide, text sits to the left in HTML
    "banner": {"size": (2400, 840), "text": .38, "bg": (.5, .62, 1.0), "players": [
        ("rose", 775, 2090, 135, 1, 0), ("ham", 770, 1730, 130, 1, 0), ("bird", 825, 1090, 30, -1, 0), ("jordan", 915, 1419, 90, 0, 0)]},
}

if __name__ == "__main__":
    for k in (sys.argv[1:] or SPECS):
        compose(SPECS[k], f"/tmp/era/v2-{k}.png")
