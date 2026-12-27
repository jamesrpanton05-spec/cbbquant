# Dynamic Editorial Engine

Chooses CBBQuant's creative editorial posts every day (1-2 a day, plus seasonal specials). Picks, previews, rankings,
recaps and the studio graphics are unchanged and always come first.

Runs inside **Daily content (editorial plan)** right after the picks are planned:
`python3 social/player-index/editorial_engine.py plan --date D` (falls back to the previous franchise calendar if it fails).

## Files

| File | What it is | Who edits it |
|---|---|---|
| `library.json` | Concept families, their builders, status, cooldowns, season phases, seasonal specials, quota and scoring weights | You (or Claude) |
| `state.json` | Learned weight and lifecycle status per family (trial / active / retired) from Instagram results | The engine |
| `ledger.json` | Every engine choice: family, subject key, teams, score breakdown, the alternatives it beat | The engine |
| `ideas.json` | Today's full ranked idea board (up to 25), plus why any family was skipped | The engine |

## Concept families (starting set)

Nobody's Talking About This · The Numbers Don't Lie (metric-lens generator) · Blind Rankings (anonymous profiles, then reveal)
· Start One, Bench One, Cut One · Contender or Pretender? · The Resumé Test · March DNA (closest champion profile) ·
Statement Made (yesterday's finals) · On This Day (ESPN box-score archive, 2002+) · Stock Watch · The Weekend Agenda (Fridays)
· Basketball Debates · Inside the Numbers (the existing franchise analytics) · What If? (off: Era vs Era is off).
Seasonal: Merry Christmas (Dec 24), Happy New Year (Dec 31). Thanksgiving, opening night, rivalry week, Selection Sunday,
NBA Draft and transfer portal are on the calendar and boost relevant families; each needs its own builder before it posts.

## How a day is decided

1. **Calendar**: season phase (preseason, non-conference, conference, championship week, tournament, portal, offseason/draft, summer) and any special due today.
2. **Ideas**: every eligible family generates candidates from today's data. No real finding, no story.
3. **Score** = stat strength, brand appeal (engagement.py) and timeliness, times the learned family weight, phase fit and novelty, plus a small seeded random term (reproducible per date).
4. **Repetition**: family cooldowns, no repeat subject for 30 days, a school that headlines a creative post sits out the next two days (never consecutive days, even when ideas are short) and scores lower the more often it appeared in the last 14, one post per school per day, one post per visual format per day.
5. **Quota**: 2 creative posts on quiet days, 1 on busy days and family holidays (Dec 25, Thanksgiving), Saturday only above a higher bar; one daily slot is always left free.

## Learning

Posts 2+ days old are scored on shares x4, saves x3, comments x2, follows x8 and likes, per reach (or per follower).
Each family's weight is shrunk toward neutral until it has evidence. Trial families graduate after 3 posts at or above
the account median; a family below 0.6x the median over 6+ posts is retired automatically and returns as a trial after 45 days.

## Controls

- Turn the engine off: `social/config.json` → `editorial_engine.enabled: false` (previous franchise calendar takes over).
- Hold or stop a series: `social/config.json` → `templates["SERIES NAME"]` = `review` (GitHub issue per post) or `off`.
- Retire, pause or re-prioritize a family: edit its `status` or `base` in `library.json`.
- See what it is thinking: `python3 social/player-index/editorial_engine.py ideas --date YYYY-MM-DD`.
- Preview without packaging: `... preview --date YYYY-MM-DD --out /tmp/ideas --n 5`.
- Self-test: `... test`. Season calendar: `... calendar --year 2027`.

## Rules the builders follow

Every number on a slide comes from the repo's data (data.json, players.json, history.json, data/history, AP poll) at
render time and is frozen into `post.json` facts. No estimated, invented or "predicted" claims; historical comparisons
say "a resemblance, not a prediction". Photos are used only where licensed and approved (logo manifest / photo library).

## Continuous discovery (Editorial Lab)

`social/player-index/editorial_lab.py` mines our own data every week for new content opportunities: relationships
between metrics and the teams that break them, rare two-way strengths, sustained rating climbs and slides, teams that
tower over their league, one player carrying a good team, current profiles that echo past Final Four teams, soft
schedules, close-game luck. Each finding type x metric lens is a possible concept (hundreds), and the weekly job
registers at least five new ones as trial families in `lab/families.json`, each with an experimental layout (scatter,
duo cards, trajectory lines, league island, ladder, history echo). The daily engine re-evaluates them with fresh data,
gives experiments roughly a quarter of creative slots, and keeps or retires them on results.

## Growth loop

- `social/growth.py weekly` (Mondays, `.github/workflows/editorial-weekly.yml`) builds `reports/growth/latest.md`:
  followers and growth rate, non-follower reach, shares and saves per 1,000 reached, best schools / players / conferences,
  headlines, hashtags, hours, series, formats, layouts, follower conversions, week-over-week trends.
- It writes `strategy.json`, which the engine and copy desk read the following week: concept, school, conference and
  layout weights (shrunk until 4+ posts), debate-question rate, best posting hours, and a volume check that lowers the
  creative cap if busier days score less per post.
- Objective = shareability: sends, saves, comments and follows per 1,000 reached (likes count least).
- Metrics Meta does not return for the current token are shown as unavailable, never estimated.

## Copy desk (every post, at publish)

`social/copydesk.py`: human headline for clear story types, a varied debate question on about half the posts, at most
5 relevant hashtags (fan tags from `social/data/teams_social.json`, league tag, discovery tags, season-event tags), at
most one official-account mention (only accounts verified through Instagram Business Discovery), the real game venue
from ESPN data, and an Instagram location tag only when a Page ID for that venue is verified. Stock AI phrasing is
stripped. Choices are recorded in post.json so the growth loop can learn from them.

## Safeguards against stalls

- Plan gate: no games today or offseason with stale data means evergreen mode (editorial only), never a block.
- Site tests: an empty slate is not a failure when the page shows its empty state; not a regression either.
- Publisher: if cbbquant.com hasn't deployed a post's images 30 minutes after its time, the byte-identical files
  are served from the repository's raw host instead.
- `tools/resilience_tests.py` (weekly): holidays, offseason, stuck deploys, calendar, caption limits, dashboard.
