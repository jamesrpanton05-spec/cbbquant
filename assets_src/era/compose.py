"""Era vs Era cover composite from the owner-supplied background and four cutouts.
Players are placed, scaled and lit; faces, jerseys and poses are never altered beyond a light, uniform colour grade."""
import sys
import numpy as np
from PIL import Image, ImageFilter, ImageChops

U = "assets_src/era/"
BG = U + "arena-background.png"
P = {"bird": U + "bird-indiana-state.png", "jordan": U + "jordan-north-carolina.png", "ham": U + "hamilton-uconn.png", "rose": U + "rose-memphis.png"}
# face centre as a fraction of the cutout (x, y): used to place heads, never to edit them
FACE = {"bird": (.49, .45), "jordan": (.46, .17), "ham": (.48, .14), "rose": (.51, .15)}


def grade(im, amt=1.0):
    """light cool grade toward the arena's blue-gray: small, uniform, applied to the whole cutout"""
    a = np.asarray(im).astype(np.float32)
    rgb, al = a[..., :3], a[..., 3:]
    lum = rgb @ np.array([.299, .587, .114], np.float32)
    rgb = rgb * (1 - .06 * amt) + lum[..., None] * .06 * amt          # 6% desaturation
    rgb = rgb * np.array([.965, .985, 1.02], np.float32) ** amt         # cool shift
    rgb = rgb * (1 - .05 * amt) + 4 * amt                               # slight lift so blacks sit in the haze
    return Image.fromarray(np.dstack([np.clip(rgb, 0, 255), al]).astype(np.uint8), "RGBA")


def rim(im, strength=.32):
    """thin cool rim light on top-facing edges (arena lights are overhead)"""
    a = im.getchannel("A")
    inner = a.filter(ImageFilter.MinFilter(9))
    edge = ImageChops.subtract(a, inner).filter(ImageFilter.GaussianBlur(2.5))
    e = np.asarray(edge).astype(np.float32) / 255
    ys = np.linspace(1, 0, e.shape[0])[:, None] ** 1.4            # stronger toward the top
    e = e * ys * strength
    arr = np.asarray(im).astype(np.float32)
    col = np.array([196, 214, 236], np.float32)
    arr[..., :3] = arr[..., :3] * (1 - e[..., None]) + col * e[..., None]
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGBA")


def layer(name, H):
    im = Image.open(P[name]).convert("RGBA")
    w = round(im.width * H / im.height)
    im = im.resize((w, H), Image.LANCZOS)
    return rim(grade(im))


def place(canvas, name, H, face_xy):
    """put the cutout so its face centre lands on face_xy; returns (layer, x, y)"""
    lay = layer(name, H)
    fx, fy = FACE[name]
    x, y = round(face_xy[0] - fx * lay.width), round(face_xy[1] - fy * lay.height)
    return lay, x, y


def shadow(canvas, lay, x, y, blur=28, off=(16, 12), op=.55):
    a = lay.getchannel("A").filter(ImageFilter.GaussianBlur(blur))
    sh = Image.new("RGBA", lay.size, (4, 8, 14, 0)); sh.putalpha(a.point(lambda v: int(v * op)))
    canvas.alpha_composite(sh, (x + off[0], y + off[1]))


def fade_bottom(lay, x, y, H_canvas, start, end):
    """dissolve the cutout's lower edge into the floor haze (canvas coordinates)"""
    a = np.asarray(lay.getchannel("A")).astype(np.float32)
    rows = np.arange(lay.height) + y
    f = np.clip((end - rows) / (end - start), 0, 1)[:, None]
    lay = lay.copy(); lay.putalpha(Image.fromarray((a * f).astype(np.uint8))); return lay


def background(W, H, crop_x=None):
    bg = Image.open(BG).convert("RGB")
    s = max(W / bg.width, H / bg.height)
    bg = bg.resize((round(bg.width * s), round(bg.height * s)), Image.LANCZOS)
    cx = (bg.width - W) // 2 if crop_x is None else crop_x
    return bg.crop((cx, 0, cx + W, H)).convert("RGBA")


def haze(canvas, start, alpha=.85):
    """floor haze in front of the players' lower bodies: the background's own smoke, blurred, plus a dark floor tone"""
    W, H = canvas.size
    g = np.zeros((H, W), np.float32)
    rows = np.arange(H)
    g[:] = np.clip((rows - start) / (H - start), 0, 1)[:, None] ** 1.3 * alpha
    dark = Image.new("RGBA", (W, H), (9, 14, 22, 0)); dark.putalpha(Image.fromarray((g * 255).astype(np.uint8)))
    canvas.alpha_composite(dark)
    smoke = canvas.convert("RGB").filter(ImageFilter.GaussianBlur(40))
    sm = np.asarray(smoke).astype(np.float32)
    lift = np.clip((rows - start + 120) / 260, 0, 1)[:, None] * (1 - np.clip((rows - H + 80) / 80, 0, 1))[:, None] * .22
    base = np.asarray(canvas).astype(np.float32)
    base[..., :3] = base[..., :3] * (1 - lift[..., None] * 0) + (255 - (255 - base[..., :3]) * (255 - sm * .55) / 255 - base[..., :3]) * lift[..., None]
    return Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), "RGBA")


def vignette(canvas, left_dark=0.0, strength=.55):
    W, H = canvas.size
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    d = np.sqrt(((xx - W / 2) / (W / 2)) ** 2 + ((yy - H * .45) / (H * .7)) ** 2)
    v = np.clip((d - .55) / .8, 0, 1) * strength
    if left_dark:
        v = np.maximum(v, np.clip(1 - xx / (W * .46), 0, 1) ** 1.6 * left_dark)
    m = Image.new("RGBA", (W, H), (5, 8, 13, 0)); m.putalpha(Image.fromarray((v * 255).astype(np.uint8)))
    canvas.alpha_composite(m); return canvas


def compose(spec, W, H, fade, out, left_dark=0.0, crop_x=None):
    cv = background(W, H, crop_x)
    layers = {n: place(cv, n, h, xy) for n, h, xy in spec["players"]}
    for n in spec["z"]:                                  # back to front
        lay, x, y = layers[n]
        lay = fade_bottom(lay, x, y, H, fade[0], fade[1])
        shadow(cv, lay, x, y)
        cv.alpha_composite(lay, (x, y)) if x >= 0 and y >= 0 else paste_any(cv, lay, x, y)
    cv = haze(cv, fade[0] - 60)
    cv = vignette(cv, left_dark)
    cv.convert("RGB").save(out, quality=95)
    return cv


def paste_any(cv, lay, x, y):
    tmp = Image.new("RGBA", cv.size, (0, 0, 0, 0)); tmp.paste(lay, (x, y), lay); cv.alpha_composite(tmp)


DESK = {"players": [("bird", 1040, (760, 450)), ("jordan", 1060, (1040, 330)), ("ham", 900, (1335, 300)), ("rose", 850, (1585, 318))],
        "z": ["rose", "ham", "bird", "jordan"]}
MOB = {"players": [("bird", 1000, (250, 540)), ("jordan", 1060, (480, 380)), ("ham", 880, (720, 330)), ("rose", 860, (905, 345))],
       "z": ["rose", "ham", "bird", "jordan"]}

if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    if which in ("all", "desk"):
        compose(DESK, 1920, 1080, (720, 1040), "/tmp/era/cover-desktop.png", left_dark=.62)
    if which in ("all", "mob"):
        compose(MOB, 1080, 1200, (760, 1060), "/tmp/era/cover-mobile.png", crop_x=None)
