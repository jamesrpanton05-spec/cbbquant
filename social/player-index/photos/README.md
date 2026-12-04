# Player photos (cached, reused every week)

`<player-id>.png` = approved, background-removed cutout. `credits.json` = license + credit for each.
`approved.json` = your approvals. `candidates.json` = freely licensed candidates found automatically.

Weekly flow (automatic): the Monday workflow finds the top 5, looks up free-license candidates
(Wikipedia -> Wikimedia Commons, license checked), imports anything you approved, renders the graphics,
and opens a **photos-needed** issue only if someone still lacks a photo.

To approve: Actions -> **Approve player photo** -> Run workflow -> player ID (+ tick the rights box).
Leave the URL blank to use the listed free-license candidate; otherwise paste the image URL, license and
source page of a photo you have permission to use. The workflow downloads it, removes the background,
crops, caches and re-renders this week's graphics.
