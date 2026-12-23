"""Legacy RecordingsController."""
import datetime as dt
import math
import re

from flask import Blueprint, abort, flash, redirect, render_template, request

from .app import get_db
from .db import current_user_id
from .models import parse_time, pretty_name, short_time, year_tape_side

bp = Blueprint("recordings", __name__, url_prefix="/recordings")
PER_PAGE = 200


@bp.app_template_global()
def recording_pretty_name(r):
    return pretty_name(r["year"], r["tape"], r["side"])


bp.add_app_template_filter(short_time, "short_time")


@bp.route("", strict_slashes=False)
@bp.route("/index")
def index():
    db = get_db()
    year_array = [(y["name"], db.execute("SELECT count(*) FROM recordings WHERE year=?", (y["name"],)).fetchone()[0])
                  for y in db.execute("SELECT name FROM years ORDER BY id")]
    return render_template("recordings/index.html", year_array=year_array)


@bp.route("/year/<int:year>")
def year(year):
    db = get_db()
    page = max(request.args.get("page", 1, type=int), 1)
    total = db.execute("SELECT count(*) FROM recordings WHERE year=?", (year,)).fetchone()[0]
    recordings = db.execute(
        "SELECT r.*, (SELECT count(*) FROM annotations a WHERE a.recording_id=r.id) AS n_annotations "
        "FROM recordings r WHERE year=? ORDER BY CAST(tape AS INTEGER), id LIMIT ? OFFSET ?",
        (year, PER_PAGE, (page - 1) * PER_PAGE)).fetchall()
    return render_template("recordings/year.html", recordings=recordings, page=page,
                           pages=max(math.ceil(total / PER_PAGE), 1), current_year=year)


@bp.route("/find", methods=["GET", "POST"])
def find():
    year = request.values.get("year", "")
    m = re.match(r"([0-9]*)([A-B]*)", request.values.get("tape", ""))
    tape, side = m.group(1), m.group(2)
    db = get_db()
    r = (db.execute("SELECT id FROM recordings WHERE year=? AND tape=? AND side=? ORDER BY id LIMIT 1", (year, tape, side)).fetchone()
         or db.execute("SELECT id FROM recordings WHERE year=? AND tape=? ORDER BY id LIMIT 1", (year, tape)).fetchone()
         or db.execute("SELECT id FROM recordings WHERE year=? ORDER BY id LIMIT 1", (year,)).fetchone())
    return redirect(f"/recordings/show/{r['id'] if r else 1}")


# ---------------------------------------------------------------- show

def start_parts(start_time: str | None) -> dict:
    """Legacy Recording#start_* (defaults 1923-01-01 00:00 when unset)."""
    t = parse_time(start_time)
    if t is None:
        return {"year": 1923, "month": 1, "day": 1, "hour": 0, "minute": 0}
    return {"year": t.year, "month": t.month, "day": t.day, "hour": t.hour, "minute": t.minute}


def flashvars(rec, user_id: int) -> str:
    yts = year_tape_side(rec["name"])
    s = start_parts(rec["start_time"])
    return (f"recording_url=/assets/recordings/{yts}&prediction_url=&visualization_url=/assets/visualizations/{yts}/spectrogram"
            f"&recording_id={rec['id']}&start_year={s['year']}&start_month={s['month']}&start_day={s['day']}"
            f"&start_hour={s['hour']}&start_minute={s['minute']}&recording_id={rec['id']}"
            f"&user_id={user_id}&annotation_user_id={user_id}&mediaserver_url=&mediaserver_active=0")


def _short_created(value: str | None) -> str:
    t = parse_time(value)
    return "" if t is None else t.strftime("%d %b %H:%M")   # Rails to_formatted_s(:short)


