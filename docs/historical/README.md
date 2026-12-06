# CBBQuant Historical Intelligence Platform

One shared historical database and analytical layer that powers Era vs. Era, Championship DNA, The Time Machine,
Then vs. Now, Rivalry Files, The March Blueprint, How Good Were They Really?, The Quant Report, All-Time Power Rankings,
Who Wins? and the planned history section of cbbquant.com. Nothing in this platform is imputed or invented: a value is
either source-reported, derived by a documented formula from source-reported values, or absent.

## 1. Data catalog (provenance, coverage, rights, reliability)

| Dataset | Source | Coverage (audited) | Fields | Rights / status | Reliability |
|---|---|---|---|---|---|
| `data/history/games/<season>.json.gz` | ESPN public scoreboard + summary API (`pipeline/hist_ingest.py`) | Box scores: complete 2008+, mostly complete 2005, absent 2002-03 (scores only); nothing listed before 2002 (audit: `data/history/coverage_audit.json`) | per game: date, season type, neutral flag, ESPN note, both teams' pts, FGM/A, 3PM/A, FTM/A, OREB, DREB, TOV | Same basis as the live site's existing ESPN data use. ESPN's API is undocumented and unlicensed; treat as **at-risk**: keep raw ingest internal, publish derived ratings with attribution, and obtain a licensed feed before commercial scale | High for 2008+ (official box scores); spot-check vs. school box scores |
| `data/h2h/*.json` | ESPN team schedules (`pipeline/h2h.py`) | 2002-03 to date, final scores only | meeting list, site, postseason flag | as above | High |
| `history.json` (legacy) | Bart Torvik team stats via a third-party GitHub re-publication (tdub29/cbb) | 2008-2026 end-of-season | AdjO, AdjD, tempo, eFG, opp 3P%, opp FT%, seeds, tournament round | **Redistribution rights unverified.** End-of-season values include tournament games: **not usable for pre-tournament research** (leakage). Kept for the existing site feature only; superseded by our own ratings | Medium (secondhand copy) |
| Kaggle "March Machine Learning Mania" | NCAA-provided via Kaggle | compact results (final scores, site) for every D-I game since 1984-85; detailed box scores since 2003; seeds since 1985 | | **Candidate.** Usage governed by the competition rules; requires the owner's Kaggle account to download and the owner to confirm the rules permit use on a commercial site | High (NCAA data) |
| Sports Reference (CBB Reference) | sports-reference.com | team seasons back decades; game logs | | **Not usable without permission**: their terms prohibit building websites or tools on scraped data. Licensed datasets are sold separately (paid, needs owner approval) | High |
| CollegeBasketballData.com | Rad Sports Analytics API (`pipeline/teams_cbbd.py` already uses it) | modern seasons | games, team stats | Commercial use permitted; paid quota tiers (owner approval required before upgrading) | High |
| KenPom / Bart Torvik (direct) | kenpom.com / barttorvik.com | 2002+ / 2008+ | ratings | Subscription / terms restrict redistribution; **not used** | High |
| NCAA record books, school archives | ncaa.org PDFs, athletic sites | champions, Final Fours, series records, all eras | records, not box scores | Facts (scores, records) are not copyrightable; cite the source document. Photos are copyrighted: no archival photography without a license | High |

### Coverage tiers (what each era can honestly support)

| Tier | Seasons | Available now | Possible with permitted sources | Not available |
|---|---|---|---|---|
| A: advanced | 2008+ (2005-07 partial) | possessions, adjusted efficiency, four factors, pre-tournament ratings, tournament validation | — | player tracking |
| B: three-point era | 1987-2004 | nothing yet (ESPN has no data) | game scores + sites from Kaggle (1985+) → schedule-adjusted margin ratings (SRS-type), no possessions | possessions, four factors (no box scores in permitted sources) |
| C: early | 1970-1986 | nothing | NCAA record-book results for champions/Final Fours; full schedules only via a licensed source | everything game-level without a license |

Rule: a team-season is only rated at the tier its data supports, and its uncertainty band widens as the tier drops.

## 2. Schema

`games/<season>.json.gz` rows: `[eid, date, season_type, neutral, note, home_id, away_id, home_stats, away_stats]`,
stats = `[pts, fgm, fga, tpm, tpa, ftm, fta, orb, drb, tov]` (`null` where ESPN has no value).
`ratings/<season>.json`: per-team `O, D, EM, T, n, z` (pre-tournament), plus season `league_eff`, `home_adv_per100`,
`tempo`, `margin_sd`, `cutoff`, `games_used`. `validation/tournament.json`: out-of-sample results.
Team identity: ESPN team id (stable across seasons; mapped to CBBQuant ids by `data/espn_map.json`).

## 3. Methodology

- **Possessions**: FGA − OREB + TOV + 0.475·FTA, averaged across both teams.
- **Ratings (TAR-AT v0)**: iterative opponent- and site-adjusted points per 100 possessions on each end, D-I vs D-I
  games, home advantage estimated from the season's own non-neutral games. **Cutoff: the day before the season's first
  NCAA tournament game**, so no tournament result ever informs a rating used to study the tournament.
- **Era relativity**: TAR-AT v0 = z-score of adjusted efficiency margin within its own season. It measures dominance
  over contemporaries. It does **not** claim one era's team would beat another's; cross-era comparisons say so.
- **Variance**: margin SD estimated from each season's own residuals (no assumed constant).
- **Simulator**: Monte Carlo on a normal margin distribution with that SD. Environments: *neutral* (pooled reference
  pace/efficiency) and *modern* (most recent season's environment). Both transplant season-relative efficiency; rule
  changes, adaptation and strategy are **unobservable assumptions** and are labelled on every output. No era-specific
  fudge factors.
- **Release gate**: no probability is published for a team-season below Tier A, or before the out-of-sample
  tournament validation in §4 passes (Brier score clearly better than 0.25 coin-flip, calibrated within ±5 pts per bin).

## 4. Validation status and release gate

See `data/history/validation/tournament.json` (regenerated by `python3 pipeline/hist_model.py validate <seasons>`).

**Release gate (simulator probabilities are not published until all hold):**
1. At least 10 held-out tournaments with complete box scores (2008+).
2. Pooled Brier ≤ 0.20 and log loss ≤ 0.60 on tournament games never used in fitting.
3. Every calibration bin with n ≥ 30 within ±0.05 of observed win rate (after any calibration step, which must
   itself be fit leave-one-season-out).
4. No single held-out season worse than a coin flip on Brier.
5. Era vs Era: cross-era matchups are labelled as resting on the era-normalisation assumption, which cannot be
   validated directly because those teams never played; only the within-era engine is validated.

**Status 2026-12-06:** 3 seasons (2023–2025), 201 games: accuracy .706, Brier .185, log loss .560, MAE 9.4.
Gate not yet met (needs ≥ 10 seasons; 0.9–1.0 bin predicted .963 vs .902 observed: mild overconfidence at the top).

## 5. Research protocol (Championship DNA / March Blueprint)

Windows tested separately and reported side by side: 2008+, 2016+ (30-second shot clock), 2021+; 2002+ once Kaggle
data is permitted. 2020 excluded (no tournament). Predictors are pre-tournament only. Profiles fit on training seasons,
scored on held-out seasons (leave-one-season-out). A **DNA score** is profile similarity, kept separate from any
calibrated championship probability. December/January comparisons use historical ratings at the same calendar point
(re-computed with an earlier cutoff), not end-of-season profiles.
