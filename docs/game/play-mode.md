# Game Center · Play Mode (Phase 1)

Code: `assets/game/engine.js` (engine, no dependencies), `PlayMode` / `PlayGame` in `index.html` (UI).
Tests: `node tools/play_engine_test.js [games per matchup]`, `node tools/play_tactics_test.js [games]`.

## Analysis vs Play
- **Analysis** (matchup simulator, projections): the CBBQuant model's expected score and win probability.
- **Play**: one stochastic game. It is one possible outcome, never a new prediction. Ratings (TAR, pTAR) are not
  changed by Play Mode, and simulated results are stored only in the browser (`cbbq_play_v1`), never in production data.

## Engine
- Possession by possession. Each chance: turnover (steal or not) → shooting-foul trip → field-goal attempt (three or
  two, and-ones) → offensive or defensive rebound → putback chance. Late game: trailing defence fouls (unless the coach
  turns it off), the leader drains the shot clock, a team down 3-8 in the last 25 seconds shoots threes.
- Inputs from real 2026-27 data: turnover, offensive-rebound and free-throw rates are the matchup of the offence's and
  defence's four factors (`data.json`); three-point share, 2P%, 3P%, FT%, assist rate, steals and blocks come from the
  team's box scores (`data/teams/<id>.json`), shrunk to league norms for small samples. Player roles (who shoots, from
  where, who rebounds, assists, turns it over) and minutes come from player game logs.
- **Anchor**: shot-making is scaled per team so the average simulated game reproduces the Analysis model's expected
  points (including home court). Mean simulated margin bias: +0.05 points over 18,000 test games.
- **Variability**: a per-game shooting-form draw (SD 3%) plus in-game regression toward the game's expectation, with
  strength chosen so favourites win as often as the Analysis model says (calibration parameters `VAR` in the engine).
- **Coherence**: scores, play-by-play, team and player box scores are all derived from one event list. `reconcile()`
  checks team points, player sums and play-by-play totals; the UI refuses to show a game that fails. Ties go to
  5-minute overtimes until there is a winner. All scores are integers.
- **Seeds**: a seed plus the list of coaching decisions fully determines a game. Playback speed never affects events.
  A decision made mid-game leaves everything already shown unchanged (tested).

## Test results (2026-12-07, 60 random matchups × 300-400 games)
| Check | Result |
|---|---|
| Reconciliation errors | 0 of 24,000 games |
| Favourite win rate vs model, by bin | .553/.548, .642/.653, .757/.757, .877/.882, .936/.933 |
| Mean margin bias | +0.05 pts |
| Margin SD around projection | 11.9 (model sigma 11.2; win rates matched instead of SD) |
| Total points | 146.7 simulated vs 147.3 projected |
| Overtime rate, near-even games | 5.6% |
| 3PA share vs team's real share | .420 vs .424, correlation .99 across 40 teams |
| FTA rate vs real | .349 vs .348 |

## Coach Mode (gameplay assumptions, not validated)
Tempo (slow / normal / fast), offence (balanced / attack inside / let it fly), defence (standard / full-court pressure /
pack the paint), late-game fouling. Effects depend on the matchup (pressure pays off against turnover-prone teams;
perimeter offence against defences that concede threes for good shooting teams). Balance test, 40 matchups × 250
games: every option's average win effect is within ±1.1 percentage points and none helps in every matchup
(helps in 15-28 of 40). Timeouts have no momentum effect; they are stoppages to change the plan.

## Not in Phase 1
Historical or cross-era play (no historical box scores or player data in place), individual fouls (not in our logs),
fatigue and foul trouble, playable tournaments and seasons, Legends rosters.