@bp.route("/show/<int:id>")
def show(id):
    db = get_db()
    rec = db.execute("SELECT * FROM recordings WHERE id=?", (id,)).fetchone()
    if rec is None:
        abort(404)
    uid = current_user_id(db)
    call_types = db.execute("SELECT * FROM call_types ORDER BY id").fetchall()
    calls = db.execute(
        "SELECT c.id, c.audio, c.image, ct.name AS name, COALESCE(c.matriline, cm.name, '') AS matriline "
        "FROM calls c LEFT JOIN call_types ct ON ct.id=c.call_type_id "
        "LEFT JOIN call_matrilines cm ON cm.id=c.call_matriline_id ORDER BY c.id").fetchall()
    call_array = [[c for c in calls if c["name"] == ct["name"]] for ct in call_types]
    max_call_types = max((len(r) for r in call_array), default=0)
    users = db.execute(
        "SELECT DISTINCT u.id, u.login FROM annotations a JOIN users u ON u.id=a.user_id "
        "WHERE a.recording_id=? ORDER BY a.id", (id,)).fetchall()
    predictions = [dict(p) | {"short": _short_created(p["created_at"])} for p in
                   db.execute("SELECT id, created_at FROM predictions WHERE recording_id=? ORDER BY id", (id,))]
    labbook_pages = db.execute(
        "SELECT lp.* FROM labbook_page_recordings lpr JOIN labbook_pages lp ON lp.id=lpr.labbook_page_id "
        "WHERE lpr.recording_id=? ORDER BY lpr.id", (id,)).fetchall()
    st = parse_time(rec["start_time"])
    incidences = db.execute("SELECT * FROM incidences WHERE date=? ORDER BY id",
                            (st.date().isoformat(),)).fetchall() if st else []
    n_annotations = db.execute("SELECT count(*) FROM annotations WHERE recording_id=?", (id,)).fetchone()[0]
    user_comments = db.execute("SELECT * FROM recording_comments WHERE recording_id=? AND user_id=? ORDER BY id",
                               (id, uid)).fetchone()
    all_comments = db.execute(
        "SELECT rc.text, u.login FROM recording_comments rc LEFT JOIN users u ON u.id=rc.user_id "
        "WHERE rc.recording_id=? ORDER BY rc.id", (id,)).fetchall()
    prev = db.execute("SELECT start_time FROM recordings WHERE id=?", (id - 1,)).fetchone()
    if st is not None:
        default_time = st
    elif prev is not None and prev["start_time"]:
        default_time = parse_time(prev["start_time"]) + dt.timedelta(minutes=45)
    else:
        default_time = dt.datetime.now()
    return render_template(
        "recordings/show.html", recording=rec, flashvars=flashvars(rec, uid), call_types=call_types,
        call_array=call_array, max_call_types=max_call_types, users=users, predictions=predictions,
        labbook_pages=labbook_pages, incidences=incidences, n_annotations=n_annotations,
        user_comments=user_comments, all_comments=all_comments, default_time=default_time,
        year_tape_side=year_tape_side(rec["name"]))


@bp.route("/upload_comments/<int:id>", methods=["POST"])
def upload_comments(id):
    db = get_db()
    uid = current_user_id(db)   # legacy trusted ?user_id=; the single user always wins here
    now = dt.datetime.now().isoformat(sep=" ", timespec="seconds")
    row = db.execute("SELECT id FROM recording_comments WHERE recording_id=? AND user_id=?", (id, uid)).fetchone()
    if row:
        db.execute("UPDATE recording_comments SET text=?, updated_at=? WHERE id=?", (request.form.get("comments", ""), now, row["id"]))
    else:
        db.execute("INSERT INTO recording_comments (text, recording_id, user_id, created_at, updated_at) VALUES (?,?,?,?,?)",
                   (request.form.get("comments", ""), id, uid, now, now))
    db.commit()
    return redirect(request.referrer or f"/recordings/show/{id}")


@bp.route("/edit_time/<int:id>", methods=["GET", "POST"])
def edit_time(id):
    db = get_db()
    if db.execute("SELECT id FROM recordings WHERE id=?", (id,)).fetchone() is None:
        abort(404)
    if request.method == "POST":
        f = request.form
        try:
            t = dt.datetime(*(int(f[f"recording[start_time({i}i)]"]) for i in range(1, 6)))
        except (KeyError, ValueError):
            abort(400)
        ts = t.isoformat(sep=" ")
        now = dt.datetime.now().isoformat(sep=" ", timespec="seconds")
        db.execute("INSERT INTO recording_start_times (start_time, recording_id, user_id, created_at, updated_at) VALUES (?,?,?,?,?)",
                   (ts, id, current_user_id(db), now, now))
        db.execute("UPDATE recordings SET start_time=?, updated_at=? WHERE id=?", (ts, now, id))
        db.commit()
        flash("Recording was successfully submitted.")
    return redirect(f"/recordings/show/{id}")


@bp.app_template_filter("pretty_identification")
def pretty_identification(s):
    """Legacy wrap hack: a space at column 30 (the legacy method returned nil for short strings; fixed)."""
    s = s or ""
    return s[:30] + " " + s[30:] if len(s) > 30 else s


@bp.route("/audacity_annotations/<int:id>")
def audacity_annotations(id):
    rows = get_db().execute("SELECT start_time_ms, end_time_ms, label FROM annotations WHERE recording_id=? ORDER BY id", (id,))
    body = "".join(f"{(r['start_time_ms'] or 0) / 1000}\t{(r['end_time_ms'] or 0) / 1000}\t{r['label'] or ''}\n" for r in rows)
    return body, 200, {"Content-Type": "text/plain; charset=utf-8"}
