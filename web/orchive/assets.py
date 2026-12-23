"""Generated media under ASSETS_DIR, served at /assets with HTTP Range (mp3 seeking)."""
from flask import Blueprint, current_app, send_from_directory

bp = Blueprint("assets", __name__)


@bp.route("/assets/<path:p>")
def asset(p):
    # send_from_directory uses safe_join: anything resolving outside ASSETS_DIR is a 404.
    # conditional=True gives ETag/Last-Modified and 206/416 Range handling.
    return send_from_directory(current_app.config["ASSETS_DIR"], p, conditional=True, max_age=3600)
