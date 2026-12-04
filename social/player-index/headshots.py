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
        out = out.crop(bb)
        out.save(os.path.join(HERE, "photos", f"{pid}.png"), optimize=True)
        print(pid, out.size)


if __name__ == "__main__":
    main(sys.argv[1:])
