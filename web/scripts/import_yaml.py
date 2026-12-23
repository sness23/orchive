"""Import the legacy YAML dump into SQLite.

usage: uv run scripts/import_yaml.py DUMP_DIR [--db data/orchive.db] [--force]
"""
import argparse
from pathlib import Path

from orchive.importer import import_dump

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("dump_dir", type=Path)
    ap.add_argument("--db", type=Path, default=Path(__file__).resolve().parent.parent / "data" / "orchive.db")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    a.db.parent.mkdir(parents=True, exist_ok=True)
    for table, n in import_dump(a.dump_dir, a.db, a.force).items():
        print(f"{table:26s} {n}")
