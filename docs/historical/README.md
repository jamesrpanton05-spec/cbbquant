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

**Status 2026-12-07 (rebuilt after 2002-2007 NCAA-game labels were fixed):** 17 held-out tournaments (2008-2019,
2021-2025), 1,126 games.
- Advanced, raw: accuracy .700, Brier .190, log loss .560, MAE 9.2. Fails criterion 3: the .7-.8 bin predicts .749
  against .680 observed (overconfident).
- Advanced, leave-one-season-out calibrated (scale k fit without the held-out season; k stable at .76-.81): Brier .189,
  log loss .554, every bin within ±.04, worst season 2011 (Brier .223). **Gate met.**
- Classic on the same 1,126 games: Brier .188, log loss .553. Elo .210 / .604.
- Era index pools Classic 1970-2000 (1,526 games) with 2008+ (2,652 games): Brier .186, log loss .547, no bin misses,
  worst season .230. Gate met.

Not yet validated: 2002-2007 tournaments (games now identified, 62-63 per season; ratings not yet rebuilt for those
years), and anything cross-era (criterion 5 — an assumption, by design).

## 5. Research protocol (Championship DNA / March Blueprint)

Windows tested separately and reported side by side: 2008+, 2016+ (30-second shot clock), 2021+; 2002+ once Kaggle
data is permitted. 2020 excluded (no tournament). Predictors are pre-tournament only. Profiles fit on training seasons,
scored on held-out seasons (leave-one-season-out). A **DNA score** is profile similarity, kept separate from any
calibrated championship probability. December/January comparisons use historical ratings at the same calendar point
(re-computed with an earlier cutoff), not end-of-season profiles.

**Status 2026-12-07** (`data/history/dna/window_*.json`):
- 2008+ (17 held-out seasons, 1,143 team-seasons): median champion rank by DNA 3, by EM 3; correlation with tournament
  wins .49 (DNA) vs .38 (EM); partial correlation of DNA with wins given EM .34. Meets the ≥10-season bar for research
  publication.
- 2016+ (9 seasons) and 2021+ (5 seasons): similar direction, too few seasons to publish.
- DNA is resemblance to past champions, not a probability. Nothing from DNA is on the site yet.

## 6. Era vs Era: dual-model architecture (2026-12-06)

**Classic model (scores only).** Ridge least squares on capped game margins with a jointly estimated home-court term
(`pipeline/classic.py`, lam=1, cap=25). Inputs are only date, teams, venue and final score. Also tested: separate
offense/defense point ratings (projects totals) and margin-aware Elo (weaker: Brier .209 vs .185 in 1970-2000).
Hyper-parameters and the probability scale were chosen leave-one-season-out; the same setting won in every one of the
39 seasons tested (lam 1, cap 25, scale 1.12-1.16).

**Advanced model (box scores).** TAR-AT efficiency ratings (section 2), 2005+.

**Accuracy lost without box scores (modern seasons, identical held-out tournament games):** none measurable.
On 1,126 games from 2008-2025 (17 tournaments), Classic Brier .188 / log loss .553 against Advanced .190 / .560
(`data/history/validation/classic_vs_advanced.json`; the earlier 2017-2025 run on 532 games gave .189 vs .190). Box scores add *description* (pace,
shooting, rebounding, turnovers), not predictive accuracy at the team-season level. The Classic rating is therefore the
single backbone for every season, so all eras are rated by one method; Advanced profiles are attached where they exist.

**Overlap bridge.** Within each season's top 100, Classic and Advanced dominance scores correlate .90 (slope .90,
residual SD .43 of a top-100 SD; `classic_bridge.json`). No mapping is applied, because both rate the same thing equally well;
the bridge study documents agreement rather than calibrating one model to the other.

**Classic-era validation (1970-2000).** 1,526 NCAA tournament games, 31 seasons, pre-tournament ratings only:
accuracy .710, Brier .185, log loss .543, every calibration bin within .03. Worst season 1979 (Brier .230).

**Release gate status: passed** (pooled 39 seasons, 2,058 games, Brier .186, log loss .547, pooled calibration within
.02). This validates within-era matchup prediction. Cross-era results additionally rest on the dominance-translation
assumption below, which cannot be validated.

**Cross-era normalization.** Dominance z = (rating - mean of that season's top 100) / SD of that season's top 100;
offense and defense likewise. This absorbs scoring environment, pace, shot-clock and three-point rule changes, and
competitive balance (the spread of the top 100), because each is measured relative to contemporaries. The z is placed
into a playing environment: the 2016-2025 pooled average (default) or either team's own season. Assumption: dominance over
contemporaries transfers across eras. No adjustment for athleticism, talent depth or rules is added, because none can be
estimated without fabricating it. Uncertainty shown: each rating's standard error from the least-squares fit
(larger for seasons with fewer or less connected games), plus the game-level SD. The environment switch is the
sensitivity check for the translation assumption.

## 7. Data sources and rights for pre-2002 seasons

| Source | Coverage | Terms | Status |
|---|---|---|---|
| ESPN public JSON | 2002+ scores; 2005+ box scores (2008+ complete) | Public endpoints, used for the live site already | In use |
| Prof. John Trono, NCAA Men's College Basketball Scores Archive (Saint Michael's College) | Every D-I vs D-I game 1949-50 to 1999-2000 with H/A/N, plus NCAA and NIT files; quality graded 1-6 | No usage terms stated. Asks only that errata be read | Ingested for research; raw files kept out of the public repo; **pre-2002 ratings not shown on the site until the owner decides** (`era_policy.json`) |
| Kenneth Massey data page | Scores; used by Trono to verify 1996-2000 | Asks for a reference/link; no commercial terms | Not used |
| Kaggle March Machine Learning Mania | Scores 1985+, box 2003+ | Competition rules (owner's account) | Not used |
| Sports Reference / Stathead | Scores and box scores back to the 1890s; box scores from ~1990s | ToS forbids building sites/tools on scraped data without permission; Stathead ($9/mo) is search access, not a data license; data licensing quoted on request | Not used; paid license would need approval |

Gap: the 2000-01 season (neither source). Massey or Kaggle could fill it.

Draft permission request (to send from business@cbbquant.com to Prof. Trono):

> Subject: Permission to use the NCAA Men's Basketball Scores Archive
>
> Professor Trono, I run CBBQuant (cbbquant.com), a college basketball analytics site. Your archive of Division I
> scores is the most careful historical record we have found. We would like to use it to compute team ratings for
> 1970-2000 and show those derived ratings in an interactive historical matchup tool, with clear credit and a link to
> your archive on every page that uses it. We would not republish the score files themselves. Would that be acceptable?
> We are also glad to report any discrepancies we find back to you.
