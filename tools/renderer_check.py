#!/usr/bin/env python3
"""Exit 0 only if this machine can really render a slide (imports, browser and pixels)."""
import os, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "social", "player-index"))
import daily as DL
from PIL import Image
f = os.path.join(tempfile.mkdtemp(), "t.png")
DL.shoot("<!doctype html><body style='margin:0'><div id='cv' style='width:200px;height:100px;background:#ff6a13'></div>", f, 200, 100)
im = Image.open(f).convert("RGB")
ok = im.size == (200, 100) and im.getpixel((50, 50))[0] > 240
print("renderer ready" if ok else f"renderer broken: {im.size}"); sys.exit(0 if ok else 1)
