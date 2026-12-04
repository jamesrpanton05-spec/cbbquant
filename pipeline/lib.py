"""Shared helpers for the CBBQuant data pipeline: HTTP with retry/backoff, Central Time, CSV, logging.
Secrets are read from the environment and never printed."""
import csv, json, os, random, re, sys, time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import requests

CT = ZoneInfo("America/Chicago")
ET = ZoneInfo("America/New_York")
UA = "CBBQuant/1.0"


def log(msg):
    print(f"[{datetime.now(timezone.utc).strftime('%H:%M:%S')}Z] {msg}", flush=True)


class FetchError(Exception):
    def __init__(self, msg, status=None, auth=False):
        super().__init__(msg)
        self.status, self.auth = status, auth


def http(method, url, *, headers=None, params=None, json_body=None, tries=5, timeout=60, expect="json", label=None):
    """Request with exponential backoff + jitter. Retries 429/5xx/network errors; fails fast on 400-level auth errors.
    Never logs headers, query keys or bodies (they can carry credentials)."""
    label = label or url.split("?")[0]
    h = {"User-Agent": UA, **(headers or {})}
    delay = 2.0
    for attempt in range(1, tries + 1):
        try:
            r = requests.request(method, url, headers=h, params=params, json=json_body, timeout=timeout)
        except requests.RequestException as e:
            if attempt == tries:
                raise FetchError(f"{label}: network error after {tries} tries ({type(e).__name__})")
            log(f"{label}: network error ({type(e).__name__}); retry {attempt}/{tries - 1} in {delay:.0f}s")
            time.sleep(delay + random.random()); delay = min(delay * 2, 60); continue
        if r.status_code in (401, 403):
            raise FetchError(f"{label}: HTTP {r.status_code} (credentials rejected or expired)", r.status_code, auth=True)
        if r.status_code == 429 or r.status_code >= 500:
            if attempt == tries:
                raise FetchError(f"{label}: HTTP {r.status_code} after {tries} tries", r.status_code)
            wait = float(r.headers.get("Retry-After", delay)) if r.headers.get("Retry-After", "").isdigit() else delay
            log(f"{label}: HTTP {r.status_code}; retry {attempt}/{tries - 1} in {wait:.0f}s")
            time.sleep(wait + random.random()); delay = min(delay * 2, 60); continue
        if r.status_code >= 400:
            raise FetchError(f"{label}: HTTP {r.status_code}", r.status_code)
        if expect == "json":
            try:
                return r.json()
            except ValueError:
                raise FetchError(f"{label}: response was not JSON")
        return r.content
    raise FetchError(f"{label}: gave up")


def now_ct():
    return datetime.now(CT)


def ct_label(d):
    """'Dec 4, 2026' — the asOf label the site and update.js use."""
    return f"{d.strftime('%b')} {d.day}, {d.year}"


def ct_day_bounds_utc(day):
    """UTC ISO bounds of a Central Time calendar day (handles DST)."""
    start = datetime(day.year, day.month, day.day, tzinfo=CT)
    end = start + timedelta(days=1)
    f = lambda x: x.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return f(start), f(end)


def season_for(d):
    """Season label = the year the season ends (Nov 2026 -> 2027)."""
    return d.year + 1 if d.month >= 7 else d.year


def write_csv(path, header, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def clean(s):
    """No commas inside fields (update.js splits on commas)."""
    return re.sub(r"\s+", " ", str(s or "").replace(",", " ")).strip()


def norm(s):
    import unicodedata
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode()
    s = s.lower().replace("&", "and").replace(".", "")
    s = re.sub(r"\bstate\b", "st", s)
    s = re.sub(r"\bsaint\b", "st", s)
    return re.sub(r"[^a-z0-9]", "", s)


def read_json(path, default=None):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def write_json(path, obj, compact=True):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w") as f:
        json.dump(obj, f, separators=(",", ":") if compact else None, indent=None if compact else 2)
