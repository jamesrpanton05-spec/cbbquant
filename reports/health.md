# CBBQuant data health — Dec 4, 2026 2:28 AM CT

**Overall: DEGRADED**

## Teams: stale
- Source: —
- Last successful fresh refresh: never
- dataAsOf: Dec 3, 2026
- error: ESPN: espn teams: HTTP 403 (credentials rejected or expired); CollegeBasketballData backup unavailable (no key)

## Players: stale
- Source: uploaded file raw/players.csv (secondary)
- Last successful fresh refresh: never
- eligible: 2265
- written: 2905
- primaryError: CBD_USERNAME / CBD_PASSWORD secrets are not set
- note: Rebuilt from the last uploaded file; stats are as of that upload.
  - ✅ players: enough eligible players — 2265
  - ✅ players: no duplicate players — 0 duplicates
  - ✅ players: rosters for nearly every team — 363 teams
  - ✅ players: team assignments stable — 0 changed []
  - ✅ players: games played never goes backwards — 0 []
  - ✅ players: no mass disappearance — 0 of 2905 missing

## Alerts
- players: no successful fresh refresh yet
- players: stale — CBD_USERNAME / CBD_PASSWORD secrets are not set
- teams: no successful fresh refresh yet
- teams: stale — ESPN: espn teams: HTTP 403 (credentials rejected or expired); CollegeBasketballData backup unavailable (no key)
