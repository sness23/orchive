"""Orchive 1.0, revived: Flask app factory."""
import os
from pathlib import Path
from urllib.parse import urlsplit

from flask import Flask, abort, g, render_template, request

from . import db as dbmod

WEB_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = WEB_DIR.parent


def get_db():
    from flask import current_app

    if "db" not in g:
        g.db = dbmod.connect(current_app.config["DB_PATH"])
    return g.db


def controller_action() -> tuple[str, str]:
    """Legacy Rails controller/action names for the current request."""
    if request.endpoint is None:
        return "", ""
    if "." in request.endpoint:
        bp, fn = request.endpoint.split(".", 1)
        return bp, g.get("action_name", fn)
    return request.endpoint, ""


def create_app(config: dict | None = None) -> Flask:
    cfg = {
        "DB_PATH": WEB_DIR / "data" / "orchive.db",
        "ASSETS_DIR": WEB_DIR / "data" / "assets",
        "LEGACY_PUBLIC": REPO_DIR / "public",
        "SECRET_KEY": os.urandom(16).hex(),   # local single-user app; only used for flash messages
    }
    cfg.update(config or {})
    app = Flask(__name__, static_folder=str(cfg["LEGACY_PUBLIC"]), static_url_path="")
    app.config.update(cfg)
    app.jinja_env.trim_blocks = False
    app.jinja_env.keep_trailing_newline = True

    @app.teardown_appcontext
    def _close(_exc):
        conn = g.pop("db", None)
        if conn is not None:
            conn.close()

    @app.context_processor
    def _ctx():
        controller, action = controller_action()
        uid = dbmod.current_user_id(get_db())
        row = get_db().execute("SELECT login FROM users WHERE id=?", (uid,)).fetchone()
        return {
            "controller_name": controller,
            "action_name": action,
            # Single user. admin stays False so links into the (unported) admin pages
            # don't render; the per-feature flags the show page checks are on.
            "current_user": {"id": uid, "login": row["login"] if row else "", "admin": False,
                             "can_annotate": True, "can_set_recording_time": True,
                             "can_set_labbook_page": False, "can_comment": True},
        }

    @app.errorhandler(404)
    def _not_found(_e):
        return render_template("404.html"), 404

    from .recordings import bp as recordings_bp

    app.register_blueprint(recordings_bp)
    from .annotations import bp as annotations_bp

    app.register_blueprint(annotations_bp)
    from .main import bp as main_bp, orchive_bp

    app.register_blueprint(main_bp)

    @app.before_request
    def reject_cross_origin_posts():
        # The SWF's saves are same-origin; a POST from another site's page (a "simple" text/plain
        # request needs no preflight) could otherwise delete every annotation.
        origin = request.headers.get("Origin")
        if request.method == "POST" and origin and urlsplit(origin).netloc != request.host:
            abort(403)
    app.register_blueprint(orchive_bp)
    from .assets import bp as assets_bp

    app.register_blueprint(assets_bp)

    ruffle_dir = Path(__file__).resolve().parent / "static_extra" / "ruffle"

    @app.route("/ruffle/<path:p>")
    def ruffle(p):
        from flask import send_from_directory

        return send_from_directory(ruffle_dir, p, max_age=86400)
    return app
