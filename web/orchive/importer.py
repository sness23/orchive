"""Import the legacy Ruby-tagged YAML dump (ar_fixtures output) into SQLite."""
import base64
import datetime as dt
import os
import shutil
import sys
from pathlib import Path

import yaml

from .db import TABLES, connect, init_schema

Loader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)


class _RubyLoader(Loader):
    pass


def _ruby_object(loader, suffix, node):
    mapping = loader.construct_mapping(node, deep=True)
    return mapping.get("attributes", mapping)


def _ruby_binary(loader, node):
    raw = base64.b64decode(loader.construct_scalar(node))
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("latin-1")


_RubyLoader.add_multi_constructor("!ruby/object:", _ruby_object)
_RubyLoader.add_constructor("!binary", _ruby_binary)


def load_ruby_yaml(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with open(path, "rb") as f:
        data = yaml.load(f, Loader=_RubyLoader)
    return [r for r in (data or []) if isinstance(r, dict)]


def _cast(value, kind: str):
    if value is None or value == "":
        return None
    if kind in ("integer", "boolean"):
        if isinstance(value, bool):
            return int(value)
        try:
            return int(value)
        except (TypeError, ValueError):
            return None
    if kind == "datetime":
        if isinstance(value, dt.datetime):
            return value.replace(tzinfo=None).isoformat(sep=" ")
        if isinstance(value, dt.date):
            return value.isoformat() + " 00:00:00"
        return str(value)
    if kind == "date":
        if isinstance(value, (dt.date, dt.datetime)):
            return value.isoformat()[:10]
        return str(value)
    return str(value) if not isinstance(value, str) else value


def _insert(conn, table: str, cols: list[tuple[str, str]], rows: list[dict]) -> int:
    allcols = [("id", "integer")] + cols + [("created_at", "datetime"), ("updated_at", "datetime")]
    names = [c for c, _ in allcols]
    sql = f"INSERT INTO {table} ({', '.join(names)}) VALUES ({', '.join('?' * len(names))})"
    conn.executemany(sql, ([_cast(r.get(c), k) for c, k in allcols] for r in rows))
    return len(rows)


def import_dump(dump_dir: Path, db_path: Path, force: bool) -> dict[str, int]:
    dump_dir, db_path = Path(dump_dir).expanduser(), Path(db_path)
    if db_path.exists():
        if not force:
            sys.exit(f"{db_path} exists; re-run with --force (it will be backed up first)")
        backups = db_path.parent / "backups"
        backups.mkdir(parents=True, exist_ok=True)
        stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        backup = backups / f"orchive-{stamp}.db"
        shutil.copy2(db_path, backup)
        print(f"backed up {db_path} -> {backup}", file=sys.stderr)
        # The live DB stays in place until the new one is complete (os.replace below).

    tmp = db_path.with_suffix(".db.tmp")
    tmp.unlink(missing_ok=True)
    conn = connect(tmp)
    init_schema(conn)
    counts: dict[str, int] = {}
    for table, cols in TABLES.items():
        counts[table] = _insert(conn, table, cols, load_ruby_yaml(dump_dir / f"{table}.yml"))

    users = load_ruby_yaml(dump_dir / "users.yml")
    conn.executemany("INSERT INTO users (id, login) VALUES (?, ?)",
                     [(int(u["id"]), u.get("login")) for u in users])
    counts["users"] = len(users)
    me = conn.execute("SELECT id FROM users WHERE login='sness'").fetchone()
    if me is None:
        conn.close()
        tmp.unlink()
        sys.exit("no legacy user with login 'sness' in users.yml")
    conn.execute("INSERT INTO meta (key, value) VALUES ('current_user_id', ?)", (str(me[0]),))
    conn.commit()
    conn.close()
    os.replace(tmp, db_path)
    return counts
