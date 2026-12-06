#!/usr/bin/env python3
"""Turn a post's story slides (1080x1920) into a Reel slideshow: reel.mp4 beside the slides.

  python3 social/player-index/reel.py social/posts/<date>/<slug>

Each slide holds ~3 s with a slow push-in and a short crossfade (the cover a little longer). H.264 / AAC, 30 fps,
a silent audio bed (Instagram attaches the licensed track by audio_id; we never supply music ourselves).
"""
import json, os, subprocess, sys

HOLD, FADE, FIRST = 2.9, .35, 3.6


def make(folder, n=None):
    m = json.load(open(os.path.join(folder, "post.json")))
    stories = [s for s in (m.get("story") or []) if os.path.exists(os.path.join(folder, s))]
    if not stories:
        return None
    stories = stories[:n or 8]
    ins, flt, last = [], [], None
    t = 0.0
    for i, s in enumerate(stories):
        d = (FIRST if i == 0 else HOLD) + FADE
        ins += ["-loop", "1", "-t", f"{d:.2f}", "-i", os.path.join(folder, s)]
        # slow 4% push-in, rendered at 2x then scaled down so the motion stays smooth
        frames = int(d * 30)
        flt.append(f"[{i}:v]scale=2160:3840,zoompan=z='min(1+0.04*on/{frames},1.04)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
                   f":d={frames}:s=1080x1920:fps=30,format=yuv420p,setsar=1[v{i}]")
    cur = "v0"
    for i in range(1, len(stories)):
        t += (FIRST if i == 1 else HOLD)
        flt.append(f"[{cur}][v{i}]xfade=transition=fade:duration={FADE}:offset={t:.2f}[x{i}]")
        cur = f"x{i}"
    total = t + (FIRST if len(stories) == 1 else HOLD) + FADE
    out = os.path.join(folder, "reel.mp4")
    cmd = ["ffmpeg", "-y", "-loglevel", "error"] + ins + ["-f", "lavfi", "-t", f"{total:.2f}", "-i", "anullsrc=r=44100:cl=stereo",
           "-filter_complex", ";".join(flt), "-map", f"[{cur}]", "-map", f"{len(stories)}:a", "-c:v", "libx264", "-preset", "veryfast",
           "-crf", "20", "-pix_fmt", "yuv420p", "-r", "30", "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart", out]
    subprocess.run(cmd, check=True)
    return out


def wanted(series):
    try:
        mc = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "config.json"))).get("music") or {}
    except Exception:
        return False
    return bool(mc.get("enabled")) and series in (mc.get("reel_series") or [])


if __name__ == "__main__":
    print(make(sys.argv[1]))
