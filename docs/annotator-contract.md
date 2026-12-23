# orcaannotator.swf wire contract

This is derived from a JPEXS FFDec 26.6.0 decompile of `public/orcaannotator.swf` (2026-12-20). Where it differs from the older Haxe source in `public/src/`, the SWF wins. Stage: 800×243.

## FlashVars

The SWF reads `recording_url`, `annotation_url` (unused), `prediction_url`, `visualization_url`, `recording_id`, `start_year`, `start_month`, `start_day`, `start_hour`, `start_minute`, `user_id`, `annotation_user_id`, `mediaserver_url`, and `mediaserver_active`.

- If `recording_url` is absent, it falls back to hardcoded debug URLs (2005/449A).
- The `start_*` values feed the wall-clock `TimeIndicator`. `Std.parseInt("")` gives null, which is fine.
- **Editing is unlocked only when `user_id == annotation_user_id`** (`GlobalSettings.getLocked()` / `sameAnnotatorUser()`). Otherwise annotations are read-only and save is a no-op.
- If `mediaserver_active == 1`, image and audio URLs are prefixed with `mediaserver_url`. We always pass `mediaserver_url=` and `mediaserver_active=0`.

## Requests

| When | Method | URL |
|---|---|---|
| startup | GET | `{recording_url}/index.xml` |
| startup | GET | `{recording_url}/audio.mp3` (flash `Sound`, progressive; seeking needs Range) |
| startup | GET | `{recording_url}/globalview.jpg` |
| startup | GET | `/src/library/slider.png` and other `/src/library/*.png` button images |
| startup, and after `visualizationChange` | GET | `{visualization_url}/index.txt` |
| per visible tile | GET | each URL from `index.txt`, used as-is (absolute path); `LoaderContext.checkPolicyFile = true` |
| startup, and after `userAnnotationChange` | GET | `/recordings/annotations/{recording_id}?user_id={annotation_user_id}` |
| if `prediction_url != ""`, and after `predictionChange` | GET | `/predictions/show/{prediction_url}.txt`, where `prediction_url` is a prediction id |
| save button, Ctrl-save, or deleting an annotation | POST | `/annotations/update` |

## index.xml

The SWF reads `xml.children().children()[0]` as the length in ms and `[1]` as max_zoom. One wrapper element under the root:

```xml
<orchive><recording><length>2878920</length><max_zoom>4</max_zoom></recording></orchive>
```

`max_zoom` defaults to 4 if it is not loaded.

## index.txt

- Lines are `zoom,index,url`. Lines starting with `#` are ignored, as are blank or unparseable lines.
- Zoom levels run 0–5 (arrays are sized for 6). Level `z` has `3**z` tiles, each covering `length/3**z` ms.
- Tiles are drawn at native size and **only scaled in X** (`content.scaleX = zoom_value`). So a tile is **2400 px wide × 150 px tall**, which is the annotator's height: `new Annotator(0, 30, 800, 150, …)`.
- Any format Flash `Loader` accepts (JPEG/PNG/GIF) works. We use JPEG.

## globalview.jpg

Drawn at native size inside `ProgressBar(0, 200, 600, 40)`, with no scaling. So it is **600 × 40 px**, a whole-recording overview.

## Annotation text format

`id,start_ms,end_ms,label`, one per line, split on `,`. Only fields 0–3 are used, so a label must not contain `,`. Lines starting with `#` are skipped. **A response starting with `e` is treated as an error**: the SWF clears its list and logs the error.

## Prediction text format

`id,start_ms,end_ms,label,confidence,color`. `color` is an int (e.g. `0xRRGGBB` as decimal); `confidence` is a float.

## Save request

The body is a raw string, **not URL-encoded**, sent as `application/x-www-form-urlencoded`:

```
recording_id=<id>&user_id=<uid>&annotation_user_id=<auid>&annotations=<line>\n<line>\n...
```

- Each line is `Annotation.to_string()`, which is `id,int(start),int(end),name`. New annotations have id `0`.
- The SWF only sends this when `user_id == annotation_user_id`.
- The **response replaces the SWF's annotation list**: it re-parses the response text as the annotation format. So the response must be the refreshed list, and must not start with `e` unless there is an error.
- **Delete:** pressing backspace on an annotation whose name is already empty dispatches delete. The handler **saves first, with the annotation still in the list and an empty name** (line `id,s,e,`), then removes it locally. So "empty label ⇒ delete" is the only delete signal. Lines after it must still be processed.

## ExternalInterface

Callbacks the SWF registers, which page JS calls on the `<embed name="orcaannotator">` element:

- `visualizationChange(url)` sets `visualization_url` and reloads tiles
- `userAnnotationChange(userId)` sets `annotation_user_id` and reloads annotations, re-evaluating the lock
- `predictionChange(predictionId)` loads `/predictions/show/{id}.txt`
- `enterAnnotation(label)` labels the current selection (creates an annotation from the grey dragger)

JS the SWF calls: `loadDtw("s=<ms>&e=<ms>")` after `enterAnnotation` creates an annotation. The page must define `loadDtw` (a no-op is fine).

## Error/empty behaviour

- A missing `index.xml` means length stays at the FlashVars default of 2878920 ms and max_zoom at 4.
- A missing `index.txt` or missing tiles leave a blank grey well.
- A missing `audio.mp3` means play does nothing.
- None of these crash the SWF; the controls still draw.
