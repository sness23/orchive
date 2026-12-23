# Orchive 1.0 Revival Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Run Orchive 1.0 again as a local, single-user Flask app that looks identical to the 2013 Rails site, with the original `orcaannotator.swf` running under Ruffle.

**Architecture:** A Flask app in `web/` reads a SQLite DB imported from the April 2019 YAML dump. Jinja templates reproduce the legacy ERB markup byte-for-byte where possible. The legacy `public/` directory is served unchanged as the static root (CSS, images, JS, SWFs, `src/library` button PNGs). A generator script turns the audio on disk into the asset tree the SWF expects (`audio.mp3`, `index.xml`, `globalview.jpg`, waveform/spectrogram tiles plus `index.txt`). The SWF runs under self-hosted Ruffle and talks to legacy-compatible text endpoints.

**Tech Stack:** Python 3.12 (uv), Flask 3, Jinja2, sqlite3 (stdlib), PyYAML, numpy, scipy, Pillow, matplotlib (colormaps only), ffmpeg (CLI), Ruffle self-hosted web build, pytest, Playwright (Python) for screenshots.

**Spec:** `docs/superpowers/specs/2026-12-19-orchive-revival-design.md`

## Global Constraints

- The legacy Rails app is the reference and is **never modified**. All new code lives under `web/`. The only exceptions are this plan, docs, and `.gitignore` entries.
- `web/data/` is gitignored. It holds `orchive.db`, `backups/`, `assets/`.
- **Never import, print, log or commit** `users.yml` password/salt/email/crypted fields or `config/database.yml`. The `users` table holds only `id`, `login`.
- No logins, no admin pages, no job queue/SQS/`orcapredict`. The single user is `CURRENT_USER_ID` = the id of the legacy user whose login is `sness`, stored in table `meta`.
- URLs keep the legacy form: `/recordings/show/<id>`, `/recordings/year/<year>`, `/recordings/index`, `/recordings/find`, `/annotations/update`, `/recordings/annotations/<id>`, `/predictions/show/<id>`, `/assets/...`, `/main/<page>`, `/orchive/index/<id>`.
- Look: rendered HTML matches the legacy ERB output (same elements, ids, classes, order, inline styles). Any visible deviation is a bug unless a dead technology forces it.
- The original `public/orcaannotator.swf` is used **unmodified**.
- Source of truth for the annotator's wire contract is the **compiled SWF** (decompiled in Task 1), not `public/src/*.hx`.
- Run everything from `web/`: tests `uv run pytest`, server `uv run flask --app orchive.app run`.

## Review Focus

1. **A recording with no audio on disk.** The show page must still render (200), with FlashVars pointing at assets that 404. It must never 500. (Test in Task 5.)
2. **Annotation labels containing `&`, `+`, `,`, or `\r`.** The SWF POSTs a raw, unencoded body. Everything after the first `annotations=` is the payload, so a `&` inside a label must survive. The payload is form-decoded (`unquote_plus`) as Rails did. `\r` is stripped. A `,` inside a label is stored as `;` so that later GETs still parse as 4 fields. (Tests in Task 6.)
3. **Audio seeking.** `Range: bytes=N-`, `bytes=N-M`, and an out-of-range start must give 206/206/416 with correct `Content-Range`. Without this, scrubbing in the annotator breaks. (Tests in Task 7.)
4. **prev/next walking off the data.** Recording ids have gaps and start well above 1, and legacy "next" is just `id+1`. A missing id gives a 404 page in the legacy layout, not a 500. (Test in Task 5.)
5. **Re-running the import after annotating.** Without `--force` it refuses (exit 1, DB untouched). With `--force` it writes `data/backups/orchive-<timestamp>.db` first. (Tests in Task 2.)

---

### Task 1: Annotator wire contract (decompile the SWF)

A research task with no product code. Every later task that touches the SWF reads its output.

**Files:**
- Create: `docs/annotator-contract.md`
- Scratch (not committed): the decompiled AS3 under `$SCRATCH/ffdec-out/`

