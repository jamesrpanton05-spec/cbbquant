#!/usr/bin/env python3
"""Clean background removal for studio headshots (plain backdrop): rembg person matte, nothing else touched.

  python3 headshots.py 5307569 5214635 ...      reads photos/<pid>-full.jpg, writes photos/<pid>.png
The face, hair, uniform and colours are the photograph's own; only backdrop pixels become transparent.
"""
import os, sys
from PIL import Image, ImageOps
HERE = os.path.dirname(os.path.abspath(__file__))


def main(pids):
    from rembg import remove, new_session
    model = os.environ.get("CUT_MODEL", "isnet-general-use")
    sess = new_session(model)
    for pid in pids:
        src = os.path.join(HERE, "photos", f"{pid}-full.jpg")
        im = ImageOps.exif_transpose(Image.open(src)).convert("RGB")
        if model == "isnet-general-use":
            out = remove(im, session=sess, alpha_matting=True, alpha_matting_foreground_threshold=240,
                         alpha_matting_background_threshold=15, alpha_matting_erode_size=6)
        else:
            out = remove(im, session=sess)
        bb = out.getchannel("A").point(lambda v: 255 if v > 20 else 0).getbbox()
        out = clean(out.crop(bb), im)
        out.save(os.path.join(HERE, "photos", f"{pid}.png"), optimize=True)
        print(pid, out.size)


def clean(out, src):
    """Drop leftover backdrop pixels along the matte edge and stray islands (no change inside the player)."""
    import numpy as np
    from scipy import ndimage
    from PIL import Image
    full = np.asarray(src).astype(int)
    bgc = np.median(np.concatenate([full[0], full[-1], full[:, 0], full[:, -1]]), 0)
    A = np.asarray(out).copy()
    a = A[..., 3] > 20
    band = a & ~ndimage.binary_erosion(a, iterations=5)
    d = np.sqrt(((A[..., :3].astype(int) - bgc) ** 2).sum(-1))
    A[..., 3][band & (d < 34)] = 0
    lab, n = ndimage.label(A[..., 3] > 20)
    if n > 1:
        sz = ndimage.sum(np.ones_like(lab), lab, range(1, n + 1)); keep = 1 + int(np.argmax(sz))
        A[..., 3][(lab != keep) & (lab > 0)] = 0
    return Image.fromarray(A)


def pending():
    """Players whose original photo is newer than their cutout (or have none): what the inbox just added."""
    import glob
    out = []
    for f in glob.glob(os.path.join(HERE, "photos", "*-full.jpg")):
        pid = os.path.basename(f)[:-9]
        c = os.path.join(HERE, "photos", f"{pid}.png")
        if not os.path.exists(c) or os.path.getmtime(c) < os.path.getmtime(f) - 1:
            out.append(pid)
    return out


if __name__ == "__main__":
    ids = pending() if sys.argv[1:] == ["--pending"] else sys.argv[1:]
    print("cutting out:", ids)
    if ids:
        main(ids)
