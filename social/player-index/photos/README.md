# Player photos (cached, reused every week)

`<player-id>.png` = approved, background-removed cutout. `credits.json` = license + credit for each.
`approved.json` = your approvals. `candidates.json` = freely licensed candidates found automatically.

`<player-id>-full.jpg` = the full, uncut original. The PLAYER POWER RANKINGS cover uses this one.

Weekly flow (automatic): the Monday morning plan (daily-content.yml) builds the PLAYER POWER RANKINGS carousel with
`power_rankings.py`; weekly-series.yml retries it and rebuilds it if the rankings change before it is posted. The cover is
the No. 1 player's full photograph when we have publication rights and it is sharp enough, otherwise a school-color cover.
player-rankings-graphic.yml looks up free-license candidates for the top 5 (Wikipedia -> Wikimedia Commons, license
checked), imports anything you approved, and opens a **photos-needed** issue only if someone still lacks a photo.

To approve: Actions -> **Approve player photo** -> Run workflow -> player ID (+ tick the rights box).
Leave the URL blank to use the listed free-license candidate; otherwise paste the image URL, license and
source page of a photo you have permission to use. The workflow downloads it, removes the background,
crops, caches and re-renders this week's graphics.
