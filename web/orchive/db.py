"""SQLite schema and connection helpers.

Columns mirror the legacy db/schema.rb, plus columns that the April 2019 dump
added (calls.call_matriline_id, call_matrilines). users keeps only id/login:
credentials are never imported.
"""
import sqlite3
from pathlib import Path

# table -> [(column, type)]; type is one of integer/text/datetime/date/boolean
TABLES: dict[str, list[tuple[str, str]]] = {
    "recordings": [("name", "text"), ("tape", "text"), ("side", "text"), ("year", "integer"),
                   ("start_time", "datetime"), ("end_time", "datetime"), ("length_ms", "integer"),
                   ("wav_audio_file_path", "text"), ("mp3_audio_file_path", "text")],
    "years": [("name", "integer")],
    "annotations": [("start_time_ms", "integer"), ("end_time_ms", "integer"), ("label", "text"),
                    ("comments", "text"), ("user_id", "integer"), ("recording_id", "integer")],
    "predictions": [("data", "text"), ("name", "text"), ("status", "integer"),
                    ("user_id", "integer"), ("recording_id", "integer")],
    "prediction_annotations": [("prediction_id", "integer"), ("annotation_id", "integer")],
    "visualizations": [("name", "text"), ("params", "text"), ("file_path", "text"),
                       ("recording_id", "integer")],
    "call_types": [("name", "text")],
    "call_matrilines": [("name", "text")],
    "calls": [("matriline", "text"), ("notes", "text"), ("audio", "text"), ("image", "text"),
              ("call_type_id", "integer"), ("call_matriline_id", "integer")],
    "labbooks": [("name", "text"), ("start_date", "date"), ("end_date", "date"),
                 ("pdf_file_path", "text")],
    "labbook_pages": [("start_date", "date"), ("end_date", "date"), ("page", "integer"),
                      ("image_file_path", "text"), ("medium_image_file_path", "text"),
                      ("small_image_file_path", "text"), ("thumbnail_image_file_path", "text"),
                      ("page_text", "text"), ("labbook_id", "integer")],
    "labbook_page_recordings": [("labbook_page_id", "integer"), ("recording_id", "integer"),
                                ("user_id", "integer")],
    "incidences": [("date", "date"), ("identification", "text"), ("acoustic_visual", "text"),
                   ("location", "text"), ("east_js", "text"), ("qcs", "text"),
                   ("observer", "text"), ("system_info", "text"), ("effort", "text"),
                   ("comments", "text")],
    "recording_comments": [("text", "text"), ("recording_id", "integer"), ("user_id", "integer")],
    "recording_start_times": [("start_time", "datetime"), ("recording_id", "integer"),
                              ("user_id", "integer")],
}
TIMESTAMPED = set(TABLES)  # all of the above carry created_at/updated_at

SQL_TYPE = {"integer": "INTEGER", "text": "TEXT", "datetime": "TEXT", "date": "TEXT",
            "boolean": "INTEGER"}


def _create(table: str, cols: list[tuple[str, str]]) -> str:
    defs = ["id INTEGER PRIMARY KEY"] + [f"{c} {SQL_TYPE[t]}" for c, t in cols]
    if table in TIMESTAMPED:
        defs += ["created_at TEXT", "updated_at TEXT"]
    return f"CREATE TABLE {table} ({', '.join(defs)});"


SCHEMA = "\n".join(
    [_create(t, c) for t, c in TABLES.items()]
    + [
        "CREATE TABLE users (id INTEGER PRIMARY KEY, login TEXT);",
        "CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);",
        "CREATE INDEX idx_recordings_year ON recordings(year);",
        "CREATE INDEX idx_annotations_rec_user ON annotations(recording_id, user_id);",
        "CREATE INDEX idx_predictions_rec ON predictions(recording_id);",
        "CREATE INDEX idx_incidences_date ON incidences(date);",
        "CREATE INDEX idx_lpr_rec ON labbook_page_recordings(recording_id);",
    ]
)


def connect(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)


def current_user_id(conn: sqlite3.Connection) -> int:
    row = conn.execute("SELECT value FROM meta WHERE key='current_user_id'").fetchone()
    return int(row[0])
