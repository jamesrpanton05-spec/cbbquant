# Game Center · Play Mode (Phase 1)

Code: `assets/game/engine.js` (engine, no dependencies), `PlayMode` / `PlayGame` / `PlayCourt` in `index.html` (UI).
Tests: `node tools/play_engine_test.js [games per matchup]`, `node tools/play_tactics_test.js [games]`.

## Analysis vs Play
- **Analysis** (matchup simulator, projections): the CBBQuant model's expected score and win probability.
- **Play**: one stochastic game, labelled "Simulation" everywhere (including share graphics). It is one possible
  outcome, never a new prediction. TAR and pTAR are not changed by Play Mode, and simulated results are stored only in
  the browser (`cbbq_play_v1`), never in production data.

## Engine
- Possession by possession: non-shooting foul (side-out, one-and-one at 7 team fouls, two shots at 10) → turnover
  (with or without a steal) → shooting foul → two or three (and-ones, blocks) → offensive rebound (shot clock back to
  20) or defensive rebound. 30-second shot clock. Late game: the trailing defence fouls (unless its coach turns that
  off), the leader drains the clock, a team down 3-8 in the last 25 seconds shoots threes.
- Inputs from real 2026-27 data: turnover, offensive-rebound and free-throw rates are the matchup of the offence's and
  defence's four factors (`data.json`); three-point share, 2P%, 3P%, FT%, assist rate, steals and blocks come from the
  team's box scores (`data/teams/<id>.json`), shrunk to league norms for small samples. Who shoots (twos, threes, free
  throws), rebounds, assists, turns it over, steals and blocks, plus starters and minutes, come from player game logs;
  jersey numbers, positions, heights and classes from `data/rosters.json`.
- **Anchor**: shot-making is scaled per team so the average simulated game reproduces the Analysis model's expected
  points (including home court).
- **Variability**: a per-game shooting-form draw (SD 3%) plus in-game regression toward the game's expectation, with
  strength chosen so favourites win as often as the Analysis model says (`VAR` in the engine).
- **Rotations**: starters from the season's game logs (or the coach's choice), substitutions only at dead balls, driven
  by each player's minutes target, energy and foul trouble. Five fouls is a foul-out.
- **Gameplay assumptions** (not validated, labelled in the UI): fatigue (energy drains on the floor, faster when pressing
  or crashing the glass; tired shooters lose up to 6% of make probability), who commits each foul (weighted toward
  shot-blockers; our logs have no foul data), and every coaching effect.
- **Coherence**: scores, play-by-play, team and player box scores and the live box score are all derived from one event
  list. `reconcile()` checks team points, player sums, play-by-play totals, fouls and lineups; the UI refuses to show
  a game that fails. Ties go to 5-minute overtimes until there is a winner. All scores are integers.
- **Seeds**: a seed plus the coaching decisions (tactics, timeouts, lineups, take-over time) fully determines a game.
  Playback speed never affects events. A decision made mid-game leaves everything already shown unchanged (tested).

## Test results (2026-12-07)
| Check | Result |
|---|---|
| Reconciliation errors | 0 of 24,000 games |
| Favourite win rate vs model, by bin | .553/.546 · .642/.662 · .757/.757 · .877/.875 · .936/.940 |
| Mean margin bias | +0.01 pts |
| Total points | 147.3 simulated vs 147.3 projected |
| Overtime rate, near-even games | 5.8% |
| Simulated minutes vs real minutes per game | correlation .968, mean error 1.3 min |
| 3PA share / FTA rate vs each team's real numbers | .421 vs .424 (r .99) / .344 vs .348 |
| Team fouls / foul-outs per team-game | 15.4 / 0.24 |
| Live box score rebuilt from events vs final box | 300 games, 0 mismatches |

## Coach Mode
Tempo, offence (balanced / inside / perimeter), defence (man / zone / full-court press), rebounding (normal / crash /
get back), rotation depth, auto or manual substitutions, foul-trouble policy, late-game fouling, starting five, lineup
changes and timeouts. Changes apply from the next possession after a stoppage. Balance test, 40 matchups × 200 games:
every option's average win effect is between -1.7 and +0.3 percentage points and none helps in every matchup
(helps in 9-22 of 40); effects depend on the matchup (e.g. pressing pays off against turnover-prone teams; a zone is
punished by teams that score well against zones, from our `vsZone` data).

## Views
Broadcast (court, play-by-play, box score), Coach (Broadcast plus pauses at media timeouts, timeouts, halftime and
foul-outs), SimCast (scoreboard, large game flow, key plays, box score), Quick Sim (straight to the postgame). You can
switch views or take over as a coach mid-game without changing what has already happened.

## Court
Shot locations, shooters, passers, rebounders, free-throw shooters and the players on the floor come from the
simulation. Where the other players stand is illustrative and labelled as such; it is not tracking data.

## Not in Phase 1
Historical or cross-era play (no historical box scores or player data yet), real foul data, injuries, pick-and-roll
or play-type tactics (no play-type data), playable tournaments and seasons (Phase 2-3), Legends rosters (needs the
validated player-to-team engine).
