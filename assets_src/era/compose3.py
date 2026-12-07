"""v1 look (the cover the owner preferred: cool grade, soft rim light, smoky floor) with the v2 positions."""
import sys
import compose as V1
import compose2 as V2
from PIL import Image

def layer(name, H, side):
    im = V2.src(name); w = round(im.width * H / im.height)
    return V1.rim(V1.grade(im.resize((w, H), Image.LANCZOS)))

def compose(spec, out):
    W, H = spec["size"]
    cv = V1.background(W, H)
    for n, h, fx, top, side, haze in spec["players"]:
        lay = layer(n, h, side)
        if top + lay.height < H + 4 and spec.get("fade"):
            lay = V1.fade_bottom(lay, 0, top, H, top + lay.height - spec["fade"], top + lay.height)
        x = round(fx - V2.FACE[n][0] * lay.width)
        V1.shadow(cv, lay, x, top)
        V2.paste(cv, lay, x, top)
    cv = V1.haze(cv, H - spec.get("floor", 240), alpha=.8)
    cv = V1.vignette(cv, spec.get("text_dark", 0))
    cv.convert("RGB").save(out, quality=95)

DARK = {"hero": .55, "banner": .6, "mobile": 0, "tile": 0}
if __name__ == "__main__":
    for k in (sys.argv[1:] or V2.SPECS):
        sp = dict(V2.SPECS[k]); sp["text_dark"] = DARK[k]
        if k == "mobile": sp["floor"] = 320
        compose(sp, f"/tmp/era/v3-{k}.png")
