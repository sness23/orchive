# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

Orchive 1.0 (2008–2013) is a **Rails 2.x** web app for browsing, annotating and classifying the OrcaLab orca (killer whale) audio archive. Users view digitized tapes (recordings), mark up call regions with a Flash annotator, and submit jobs that train or run Marsyas classifiers. It is a legacy archive: there is no Gemfile, Rails is not vendored, and it does not run on modern Ruby without a period-correct Rails 2.2/2.3 toolchain. Treat changes as archival edits unless asked to modernize.

## Commands (Rails 2.x era)

- Dev server: `script/server` (Mongrel/WEBrick, port 3000)
- Console: `script/console`
- Tests: `rake test`; single file: `ruby -Itest test/unit/recording_test.rb` (or `test/functional/...`)
- Rebuild the DB and load the YAML data (from `tips/migrate.txt`):
  `rake db:migrate VERSION=0 ; rake db:migrate ; rake db:test:clone ; rake annotate_models ; rake dev db:load:all`
  (`db:load:all` comes from `vendor/plugins/ar_fixtures`, which loads `db/*.yml`.)
- Flash annotator: `cd public/src && make` (Haxe → `public/orcaannotator.swf`; needs `haxe` and `swfmill`)
- Deploy: Capistrano/Vlad to Passenger (`config/deploy.rb`, `Capfile`; restart by touching `tmp/restart.txt`)

## Architecture

- **Routing** is only the default `:controller/:action/:id(.:format)` (`config/routes.rb`), so every public controller method is a URL. Root goes to `MainController`.
- **Core models**: `Recording` (one tape side: year/tape/side, start time, and paths to mp3/waveform/spectrogram) → `Annotation` (user-labelled time regions) and `Prediction`/`PredictionAnnotation` (classifier output). `Labbook` → `LabbookPage` → `LabbookPageRecording` link OrcaLab's handwritten logbook pages to recordings. `Call`/`CallType` are the call catalogue; `Classifier`/`ClassifierAnnotation` hold the training sets. Schema: `db/schema.rb`; models carry `annotate_models` header comments.
- **Flash front end**: `public/*.swf`, built from the Haxe sources in `public/src/`. The annotator fetches its media and data from `RecordingsController` (`mp3_for_annotator`, `waveform_for_annotator`, `spectrogram_for_annotator`, `annotations`, `predictions`), which returns plain text or files.
- **Media** is not in the repo. `public/assets` and `public/labbook_pdf` are symlinks to `/Volumes/Orchive2/...`.
- **Job pipeline**: `Job#send_job_to_sqs` puts the job id on an Amazon SQS queue (`SQS_QUEUE_NAME` in `config/environments/*.rb`). The workers in `orcapredict/` (`orcapredict-server.rb`, `orca-build-classifier.rb`) poll SQS, pull annotations over HTTP from the site (`WEB_SERVER` is hardcoded at the top of each script), write Marsyas `.mf`/`.mtl` files, run `bextract`, and post results back through `RunController` (`set_state_as_running`, `set_state_as_completed_successfully`).
- **Auth**: `acts_as_authenticated` plugin. `before_filter :login_required` guards the `admin_*` controllers, and `AdminController` adds `check_admin_user`. Sessions are stored in ActiveRecord.

## Revived app (`web/`)

A Flask + SQLite port of Orchive 1.0 for single-user local use (branch `orchive-revival`). The Rails code above is left untouched; `web/` serves the legacy `public/` folder (CSS, images, SWFs) as-is and ports the ERB views to Jinja so pages render the same HTML. Orchive 2.0 (thesis ch. 3) is a separate, later project: don't build toward it here.

```
cd web
uv run scripts/import_yaml.py ~/dev/orchive/orchive_db_apr2019   # → data/orchive.db; refuses if it exists, --force backs up first
uv run scripts/make_assets.py                                    # audio → data/assets/ (mp3, index.xml, tiles, globalview)
scripts/fetch_ruffle.sh                                          # self-hosted Ruffle (pinned in orchive/static_extra/ruffle/VERSION)
uv run flask --app orchive.app:create_app run                    # http://localhost:5000
uv run pytest -q                                                 # single file: uv run pytest -q tests/test_show.py
```

- **No logins.** The current user is the legacy login `sness` (`meta.current_user_id`); the importer keeps only `users.id`/`login`. Other users' annotations are visible read-only.
- **Data**: `web/data/` (gitignored) holds `orchive.db`, `backups/` and `assets/`. Audio is found under `~/dev/orchive` and `public/sample_audio` (`YYYY_TTTS.ext` or `YYYY/TTTS.ext`); only 1985_001A/B and 2005_449A exist locally. A recording with no assets still renders.
- **Annotator**: the original `public/orcaannotator.swf` runs unmodified under Ruffle (go/no-go: GO, `docs/annotator-go-no-go.md`; re-run with `scripts/annotator_check.py`). The committed Haxe in `public/src/` is older than the SWF: the wire contract it really uses is `docs/annotator-contract.md`. A JavaScript rewrite is a later, optional phase.
- **Routes** keep the legacy URLs (`/recordings/show/<id>`, `/annotations/update`, `/assets/...`). Each blueprint mirrors a Rails controller; a view sets `g.action_name` when one function serves several Rails actions (nav rollovers depend on it).
- **Look-alike** status and references (Wayback captures, thesis Fig 3.1): `docs/look-alike.md`; `scripts/screenshots.py` regenerates the comparison.
- Out of scope so far: admin pages, the SQS/Marsyas job pipeline, labbook/call/annotation list pages.

## Repo conventions and caveats

- Files and directories named `save` (and `config/#save#`) are old scratch copies, not live code.
- `db/*.yml` and `db/Production/*.yml` are data dumps. `db/users.yml`, `db/Production/users.yml` and `config/database.yml` hold credentials. Never publish, paste or copy them unsanitized. The sanitized public labels-only release is a separate repo (`orchiver`). OrcaLab-derived data (audio, incidences, labbooks, calls) and classifier predictions are excluded from that release.
