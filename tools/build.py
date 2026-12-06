"""Production build for cbbquant.com.

    python3 tools/build.py [--out dist] [--last-good SHA] [--no-css]

1. Refreshes the feature-module bridge list in index.html (names the on-demand modules may use).
2. Syntax-checks the main app script and every feature module with Node (each in isolation).
3. Validates every data file the site reads; an invalid or missing file is replaced by the copy from the last
   known-good production commit (--last-good), and the build says so.
4. Compiles Tailwind ahead of time (no in-browser compiler in production) and stamps the build id.
5. Assembles dist/ with only the files the public site needs (internal tools are excluded).
Exit code != 0 means: do not deploy.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PUBLIC = ["index.html", "CNAME", "robots.txt", "sitemap.xml", "data.json", "players.json", "history.json", "status.json",
          "assets", "data", "team", "player", "conference", "news", "og", "era", "social/player-index/photos",
          "social/posts", "social/studio"]   # social/*: Instagram fetches post images from these public URLs
EXCLUDE = ["data/health.json", "data/games", "data/history/games", "data/history/classic_raw", "data/availability/log.json", "assets/features/studio.js"]
# data the app needs at load: (path, required keys, min items)
REQUIRED = [("data.json", ["teams", "games", "asOf"], ("teams", 300)), ("players.json", ["keys", "rows"], ("rows", 1000)),
            ("history.json", ["rows", "cols"], ("rows", 1000)), ("data/news/wire.json", ["items"], None),
            ("data/news/originals.json", ["items"], None), ("data/performance.json", ["out_of_sample", "games"], None),
            ("data/live/scores.json", ["games"], None), ("data/availability/today.json", ["games", "rates"], None),
            ("data/players/history.json", [], None), ("data/players/comps.json", ["comps"], None), ("data/conferences.json", ["conf"], None)]
log = []


def say(*a):
    m = " ".join(str(x) for x in a)
    log.append(m)
    print(m)


def main_block(s):
    m = re.search(r"<script>\n\{\n(.*)\n\}\n</script>", s, re.S)
    if not m:
        raise SystemExit("build: main app script not found")
    return m


def names_of(code):
    out = set(re.findall(r"^(?:async\s+)?function\s+([A-Za-z_$][\w$]*)", code, re.M))
    out |= set(re.findall(r"^class\s+([A-Za-z_$][\w$]*)", code, re.M))
    for decl in re.findall(r"^(?:const|let|var)\s+(.+?)=", code, re.M):
        decl = decl.strip()
        if decl.startswith("{"):
            out |= set(re.findall(r"[A-Za-z_$][\w$]*", decl))
        else:
            out |= set(re.findall(r"^([A-Za-z_$][\w$]*)", decl))
    # declarations after ';' on top-level lines: let A=null;const B=...
    for line in code.split("\n"):
        if line[:1] in (" ", "\t", ""):
            continue
        out |= set(re.findall(r";\s*(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=", line))
        out |= set(re.findall(r";\s*(?:async\s+)?function\s+([A-Za-z_$][\w$]*)", line))
    # comma-chained declarations at top level: let A=null,B=null,...
    for line in re.findall(r"^(?:const|let)\s+(.*)$", code, re.M):
        out |= set(re.findall(r"(?:^|,)\s*([A-Za-z_$][\w$]*)\s*=", line))
    out -= {"__CBBQ_NAMES", "__look"}
    return sorted(out)


def refresh_names():
    p = os.path.join(ROOT, "index.html")
    s = open(p).read()
    code = main_block(s).group(1)
    names = names_of(code)
    new = re.sub(r"const __CBBQ_NAMES=new Set\(/\*NAMES\*/\[.*?\]\);", "const __CBBQ_NAMES=new Set(/*NAMES*/" + json.dumps(names, separators=(",", ":")) + ");", s, flags=re.S)
    if new != s:
        open(p, "w").write(new)
        say(f"bridge: {len(names)} names refreshed in index.html")
    return names


def node_check(label, code):
    tmp = os.path.join("/tmp", f"cbbq-check-{hashlib.md5(label.encode()).hexdigest()[:8]}.js")
    open(tmp, "w").write(code)
    r = subprocess.run(["node", "--check", tmp], capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(f"build: syntax error in {label}:\n{r.stderr[-1500:]}")
    say(f"syntax ok: {label}")


def used_names(code, names):
    """Feature modules may only use names the bridge exports (or browser globals)."""
    return None


def validate_data(out, last_good):
    for path, keys, minn in REQUIRED:
        full = os.path.join(out, path)
        ok, why = True, ""
        try:
            d = json.load(open(full))
            miss = [k for k in keys if k not in d]
            if miss:
                ok, why = False, f"missing {miss}"
            elif minn and len(d.get(minn[0], [])) < minn[1]:
                ok, why = False, f"{minn[0]} has {len(d.get(minn[0], []))} < {minn[1]}"
        except FileNotFoundError:
            ok, why = False, "missing file"
        except Exception as e:
            ok, why = False, f"unreadable ({e})"
        if ok:
            continue
        if last_good:
            r = subprocess.run(["git", "show", f"{last_good}:{path}"], cwd=ROOT, capture_output=True)
            if r.returncode == 0:
                os.makedirs(os.path.dirname(full) or ".", exist_ok=True)
                open(full, "wb").write(r.stdout)
                say(f"FALLBACK {path}: {why}; using last known-good copy from {last_good[:7]}")
                continue
        if path in ("data.json", "players.json", "history.json"):
            raise SystemExit(f"build: essential data {path} invalid ({why}) and no known-good copy")
        say(f"WARN {path}: {why}; the section that uses it will show 'unavailable'")


def tailwind(out, s):
    cfg = re.search(r"<script>\s*tailwind\.config=(\{.*?\})\s*</script>", s, re.S)
    if not cfg:
        raise SystemExit("build: tailwind config not found")
    os.makedirs("/tmp/tw", exist_ok=True)
    open("/tmp/tw/tailwind.config.js", "w").write(
        "module.exports=Object.assign(" + cfg.group(1) + ",{content:[" + json.dumps(os.path.join(out, "index.html")) + "," + json.dumps(os.path.join(out, "assets/features/*.js")) + "]});")
    open("/tmp/tw/in.css", "w").write("@tailwind base;@tailwind components;@tailwind utilities;")
    tw = os.environ.get("TAILWIND_BIN", "npx --no-install tailwindcss")
    r = subprocess.run(f"{tw} -c /tmp/tw/tailwind.config.js -i /tmp/tw/in.css -o /tmp/tw/app.css --minify", shell=True, capture_output=True, text=True, cwd=ROOT)
    if r.returncode or not os.path.exists("/tmp/tw/app.css"):
        raise SystemExit("build: tailwind failed: " + (r.stderr or r.stdout)[-800:])
    css = open("/tmp/tw/app.css").read()
    h = hashlib.sha1(css.encode()).hexdigest()[:10]
    open(os.path.join(out, "assets", f"app.{h}.css"), "w").write(css)
    s = s.replace(cfg.group(0), "")
    s = re.sub(r'<script src="https://cdn\.tailwindcss\.com/[^"]*"></script>', f'<link rel="stylesheet" href="assets/app.{h}.css">', s)
    say(f"tailwind: assets/app.{h}.css ({len(css) // 1024} KB)")
    return s


VENDOR = {"https://unpkg.com/react@18.3.1/umd/react.production.min.js": "react/umd/react.production.min.js",
          "https://unpkg.com/react-dom@18.3.1/umd/react-dom.production.min.js": "react-dom/umd/react-dom.production.min.js",
          "https://unpkg.com/htm@3.1.1/dist/htm.umd.js": "htm/dist/htm.umd.js",
          "https://unpkg.com/lucide@0.469.0/dist/umd/lucide.min.js": "lucide/dist/umd/lucide.min.js"}


def vendor(out, s):
    """Serve pinned React/htm/lucide from our own origin (no runtime dependency on a third-party CDN)."""
    nm = os.path.join(ROOT, "node_modules")
    vd = os.path.join(out, "assets", "vendor")
    os.makedirs(vd, exist_ok=True)
    for url, rel in VENDOR.items():
        src = os.path.join(nm, rel)
        if not os.path.exists(src):
            say(f"vendor: {rel} not installed; keeping CDN for it")
            continue
        name = os.path.basename(rel)
        shutil.copy2(src, os.path.join(vd, name))
        s = s.replace(f'<script src="{url}"></script>', f'<script src="assets/vendor/{name}"></script>')
        say(f"vendor: {name}")
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(ROOT, "dist"))
    ap.add_argument("--last-good", default=os.environ.get("LAST_GOOD_SHA", ""))
    ap.add_argument("--no-css", action="store_true")
    ap.add_argument("--internal", action="store_true", help="include internal tools (Content Studio); never deployed")
    ap.add_argument("--build-id", default=os.environ.get("GITHUB_SHA", "local"))
    a = ap.parse_args()
    refresh_names()
    src = open(os.path.join(ROOT, "index.html")).read()
    node_check("index.html main script", "{\n" + main_block(src).group(1) + "\n}")
    for f in sorted(os.listdir(os.path.join(ROOT, "assets", "features"))):
        if f.endswith(".js"):
            node_check(f"assets/features/{f}", open(os.path.join(ROOT, "assets", "features", f)).read())
    out = a.out
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out)
    for p in PUBLIC:
        sp = os.path.join(ROOT, p)
        dp = os.path.join(out, p)
        if os.path.isdir(sp):
            shutil.copytree(sp, dp, ignore=shutil.ignore_patterns("*.tmp", ".keep"))
        elif os.path.exists(sp):
            os.makedirs(os.path.dirname(dp) or out, exist_ok=True)
            shutil.copy2(sp, dp)
    if a.internal:
        for extra in ("social/data", "social/media"):
            if os.path.isdir(os.path.join(ROOT, extra)):
                shutil.copytree(os.path.join(ROOT, extra), os.path.join(out, extra), dirs_exist_ok=True)
    for p in ([x for x in EXCLUDE if not x.endswith("studio.js")] if a.internal else EXCLUDE):
        fp = os.path.join(out, p)
        shutil.rmtree(fp, ignore_errors=True) if os.path.isdir(fp) else (os.path.exists(fp) and os.remove(fp))
    validate_data(out, a.last_good)
    s = src
    if not a.no_css:
        s = tailwind(out, s)
    s = vendor(out, s)
    s = s.replace("<head>", f'<head>\n<meta name="cbbq-build" content="{a.build_id}">', 1)
    open(os.path.join(out, "index.html"), "w").write(s)
    open(os.path.join(out, "build.json"), "w").write(json.dumps({"build": a.build_id, "log": log}))
    say(f"dist ready: {out}")


if __name__ == "__main__":
    main()
