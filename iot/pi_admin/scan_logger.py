"""Records every face scan (room, time, person, status, snapshot) into a local SQLite database.

Use it from your face recognition script:

    from scan_logger import log_scan
    log_scan(face_img=face_crop, status="SUCCESS", person="Ali (A123456)",
             confidence=0.87, reason="Booking confirmed")

Run `python scan_logger.py --demo` to add fake records for testing the admin page.
"""
import argparse
import random
import sqlite3
import uuid
from datetime import datetime, timedelta

import cv2
import numpy as np

from config import DATA_DIR, DB_PATH, ROOM_ID, SNAPSHOT_DIR

SCHEMA = """
CREATE TABLE IF NOT EXISTS scans (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    room_id     TEXT NOT NULL,
    scanned_at  TEXT NOT NULL,              -- ISO format, local time, e.g. 2026-12-15T23:10:05+08:00
    person      TEXT,                       -- matched student, NULL if unknown face
    confidence  REAL,                       -- face match score (0-1)
    status      TEXT NOT NULL CHECK (status IN ('SUCCESS', 'FAILED')),
    reason      TEXT,                       -- e.g. "Booking confirmed", "Face not recognised"
    image_file  TEXT                        -- snapshot file name in data/snapshots/
);
CREATE INDEX IF NOT EXISTS idx_scans_time ON scans (scanned_at);
"""


def get_conn():
    """Open the database (creating folders and the table the first time)."""
    SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def log_scan(face_img, status, person=None, confidence=None, reason="", room_id=ROOM_ID, when=None):
    """Save one scan. face_img is an OpenCV image (numpy array) or None.
    status must be "SUCCESS" or "FAILED". Returns the new record id."""
    status = status.upper()
    if status not in ("SUCCESS", "FAILED"):
        raise ValueError("status must be 'SUCCESS' or 'FAILED'")

    when = when or datetime.now().astimezone()

    image_file = None
    if face_img is not None:
        SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
        image_file = f"{when:%Y%m%d_%H%M%S}_{uuid.uuid4().hex[:6]}.jpg"
        if not cv2.imwrite(str(SNAPSHOT_DIR / image_file), face_img):
            print(f"Warning: could not save snapshot {image_file}")
            image_file = None

    conn = get_conn()
    try:
        cur = conn.execute(
            "INSERT INTO scans (room_id, scanned_at, person, confidence, status, reason, image_file) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (room_id, when.isoformat(timespec="seconds"), person, confidence, status, reason, image_file),
        )
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


def find_scans(date="", status="", room="", page=1, size=50):
    """One page of scans, newest first, with today's numbers. Used by both admin pages."""
    filters = [("scanned_at LIKE ?", f"{date}%" if date else ""), ("room_id = ?", room),
               ("status = ?", status if status in ("SUCCESS", "FAILED") else "")]
    filters = [(sql, value) for sql, value in filters if value]
    where = f"WHERE {' AND '.join(sql for sql, _ in filters)}" if filters else ""
    values = [value for _, value in filters]
    today = datetime.now().astimezone().strftime("%Y-%m-%d")
    conn = get_conn()
    try:
        total = conn.execute(f"SELECT COUNT(*) FROM scans {where}", values).fetchone()[0]
        rows = conn.execute(f"SELECT * FROM scans {where} ORDER BY scanned_at DESC LIMIT ? OFFSET ?",
                            values + [size, (page - 1) * size]).fetchall()
        stats = conn.execute(
            "SELECT COUNT(*) AS total, "
            "SUM(status = 'SUCCESS') AS success, SUM(status = 'FAILED') AS failed "
            "FROM scans WHERE scanned_at LIKE ?", (f"{today}%",)).fetchone()
    finally:
        conn.close()
    return {"scans": [dict(row) for row in rows], "total": total, "page": page,
            "pages": max((total + size - 1) // size, 1), "stats": {key: stats[key] or 0 for key in stats.keys()}}


def _fake_face(label, ok):
    """Draw a placeholder 'face' picture for demo records."""
    img = np.full((200, 200, 3), (60, 60, 60), dtype=np.uint8)
    colour = (80, 200, 80) if ok else (70, 70, 220)
    cv2.circle(img, (100, 85), 45, colour, -1)
    cv2.ellipse(img, (100, 200), (70, 55), 0, 180, 360, colour, -1)
    cv2.putText(img, label[:12], (10, 190), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
    return img


def add_demo_records(count=25):
    people = ["Ali (A123456)", "Mei Ling (A234567)", "Kumar (A345678)", "Siti (A456789)"]
    now = datetime.now().astimezone()
    for i in range(count):
        when = now - timedelta(minutes=random.randint(0, 60 * 48))
        if random.random() < 0.7:
            person = random.choice(people)
            log_scan(_fake_face(person, True), "SUCCESS", person, round(random.uniform(0.75, 0.98), 2),
                     "Booking confirmed", when=when)
        else:
            known = random.random() < 0.4
            person = random.choice(people) if known else None
            reason = "No active booking" if known else "Face not recognised"
            log_scan(_fake_face(person or "Unknown", False), "FAILED", person,
                     round(random.uniform(0.3, 0.7), 2), reason, when=when)
    print(f"Added {count} demo records to {DB_PATH}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Scan logger utilities")
    parser.add_argument("--demo", action="store_true", help="add fake records for testing")
    args = parser.parse_args()
    if args.demo:
        add_demo_records()
    else:
        get_conn().close()
        print(f"Database ready at {DB_PATH}")
