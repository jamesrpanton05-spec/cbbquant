# CBBQuant data health — Dec 4, 2026 2:35 AM CT

**Overall: DEGRADED**

## Teams: stale
- Source: —
- Last successful fresh refresh: never
- dataAsOf: Dec 3, 2026
- error: ESPN: only 342 of 363 teams matched to ESPN; missing ['Abl Christian', 'Albany', 'CS Bakersfield', 'CS Fullerton', 'CS Northridge', 'Cal Baptist', 'F Dickinson', 'Florida Intl', 'Illinois Chicago', 'J Madison', 'Loyola Chi', 'Loyola Mymt']; CollegeBasketballData backup unavailable (no key)

## Players: fresh
- Source: ESPN box scores (BPM calibrated to BartTorvik)
- Last successful fresh refresh: 2026-12-04T08:47:20Z
- eligible: 2126
- written: 2736
- primaryError: CBD_USERNAME / CBD_PASSWORD secrets are not set
- Fetch details: `{"source": "ESPN box scores (BPM calibrated to BartTorvik)", "players": 4860, "model_r": 0.889, "model_n": 3187, "rosters_refreshed": true, "injuries_auto": 0, "note": "BPM model recalibrated against BartTorvik"}`
  - ✅ players: BPM model fits BartTorvik closely — r=0.889 MAE=1.58 n=3187
  - ✅ players: enough eligible players — 2126
  - ✅ players: no duplicate players — 0 duplicates
  - ✅ players: rosters for nearly every team — 342 teams
  - ✅ players: continuity checks — skipped today: player ids changed because the source changed

## Alerts
- teams: no successful fresh refresh yet
- teams: stale — ESPN: only 342 of 363 teams matched to ESPN; missing ['Abl Christian', 'Albany', 'CS Bakersfield', 'CS Fullerton', 'CS Northridge', 'Cal Baptist', 'F Dickinson', 'Florida Intl', 'Illinois Chicago', 'J Madison', 'Loyola Chi', 'Loyola Mymt']; CollegeBasketballData backup unavailable (no key)