**Interfaces:**
- Produces: `docs/annotator-contract.md`, with these exact headed sections, each filled with concrete values:
  - `## FlashVars`
  - `## Requests` (every URL the SWF builds, method, and when)
  - `## index.xml` (literal example document)
  - `## index.txt` (line format, zoom levels, tiles per level, tile pixel width/height, image format)
  - `## globalview.jpg` (pixel size)
  - `## Annotation text format` and `## Prediction text format`
  - `## Save request` (exact body the SWF POSTs, including any `user_id` fields; how it treats the response)
  - `## ExternalInterface` (callbacks the SWF registers, and JS functions it calls)
  - `## Error/empty behaviour` (what it does when a URL 404s)

- [ ] **Step 1: Get JPEXS FFDec.** Download the latest release zip from https://github.com/jindrapetrik/jpexs-decompiler/releases into `$SCRATCH/ffdec/` (Java is at `/usr/bin/java`).
- [ ] **Step 2: Decompile.** Run `java -jar $SCRATCH/ffdec/ffdec.jar -export script $SCRATCH/ffdec-out /home/sness/github/sness23/orchive/public/orcaannotator.swf`. Expected: `.as` files including `OrcaAnnotator.as`, `Annotator.as`, `XMLLoader.as`.
- [ ] **Step 3: Write `docs/annotator-contract.md`** from the decompiled code. Known starting points (verify each one, don't copy):
  - zoom level `i` has `3^i` sections; tiles are 2400 px wide.
  - `index.xml` is read as `firstChild` → each child element → `length`, `max_zoom`.
  - requests seen in the SWF strings: `/annotations/update`, `/recordings/annotations/`, `/predictions/show/`, `{recording_url}/audio.mp3|index.xml|globalview.jpg`, `{visualization_url}/index.txt`, `/src/library/*.png`.
  - JS callbacks: `visualizationChange`, `followModeChange`, `userAnnotationChange`, `predictionChange`.
- [ ] **Step 4: Commit**

```bash
git add docs/annotator-contract.md
git commit -m "docs: annotator wire contract from decompiled orcaannotator.swf"
```

---

### Task 2: Project scaffold, schema, and YAML import

**Files:**
- Create: `web/pyproject.toml`, `web/.gitignore` (`data/`), `web/orchive/__init__.py`, `web/orchive/db.py`, `web/scripts/import_yaml.py`, `web/tests/conftest.py`, `web/tests/test_import.py`, `web/tests/fixtures/dump/` (tiny hand-written Ruby-tagged YAML files)

**Interfaces:**
- Produces:
  - `orchive.db.SCHEMA: str`: CREATE TABLEs for `recordings, years, annotations, predictions, prediction_annotations, visualizations, call_types, calls, labbooks, labbook_pages, labbook_page_recordings, incidences, recording_comments, recording_start_times, users(id, login), meta(key TEXT PRIMARY KEY, value TEXT)`. Columns match `db/schema.rb` (read it for each table) plus `id INTEGER PRIMARY KEY`. Exceptions: `users`, which has only id/login, and `meta`.
  - `orchive.db.connect(path: Path) -> sqlite3.Connection` (`row_factory = sqlite3.Row`)
  - `orchive.db.current_user_id(conn) -> int` (reads `meta.current_user_id`)
  - `scripts/import_yaml.py`: `load_ruby_yaml(path: Path) -> list[dict]`; `import_dump(dump_dir: Path, db_path: Path, force: bool) -> dict[str, int]` (row counts per table); CLI `uv run scripts/import_yaml.py DUMP_DIR [--db data/orchive.db] [--force]`
  - `conftest.py` fixtures: `db_path` (an imported tmp DB built from `tests/fixtures/dump`), `app`, `client` (the last two are filled in by Task 3)

- [ ] **Step 1: `pyproject.toml`**: `requires-python = ">=3.12"`; deps `flask>=3`, `pyyaml`, `numpy`, `scipy`, `pillow`, `matplotlib`; dev deps `pytest`, `playwright`. Run `cd web && uv sync`. Expected: exits 0.
- [ ] **Step 2: Write failing tests** in `tests/test_import.py`:

```python
def test_ruby_tags_become_attribute_dicts(tmp_path):
    rows = load_ruby_yaml(FIXTURES / "recordings.yml")
    assert rows[0]["name"] == "1985_001A" and rows[0]["id"] == "269"

def test_import_counts_and_types(tmp_path):
    counts = import_dump(FIXTURES, tmp_path / "o.db", force=False)
    assert counts["recordings"] == 4
    conn = connect(tmp_path / "o.db")
    assert conn.execute("select year from recordings where id=269").fetchone()[0] == 1985

def test_users_only_id_and_login(tmp_path):
    import_dump(FIXTURES, tmp_path / "o.db", force=False)
    cols = [r[1] for r in connect(tmp_path / "o.db").execute("pragma table_info(users)")]
    assert cols == ["id", "login"]

def test_current_user_is_sness(tmp_path):
    import_dump(FIXTURES, tmp_path / "o.db", force=False)
    assert current_user_id(connect(tmp_path / "o.db")) == 1   # fixture user 1 has login "sness"

def test_refuses_existing_db_without_force(tmp_path):
    db = tmp_path / "o.db"; import_dump(FIXTURES, db, force=False)
    before = db.read_bytes()
    with pytest.raises(SystemExit): import_dump(FIXTURES, db, force=False)
    assert db.read_bytes() == before

def test_force_backs_up_first(tmp_path):
    db = tmp_path / "o.db"; import_dump(FIXTURES, db, force=False)
    import_dump(FIXTURES, db, force=True)
    assert len(list((tmp_path / "backups").glob("orchive-*.db"))) == 1
```

  Fixture recordings are ids 269 (1985 001A), 270 (1985 001B), 272 (1985 tape "2" side A), and 273 (1985 tape "10" side A). Id 271 is deliberately missing (a gap). Later tasks rely on these.
  The fixture `users.yml` is **hand-written fake data**: logins `sness` (id 1) and `other` (id 2), with fake `crypted_password`/`salt`/`email` fields present so the test proves they are dropped. Never copy from the real file.
- [ ] **Step 3: Run** `uv run pytest tests/test_import.py -v`. Expected: FAIL (ImportError).
- [ ] **Step 4: Implement `db.py` and `import_yaml.py`.**
  - Register `yaml.SafeLoader.add_multi_constructor("!ruby/object:", ...)`, which returns the node's `attributes` mapping.
  - Cast values per the schema's column type: integer → int, datetime → ISO string or NULL.
  - Insert only schema columns, ignoring unknown keys. For `users` that means id+login only.
  - Missing or empty yml files (`visualizations.yml` is 8 bytes) import 0 rows.
  - Set `meta.current_user_id` from the login `sness`. If that login is absent, exit with a message.
  - Backups go to `db_path.parent / "backups" / f"orchive-{YYYYmmdd-HHMMSS}.db"`.
- [ ] **Step 5: Run** `uv run pytest tests/test_import.py -v`. Expected: PASS.
- [ ] **Step 6: Real import.** Run `uv run scripts/import_yaml.py ~/dev/orchive/orchive_db_apr2019`. Expected: prints counts, with recordings in the thousands and annotations around 23.6k. Then run `sqlite3 data/orchive.db "select count(*) from users where login='sness'"` and expect `1`. Do not print other user rows.
- [ ] **Step 7: Commit**

```bash
git add web/pyproject.toml web/uv.lock web/.gitignore web/orchive web/scripts/import_yaml.py web/tests
git commit -m "feat(web): sqlite schema and Ruby-YAML dump importer"
```

---

### Task 3: Flask app, static root, layouts and helper macros

**Files:**
- Create: `web/orchive/app.py`, `web/orchive/helpers.py`, `web/orchive/templates/layouts/{application,recordings,orchive}.html`, `web/orchive/templates/layouts/_{xhtml_header,header,footer,topnav,leftnav,secnav,orchive_controller_header}.html`, `web/orchive/templates/macros.html`, `web/orchive/templates/404.html`, `web/tests/test_layout.py`

**Interfaces:**
- Consumes: `orchive.db.connect`, `current_user_id`
- Produces:
  - `orchive.app.create_app(config: dict | None = None) -> Flask`. Config keys: `DB_PATH` (default `web/data/orchive.db`), `ASSETS_DIR` (default `web/data/assets`), `LEGACY_PUBLIC` (default `<repo>/public`).
  - `static_folder=LEGACY_PUBLIC`, `static_url_path=""`.
  - `orchive.app.get_db() -> sqlite3.Connection` (per-request, in `g`)
  - Jinja macros in `macros.html`: `link_to(text, href)`, `image_tag(src, alt="", **attrs)`, `stylesheet_link_tag(name, media)`, `javascript_include_tag(name)`. Each emits **exactly** the Rails 2 markup, e.g. `<link href="/stylesheets/orchive.css" media="screen, projection" rel="stylesheet" type="text/css" />`. Asset cache-buster query strings are omitted.
  - Template context global `current_user = {"id": ..., "login": "sness", "admin": False}`
  - Layout blocks: `{% block content %}`, `{% block title %}`

- [ ] **Step 1: Write failing tests**:

```python
def test_static_root_serves_legacy_css(client):
    assert client.get("/stylesheets/orchive.css").status_code == 200

def test_swf_button_images_served(client):
    assert client.get("/src/library/play.png").status_code == 200

def test_layout_head_matches_legacy_order(client):
    html = client.get("/recordings/index").get_data(as_text=True)
    order = [html.index(s) for s in ("reset-fonts-grids.css", "orchive-admin.css",
             "orchive-colours.css", "orchive.css", "jquery.js", "jquery.tree.js",
             "jquery.tree.checkbox.js", "my.js")]
    assert order == sorted(order)

def test_unknown_recording_is_404_in_layout(client):
    r = client.get("/recordings/show/999999")
    assert r.status_code == 404 and "orchive.css" in r.get_data(as_text=True)
```

- [ ] **Step 2: Run** `uv run pytest tests/test_layout.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement.** Port each legacy layout and partial in `app/views/layouts/` (skip `save`) line by line. Keep whitespace and inline markup. `_user_login_info`-style login boxes render the logged-in branch, with a link to `#` instead of `account/index`. Add a stub `/recordings/index` route so the head test passes; Task 4 fills it in.
- [ ] **Step 4: Run** `uv run pytest -v`. Expected: PASS.
- [ ] **Step 5: Commit** `git commit -m "feat(web): flask app, legacy static root, ported layouts"`

---

### Task 4: Recording list pages (index, year, find)

**Files:**
- Create: `web/orchive/recordings.py` (Blueprint, `url_prefix="/recordings"`), `web/orchive/templates/recordings/{index,year,_recording_list,_leftnav}.html`, `web/tests/test_recordings_list.py`
- Modify: `web/orchive/app.py` (register blueprint; remove the Task 3 stub)

**Interfaces:**
- Produces:
  - `orchive.models.year_tape_side(name: str) -> str` (`"1985_001A" -> "1985/001A"`)
  - `orchive.models.pretty_name(year, tape, side) -> str` (`"1985 001A"`; `"---"` if any is None)
  - routes `GET /recordings/index`, `GET /recordings/year/<int:year>?page=N` (200 per page, ordered by `CAST(tape AS INTEGER)`, will_paginate markup ported as a macro), `POST|GET /recordings/find` (year, tape → redirect to `/recordings/show/<id>`)

- [ ] **Step 1: Write failing tests**:

```python
def test_year_tape_side(): assert year_tape_side("1985_001A") == "1985/001A"
def test_pretty_name(): assert pretty_name(1985, "1", "A") == "1985 001A"
def test_index_lists_years_with_counts(client):
    assert "1985" in client.get("/recordings/index").get_data(as_text=True)
def test_year_page_orders_numerically(client): ...   # fixture 272 (tape "2") listed before 273 (tape "10")
def test_find_exact_then_tape_then_year(client):
    assert client.post("/recordings/find", data={"year":"1985","tape":"001B"}).headers["Location"].endswith("/recordings/show/270")
    assert client.post("/recordings/find", data={"year":"1985","tape":"001C"}).headers["Location"].endswith("/recordings/show/269")
def test_find_nothing_redirects_to_show_1(client):
    assert client.post("/recordings/find", data={"year":"1900","tape":"1"}).headers["Location"].endswith("/recordings/show/1")
```

  `find` mirrors legacy: regex `([0-9]*)([A-B]*)` on tape; try year+tape+side, then year+tape, then year, else id 1.
- [ ] **Step 2: Run, expect FAIL. Step 3: Implement** by porting `index.html.erb`, `year.html.erb`, `_recording_list`, `_leftnav` verbatim. **Step 4: Run, expect PASS.**
- [ ] **Step 5: Commit** `git commit -m "feat(web): recording index, year and find pages"`

---

### Task 5: Recording show page

**Files:**
- Create: `web/orchive/templates/recordings/show.html` and the partials `_annotation_table, _visualizations_form, _predictions_form, _catalog, _comment_view, _labbook_page_view, _incidences, _download_annotations, _user_annotations_form, _user_login_info, _set_labbook_page, _set_recording_time, _set_start_time, _audio_js` (`.html`); `web/tests/test_show.py`
- Modify: `web/orchive/recordings.py`

**Interfaces:**
- Consumes: `year_tape_side`, `current_user_id`, the contract's `## FlashVars` (Task 1)
- Produces:
  - `GET /recordings/show/<int:id>` (404 if missing)
  - `POST /recordings/upload_comments/<int:id>` (inserts `recording_comments` as the current user; redirects back)
  - `GET|POST /recordings/edit_time/<int:id>` (port of legacy: records a `recording_start_times` row, updates `recordings.start_time`, redirects to show)
  - `orchive.recordings.flashvars(rec, user_id: int) -> str`

- [ ] **Step 1: Write failing tests**:

```python
def test_flashvars_match_legacy(app):
    fv = flashvars(rec_269, user_id=1)
    assert fv.startswith("recording_url=/assets/recordings/1985/001A&prediction_url=&visualization_url=/assets/visualizations/1985/001A/spectrogram&recording_id=269&")
    assert "&user_id=1&annotation_user_id=1&mediaserver_url=&mediaserver_active=0" in fv

def test_show_embeds_original_swf_800x243(client):
    html = client.get("/recordings/show/269").get_data(as_text=True)
    assert 'src="/orcaannotator.swf"' in html and 'width="800"' in html and 'height="243"' in html

def test_show_renders_without_audio(client):          # Review Focus 1
    assert client.get("/recordings/show/270").status_code == 200   # no assets on disk in tests

def test_gap_id_is_404(client):                       # Review Focus 4 (271 is the gap)
    assert client.get("/recordings/show/271").status_code == 404

def test_upload_comment_saved_as_current_user(client, db_path): ...
def test_edit_time_sets_start_time(client, db_path): ...
```

  FlashVars param order and content are copied from `app/views/recordings/show.html.erb:89`. The start_* values are empty when `start_time` is NULL (legacy model behaviour). `mediaserver_url=` is empty and `mediaserver_active=0`.
- [ ] **Step 2: Run, expect FAIL. Step 3: Implement** by porting `show.html.erb` and each partial line by line from the legacy views. Data each needs: `calls` grouped by `call_types`, the recording's labbook pages, incidences by `start_time` date, comments, and the distinct annotators for `_user_annotations_form`. JS that the partials call into the SWF (`visualizationChange` etc.) is kept verbatim. **Step 4: Run, expect PASS.**
- [ ] **Step 5: Commit** `git commit -m "feat(web): recording show page with legacy FlashVars"`

---

### Task 6: Annotation and prediction text endpoints

**Files:**
- Create: `web/orchive/annotations.py` (Blueprint), `web/tests/test_annotations.py`
- Modify: `web/orchive/app.py`

**Interfaces:**
- Consumes: the contract's `## Annotation text format`, `## Prediction text format`, `## Save request` (Task 1)
- Produces:
  - `annotation_line(row) -> str`: `f"{id},{start_time_ms},{end_time_ms},{label}"`
  - `parse_update_body(raw: bytes) -> tuple[int, list[str]]`
  - `apply_update(conn, recording_id: int, lines: list[str], user_id: int) -> list[str]` (error strings)
  - routes:
    - `GET /recordings/annotations/<int:id>?user_id=N` → `text/plain`, lines for that user. This lets the SWF show other users' layers read-only.
    - `GET /predictions/show/<int:id>` → that prediction's `data` text
    - `POST /annotations/update` → errors joined, then the refreshed lines for the current user

- [ ] **Step 1: Write failing tests**:

```python
def test_get_annotations_for_user(client): ...          # only user_id's rows, legacy line format
def test_create_with_id_zero(client): ...               # "0,100,200,S1" creates a row owned by current user
def test_update_existing(client): ...
def test_empty_label_deletes_and_keeps_processing(client):
    # "5,0,0,\n0,300,400,S2" → row 5 deleted AND S2 created (legacy `break` bug fixed)
def test_cannot_touch_other_users_annotation(client): ... # id owned by user 2 → unchanged, error line returned
def test_duplicate_is_skipped(client): ...
def test_raw_body_ampersand_and_plus(client):            # Review Focus 2
    body = b"recording_id=269&annotations=0,1,2,N4 & echo\n0,3,4,a+b\r\n"
    client.post("/annotations/update", data=body, content_type="application/x-www-form-urlencoded")
    assert labels(269) >= {"N4 & echo", "a b"}
def test_comma_in_label_stored_as_semicolon(client): ... # "0,1,2,S1,x" → label "S1;x"
def test_response_is_refreshed_list(client): ...
```

- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.** Read the body with `request.get_data()` and never `request.form`. Take `recording_id` from the prefix, and the payload is everything after the first `annotations=`, decoded with `unquote_plus`. If the contract shows the SWF also sends `user_id`/`annotation_user_id`, parse them but ignore them for ownership: `CURRENT_USER_ID` always wins.
- [ ] **Step 4: Run, expect PASS. Step 5: Commit** `git commit -m "feat(web): annotation/prediction text endpoints with legacy save semantics"`

---

### Task 7: Asset serving with HTTP Range

**Files:**
- Create: `web/orchive/assets.py`, `web/tests/test_assets.py`
- Modify: `web/orchive/app.py`

**Interfaces:**
- Produces: `GET /assets/<path:p>`, served from `ASSETS_DIR`. It blocks path traversal (no `..` and nothing that resolves outside the dir) and supports conditional requests and Range. Use Flask `send_file(..., conditional=True)`, which implements Range. The tests prove it.

- [ ] **Step 1: Write failing tests** (Review Focus 3), against a 1000-byte file in a tmp `ASSETS_DIR`:

```python
def test_range_open_ended(client):  r = get("bytes=900-");   assert r.status_code == 206 and r.headers["Content-Range"] == "bytes 900-999/1000"
def test_range_closed(client):      r = get("bytes=0-99");   assert r.status_code == 206 and len(r.data) == 100
def test_range_unsatisfiable(client): assert get("bytes=5000-").status_code == 416
def test_traversal_blocked(client): assert client.get("/assets/../orchive.db").status_code == 404
def test_missing_is_404(client):    assert client.get("/assets/recordings/1985/001B/audio.mp3").status_code == 404
```

- [ ] **Step 2: FAIL → Step 3: implement → Step 4: PASS → Step 5: Commit** `git commit -m "feat(web): /assets with range requests"`

---

### Task 8: Asset generator (`make_assets.py`)

**Files:**
- Create: `web/scripts/make_assets.py`, `web/orchive/assetgen.py` (pure functions, testable), `web/tests/test_assetgen.py`

**Interfaces:**
- Consumes: the contract's `## index.xml`, `## index.txt`, `## globalview.jpg` (Task 1); `orchive.db.connect`
- Produces:
  - `discover_audio(roots: list[Path]) -> dict[str, Path]`: keys are `"1985_001A"` (the recording `name`). It recognises `<root>/<year>/<tape><side>.wav`, `<root>/<year>_<tape><side>.{wav,mp3}`, `<root>/mp3*/<year>/<tape><side>.mp3` and `<root>/mp3*/<year>/<year>_<tape><side>.mp3`. It prefers wav (better spectrograms) for tiles and mp3 for `audio.mp3` when both exist.
  - `tile_plan(length_ms: int, max_zoom: int) -> list[tuple[int, int, float, float]]` → `(zoom, index, start_ms, end_ms)`, with `3**zoom` tiles at each zoom.
  - `index_xml(length_ms: int, max_zoom: int) -> str` (exact structure from the contract)
  - `index_txt(entries: list[tuple[int, int, str]]) -> str` (`zoom,index,url` lines)
  - `render_tile(samples: np.ndarray, sr: int, kind: Literal["waveform","spectrogram"], width: int, height: int) -> PIL.Image`
  - `build_recording(name: str, audio: Path, assets_dir: Path, conn) -> None`. It writes `recordings/<y>/<ts>/{audio.mp3,index.xml,globalview.jpg}` and `visualizations/<y>/<ts>/{waveform,spectrogram}/{index.txt,<zoom>_<index>.jpg}`. It upserts two `visualizations` rows (`Waveform`, `Spectrogram`, `file_path=/assets/visualizations/<y>/<ts>/<kind>`) and sets `recordings.length_ms` from the real duration.
  - CLI `uv run scripts/make_assets.py [--roots ~/dev/orchive ../public/sample_audio] [--only 1985_001A]`

- [ ] **Step 1: Write failing tests**:

```python
def test_tile_plan_counts():  assert [sum(1 for t in tile_plan(90_000, 3) if t[0]==z) for z in range(4)] == [1,3,9,27]
def test_tile_plan_covers_length(): assert tile_plan(90_000, 2)[-1][3] == 90_000
def test_index_xml_roundtrip(): assert parsed(index_xml(2878920, 4)) == {"length": "2878920", "max_zoom": "4"}
def test_index_txt_format(): assert index_txt([(0,0,"/a/0_0.jpg")]) == "0,0,/a/0_0.jpg\n"
def test_discover_audio(tmp_path): ...   # builds the four layouts above, asserts keys
def test_build_small_wav(tmp_path, db_path):   # 10 s synthetic 440 Hz wav
    build_recording("1985_001A", wav, tmp_path, connect(db_path))
    assert (tmp_path/"recordings/1985/001A/audio.mp3").exists()
    assert Image.open(tmp_path/"visualizations/1985/001A/spectrogram/0_0.jpg").size == (TILE_W, TILE_H)
```

  `TILE_W`/`TILE_H`, the globalview size, and the default `max_zoom` are module constants taken from the contract (tile width 2400 is expected).
- [ ] **Step 2: FAIL → Step 3: implement.**
  - Decode with ffmpeg to mono float32 PCM via a pipe. Process in chunks per tile so a 485 MB wav never loads whole.
  - Spectrogram: STFT with Hann window, log-magnitude, a colormap and FFT size tuned to visually match `public/sample_audio/orca-original-spectrogram.jpg`, with low frequencies at the bottom.
  - Waveform: match `orca-original-waveform.jpg`.
  - Encode mp3 with `ffmpeg -b:a 128k`, or copy when the source is an mp3.
- [ ] **Step 4: PASS.**
- [ ] **Step 5: Real run** `uv run scripts/make_assets.py`. Expected: assets built for 1985_001A, 1985_001B and 2005_449A (whichever exist), plus sample_audio if it maps to a recording, else skipped with a note. The JPGs open, and a visual check against the sample JPGs is done side by side.
- [ ] **Step 6: Commit** `git commit -m "feat(web): generate annotator assets from audio"`

---

### Task 9: Ruffle and the annotator go/no-go

**Files:**
- Create: `web/orchive/static_extra/ruffle/` (self-hosted Ruffle web build, served at `/ruffle/`), `web/scripts/annotator_check.py` (Playwright), `docs/annotator-go-no-go.md`
- Modify: `web/orchive/templates/layouts/_xhtml_header.html` (one `<script src="/ruffle/ruffle.js"></script>` line, the only deliberate markup addition), `web/orchive/app.py` (route for `/ruffle/<path>`)

**Interfaces:**
- Consumes: everything above; the contract's `## ExternalInterface`

- [ ] **Step 1: Vendor Ruffle.** Get the latest `selfhosted` zip from https://github.com/ruffle-rs/ruffle/releases and unpack it into `static_extra/ruffle/`. Record the version in `static_extra/ruffle/VERSION`. Configure `window.RufflePlayer.config = {autoplay: "on", unmuteOverlay: "hidden", allowScriptAccess: true}` so the legacy `<object>/<embed>` gets polyfilled and ExternalInterface works.
- [ ] **Step 2: Go/no-go on 1985_001A.** Run the server and `uv run scripts/annotator_check.py 269`, which screenshots `/recordings/show/269` at each step into `$SCRATCH/annotator/`. Check each item:
  - (a) the annotator draws, with the controls and the `/src/library` buttons
  - (b) spectrogram tiles appear at zoom 0 and after zooming
  - (c) play makes audio advance (playhead moves)
  - (d) drag-creating an annotation and saving POSTs `/annotations/update` and the row appears in SQLite
  - (e) edit and delete round-trip
  - (f) the page's visualization switch calls `visualizationChange` and the waveform appears
  - (g) the user picker shows another user's annotations read-only
- [ ] **Step 3: Write `docs/annotator-go-no-go.md`.** Give each item (a)–(g) PASS or FAIL with a screenshot reference, the Ruffle version, and any workaround used. Server-side workarounds are allowed, such as adjusting response formats or headers. Modifying the SWF is not.
- [ ] **Step 4: Gate.** If any of (a)–(e) FAIL, **stop and report to sness**: phase 2 (a JS/canvas rewrite from the decompile) needs its own design. Failures in (f)/(g) are noted and execution continues.
- [ ] **Step 5: Commit** `git commit -m "feat(web): run original annotator under self-hosted Ruffle; go/no-go report"`

---

### Task 10: Main pages and the orchive page

**Files:**
- Create: `web/orchive/main.py` (Blueprint), `web/orchive/templates/main/{index,about,tour,people,press,contact,player,orchive}.html`, `web/orchive/templates/orchive/index.html`, `web/tests/test_main.py`

**Interfaces:**
- Produces: `GET /` (= `main/index`), `GET /main/<page>` for the pages listed, `GET /orchive/index[/<id>]` (default: the first recording with assets, since legacy id 1 is not in the 2019 dump)

- [ ] **Step 1: Failing tests**, one per page: status 200 and the page's own distinctive heading text from the legacy template. Also `/main/nope` → 404.
- [ ] **Step 2: FAIL → Step 3: port verbatim.** Rails `.rhtml` and `.html.erb` are treated the same. Skip `#about.rhtml#` and `save`. SWFs (`fftplay.swf`, `demosimplefftplay.swf`) are embedded unchanged and Ruffle handles them, best effort. Dead external links stay as they are. → **Step 4: PASS → Step 5: Commit** `git commit -m "feat(web): main site pages"`

---

### Task 11: Look-alike pass

**Files:**
- Create: `web/scripts/screenshots.py` (Playwright: full-page PNGs of a fixed URL list), `docs/look-alike.md`
- Modify: templates only where a difference is found

- [ ] **Step 1: Gather references into `$SCRATCH/refs/`.**
  - Run `pdfimages -png` and `pdftoppm -r 110` on the pages of `~/github/sness23/orchiver/Ness_Steven_PhD_2013.pdf` that show Orchive or the annotator. Find them with `pdftotext` and a grep for "Orchive", "annotator" and "Figure".
  - Fetch Wayback Machine captures of the old public site. Find the domain from `config/environment.rb` (`orchive.sness.org`) and query the Wayback CDX API for `orchive.sness.org/*` and `orchive.cs.uvic.ca/*`. Save the HTML and take screenshots of 2009–2013 captures.
- [ ] **Step 2: Screenshot the new app** at 1280 px width for `/`, `/recordings/index`, `/recordings/year/1985`, `/recordings/show/269`, `/main/about`, `/main/tour`.
- [ ] **Step 3: Compare side by side.** For Wayback pages, also diff the archived HTML against ours (normalize whitespace, strip the Wayback toolbar). Fix markup differences in templates.
- [ ] **Step 4: Write `docs/look-alike.md`**, a table: page | reference used | remaining differences | reason (e.g. "dead technology", "data differs").
- [ ] **Step 5: Commit** `git commit -m "fix(web): look-alike pass against thesis figures and archived pages"`

---

### Task 12: Docs

**Files:**
- Modify: `CLAUDE.md` (repo root): add a "Revived app (`web/`)" section with the run commands from the spec's **Run** block, the data and asset locations, and the go/no-go outcome.

- [ ] **Step 1:** Edit. **Step 2:** `cd web && uv run pytest -q`. Expected: all pass. **Step 3: Commit** `git commit -m "docs: how to run the revived Orchive 1.0"`

---

Not in this plan (spec: later/optional): `labbooks/*`, `calls/*`, `annotations/*` list pages; the phase‑2 JS annotator.
