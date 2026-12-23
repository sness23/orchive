"""Generate annotator assets for every recording whose audio is on disk.

usage: uv run scripts/make_assets.py [--roots DIR ...] [--only NAME ...] [--max-zoom 4]
"""
import argparse
import time
from pathlib import Path

from orchive.assetgen import DEFAULT_MAX_ZOOM, build_recording, discover_audio
from orchive.db import connect

WEB = Path(__file__).resolve().parent.parent

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--roots", nargs="+", type=Path,
                    default=[Path("~/dev/orchive").expanduser(), WEB.parent / "public" / "sample_audio"])
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--max-zoom", type=int, default=DEFAULT_MAX_ZOOM)
    ap.add_argument("--db", type=Path, default=WEB / "data" / "orchive.db")
    ap.add_argument("--assets", type=Path, default=WEB / "data" / "assets")
    a = ap.parse_args()
    conn = connect(a.db)
    found = discover_audio(a.roots)
    for name, src in sorted(found.items()):
        if a.only and name not in a.only:
            continue
        if conn.execute("SELECT 1 FROM recordings WHERE name=?", (name,)).fetchone() is None:
            print(f"skip {name}: no recording with that name")
            continue
        t = time.time()
        build_recording(name, src, a.assets, conn, max_zoom=a.max_zoom)
        print(f"built {name} from {src.best} in {time.time() - t:.0f}s")
