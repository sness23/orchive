# Orchive 1.0 revival: Flask port — design

## Intent

Get **Orchive 1.0** (the 2013 Rails 2.x app in this repo) running again as a **personal toy and tool for sness**, as a base to develop further. It should **look identical to the original**: same pages, same CSS and images, same annotator. Single user, local only.

## Goals

- Browse recordings by year/tape/side and open a recording page that looks like the original `recordings/show`.
- The orca annotator works on that page: plays audio, shows waveform/spectrogram tiles, zooms and scrolls, and creates, edits and saves annotations.
- The public "main" pages (`main/index`, about, tour, people, press, contact) render as they did.
- A codebase that is easy to extend (Python), particularly toward audio/ML work later.

## Non-goals (for now)

- Logins, signup, password reset, accounts. The app is single-user.
- Admin pages (`admin_*` controllers).
- Classifier/job pipeline (SQS, `orcapredict/`, Marsyas `bextract`).
- Deployment, multi-user or public hosting.
- Recovering the missing audio. Only recordings whose audio is on disk will be playable.

## Anti-goals

- A "modernized" restyle. Any visible deviation from the original look is a bug unless forced by a dead technology.
- Modifying or deleting the legacy Rails code. It stays in place as the reference.
- Publishing anything. `users.yml`, credentials and OrcaLab audio stay local (see the repo's `CLAUDE.md`).

## Constraints and facts

- **Legacy app**: Rails 2.x, default routes `:controller/:action/:id(.:format)`. The look comes from `app/views/layouts/*`, `public/stylesheets/*.css` (4 files), and `public/images/`. There are about 104 ERB/RHTML templates; files named `save` are scratch copies and are ignored.
- **Data**: the newest dump is `~/dev/orchive/orchive_db_apr2019/*.yml`. These are Ruby-tagged YAML (`!ruby/object:Recording` with an `attributes:` map), about 297k lines in `recordings.yml`. The repo's `db/*.yml` is an older dump. Schema: `db/schema.rb`.
- **Audio on disk**: only `~/dev/orchive/1985/001A.wav`, `~/dev/orchive/1985_001A.wav`, `1985_001B.wav/.mp3`, `2005_449A.wav`, `mp3/1985/001A.mp3`, `mp3-128kbs/1985/1985_001B.mp3`, and `public/sample_audio/*`. `/Volumes/Orchive2` (the original assets) is gone.
- **Annotator** (`public/orcaannotator.swf`; the Haxe source in `public/src/` is **older than the compiled SWF**, so the SWF is the source of truth, ~3,300 lines, SWF v9/AS3, 800×243):
  - FlashVars: `recording_url`, `annotation_url`, `prediction_url`, `visualization_url`, `recording_id`.
  - Fetches `{recording_url}/index.xml` (`<length>` ms, `<max_zoom>`), `{recording_url}/audio.mp3`, and `{recording_url}/globalview.jpg` (overview strip).
  - Fetches `{visualization_url}/index.txt`, with lines `zoomlevel,index,url` (6 zoom levels; tiles are 2400 px wide).
  - Annotations text: lines `id,start_ms,end_ms,label`. Predictions text: lines `id,start_ms,end_ms,label,confidence,color`. Lines starting with `#` are comments.
  - Saves by POSTing `recording_id=…&annotations=<lines>` to `/annotations/update`. New annotations use id `0`; a line with no label deletes. The response is the refreshed annotation list (a response starting with `e` is treated as an error).
  - JavaScript calls into it via `ExternalInterface`: `visualizationChange`, `followModeChange`.
- **No newer annotator source exists** in the places searched on 2026-12-19: `~/github`, `~/dev`, `~/data`, and github.com/sness (`orchive`, `openmir`, `openmir-dev`). `~/dev/mDEV/mDEV-backup/haxe/orcaannotator` is an older 2008 prototype. The compiled SWF is the only record of the final version.
- **Tools available**: Python 3, `uv`, `ffmpeg`.

## Approaches considered

1. **Run the original Rails 2 in Docker with period Ruby.** Gives an identical look almost for free, but it's a dead end for further development. Rejected.
2. **Port to Rails 8.** ERB templates carry over, but the Prototype-era AJAX helpers all need rewriting, and Ruby is weaker for later audio/ML work. Rejected.
3. **Port to Flask + SQLite, with Jinja templates producing the same HTML. The annotator runs under Ruffle first.** **Chosen by sness.** It reuses the CSS and images untouched and makes Python the base for future work. A JavaScript rewrite of the annotator stays as the fallback if Ruffle fails, and as the long-term path.

## Design

### Layout

The new app lives in `web/` inside this repo. The legacy app is left untouched beside it.

```
web/
  pyproject.toml          # uv-managed; Flask, PyYAML, numpy, scipy/matplotlib (tile gen)
  orchive/
    app.py                # Flask app factory; routes mirror legacy URLs
    db.py                 # SQLite (sqlite3 or SQLAlchemy Core; builder's call)
    templates/            # Jinja ports of app/views (layouts + partials)
    static/               # symlink or copy of legacy public/{stylesheets,images,javascripts,*.swf}
  scripts/
    import_yaml.py        # Ruby-tagged YAML dump -> SQLite
    make_assets.py        # audio -> assets tree (audio.mp3, index.xml, globalview.jpg, tiles, index.txt)
  data/                   # gitignored: orchive.db, assets/
```

### Data import

- `import_yaml.py` reads `~/dev/orchive/orchive_db_apr2019/*.yml`. It registers a PyYAML constructor that turns any `!ruby/object:X` into its `attributes` dict, and creates tables from `db/schema.rb` columns.
- Import: recordings, years, annotations, visualizations, predictions/prediction_annotations, call_types, calls, labbooks/pages/page_recordings, incidences, recording_comments, recording_start_times.
- `users`: import only `id` and `login`. Never password, salt or email columns.
- Re-runnable, but safe: *(my call)* if `data/orchive.db` exists, the import refuses unless given `--force`, and `--force` first copies the old DB to `data/backups/orchive-<timestamp>.db`. Annotations made in the new app are never silently lost.

### Single user

- There is no login. A config value `CURRENT_USER_ID` (the legacy user whose login is `sness`, looked up by the import script so nobody reads `users.yml` by hand; this is *my call*) stands in for `current_user` everywhere templates or save logic use it.
- Templates that showed login/logout boxes render the logged-in state.

### Pages (in priority order)

1. Layouts: `application.rhtml`, `recordings.html.erb`, `orchive.html.erb` plus partials `_header`, `_footer`, `_topnav`, `_leftnav`, `_secnav`, `_xhtml_header`.
2. `recordings/index`, `recordings/year`, `recordings/show` (with its partials: annotation table, visualizations form, predictions form, catalog, comments, labbook page view, incidences, download annotations), and `recordings/find`.
3. `main/*` static pages, `orchive/index`.
4. Later or optional: `labbooks/*`, `calls/*`, `annotations/*` lists.

URLs keep the legacy form (`/recordings/show/269`, `/recordings/year/1985`) so the original links and the SWF's hardcoded paths still work.

Porting rule: translate each ERB template to Jinja so the **rendered HTML is the same** as the original, including class names, ids and nesting. Rails helpers (`link_to`, `image_tag`, `will_paginate`, `form_tag`) become small Jinja macros that emit the same markup. Prototype/script.aculo.us AJAX helpers (`link_to_remote`, `observe_field`) become small hand-written JS doing the same request and DOM update. The Prototype/jQuery files are served as-is where pages still use them.

### Annotator endpoints

These mirror legacy behavior:

- `GET /recordings/annotations/<id>?user_id=` returns annotation lines for the current user.
- `GET /recordings/predictions/<id>?user_id=` returns prediction lines.
- `POST /annotations/update` keeps the legacy wire format and semantics (id `0` creates, an empty label deletes, duplicates are skipped, the response is the refreshed list), with two deliberate fixes *(my call)*: a delete no longer `break`s out of the loop and silently drops the remaining lines, and updates and deletes only touch annotations owned by `CURRENT_USER_ID`.
- Other annotators' layers *(my call)*: keep the legacy user multi-select (`_user_annotations_form`, which calls the SWF's `userAnnotationChange`). Other users' annotations are shown read-only, matching the SWF's `user_id != annotation_user_id` lock.
- Endpoints and FlashVars follow **what the compiled SWF and `recordings/show.html.erb` actually use**, not the older Haxe source. Those include `mediaserver_url`/`mediaserver_active`, `user_id`, `annotation_user_id`, `/recordings/annotations/<id>?user_id=`, `/predictions/show/<id>`, and the JS callbacks `userAnnotationChange` and `predictionChange`.
- Serve `/src/library/*.png` (the SWF's button images).
- `GET /assets/...` serves files from `data/assets/` with HTTP Range support (needed for mp3 seeking).

### Media assets (`make_assets.py`)

For each recording whose audio exists (a mapping from `year/tape+side` to a file on disk, discovered by scanning `~/dev/orchive` and `public/sample_audio`), it generates:

- `data/assets/recordings/<year>/<tape><side>/audio.mp3` with ffmpeg (copied if already an mp3).
- `index.xml`: `<length>` = duration in ms, `<max_zoom>` = 5. The exact wrapper element names come from `XMLLoader.hx`/`GlobalSettings.hx` and the old `index.xml` format; the builder confirms them from the Haxe source.
- `globalview.jpg`: whole-recording waveform overview, sized to what `ProgressBar.hx` expects.
- `data/assets/visualizations/<year>/<tape><side>/{waveform,spectrogram}/` holds tiles plus `index.txt`. There are 6 zoom levels; tile width is 2400 px. Height, per-level section counts and colors are derived from `Annotator.hx` so the SWF displays them correctly. The spectrogram look should match the originals (the sample spectrogram JPGs in `public/sample_audio/` are the visual reference).
- `visualizations.yml` in the 2019 dump is empty, so `make_assets.py` **creates** the Waveform/Spectrogram visualization rows.

Recordings without audio still show their page; the annotator area shows the same "no audio" state the SWF gives on a failed load (acceptable), or a plain note.

### Annotator phase 1: Ruffle

- Self-host the Ruffle web build under `static/ruffle/`, and load the **original, unmodified** `orcaannotator.swf` with the same FlashVars and size.
- Ruffle's ExternalInterface emulation wires the page's existing JS (`visualizationChange`, `followModeChange`).
- **Go/no-go check** on 1985_001A: audio plays; tiles draw at every zoom level; drag and zoom work; creating, editing, deleting and saving annotations round-trips through `/annotations/update`; switching waveform/spectrogram works.
- If any of these fail in a way that can't be worked around server-side, stop and report to sness. The fallback is phase 2 (a JS/canvas rewrite matching the SWF pixel for pixel), which gets its own design. It is built from a **decompile of the compiled SWF** (e.g. JPEXS FFDec), which sness has approved, alongside the older Haxe source.
- The other SWFs (`fftplay.swf`, `demosimplefftplay.swf` on tour/orchive pages) also go through Ruffle, best effort.

### Testing

- pytest for: YAML import (the Ruby tag constructor; credential columns are not imported), annotation text formats, `/annotations/update` semantics (create, update, delete, duplicate-skip), Range requests on assets, and `index.txt`/`index.xml` generation.
- Look-alike check *(sness: "try your best")*: compare against (1) screenshots of Orchive and the annotator among the figures in sness's thesis, `~/github/sness23/orchiver/Ness_Steven_PhD_2013.pdf` (extract the relevant pages as images); (2) Wayback Machine captures of the old public site, where they exist; (3) the legacy markup and CSS read by hand. Side-by-side screenshots of the new pages against these, plus sness's eye.
- Annotator: a manual go/no-go in a browser (Playwright screenshots are fine).

## Left to the builder

- sqlite3 vs SQLAlchemy Core; Jinja macro organization.
- Exact tile heights and colors, the `index.xml` element names, and the globalview dimensions (all derived from the Haxe source).
- Spectrogram parameters (FFT size, colormap) to visually match `public/sample_audio/*-spectrogram.jpg`.
- Which `main/*` content is stale (links to dead sites); render it as-is.

## Run

```
cd web
uv run scripts/import_yaml.py ~/dev/orchive/orchive_db_apr2019
uv run scripts/make_assets.py
uv run flask --app orchive.app run   # http://localhost:5000
```
