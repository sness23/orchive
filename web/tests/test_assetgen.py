import subprocess
import xml.etree.ElementTree as ET

import numpy as np
import pytest
from PIL import Image

from orchive.assetgen import (GLOBAL_H, GLOBAL_W, TILE_H, TILE_W, build_recording, discover_audio,
                              index_txt, index_xml, render_tile, tile_plan)
from orchive.db import connect


def test_contract_constants():
    assert (TILE_W, TILE_H, GLOBAL_W, GLOBAL_H) == (2400, 150, 600, 40)


def test_tile_plan_counts():
    assert [sum(1 for t in tile_plan(90_000, 3) if t[0] == z) for z in range(4)] == [1, 3, 9, 27]


def test_tile_plan_covers_length():
    plan = tile_plan(90_000, 2)
    assert plan[-1][3] == 90_000 and plan[0][2] == 0


def test_index_xml_roundtrip():
    root = ET.fromstring(index_xml(2878920, 4))
    rec = list(root)[0]
    assert [c.tag for c in rec] == ["length", "max_zoom"] and [c.text for c in rec] == ["2878920", "4"]


def test_index_txt_format():
    assert index_txt([(0, 0, "/a/0_0.jpg")]) == "0,0,/a/0_0.jpg\n"


def test_discover_audio(tmp_path):
    (tmp_path / "1985").mkdir()
    (tmp_path / "1985" / "001A.wav").write_bytes(b"")
    (tmp_path / "1985_001B.wav").write_bytes(b"")
    (tmp_path / "1985_001B.mp3").write_bytes(b"")
    (tmp_path / "mp3" / "1985").mkdir(parents=True)
    (tmp_path / "mp3" / "1985" / "001A.mp3").write_bytes(b"")
    (tmp_path / "mp3-128kbs" / "1985").mkdir(parents=True)
    (tmp_path / "mp3-128kbs" / "1985" / "1985_002A.mp3").write_bytes(b"")
    (tmp_path / "orcaLong.wav").write_bytes(b"")
    found = discover_audio([tmp_path])
    assert set(found) == {"1985_001A", "1985_001B", "1985_002A"}
    assert found["1985_001A"].wav.name == "001A.wav" and found["1985_001A"].mp3.name == "001A.mp3"
    assert found["1985_002A"].wav is None and found["1985_002A"].best.name == "1985_002A.mp3"


def test_render_tile_shapes_and_styles():
    rng = np.random.default_rng(0)
    cols = rng.random((TILE_W, 2)).astype(np.float32) * 2 - 1
    w = render_tile(np.sort(cols, axis=1), "waveform")
    assert w.size == (TILE_W, TILE_H) and w.getpixel((0, 0)) == (192, 192, 192)
    s = render_tile(rng.random((TILE_W, TILE_H)).astype(np.uint8) * 255, "spectrogram")
    assert s.size == (TILE_W, TILE_H) and s.mode == "L"


@pytest.fixture
def wav(tmp_path):
    p = tmp_path / "tone.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=10",
                    "-ar", "44100", "-ac", "2", str(p)], check=True)
    return p


def test_build_small_wav(tmp_path, db_path, wav):
    from orchive.assetgen import AudioSources
    out = tmp_path / "assets"
    build_recording("1985_001A", AudioSources(wav=wav, mp3=None), out, connect(db_path), max_zoom=2)
    rec = out / "recordings/1985/001A"
    assert (rec / "audio.mp3").stat().st_size > 1000
    assert Image.open(rec / "globalview.jpg").size == (GLOBAL_W, GLOBAL_H)
    assert ET.fromstring((rec / "index.xml").read_text())[0][0].text == "10000"
    for kind in ("spectrogram", "waveform"):
        d = out / f"visualizations/1985/001A/{kind}"
        lines = (d / "index.txt").read_text().splitlines()
        assert len(lines) == 1 + 3 + 9
        assert lines[0] == f"0,0,/assets/visualizations/1985/001A/{kind}/0_0.jpg"
        assert Image.open(d / "2_8.jpg").size == (TILE_W, TILE_H)
    conn = connect(db_path)
    assert conn.execute("select length_ms from recordings where id=269").fetchone()[0] == 10000
    vis = conn.execute("select name, file_path from visualizations where recording_id=269 order by id").fetchall()
    assert [tuple(v) for v in vis] == [("Waveform", "/assets/visualizations/1985/001A/waveform"),
                                       ("Spectrogram", "/assets/visualizations/1985/001A/spectrogram")]


def test_spectrogram_shows_tone_band(tmp_path, db_path, wav):
    from orchive.assetgen import AudioSources
    out = tmp_path / "assets"
    build_recording("1985_001A", AudioSources(wav=wav, mp3=None), out, connect(db_path), max_zoom=0)
    a = np.asarray(Image.open(out / "visualizations/1985/001A/spectrogram/0_0.jpg"), dtype=float)
    row_means = a[:, 100:2300].mean(axis=1)
    darkest = int(row_means.argmin())
    expected = TILE_H - 1 - int(440 / 11025 * TILE_H)     # low freqs at the bottom
    assert abs(darkest - expected) <= 2


def test_rebuild_is_idempotent_for_visualization_rows(tmp_path, db_path, wav):
    from orchive.assetgen import AudioSources
    for _ in range(2):
        build_recording("1985_001A", AudioSources(wav=wav, mp3=None), tmp_path / "a", connect(db_path), max_zoom=0)
    assert connect(db_path).execute("select count(*) from visualizations where recording_id=269").fetchone()[0] == 2
