# CBBQuant data health — Dec 21, 2026 3:26 PM CT

**Overall: OK**

## Teams: fresh
- Source: ESPN public box scores
- Last successful fresh refresh: 2026-12-21T21:26:57Z
- dataAsOf: Dec 21, 2026
- teams: 365
- gamesToday: 48
- linesToday: 34
- Fetch details: `{"days_fetched": 3, "summaries_fetched": 6, "games_in_archive": 2610, "teams_matched": 365, "unmatched_espn": [], "teams_with_stats": 365, "games_today": 48, "lines_today": 34, "results_yesterday": 33, "requests": 11}`
  - ✅ raw: teams with offense/defense/pace/schedule — 365/365/365/365
  - ✅ raw: no duplicate teams — 0 duplicates
  - ✅ raw: efficiencies in a sane range — 0 out of range []
  - ✅ teams: at least 340 rated — 365
  - ✅ teams: unique ids 
  - ✅ teams: no missing or non-numeric ratings 
  - ✅ teams: ids match yesterday's (no renamed teams) — 365 of 365; new today: []
  - ✅ teams: no implausible one-day rating swings — 0 teams moved >20 pts/100 []
  - ✅ teams: games played never goes backwards — 0 []

## Players: fresh
- Source: ESPN box scores (BPM calibrated to BartTorvik)
- Last successful fresh refresh: 2026-12-21T21:26:59Z
- eligible: 2249
- written: 2921
- primaryError: CBD_USERNAME / CBD_PASSWORD secrets are not set
- Fetch details: `{"source": "ESPN box scores (BPM calibrated to BartTorvik)", "players": 5311, "model_r": 0.888, "model_n": 3385, "rosters_refreshed": false, "injuries_auto": 0, "note": null}`
  - ✅ players: BPM model fits BartTorvik closely — r=0.888 MAE=1.58 n=3385
  - ✅ players: enough eligible players — 2249
  - ✅ players: no duplicate players — 0 duplicates
  - ✅ players: rosters for nearly every team — 365 teams
  - ✅ players: team assignments stable — 0 changed []
  - ✅ players: games played never goes backwards — 0 []
  - ✅ players: no mass disappearance — 1 of 2921 missing

