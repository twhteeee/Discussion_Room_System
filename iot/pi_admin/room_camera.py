"""Takes the "before" and "after" photo of the room.
The camera is only switched on for these photos, never during a session (PDPA)."""
import time
import uuid
from datetime import datetime, timedelta

import cv2

import config
import outbox
from scan_logger import get_conn

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    booking_id INTEGER PRIMARY KEY,
    ends_at    TEXT NOT NULL,
    after_done INTEGER NOT NULL DEFAULT 0
);
"""
PHOTO_DIR = config.DATA_DIR / "room_photos"
KEEP_SESSION = timedelta(hours=24)
LEAVE_TIME = timedelta(minutes=2)      # time to walk out before the "after" photo


def init():
    PHOTO_DIR.mkdir(parents=True, exist_ok=True)
    conn = get_conn()
    conn.executescript(SCHEMA)
    conn.close()


def capture():
    """Take one photo. Returns None if the camera does not work."""
    if not config.ROOM_CAMERA:
        return None
    is_number = config.ROOM_CAMERA.isdigit()
    cap = cv2.VideoCapture(int(config.ROOM_CAMERA) if is_number else config.ROOM_CAMERA)
    try:
        if is_number:
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
            stop = time.monotonic() + 1        # webcams need a moment to adjust to the light
            while time.monotonic() < stop and cap.read()[0]:
                pass
        ok, image = cap.read()
        return image if ok else None
    finally:
        cap.release()


def _queue(booking_id, moment, image):
    path = PHOTO_DIR / f"{booking_id}_{moment}_{uuid.uuid4().hex[:6]}.jpg"
    if cv2.imwrite(str(path), image, [cv2.IMWRITE_JPEG_QUALITY, 85]):
        outbox.add("room-photo", {"booking_id": booking_id, "moment": moment}, path)


def finish_sessions(now, image=None, leave_time=LEAVE_TIME):
    """Take the "after" photo of every session that has ended."""
    conn = get_conn()
    try:
        ended = [row["booking_id"] for row in conn.execute("SELECT * FROM sessions WHERE after_done = 0")
                 if datetime.fromisoformat(row["ends_at"]) + leave_time <= now]
        for row in conn.execute("SELECT * FROM sessions WHERE after_done = 1").fetchall():
            if datetime.fromisoformat(row["ends_at"]) + KEEP_SESSION <= now:
                conn.execute("DELETE FROM sessions WHERE booking_id = ?", (row["booking_id"],))
        conn.commit()
        if not ended:
            return
        if image is None:
            image = capture()
        if image is None:
            print("The room camera does not work, trying again later")
            return
        for booking_id in ended:
            _queue(booking_id, "after", image)
            conn.execute("UPDATE sessions SET after_done = 1 WHERE booking_id = ?", (booking_id,))
            conn.commit()              # before the next _queue(), which uses its own connection
    finally:
        conn.close()


def start_session(booking, now):
    """Call just before the door opens. Only the first entry takes a photo."""
    conn = get_conn()
    try:
        if conn.execute("SELECT 1 FROM sessions WHERE booking_id = ?", (booking["id"],)).fetchone():
            return
        image = capture()
        if image is not None:
            # The next student may arrive before LEAVE_TIME is over: this photo then also ends the last session
            finish_sessions(now, image, timedelta(0))
            _queue(booking["id"], "before", image)
        conn.execute("INSERT INTO sessions (booking_id, ends_at) VALUES (?, ?)", (booking["id"], booking["end"]))
        conn.commit()
    finally:
        conn.close()
