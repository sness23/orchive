"""Turn audio on disk into the asset tree orcaannotator.swf expects.

Layout (see docs/annotator-contract.md):
  recordings/<year>/<tape><side>/{audio.mp3, index.xml, globalview.jpg}
  visualizations/<year>/<tape><side>/{waveform,spectrogram}/{index.txt, <zoom>_<index>.jpg}
Zoom level z has 3**z tiles of TILE_W x TILE_H covering the whole recording.
"""
import datetime as dt
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

TILE_W, TILE_H = 2400, 150          # tiles are only scaled in X by the SWF
GLOBAL_W, GLOBAL_H = 600, 40        # ProgressBar(0, 200, 600, 40)
DEFAULT_MAX_ZOOM = 4                # GlobalSettings default
DECODE_SR = 22050
N_FFT = 1024
DB_RANGE = 60.0
BG_GREY = (192, 192, 192)           # sampled from public/sample_audio/orca-original-waveform.jpg
WAVE_BLUE = (100, 100, 220)
WHITE = (255, 255, 255)

_YTS = re.compile(r"^(\d{4})_(\d{1,4}[AB])$")
_TS = re.compile(r"^(\d{1,4}[AB])$")
_YEAR = re.compile(r"^\d{4}$")


@dataclass
class AudioSources:
    wav: Path | None
    mp3: Path | None

    @property
    def best(self) -> Path:
        return self.wav or self.mp3


def discover_audio(roots: list[Path], max_depth: int = 3) -> dict[str, AudioSources]:
    found: dict[str, AudioSources] = {}
    for root in roots:
        root = Path(root).expanduser()
        for dirpath, dirnames, filenames in os.walk(root):
            depth = len(Path(dirpath).relative_to(root).parts)
            if depth >= max_depth:
                dirnames[:] = []
            dirnames[:] = [d for d in dirnames if not d.startswith(".") and d not in ("venv", "node_modules")]
            for fn in filenames:
                p = Path(dirpath) / fn
                ext = p.suffix.lower()
                if ext not in (".wav", ".mp3"):
                    continue
                m = _YTS.match(p.stem)
                if m:
                    key = f"{m.group(1)}_{m.group(2)}"
                elif _TS.match(p.stem) and _YEAR.match(p.parent.name):
                    key = f"{p.parent.name}_{p.stem}"
                else:
                    continue
                src = found.setdefault(key, AudioSources(None, None))
                if ext == ".wav" and src.wav is None:
                    src.wav = p
                if ext == ".mp3" and src.mp3 is None:
                    src.mp3 = p
    return found


def tile_plan(length_ms: int, max_zoom: int) -> list[tuple[int, int, float, float]]:
    plan = []
    for z in range(max_zoom + 1):
        n = 3 ** z
        for i in range(n):
            plan.append((z, i, length_ms * i / n, length_ms * (i + 1) / n))
    return plan


def index_xml(length_ms: int, max_zoom: int) -> str:
    return (f"<orchive><recording><length>{length_ms}</length>"
            f"<max_zoom>{max_zoom}</max_zoom></recording></orchive>\n")


def index_txt(entries: list[tuple[int, int, str]]) -> str:
    return "".join(f"{z},{i},{url}\n" for z, i, url in entries)


def render_tile(data: np.ndarray, kind: str) -> Image.Image:
    """waveform: data (W, 2) of per-column (min, max) in [-1, 1] -> RGB.
    spectrogram: data (W, H) uint8 grey, column-major, row 0 = highest frequency -> L."""
    if kind == "spectrogram":
        return Image.fromarray(np.ascontiguousarray(data.T.astype(np.uint8)), "L")
    h = TILE_H
    lo = np.clip(data[:, 0], -1, 1)
    hi = np.clip(data[:, 1], -1, 1)
    ytop = np.floor((1 - hi) * 0.5 * (h - 1)).astype(int)
    ybot = np.ceil((1 - lo) * 0.5 * (h - 1)).astype(int)
    rows = np.arange(h)[:, None]
    mask = (rows >= ytop[None, :]) & (rows <= ybot[None, :])
    img = np.empty((h, data.shape[0], 3), np.uint8)
    img[:] = BG_GREY
    img[mask] = WAVE_BLUE
    return Image.fromarray(img, "RGB")


def _decode(path: Path) -> np.ndarray:
    out = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(DECODE_SR),
                          "-f", "s16le", "-"], check=True, capture_output=True).stdout
    return np.frombuffer(out, dtype=np.int16)


