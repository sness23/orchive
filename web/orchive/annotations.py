"""Text endpoints the annotator SWF talks to (see docs/annotator-contract.md)."""
import datetime as dt
from urllib.parse import parse_qs, unquote_plus

from flask import Blueprint, abort, request

from .app import get_db
from .db import current_user_id

bp = Blueprint("annotations", __name__)
TEXT = {"Content-Type": "text/plain; charset=utf-8"}


def annotation_line(row) -> str:
    return f"{row['id']},{row['start_time_ms']},{row['end_time_ms']},{row['label'] or ''}"


def _user_lines(conn, recording_id: int, user_id: int) -> str:
    rows = conn.execute("SELECT id, start_time_ms, end_time_ms, label FROM annotations "
                        "WHERE recording_id=? AND user_id=? ORDER BY id", (recording_id, user_id))
    return "".join(annotation_line(r) + "\n" for r in rows)


def parse_update_body(raw: bytes) -> tuple[int, list[str]]:
    """The SWF POSTs an unencoded string: everything after the first `annotations=` is the payload."""
    text = raw.decode("utf-8", errors="replace")
    head, sep, payload = text.partition("annotations=")
    params = parse_qs(head)
    recording_id = int(params.get("recording_id", ["0"])[0] or 0)
    lines = [ln.replace("\r", "") for ln in unquote_plus(payload).split("\n")] if sep else []
    return recording_id, [ln for ln in lines if ln.strip()]


def apply_update(conn, recording_id: int, lines: list[str], user_id: int) -> list[str]:
    errors: list[str] = []
    now = dt.datetime.now().isoformat(sep=" ", timespec="seconds")
    for line in lines:
        fields = line.split(",")
        try:
            ann_id, start, end = int(fields[0]), int(fields[1]), int(fields[2])
        except (IndexError, ValueError):
            errors.append(f"error in parsing annotation line {line!r}")
            continue
        label = ";".join(fields[3:])          # commas would break the SWF's 4-field parse
        existing = None
        if ann_id != 0:
            existing = conn.execute("SELECT * FROM annotations WHERE id=?", (ann_id,)).fetchone()
            if existing is None or existing["user_id"] != user_id:
                errors.append(f"error in saving annotation_id {ann_id}")
                continue
        if label == "":
            if existing is not None:
                conn.execute("DELETE FROM annotations WHERE id=?", (ann_id,))
            continue
        dup = conn.execute("SELECT 1 FROM annotations WHERE start_time_ms=? AND end_time_ms=? AND label=? "
                           "AND recording_id=? AND user_id=?", (start, end, label, recording_id, user_id)).fetchone()
        if dup:
            continue
        if existing is None:
            conn.execute("INSERT INTO annotations (start_time_ms, end_time_ms, label, user_id, recording_id, "
                         "created_at, updated_at) VALUES (?,?,?,?,?,?,?)",
                         (start, end, label, user_id, recording_id, now, now))
        else:
            conn.execute("UPDATE annotations SET start_time_ms=?, end_time_ms=?, label=?, recording_id=?, "
                         "updated_at=? WHERE id=?", (start, end, label, recording_id, now, ann_id))
    conn.commit()
    return errors


@bp.route("/recordings/annotations/<int:id>")
def recording_annotations(id):
    uid = request.args.get("user_id", -1, type=int)
    return _user_lines(get_db(), id, uid), 200, TEXT


@bp.route("/predictions/show/<int:id>.txt")
@bp.route("/predictions/show/<int:id>")
def prediction_show(id):
    row = get_db().execute("SELECT data FROM predictions WHERE id=?", (id,)).fetchone()
    if row is None:
        abort(404)
    return row["data"] or "", 200, TEXT


@bp.route("/annotations/update", methods=["POST"])
def update():
    conn = get_db()
    uid = current_user_id(conn)          # posted user_id/annotation_user_id are ignored for ownership
    recording_id, lines = parse_update_body(request.get_data())
    if conn.execute("SELECT 1 FROM recordings WHERE id=?", (recording_id,)).fetchone() is None:
        return f"error: no recording {recording_id}\n", 200, TEXT
    errors = apply_update(conn, recording_id, lines, uid)
    out = "".join(e + "\n" for e in errors) + _user_lines(conn, recording_id, uid)
    return out, 200, TEXT
