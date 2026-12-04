# CBBQuant data health — Dec 4, 2026 2:54 AM CT

**Overall: OK**

## Teams: fresh
- Source: ESPN public box scores
- Last successful fresh refresh: 2026-12-04T08:55:07Z
- dataAsOf: Dec 4, 2026
- teams: 362
- gamesToday: 18
- linesToday: 18
- Fetch details: `{"days_fetched": 3, "summaries_fetched": 165, "games_in_archive": 1810, "teams_matched": 362, "unmatched_espn": ["2426:Navy", "23:San Jos\u00e9 State", "43:Yale"], "teams_with_stats": 362, "games_today": 18, "lines_today": 18, "results_yesterday": 24, "requests": 170}`
  - ✅ raw: teams with offense/defense/pace/schedule — 362/362/362/362
  - ✅ raw: no duplicate teams — 0 duplicates
  - ✅ raw: efficiencies in a sane range — 0 out of range []
  - ✅ teams: at least 340 rated — 362
  - ✅ teams: unique ids 
  - ✅ teams: no missing or non-numeric ratings 
  - ✅ teams: ids match yesterday's (no renamed teams) — 362 of 362
  - ✅ teams: no implausible one-day rating swings — 5 teams moved >20 pts/100 ['Lindenwood', 'S Utah', 'Stetson', 'W Carolina', 'Wagner']
  - ✅ teams: games played never goes backwards — 0 []

## Players: fresh
- Source: ESPN box scores (BPM calibrated to BartTorvik)
- Last successful fresh refresh: 2026-12-04T08:55:08Z
- eligible: 2255
- written: 2896
- primaryError: CBD_USERNAME / CBD_PASSWORD secrets are not set
- Fetch details: `{"source": "ESPN box scores (BPM calibrated to BartTorvik)", "players": 5133, "model_r": 0.888, "model_n": 3385, "rosters_refreshed": false, "injuries_auto": 0, "note": "BPM model recalibrated against a new BartTorvik file"}`
  - ✅ players: BPM model fits BartTorvik closely — r=0.888 MAE=1.58 n=3385
  - ✅ players: enough eligible players — 2255
  - ✅ players: no duplicate players — 0 duplicates
  - ✅ players: rosters for nearly every team — 362 teams
  - ✅ players: team assignments stable — 0 changed []
  - ✅ players: games played never goes backwards — 0 []
  - ✅ players: no mass disappearance — 0 of 2896 missing

