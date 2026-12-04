#!/usr/bin/env python3
"""Player photo library builder (top-N players, refreshed as rankings change).

Sources, in order:
  1. Wikimedia Commons via the player's Wikipedia article (identity verified: article must be about a
     basketball player; license must be free: PD / CC0 / CC BY / CC BY-SA).
  2. A licensed provider API (Imagn, Getty, IMAGO ...) if credentials are configured (PHOTO_PROVIDER + key).
     Not active until you have a subscription; nothing is purchased automatically.

Auto-approval policy (social/config.json -> photos.auto_approve_free_licenses):
  free license AND current-team uniform evidence -> publishable;  everything else -> candidate / preview only.

  python3 social/player-index/library.py [--top 100] [--budget 60] [--dry-run]
"""
import argparse, datetime as dt, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import photos as PH

ROOT = PH.ROOT
CFG = os.path.join(ROOT, "social", "config.json")
LIB = os.path.join(PH.PHOTOS, "library.json")


def cfg():
    try:
        return json.load(open(CFG))
    except Exception:
        return {}


def provider_search(name, team):
    """Licensed provider hook. Returns [] unless a provider is configured (no subscription is bought automatically)."""
    prov = os.environ.get("PHOTO_PROVIDER", "").lower()
    key = os.environ.get("PHOTO_PROVIDER_KEY", "")
    if not prov or not key:
        return []
    # Implement the chosen provider's search endpoint here once a subscription exists (Imagn / Getty / IMAGO).
    print(f"provider {prov}: configured but no adapter implemented yet", file=sys.stderr)
    return []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--top", type=int, default=100)
    ap.add_argument("--budget", type=int, default=60, help="max lookups per run")
    ap.add_argument("--recheck-days", type=int, default=14)
    ap.add_argument("--dry-run", action="store_true", help="look up metadata only; download nothing")
    a = ap.parse_args()
    c = cfg().get("photos", {})
    auto = c.get("auto_approve_free_licenses", True)
    lib = PH.rj(LIB, {})
    ap_ = PH.rj(PH.APPROVED, {})
    today = dt.date.today()
    top = PH.ranked(a.top)
    looked = approved = 0
    for p in top:
        pid = p["pid"]
        e = lib.get(pid, {})
        if PH.has_photo(pid) or os.path.exists(os.path.join(PH.PHOTOS, f"{pid}-full.jpg")):
            lib[pid] = dict(e, name=p["name"], team=p["team"], status="in library", checked=today.isoformat()); continue
        if e.get("checked") and (today - dt.date.fromisoformat(e["checked"])).days < a.recheck_days:
            continue
        if looked >= a.budget:
            break
        looked += 1
        try:
            cand = PH.commons_candidate(p["name"], p["team"]) or {}
        except Exception as ex:
            cand = {"error": str(ex)[:120]}
        prov = [] if cand.get("image_url") else provider_search(p["name"], p["team"])
        status = "none found"
        if cand.get("image_url"):
            current = cand.get("uniform") == "current team"
            if cand.get("free") and current and auto:
                status = "auto-approved (free license, current team)"
                if not a.dry_run:
                    ap_[pid] = {"image": cand["image_url"], "license": cand["license"], "credit": cand.get("artist", ""),
                                "source_page": cand.get("source_page", ""), "approved_by_owner": True, "approved_by": "auto-policy"}
                    approved += 1
            elif cand.get("free"):
                status = "candidate: free license but uniform not verified (preview only)"
            else:
                status = f"candidate: {cand.get('license')} is not a free license"
        lib[pid] = {"name": p["name"], "team": p["team"], "rank": p["rk"], "checked": today.isoformat(), "status": status,
                    **{k: cand.get(k) for k in ("file", "license", "artist", "source_page", "image_url", "uniform", "date") if cand.get(k)}}
        print(f'#{p["rk"]:>3} {p["name"]:<28} {status}')
    if not a.dry_run:
        json.dump(ap_, open(PH.APPROVED, "w"), indent=1, sort_keys=True)
    json.dump(lib, open(LIB, "w"), indent=1, sort_keys=True)
    have = sum(1 for p in top if lib.get(p["pid"], {}).get("status") == "in library")
    print(f"looked up {looked}, auto-approved {approved}; library covers {have}/{len(top)} of the top {a.top}")


if __name__ == "__main__":
    main()
