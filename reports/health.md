# CBBQuant data health — Dec 17, 2026 5:39 AM CT

**Overall: OK**

## Teams: fresh
- Source: ESPN public box scores
- Last successful fresh refresh: 2026-12-17T11:40:04Z
- dataAsOf: Dec 17, 2026
- teams: 365
- gamesToday: 14
- linesToday: 14
- Fetch details: `{"days_fetched": 3, "summaries_fetched": 114, "games_in_archive": 2411, "teams_matched": 365, "unmatched_espn": [], "teams_with_stats": 365, "games_today": 14, "lines_today": 14, "results_yesterday": 44, "requests": 119}`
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
- Last successful fresh refresh: 2026-12-17T11:40:05Z
- eligible: 2267
- written: 2921
- primaryError: CBD_USERNAME / CBD_PASSWORD secrets are not set
- Fetch details: `{"source": "ESPN box scores (BPM calibrated to BartTorvik)", "players": 5285, "model_r": 0.888, "model_n": 3385, "rosters_refreshed": false, "injuries_auto": 0, "note": null}`
  - ✅ players: BPM model fits BartTorvik closely — r=0.888 MAE=1.58 n=3385
  - ✅ players: enough eligible players — 2267
  - ✅ players: no duplicate players — 0 duplicates
  - ✅ players: rosters for nearly every team — 365 teams
  - ✅ players: team assignments stable — 0 changed []
  - ✅ players: games played never goes backwards — 0 []
  - ✅ players: no mass disappearance — 0 of 2921 missing

