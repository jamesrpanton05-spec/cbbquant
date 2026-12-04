#!/usr/bin/env python3
"""Official weekly production for the CBBQuant Power Rankings ("The Featured Five").

  python3 social/player-index/produce.py [--date YYYY-MM-DD]
      out/<date>/preview/feed.png   always rendered, any cached photo (private review)
      out/<date>/publish/feed.png   ONLY if every photo used has a recorded license and owner approval
      out/<date>/status.json        what was used, what blocks publishing
  python3 social/player-index/produce.py --inbox
      processes photos dropped into social/player-index/inbox/ (see inbox/README.md)

Nothing here posts to Instagram or any other platform."""
import argparse, datetime as dt, json, os, re, shutil, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import render as R
import concepts as C
import photos as PH

INBOX = os.path.join(HERE, "inbox")


def norm(s):
    return re.sub(r"[^a-z0-9]", "", s.lower())


def player_index():
    P = json.load(open(os.path.join(R.ROOT, "players.json")))
    K = P["keys"]
    return {norm(r[K.index("n")]): str(r[K.index("pid")]).split(":")[-1] for r in P["rows"]}


def process_inbox():
    """inbox/<player id or player name>.(jpg|jpeg|png|webp)  +  optional same-name .txt with lines
         license: CC BY 4.0 | Permission from Illinois Athletics | Imagn license #1234
         credit: Photographer name
         source: https://page-where-the-photo-and-terms-appear
         focus: 50,20          (optional crop focus, x,y percent)
       A photo without a license line is cached for PREVIEW ONLY and never published."""
    if not os.path.isdir(INBOX):
        return 0
    idx, n = player_index(), 0
    ap, cr = PH.rj(PH.APPROVED, {}), PH.credits()
    defaults = {}                                  # inbox/_all.txt: license/credit/source lines applied to every photo in the batch
    dp = os.path.join(INBOX, "_all.txt")
    if os.path.exists(dp):
        for line in open(dp):
            if ":" in line:
                k, v = line.split(":", 1); defaults[k.strip().lower()] = v.strip()
    for fn in sorted(os.listdir(INBOX)):
        stem, ext = os.path.splitext(fn)
        if ext.lower() not in (".jpg", ".jpeg", ".png", ".webp"):
            continue
        pid = stem if stem.isdigit() else idx.get(norm(stem))
        if not pid:
            print(f"inbox: could not match '{stem}' to a ranked player (use the player ID or exact name)"); continue
        meta = dict(defaults)
        txt = os.path.join(INBOX, stem + ".txt")
        if os.path.exists(txt):
            for line in open(txt):
                if ":" in line:
                    k, v = line.split(":", 1); meta[k.strip().lower()] = v.strip()
        size = PH.save_original(pid, open(os.path.join(INBOX, fn), "rb").read())
        lic = meta.get("license", "")
        ap[pid] = {"image": "inbox upload", "license": lic, "credit": meta.get("credit", ""), "source_page": meta.get("source", ""),
                   "approved_by_owner": bool(lic), **({"focus": meta["focus"]} if meta.get("focus") else {})}
        cr[pid] = {"license": lic or "UNSPECIFIED (preview only)", "credit": meta.get("credit", ""), "source_page": meta.get("source", ""),
                   "image": "inbox upload", "size": f"{size[0]}x{size[1]}", "publishable": bool(lic)}
        for f in (fn, stem + ".txt"):
            if os.path.exists(os.path.join(INBOX, f)):
                os.remove(os.path.join(INBOX, f))
        print(f"inbox: {fn} -> player {pid} ({'publishable' if lic else 'PREVIEW ONLY: no license line'})"); n += 1
    json.dump(ap, open(PH.APPROVED, "w"), indent=1, sort_keys=True)
    json.dump(cr, open(PH.CREDITS, "w"), indent=1, sort_keys=True)
    return n


def publishable(pid):
    c, a = PH.credits().get(pid, {}), PH.rj(PH.APPROVED, {}).get(pid, {})
    lic = (c.get("license") or "").strip()
    return bool(lic) and not lic.startswith("UNSPECIFIED") and c.get("publishable", True) and a.get("approved_by_owner", False)


def render(date):
    top, *_ = R.load(5)
    ap = PH.rj(PH.APPROVED, {})
    for p in top:
        pid = str(p["pid"]).split(":")[-1]
        f = ap.get(pid, {}).get("focus")
        if f:
            x, y = f.split(","); p["focus_css"] = f"{float(x)}% {float(y)}%"
    label = dt.date.fromisoformat(date).strftime("%B %-d, %Y")
    out = os.path.join(HERE, "out", date)
    used = [str(p["pid"]).split(":")[-1] for p in top if C._full(p)]
    blocked = [p["name"] for p in top if C._full(p) and not publishable(str(p["pid"]).split(":")[-1])]
    missing = [p["name"] for p in top if not C._full(p)]
    from playwright.sync_api import sync_playwright
    os.makedirs(os.path.join(out, "preview"), exist_ok=True)
    html = os.path.join(out, "preview", "feed.html")
    open(html, "w").write(C.featured_five(top, label))
    with sync_playwright() as pw:
        b = pw.chromium.launch(); pg = b.new_page(viewport={"width": C.W, "height": C.HH}, device_scale_factor=1)
        pg.goto("file://" + html); pg.wait_for_timeout(500); pg.locator("#cv").screenshot(path=os.path.join(out, "preview", "feed.png")); b.close()
    os.remove(html)
    cr = PH.credits()
    credit = "; ".join(f'{p["name"]}: {cr[i].get("credit") or "photo"} ({cr[i]["license"]})'
                       for p in top for i in [str(p["pid"]).split(":")[-1]] if i in used and i in cr)
    cap = [f"CBBQuant Power Rankings: the top 5 players in college basketball ({label}).", ""]
    cap += [f'{p["rk"]}. {p["name"]}, {p["team"]}: {p["ptar"]:.1f}' for p in top]
    cap += ["", "Ratings from the CBBQuant Player Model. Full rankings at cbbquant.com"] + (["", "Photos: " + credit] if credit else [])
    open(os.path.join(out, "preview", "caption.txt"), "w").write("\n".join(cap) + "\n")
    pub = os.path.join(out, "publish")
    shutil.rmtree(pub, ignore_errors=True)
    if not blocked:
        os.makedirs(pub)
        for f in ("feed.png", "caption.txt"):
            shutil.copy(os.path.join(out, "preview", f), os.path.join(pub, f))
    st = {"date": date, "publishable": not blocked, "photos_used": used, "blocked_unlicensed": blocked, "no_photo_yet": missing}
    json.dump(st, open(os.path.join(out, "status.json"), "w"), indent=1)
    print(json.dumps(st))
    return st


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=dt.date.today().isoformat())
    ap.add_argument("--inbox", action="store_true")
    a = ap.parse_args()
    if a.inbox:
        print(f"processed {process_inbox()} inbox photo(s)"); return
    render(a.date)


if __name__ == "__main__":
    main()
