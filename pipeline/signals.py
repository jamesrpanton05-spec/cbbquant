#!/usr/bin/env python3
"""Team signals: who our model thinks the public is sleeping on, and who it thinks is overrated.

  python3 pipeline/signals.py snapshot [--date D]          freeze today's pregame signals (never overwritten)
  python3 pipeline/signals.py backfill --date D --commit SHA   rebuild a past day's snapshot from data committed before tip
  python3 pipeline/signals.py show [--date D]

Every number is the same one the site shows (index.html enrich(): fraud = inf + lk), plus the AP poll and the market.
Labels
  sleeper          luck score <= -2.5 (results understate the team: cold shooting luck, opponents' hot shooting,
                   close-game losses), TAR rank <= 100, and the public isn't already on them (unranked, or the AP has
                   them 5+ spots lower than TAR)
  fraud            luck score >= +2.5 (results propped up by shooting and close-game luck that rarely lasts) and the
                   public rates them above the model: AP-ranked 5+ spots higher than TAR, or unranked with a 75%+ record
                   while outside the TAR top 25
  quiet_contender  TAR top 25 but unranked in the AP poll, or ranked 10+ spots lower by the AP than by TAR
  poll_overrated   AP-ranked 12+ spots higher than TAR
A snapshot is written once per day before the first tipoff and is the only evidence postgame verdicts may cite.
"""
import argparse, datetime as dt, json, os, re, subprocess, sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
DIR = os.path.join(ROOT, "data", "signals")
SLEEPER, FRAUD = -2.5, 2.5          # the site's Fraud vs. Sleeper radar thresholds


def ct_today():
    from zoneinfo import ZoneInfo
    return dt.datetime.now(ZoneInfo("America/Chicago")).date().isoformat()


def league(index_html=None):
    """League constants straight from the site (const LG={...}) so the two can never drift apart."""
    src = index_html if index_html is not None else open(os.path.join(ROOT, "index.html")).read()
    m = re.search(r"const LG=\{([^}]*)\}", src)
    out = {"p3": 33.0, "ft": 71.5}
    if m:
        for k, v in re.findall(r"(\w+):([-\d.]+)", m.group(1)):
            out[k] = float(v)
    return out


def _display(tid, short):
    try:
        sys.path.insert(0, os.path.join(ROOT, "social"))
        import names
        return names.display(tid, short)
    except Exception:
        return short


def ap_ranks(ap):
    return {t["id"]: t["rank"] for t in (ap or {}).get("teams", []) if t.get("id")}


def team_signals(data, ap=None, LG=None):
    LG = LG or league()
    apr = ap_ranks(ap)
    out = {}
    for t in data["teams"]:
        if t.get("rank0") is None:
            continue
        shot = (t["eFG"] - t["xEFG"]) * .95
        opp3 = (LG["p3"] - t["opp3P"]) * 1.1
        oppft = (LG["ft"] - t["oppFT"]) * .2
        lk = t["luck"] * 12
        score = shot + opp3 + oppft + lk
        r, a = t["rank0"], apr.get(t["id"])
        labels = []
        g = (t.get("w") or 0) + (t.get("l") or 0)
        wpct = (t.get("w") or 0) / g if g else 0
        # relative to public expectation: the poll when ranked, the win-loss record when not
        if score <= SLEEPER and r <= 100 and (a is None or a >= r + 5):
            labels.append("sleeper")
        if score >= FRAUD and ((a and r >= a + 5) or (a is None and 25 < r <= 100 and wpct >= .75)):
            labels.append("fraud")
        if r <= 25 and (a is None or a >= r + 10):
            labels.append("quiet_contender")
        if a and r >= a + 12:
            labels.append("poll_overrated")
        out[t["id"]] = {
            "id": t["id"], "name": _display(t["id"], t["name"]), "conf": t.get("conf"), "w": t.get("w"), "l": t.get("l"),
            "rank": r, "tar": t.get("tar0"), "ap": a, "score": round(score, 2),
            "parts": {"shot": round(shot, 2), "opp3": round(opp3, 2), "oppft": round(oppft, 2), "close": round(lk, 2)},
            "raw": {"eFG": t["eFG"], "xEFG": t["xEFG"], "opp3P": t["opp3P"], "oppFT": t["oppFT"], "luck": t["luck"],
                    "lg3": LG["p3"], "lgft": LG["ft"]},
            "labels": labels}
    return out


