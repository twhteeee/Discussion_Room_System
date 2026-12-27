"""Raspberry Pi admin page: shows every face scan recorded by scan_logger.py.

Run:   python admin_app.py
Open:  http://<pi-hostname>.local:5000
"""
from datetime import datetime
from functools import wraps

from flask import (Flask, abort, flash, redirect, render_template, request,
                   send_from_directory, session, url_for)
from werkzeug.security import check_password_hash

import config
from scan_logger import get_conn

app = Flask(__name__)
app.secret_key = config.SECRET_KEY

PAGE_SIZE = 50


# ---------- login ----------
def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not session.get("logged_in"):
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)
    return wrapper


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "")
        password = request.form.get("password", "")
        if (config.ADMIN_PASSWORD_HASH
                and username == config.ADMIN_USERNAME
                and check_password_hash(config.ADMIN_PASSWORD_HASH, password)):
            session["logged_in"] = True
            next_url = request.args.get("next", "")
            return redirect(next_url if next_url.startswith("/") and next_url[1:2] not in ("/", "\\") else url_for("dashboard"))
        flash("Wrong username or password.")
    if not config.ADMIN_PASSWORD_HASH:
        flash("No admin password set yet. Add ADMIN_PASSWORD_HASH to the .env file (see README).")
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


# ---------- dashboard ----------
def _format(row):
    """Split the stored ISO timestamp into date and time for display."""
    dt = datetime.fromisoformat(row["scanned_at"])
    item = dict(row)
    item["date"] = dt.strftime("%d %b %Y")
    item["time"] = dt.strftime("%H:%M:%S")
    return item


@app.route("/")
@login_required
def dashboard():
    date = request.args.get("date", "").strip()          # YYYY-MM-DD
    status = request.args.get("status", "").upper()       # SUCCESS / FAILED / ""
    room = request.args.get("room", "").strip()
    page = max(int(request.args.get("page", 1) or 1), 1)

    where, params = [], []
    if date:
        where.append("scanned_at LIKE ?")
        params.append(f"{date}%")
    if status in ("SUCCESS", "FAILED"):
        where.append("status = ?")
        params.append(status)
    if room:
        where.append("room_id = ?")
        params.append(room)
    where_sql = f"WHERE {' AND '.join(where)}" if where else ""

    today = datetime.now().astimezone().strftime("%Y-%m-%d")
    conn = get_conn()
    try:
        total = conn.execute(f"SELECT COUNT(*) FROM scans {where_sql}", params).fetchone()[0]
        rows = conn.execute(
            f"SELECT * FROM scans {where_sql} ORDER BY scanned_at DESC LIMIT ? OFFSET ?",
            params + [PAGE_SIZE, (page - 1) * PAGE_SIZE],
        ).fetchall()
        stats = conn.execute(
            "SELECT COUNT(*) AS total, "
            "SUM(status = 'SUCCESS') AS success, SUM(status = 'FAILED') AS failed "
            "FROM scans WHERE scanned_at LIKE ?",
            (f"{today}%",),
        ).fetchone()
        rooms = [r[0] for r in conn.execute("SELECT DISTINCT room_id FROM scans ORDER BY room_id")]
    finally:
        conn.close()

    pages = max((total + PAGE_SIZE - 1) // PAGE_SIZE, 1)
    return render_template(
        "dashboard.html",
        scans=[_format(r) for r in rows],
        stats={"total": stats["total"] or 0, "success": stats["success"] or 0, "failed": stats["failed"] or 0},
        filters={"date": date, "status": status, "room": room},
        rooms=rooms, page=page, pages=pages, total=total,
        this_room=config.ROOM_ID,
    )


@app.route("/snapshots/<path:filename>")
@login_required
def snapshot(filename):
    if "/" in filename or "\\" in filename or ".." in filename:
        abort(404)
    return send_from_directory(config.SNAPSHOT_DIR, filename)


if __name__ == "__main__":
    get_conn().close()   # make sure the database exists
    app.run(host=config.HOST, port=config.PORT, debug=False)
