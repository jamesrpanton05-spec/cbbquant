"""BartTorvik player season stats via the cbbdata API (https://github.com/andreweatherman/cbbdata).

Auth: POST /api/auth/login {username,password} -> API key. If the account does not exist yet and CBD_EMAIL is set,
the account is created once with POST /api/auth/register. Data: GET /api/torvik/player/season?year=YYYY&key=KEY (Parquet).
Output: a CSV with BartTorvik's own column names, which tools/players.js reads by header."""
import csv, io, os

from lib import FetchError, http, log

BASE = "https://www.cbbdata.com/api"

# BartTorvik header (what players.js understands) -> candidate column names in cbbdata's parquet
FIELDS = {
    "player_name": ["player", "player_name", "name"], "team": ["team"], "conf": ["conf", "conference"],
    "GP": ["g", "gp", "games"], "Min_per": ["min", "min_per", "min_pct", "minutes_pct"], "ORtg": ["ortg", "o_rtg", "off_rtg"],
    "usg": ["usg", "usage"], "eFG": ["efg", "e_fg"], "TS_per": ["ts", "ts_per", "ts_pct"], "ORB_per": ["oreb_rate", "orb_per", "orb", "or_pct"],
    "DRB_per": ["dreb_rate", "drb_per", "drb", "dr_pct"], "AST_per": ["ast", "ast_per", "ast_rate", "ast_pct"], "TO_per": ["to", "to_per", "tov", "tov_rate", "to_pct"],
    "FTM": ["ftm"], "FTA": ["fta"], "FT_per": ["ft_pct", "ft_per"], "twoPM": ["two_m", "twopm", "two_pm", "fg2m"], "twoPA": ["two_a", "twopa", "two_pa", "fg2a"],
    "twoP_per": ["two_pct", "twop_per"], "TPM": ["three_m", "tpm", "fg3m"], "TPA": ["three_a", "tpa", "fg3a"], "TP_per": ["three_pct", "tp_per"],
    "blk_per": ["blk", "blk_per", "blk_rate", "blk_pct"], "stl_per": ["stl", "stl_per", "stl_rate", "stl_pct"], "ftr": ["ftr", "ft_rate"],
    "yr": ["exp", "yr", "class"], "ht": ["hgt", "ht", "height"], "num": ["num", "number"], "year": ["year", "season"], "pid": ["id", "pid", "player_id"],
    "rimmade": ["rim_m", "rimmade", "rim_made"], "rimmade+rimmiss": ["rim_a", "rim_att", "rimatt"], "midmade": ["mid_m", "midmade", "mid_made"],
    "midmade+midmiss": ["mid_a", "mid_att", "midatt"], "drtg": ["drtg", "d_rtg"], "bpm": ["bpm"], "obpm": ["obpm"], "dbpm": ["dbpm"],
    "mp": ["mpg", "mp", "min_per_game"], "treb": ["rpg", "treb"], "ast": ["apg"], "pts": ["ppg", "pts"], "role": ["pos", "role", "position"],
}
REQUIRED = ["player_name", "team", "GP", "Min_per", "usg", "eFG", "bpm", "yr", "role", "TPM", "TPA", "FTM", "FTA"]


def login():
    user, pw, email = os.environ.get("CBD_USERNAME", ""), os.environ.get("CBD_PASSWORD", ""), os.environ.get("CBD_EMAIL", "")
    if not user or not pw:
        raise FetchError("cbbdata: CBD_USERNAME / CBD_PASSWORD secrets are not set", auth=True)
    try:
        r = http("POST", BASE + "/auth/login", json_body={"username": user, "password": pw}, tries=3, label="cbbdata login")
    except FetchError as e:
        if not e.auth or not email:
            raise
        log("cbbdata: login rejected; creating the account once with the stored credentials")
        try:
            http("POST", BASE + "/auth/register", json_body={"username": user, "email": email, "password": pw, "confirm_password": pw}, tries=2, label="cbbdata register")
        except FetchError as e2:
            raise FetchError(f"cbbdata: login rejected and account creation failed ({e2})", auth=True)
        r = http("POST", BASE + "/auth/login", json_body={"username": user, "password": pw}, tries=3, label="cbbdata login")
    key = r[0] if isinstance(r, list) else (r.get("api_key") or r.get("key") or next(iter(r.values()), None)) if isinstance(r, dict) else None
    if not key or not isinstance(key, str):
        raise FetchError("cbbdata: login succeeded but no API key was returned", auth=True)
    return key


def fetch_season(key, year):
    import pyarrow.parquet as pq
    blob = http("GET", BASE + "/torvik/player/season", params={"year": year, "key": key}, expect="bytes", timeout=180, label=f"cbbdata player season {year}")
    if not blob or blob[:4] != b"PAR1":
        raise FetchError(f"cbbdata player season {year}: response was not a Parquet file")
    return pq.read_table(io.BytesIO(blob)).to_pylist()


def to_torvik_csv(rows, path):
    if not rows:
        raise FetchError("cbbdata: player file is empty")
    cols = {c.lower(): c for c in rows[0].keys()}
    pick = {}
    for out, cands in FIELDS.items():
        for c in cands:
            if c in cols:
                pick[out] = cols[c]; break
    missing = [f for f in REQUIRED if f not in pick]
    if missing:
        raise FetchError(f"cbbdata: columns changed; could not find {missing}. Columns: {sorted(cols)[:90]}")
    pct_fields = {"FT_per", "twoP_per", "TP_per"}
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        hdr = list(pick.keys())
        w.writerow(hdr)
        for r in rows:
            out = []
            for k in hdr:
                v = r.get(pick[k])
                if k in pct_fields and isinstance(v, (int, float)) and v > 1.5:
                    v = v / 100  # BartTorvik stores shooting splits as fractions
                out.append("" if v is None else v)
            w.writerow(out)
    return {"columns_mapped": len(pick), "unmapped_optional": [f for f in FIELDS if f not in pick]}


def run(out_dir, season):
    key = login()
    rows = fetch_season(key, season)
    meta = {"source": "cbbdata API (BartTorvik)", "rows": len(rows)}
    meta.update(to_torvik_csv(rows, os.path.join(out_dir, "players.csv")))
    try:
        prev = fetch_season(key, season - 1)
        to_torvik_csv(prev, os.path.join(out_dir, "players-prev.csv"))
        meta["prev_rows"] = len(prev)
    except FetchError as e:
        log(f"cbbdata: last season's file unavailable ({e}); transfers will not be flagged today")
    return meta
