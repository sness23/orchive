# Look-alike pass (Task 11)

References used:

- **Wayback Machine captures of orchive.cs.uvic.ca** (raw HTML, `id_` form):
  `main/index`, `main/about`, `main/people` (2009-02-28), `main/tour` (2011-09-11),
  `recordings` and `recordings/show/1000` (2015-08-26/27).
- **Thesis** (`../orchiver/Ness_Steven_PhD_2013.pdf`): Figure 3.1 (p. 58) shows the 1.0 recording
  view. Figure 3.3 is Orchive **2.0** and was deliberately not used.

Method: `web/scripts/screenshots.py BASE OUT --archived DIR` screenshots our pages and renders the
archived HTML against the same legacy CSS/images, so only markup differences show. Side-by-side
images (archived left, revived right) are in `look-alike/`.

## Result

| Page | Match | Remaining differences (cause) |
|------|-------|-------------------------------|
| `/main/tour` | identical layout (same page height) | counts reflect the 2019 dump; Google Analytics dropped |
| `/recordings` | identical layout | year counts from the 2019 dump |
| `/recordings/show/N` | same header, nav, find box, annotator frame, call catalog grid, details box | see below |
| `/main/index`, `about`, `people` | same chrome | 2009 captures predate the repo's page text and its 5-button nav (press/contact were dropped later) |

Recording page differences, all explained:

- The 2015 deployment had a **Matrilines** checkbox column (`call_catalog.js`) that is not in this
  repo; the repo's source has the **DTW** panel instead. The port follows the repo.
- The capture is logged out; the revived app is always "logged in" as sness, so the comments,
  start-time and labbook sections show (as they did for logged-in users).
- Call-catalog thumbnails and labbook page images 404: that media was never in the repo.

## Fixes made in this pass

- Nav rollover never showed the selected state: `rollover_link` was imported without context, so
  `action_name` was undefined. Fixed (`import ... with context`). Like Rails, selection compares
  only the action name, so `recordings/index` lights up Home (legacy behaviour, kept).
- `/recordings` and `/main` (Rails' default `:controller` → `index`) were 404; the show page's
  "list" link now points at `/recordings` like the original.