def _spectrogram_power(x: np.ndarray, n_cols: int, chunk: int = 4096) -> np.ndarray:
    """Mean power per (column, row) at n_cols columns; rows are TILE_H linear bands, row 0 = top."""
    n = len(x)
    half = N_FFT // 2
    padded = np.pad(x, (half, half))
    window = np.hanning(N_FFT).astype(np.float32)
    edges = np.linspace(0, N_FFT // 2 + 1, TILE_H + 1).astype(int)
    counts = np.diff(edges).astype(np.float32)
    out = np.empty((n_cols, TILE_H), np.float32)
    offsets = np.arange(N_FFT)
    for c0 in range(0, n_cols, chunk):
        cols = np.arange(c0, min(c0 + chunk, n_cols))
        centers = ((cols + 0.5) * n / n_cols).astype(np.int64)
        frames = padded[centers[:, None] + offsets[None, :]].astype(np.float32) / 32768.0
        power = np.abs(np.fft.rfft(frames * window, axis=1)) ** 2
        bands = np.add.reduceat(power, edges[:-1], axis=1) / counts
        out[cols] = bands[:, ::-1]
    return out


def _wave_minmax(x: np.ndarray, n_cols: int) -> np.ndarray:
    n = len(x)
    bounds = (np.arange(n_cols) * n / n_cols).astype(np.int64)
    bounds = np.minimum(bounds, n - 1)
    xf = x.astype(np.float32) / 32768.0
    mn = np.minimum.reduceat(xf, bounds)
    mx = np.maximum.reduceat(xf, bounds)
    return np.stack([mn, mx], axis=1)


def _downsample(power: np.ndarray, wave: np.ndarray):
    p = power.reshape(-1, 3, power.shape[1]).mean(axis=1)
    w = wave.reshape(-1, 3, 2)
    return p, np.stack([w[:, :, 0].min(axis=1), w[:, :, 1].max(axis=1)], axis=1)


def build_recording(name: str, audio: AudioSources, assets_dir: Path, conn,
                    max_zoom: int = DEFAULT_MAX_ZOOM) -> None:
    year, ts = name.split("_", 1)
    rec_dir = Path(assets_dir) / "recordings" / year / ts
    vis_url = f"/assets/visualizations/{year}/{ts}"
    vis_dir = Path(assets_dir) / "visualizations" / year / ts
    rec_dir.mkdir(parents=True, exist_ok=True)

    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(audio.best), "-ac", "1", "-ar", "44100",
                    "-b:a", "96k", str(rec_dir / "audio.mp3")], check=True)
    x = _decode(audio.best)
    length_ms = int(round(len(x) / DECODE_SR * 1000))
    (rec_dir / "index.xml").write_text(index_xml(length_ms, max_zoom))

    n_cols = TILE_W * 3 ** max_zoom
    power = _spectrogram_power(x, n_cols)
    wave = _wave_minmax(x, n_cols)
    db = 10 * np.log10(power + 1e-12)
    vmax = float(np.percentile(db, 99.5))
    vmin = vmax - DB_RANGE

    levels = {max_zoom: (power, wave)}
    for z in range(max_zoom - 1, -1, -1):
        levels[z] = _downsample(*levels[z + 1])

    entries = {"spectrogram": [], "waveform": []}
    for kind in entries:
        (vis_dir / kind).mkdir(parents=True, exist_ok=True)
    for z in range(max_zoom + 1):
        p, w = levels[z]
        grey = np.clip(255 * (vmax - 10 * np.log10(p + 1e-12)) / (vmax - vmin), 0, 255).astype(np.uint8)
        for i in range(3 ** z):
            sl = slice(i * TILE_W, (i + 1) * TILE_W)
            for kind, data in (("spectrogram", grey[sl]), ("waveform", w[sl])):
                fn = f"{z}_{i}.jpg"
                render_tile(data, kind).save(vis_dir / kind / fn, quality=85)
                entries[kind].append((z, i, f"{vis_url}/{kind}/{fn}"))
    for kind, e in entries.items():
        (vis_dir / kind / "index.txt").write_text(index_txt(e))

    g = levels[0][1].reshape(GLOBAL_W, -1, 2)
    gmm = np.stack([g[:, :, 0].min(axis=1), g[:, :, 1].max(axis=1)], axis=1)
    lo, hi = gmm[:, 0], gmm[:, 1]
    ytop = np.floor((1 - hi) * 0.5 * (GLOBAL_H - 1)).astype(int)
    ybot = np.ceil((1 - lo) * 0.5 * (GLOBAL_H - 1)).astype(int)
    rows = np.arange(GLOBAL_H)[:, None]
    img = np.empty((GLOBAL_H, GLOBAL_W, 3), np.uint8)
    img[:] = WHITE
    img[(rows >= ytop[None, :]) & (rows <= ybot[None, :])] = WAVE_BLUE
    Image.fromarray(img, "RGB").save(rec_dir / "globalview.jpg", quality=90)

    now = dt.datetime.now().isoformat(sep=" ", timespec="seconds")
    rid = conn.execute("SELECT id FROM recordings WHERE name=?", (name,)).fetchone()
    if rid is not None:
        rid = rid[0]
        conn.execute("UPDATE recordings SET length_ms=? WHERE id=?", (length_ms, rid))
        conn.execute("DELETE FROM visualizations WHERE recording_id=?", (rid,))
        for vname, kind in (("Waveform", "waveform"), ("Spectrogram", "spectrogram")):
            conn.execute("INSERT INTO visualizations (name, params, file_path, recording_id, created_at, updated_at) "
                         "VALUES (?, 'default', ?, ?, ?, ?)", (vname, f"{vis_url}/{kind}", rid, now, now))
        conn.commit()
