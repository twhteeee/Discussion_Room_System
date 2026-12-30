"""Answers the Pi admin page of the website. It can only read: nothing here opens the door or changes the Pi."""
import base64
import shutil
from collections import deque
from datetime import datetime
from pathlib import Path

import config
import secure
from scan_logger import find_scans, get_conn

MAX_AGE = 60            # seconds. An older request was recorded and sent again
PAGE_SIZE = 20
seen = deque(maxlen=1000)


def answer(payload):
    """Return (request id, encrypted answer), or None if the request must be ignored."""
    request = secure.decrypt("request", payload, MAX_AGE)
    if request is None or request["id"] in seen:
        return None
    seen.append(request["id"])
    if request["what"] == "scans":
        data = scans(request)
    elif request["what"] == "photo":
        data = photo(request)
    else:
        return None
    return request["id"], secure.encrypt("reply", {"id": request["id"], **data})


def scans(request):
    data = find_scans(request.get("date", ""), request.get("status", ""), page=request.get("page", 1), size=PAGE_SIZE)
    data["scans"] = [{key: row[key] for key in ("id", "scanned_at", "person", "confidence", "status", "reason")}
                     | {"has_photo": bool(row["image_file"]) and (config.SNAPSHOT_DIR / row["image_file"]).exists()}
                     for row in data["scans"]]
    return data | {"health": health()}


def photo(request):
    conn = get_conn()
    row = conn.execute("SELECT image_file FROM scans WHERE id = ?", (request.get("scan"),)).fetchone()
    conn.close()
    file = config.SNAPSHOT_DIR / row["image_file"] if row and row["image_file"] else None
    return {"photo": base64.b64encode(file.read_bytes()).decode() if file and file.exists() else None}


def health():
    conn = get_conn()
    waiting = conn.execute("SELECT COUNT(*) FROM outbox").fetchone()[0]
    conn.close()
    try:                # written after every successful download of the bookings
        synced = datetime.fromtimestamp(config.STATE_FILE.stat().st_mtime).astimezone().isoformat()
    except OSError:
        synced = None
    try:
        temperature = round(int(Path("/sys/class/thermal/thermal_zone0/temp").read_text()) / 1000)
    except (OSError, ValueError):
        temperature = None          # not a Raspberry Pi
    return {"waiting": waiting, "last_sync": synced, "temperature": temperature,
            "free_gb": round(shutil.disk_usage(config.DATA_DIR).free / 1e9, 1)}
