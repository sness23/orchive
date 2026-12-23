"""Go/no-go check of the original orcaannotator.swf running under Ruffle.

Run it against a server that uses a COPY of the database: it creates, edits and deletes annotations.

usage: uv run scripts/annotator_check.py BASE_URL RECORDING_ID DB_COPY OUT_DIR
(check g needs another user's annotation on RECORDING_ID; see docs/annotator-go-no-go.md)
"""
import sqlite3
import sys
import time
from pathlib import Path

from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright

base, rid, db_path, out = sys.argv[1], int(sys.argv[2]), sys.argv[3], Path(sys.argv[4])
out.mkdir(parents=True, exist_ok=True)
results: dict[str, str] = {}


def db_rows(label_like="%"):
    with sqlite3.connect(db_path) as c:
        return c.execute("SELECT id, start_time_ms, end_time_ms, label FROM annotations "
                         "WHERE recording_id=? AND user_id=1 AND label LIKE ? ORDER BY id", (rid, label_like)).fetchall()


def record(key, ok, note):
    results[key] = ("PASS" if ok else "FAIL") + f" — {note}"
    print(key, results[key], flush=True)


def find_label_y(stage, x0=305, x1=415):
    """The SWF stacks labels at varying heights: find the new label's white text box between the
    selection's ends (pure white never occurs in the grey spectrogram). Falls back to y=45."""
    rows = [y for y in range(25, 185)
            if sum(stage.getpixel((x, y)) == (255, 255, 255) for x in range(x0, x1)) >= 30]
    return rows[len(rows) // 2] if rows else 45


with sync_playwright() as p:
    b = p.chromium.launch(args=["--autoplay-policy=no-user-gesture-required", "--use-angle=swiftshader",
                                 "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
    pg = b.new_page(viewport={"width": 1280, "height": 1100})
    reqs: list[tuple[str, str, int]] = []
    pg.on("response", lambda r: reqs.append((r.request.method, r.url.split("5056")[-1].split("5055")[-1], r.status)))

    def since(n, frag):
        return [r for r in reqs[n:] if frag in r[1]]

    pg.goto(f"{base}/recordings/show/{rid}")
    pg.wait_for_selector("ruffle-embed")
    time.sleep(8)
    box = pg.locator("ruffle-embed").bounding_box()
    sx = lambda x: box["x"] + x            # noqa: E731  stage -> page coords
    sy = lambda y: box["y"] + y            # noqa: E731
    # Headless Chrome has no GPU, so Ruffle shows a "hardware acceleration is disabled" banner over
    # the top of the stage that eats clicks. Close it with its x button (a real Chrome doesn't show it).
    pg.mouse.click(sx(755), sy(21))
    time.sleep(1)

    def shot(name, region=None):
        path = out / f"{name}.png"
        clip = {"x": box["x"], "y": box["y"], "width": 800, "height": 243}
        if region:
            clip = {"x": sx(region[0]), "y": sy(region[1]), "width": region[2], "height": region[3]}
        pg.screenshot(path=str(path), clip=clip)
        return Image.open(path).convert("RGB")

    a = shot("a-loaded")
    lib = [r for r in reqs if r[1].startswith("/src/library/") and r[2] == 200]
    record("a", len(lib) >= 2 and a.getbbox() is not None, f"annotator drawn; {len(lib)} /src/library images loaded")

    t0 = shot("c-time-before", (600, 215, 200, 28))
    pg.mouse.click(sx(230), sy(16))        # play
    time.sleep(4)
    t1 = shot("c-time-after", (600, 215, 200, 28))
    pg.mouse.click(sx(230), sy(16))        # pause
    audio = [r for r in reqs if r[1].endswith("/audio.mp3")]
    record("c", ImageChops.difference(t0, t1).getbbox() is not None,
           f"time indicator changed while playing; audio.mp3 responses {[r[2] for r in audio]}")

    before = len(db_rows())
    n = len(reqs)
    pg.keyboard.down("Control")
    pg.mouse.move(sx(300), sy(100))
    pg.mouse.down()
    pg.mouse.move(sx(360), sy(100), steps=8)
    pg.mouse.move(sx(420), sy(100), steps=8)
    pg.mouse.up()
    pg.keyboard.up("Control")
    time.sleep(0.5)
    pg.evaluate("window.movie.enterAnnotation('ZZcheck')")
    time.sleep(0.5)
    pg.mouse.click(sx(720), sy(16))        # empty toolbar spot: gives the stage keyboard focus
    pg.keyboard.press("Control+s")
    time.sleep(2)
    created = shot("d-created")
    posts = since(n, "/annotations/update")
    made = db_rows("ZZcheck")
    record("d", len(made) == 1 and len(db_rows()) == before + 1,
           f"POST /annotations/update x{len(posts)}; new row {made}")

    edited_ok = deleted_ok = False
    if made:
        ann_id = made[0][0]
        label_y = find_label_y(created)
        # Edit the way a user does: click the label's text box, type, press Enter (Enter saves).
        pg.mouse.click(sx(360), sy(label_y))
        time.sleep(0.3)
        pg.keyboard.press("End")
        pg.keyboard.type("2")
        pg.keyboard.press("Enter")
        time.sleep(2)
        edited_ok = [r[3] for r in db_rows() if r[0] == ann_id] == ["ZZcheck2"]
        shot("e-edited")
        # Delete: empty the label, then one more Backspace dispatches DELETE (saved with an empty label).
        pg.mouse.click(sx(360), sy(label_y))
        time.sleep(0.3)
        pg.keyboard.press("End")
        for _ in range(len("ZZcheck2") + 1):
            pg.keyboard.press("Backspace")
            time.sleep(0.1)
        time.sleep(2)
        deleted_ok = not [r for r in db_rows() if r[0] == ann_id]
        shot("e-after-delete")
    record("e", edited_ok and deleted_ok,
           f"relabel persisted={edited_ok}; empty-label delete persisted={deleted_ok}")

    tiles0 = {r[1].rsplit('/', 1)[-1] for r in reqs if "/spectrogram/" in r[1] and r[1].endswith(".jpg") and r[2] == 200}
    n = len(reqs)
    # Annotation labels sit over the toolbar strip, so zoom with the SWF's keys (Up = out, Down = in)
    # after giving the stage focus with a click on an empty part of the spectrogram.
    pg.mouse.click(sx(20), sy(170))
    for _ in range(6):
        pg.keyboard.press("ArrowUp")
        time.sleep(0.4)
    time.sleep(2)
    shot("b-zoomed-out")
    for _ in range(9):
        pg.keyboard.press("ArrowDown")
        time.sleep(0.4)
    time.sleep(3)
    shot("b-zoomed-in")
    tiles1 = {r[1].rsplit('/', 1)[-1] for r in since(n, "/spectrogram/") if r[1].endswith(".jpg") and r[2] == 200}
    levels = sorted({t.split("_")[0] for t in tiles0 | tiles1})
    record("b", bool(tiles0) and len(levels) >= 3,
           f"tiles at load {sorted(tiles0)}; zoom levels fetched while zooming out/in: {levels}")

    n = len(reqs)
    rec_name = pg.evaluate("document.querySelector('input#year').value + '/' + document.querySelector('input#tape').value")
    pg.evaluate(f"window.movie.visualizationChange('/assets/visualizations/{rec_name}/waveform')")
    time.sleep(4)
    shot("f-waveform")
    wf = [r for r in since(n, "/waveform/") if r[2] == 200]
    record("f", any(r[1].endswith("index.txt") for r in wf) and any(r[1].endswith(".jpg") for r in wf),
           f"waveform index.txt + {sum(r[1].endswith('.jpg') for r in wf)} tiles after visualizationChange")

    with sqlite3.connect(db_path) as c:
        other = c.execute("SELECT user_id, count(*) FROM annotations WHERE recording_id=? AND user_id!=1 "
                          "GROUP BY user_id ORDER BY 2 DESC LIMIT 1", (rid,)).fetchone()
    if other:
        n = len(reqs)
        pg.evaluate(f"window.movie.userAnnotationChange('{other[0]}')")
        time.sleep(3)
        shot("g-other-user")
        got = since(n, f"/recordings/annotations/{rid}?user_id={other[0]}")
        before = len(db_rows())
        pg.keyboard.down("Control")
        pg.mouse.move(sx(500), sy(100))
        pg.mouse.down()
        pg.mouse.move(sx(560), sy(100), steps=8)
        pg.mouse.up()
        pg.keyboard.up("Control")
        pg.evaluate("window.movie.enterAnnotation('ZZlocked')")
        pg.keyboard.press("Control+s")
        time.sleep(2)
        record("g", bool(got) and len(db_rows()) == before and not db_rows("ZZlocked"),
               f"loaded user {other[0]}'s {other[1]} annotations; edit attempt blocked")
    else:
        record("g", False, "no other annotator on this recording")

    pg.screenshot(path=str(out / "full-page.png"), full_page=True)
    b.close()

print("\nSUMMARY")
for k, v in results.items():
    print(f"({k}) {v}")
