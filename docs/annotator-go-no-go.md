# Annotator go/no-go: original `orcaannotator.swf` under Ruffle

- **Date:** 2026-12-20
- **Ruffle:** v0.8.0, self-hosted web build (`web/orchive/static_extra/ruffle`, fetched by `web/scripts/fetch_ruffle.sh`)
- **SWF:** `public/orcaannotator.swf`, unmodified
- **Recording:** 22339 (2005_449A), which has sness's 69 annotations and 7 other annotators
- **How:** `web/scripts/annotator_check.py` (Playwright + headless Chromium), run against a second server pointed at a **copy** of the DB. It passed 7/7 on two consecutive runs.

## Verdict: GO

| # | Check | Result | Evidence |
|---|---|---|---|
| a | Annotator draws, with controls and `/src/library` buttons | PASS | `annotator-go-no-go/a-loaded.png` |
| b | Spectrogram tiles load at zoom 0..4 while zooming out and in | PASS: levels 1–4 fetched | `annotator-go-no-go/b-zoomed-in.png` |
| c | Play advances the playhead and time indicator | PASS: `audio.mp3` 200, time changed | — |
| d | Ctrl-drag + label + save POSTs `/annotations/update`, and the row lands in SQLite | PASS | `annotator-go-no-go/d-created.png` |
| e | Editing the label (click, type, Enter) and deleting it (empty the label, Backspace) round-trip | PASS | `annotator-go-no-go/e-edited.png` |
| f | `visualizationChange(...)` switches to the waveform tiles | PASS | `annotator-go-no-go/f-waveform.png` |
| g | `userAnnotationChange(17)` shows another user's layer read-only; edits are blocked | PASS | `annotator-go-no-go/g-other-user.png` |

## Workarounds used

None of these touch the SWF.

- **`window.movie` shim**, in `layouts/_xhtml_header.html`. Legacy page JS finds the player with `window.movie || document.movie`. Ruffle replaces `<embed name="movie">` with `<ruffle-embed>`, which named document access doesn't reach, so a getter points `window.movie` at it.
- **Ruffle config:** `allowScriptAccess: true` (needed for ExternalInterface), `autoplay: "on"`, `splashScreen: false`, `unmuteOverlay: "hidden"`.

## Notes

These are things to know when using the annotator, not failures.

- The legacy show page has **no visualization picker**: `_visualizations_form` was never rendered there. It opens on the spectrogram. Switching to the waveform is only possible from JS, e.g. `window.movie.visualizationChange('/assets/visualizations/2005/449A/waveform')`.
- **Annotation labels are drawn over the toolbar strip**, which is original SWF behaviour. A label can sit on top of a button. The keyboard works regardless: ←/→ seek (Shift for 10 s), ↑/↓ zoom out/in, Space play/pause, Ctrl+S save, Enter save.
- **Creating an annotation:** Ctrl+drag across the spectrogram, then type the label (or click a call in the catalog, which calls `enterAnnotation`). Enter or Ctrl+S saves.
- **Deleting an annotation:** click its label, backspace until it's empty, then press Backspace once more.
- **Keyboard shortcuts need focus:** the player only receives keys after you click inside it.
- **Headless test browser only:** headless Chromium (no GPU) shows a Ruffle "hardware acceleration is disabled" banner, which the check script closes. A normal desktop Chrome or Firefox doesn't show it.

## Re-check after the final review (2026-12-20)

Re-run after the Origin check was added to POSTs: 7/7 on two consecutive runs, and no 403s from Ruffle's saves. Two notes for re-running:

- Check (g) needs another user's annotation on the recording. Recording 269 has none in the real DB, so seed one into the **copy** first: `INSERT INTO annotations (recording_id,user_id,start_time_ms,end_time_ms,label) VALUES (269,17,60000,64000,'N4')`.
- Check (e) used to click a fixed spot (y=45). The annotator stacks labels at varying heights, so it now finds the new label's white box in the stage screenshot (`find_label_y`).