def explain(s, n=2):
    """Short, factual reasons behind a sleeper/fraud score, biggest effects first."""
    p, raw = s["parts"], s["raw"]
    sign = -1 if s["score"] < 0 else 1
    txt = {
        "shot": (f"Shooting {raw['eFG'] - raw['xEFG']:+.1f} eFG% vs. shot quality" if p["shot"] else None),
        "opp3": (f"Opponents hitting {raw['opp3P']:.1f}% from 3 (D-I avg {raw['lg3']:.1f}%)" if p["opp3"] else None),
        "oppft": (f"Opponents {raw['oppFT']:.1f}% at the line (avg {raw['lgft']:.1f}%)" if p["oppft"] else None),
        "close": (f"{'Unlucky' if p['close'] < 0 else 'Lucky'} in close games ({p['close']:+.1f} pts)" if p["close"] else None)}
    keys = sorted((k for k in p if p[k] * sign > 0 and abs(p[k]) >= .6 and txt[k]), key=lambda k: -abs(p[k]))
    return [txt[k] for k in keys[:n]]


def path(date):
    return os.path.join(DIR, f"{date}.json")


def load(date):
    try:
        return json.load(open(path(date)))
    except Exception:
        return None


def _ap_for(date):
    """The AP poll that was current on `date` (latest snapshot fetched on or before that day)."""
    f = os.path.join(ROOT, "social", "data", "ap_poll.json")
    try:
        ap = json.load(open(f))
    except Exception:
        return None
    if (ap.get("date") or ap.get("fetched") or "")[:10] <= date:      # the poll is public from its release date
        return ap
    try:                                      # an older version from git history
        log = subprocess.run(["git", "-C", ROOT, "log", "--format=%H %aI", "--", "social/data/ap_poll.json"], capture_output=True, text=True).stdout.split("\n")
        for line in log:
            if line:
                old = json.loads(subprocess.run(["git", "-C", ROOT, "show", f"{line.split()[0]}:social/data/ap_poll.json"], capture_output=True, text=True).stdout)
                if (old.get("date") or "")[:10] <= date:
                    return old
    except Exception:
        pass
    return None


def snapshot(date=None, data=None, source="pipeline", data_time=None, force=False):
    date = date or ct_today()
    if os.path.exists(path(date)) and not force:
        return load(date)                       # frozen: the first pregame snapshot of the day stands
    data = data or json.load(open(os.path.join(ROOT, "data.json")))
    ap = _ap_for(date)
    sig = team_signals(data, ap)
    snap = {"date": date, "logged_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "data_time": data_time, "source": source, "data_asof": data.get("asOf"),
            "ap_week": (ap or {}).get("week"), "ap_date": (ap or {}).get("date"),
            "thresholds": {"sleeper": SLEEPER, "fraud": FRAUD}, "teams": sig}
    os.makedirs(DIR, exist_ok=True)
    json.dump(snap, open(path(date), "w"), separators=(",", ":"))
    if date >= ct_today():                          # the site reads the same labels (data/signals/latest.json)
        json.dump(snap, open(os.path.join(DIR, "latest.json"), "w"), separators=(",", ":"))
    return snap


def backfill(date, commit):
    """Rebuild a past pregame snapshot from the data.json that was committed (and public) at `commit`."""
    t = subprocess.run(["git", "-C", ROOT, "show", "-s", "--format=%aI", commit], capture_output=True, text=True).stdout.strip()
    d = json.loads(subprocess.run(["git", "-C", ROOT, "show", f"{commit}:data.json"], capture_output=True, text=True).stdout)
    html = subprocess.run(["git", "-C", ROOT, "show", f"{commit}:index.html"], capture_output=True, text=True).stdout
    snap = snapshot(date, d, source=f"git:{commit[:8]} (backfilled from data published at that commit)", data_time=t, force=True)
    snap["teams"] = team_signals(d, _ap_for(date), league(html))
    json.dump(snap, open(path(date), "w"), separators=(",", ":"))
    return snap


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    a = sp.add_parser("snapshot"); a.add_argument("--date")
    b = sp.add_parser("backfill"); b.add_argument("--date", required=True); b.add_argument("--commit", required=True)
    c = sp.add_parser("show"); c.add_argument("--date")
    x = ap.parse_args()
    if x.cmd == "snapshot":
        s = snapshot(x.date)
    elif x.cmd == "backfill":
        s = backfill(x.date, x.commit)
    else:
        s = load(x.date or ct_today()) or snapshot(x.date)
    T = s["teams"]
    for lab in ("sleeper", "fraud", "quiet_contender", "poll_overrated"):
        L = sorted((t for t in T.values() if lab in t["labels"]), key=lambda t: (t["score"] if lab != "fraud" else -t["score"]) if lab in ("sleeper", "fraud") else t["rank"])
        print(f"{lab:16s} {len(L):3d}  " + ", ".join(f"{t['name']} (#{t['rank']}{', AP ' + str(t['ap']) if t['ap'] else ''}, {t['score']:+.1f})" for t in L[:6]))
    print(f"snapshot {s['date']} logged {s['logged_at']} data {s.get('data_time') or s.get('data_asof')}")


if __name__ == "__main__":
    main()
