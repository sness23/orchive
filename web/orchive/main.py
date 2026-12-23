"""Legacy MainController and OrchiveController."""
import io

from flask import Blueprint, abort, g, render_template, send_file

from .app import get_db

bp = Blueprint("main", __name__)
orchive_bp = Blueprint("orchive", __name__)
PAGES = {"index", "about", "tour", "people", "press", "contact", "player", "orchive"}


@bp.route("/")
@bp.route("/main")
def index():
    return page("index")


@bp.route("/main/<page>")
def page(page):
    if page == "year_graph":
        return year_graph()
    if page not in PAGES:
        abort(404)
    g.action_name = page            # Rails action name drives the nav rollover state
    ctx = {}
    if page == "tour":
        n = get_db().execute("SELECT count(*) FROM recordings").fetchone()[0]
        ctx = {"num_recordings": n, "tour_years": round(n * 45.0 / 60.0 / 8 / 365 * 10) / 10.0}
    return render_template(f"main/{page}.html", **ctx)


def year_graph():
    """Legacy Gruff::Bar 700x400 "Number of tapes digitized by year", bars #008B00."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    db = get_db()
    years = [r["name"] for r in db.execute("SELECT name FROM years ORDER BY name")]
    counts = [db.execute("SELECT count(*) FROM recordings WHERE year=?", (y,)).fetchone()[0] for y in years]
    fig = plt.figure(figsize=(7, 4), dpi=100)
    ax = fig.add_subplot(111)
    ax.bar(range(len(years)), counts, color="#008B00")
    ax.set_title("Number of tapes digitized by year", fontsize=16)
    ax.set_xticks(range(len(years)), [str(y) for y in years], rotation=90, fontsize=7)
    ax.set_ylim(0, max(counts, default=0) or 1)
    ax.grid(axis="y", color="#cccccc")
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png")
    plt.close(fig)
    buf.seek(0)
    return send_file(buf, mimetype="image/png", download_name="years.png")


@orchive_bp.route("/orchive")
@orchive_bp.route("/orchive/index")
@orchive_bp.route("/orchive/index/<int:id>")
def index(id=None):
    # Legacy defaulted to Recording 1, which the 2019 dump lacks; the static page doesn't use it anyway.
    return render_template("orchive/index.html")
