"""The main program of the Raspberry Pi: scan faces at the door, open it, and report to the website.

Run:   python door_service.py
Stop:  Ctrl+C
Blink problems:  python door_service.py --debug   prints how open the eyes are (1 = open, 0 = closed)

Threads:  main = door camera | sync = download bookings | sender = MQTT and photo uploads | room = room photos
"""
import argparse
import json
import os
import threading
import time
import uuid
from datetime import datetime, timedelta

import cv2
import requests

import access_rules
import config
import outbox
import room_camera
from door_lock import get_lock
from face_recognition.recognizer import BlinkCheck, FaceEngine
from scan_logger import get_conn, log_scan

SYNC_SECONDS = 30
BLINK_TIMEOUT = 6          # seconds without a blink before it is logged as refused (blinking later still works)
PAUSE = 5                  # seconds between two decisions
KEEP_BOOKING = timedelta(hours=24)     # after the end time, the student's details and face are deleted from this Pi
GONE = 2                   # seconds without a face before the next face counts as a new visitor


def now():
    return datetime.now().astimezone()


# ---------- background jobs ----------
class State:
    """The last bookings and faces from the website, also saved on disk for when the internet is down."""

    def __init__(self):
        self.data = {"bookings": [], "faces": {}}
        self.lock = threading.Lock()
        try:
            self.data = json.loads(config.STATE_FILE.read_text())
        except (OSError, ValueError):
            pass
        self.forget_old()

    def sync(self):
        response = requests.get(f"{config.SERVER_URL}/api/device/sync/", headers=outbox.auth_header(), timeout=15)
        if response.status_code == 403:
            print("The website refused this Pi. Check ROOM_ID and DEVICE_KEY in .env")
        response.raise_for_status()
        data = response.json()
        drift = abs((datetime.fromisoformat(data["server_time"]) - now()).total_seconds())
        if drift > 60:
            print(f"Warning: the clock of this Pi is {drift:.0f} seconds wrong")
        with self.lock:
            self.save(data)

    def forget_old(self):
        """Without internet no new list replaces the old one, so this Pi deletes old students by itself.
        The door scans are not touched."""
        with self.lock:
            bookings = [b for b in self.data["bookings"] if datetime.fromisoformat(b["end"]) + KEEP_BOOKING > now()]
            users = {str(b["user_id"]) for b in bookings}
            faces = {user: face for user, face in self.data["faces"].items() if user in users}
            if (len(bookings), len(faces)) != (len(self.data["bookings"]), len(self.data["faces"])):
                self.save(self.data | {"bookings": bookings, "faces": faces})
                print("Deleted the details and faces of bookings that ended more than 24 hours ago")

    def save(self, data):
        self.data = data
        temp = config.STATE_FILE.with_suffix(".tmp")
        with os.fdopen(os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as file:
            json.dump(data, file)              # face data: only readable by this user
        os.replace(temp, config.STATE_FILE)


def repeat(name, job, seconds):
    """Run job forever in the background. An error is printed and the job runs again."""
    def loop():
        while True:
            try:
                job()
            except requests.RequestException as error:
                print(f"{name}: website not reachable ({type(error).__name__})")
            except Exception as error:
                print(f"{name}: {type(error).__name__}: {error}")
            time.sleep(seconds)
    threading.Thread(target=loop, name=name, daemon=True).start()


def delete_old_snapshots():
    limit = time.time() - config.PHOTO_KEEP_DAYS * 24 * 60 * 60
    for file in config.SNAPSHOT_DIR.glob("*.jpg"):
        if file.stat().st_mtime < limit:
            file.unlink()


# ---------- door ----------
class Door:
    def __init__(self, engine, state, lock, debug=False):
        self.debug = debug
        self.engine, self.state, self.lock = engine, state, lock
        self.blink = BlinkCheck()
        self.first_seen = None         # when this visitor arrived
        self.last_seen = 0.0
        self.refused = False           # "no blink" is logged once per visitor
        self.pause_until = 0.0

    def process(self, frame, clock):
        """Look at one camera frame. Returns the Decision when a scan is finished, otherwise None."""
        if clock < self.pause_until:
            return None
        face = self.engine.largest_face(frame)
        if face is None or min(face[2:4]) < 80:        # nobody, or too far away
            self.blink.reset()
            if clock - self.last_seen > GONE:
                self.first_seen = None
            return None
        self.last_seen = clock
        if self.first_seen is None:
            self.first_seen, self.refused = clock, False
            print("Face seen, please look at the camera and blink")
        eyes = self.engine.eyes_open(frame, face)
        blinked = self.blink.update(face, eyes, clock)
        if self.debug:
            print(f"{clock:9.2f}  eyes {'outside the picture' if eyes is None else ' '.join(f'{e:.2f}' for e in eyes)}"
                  f"  face {int(face[2])}px{'  BLINK' if blinked else ''}")
        if not blinked and (self.refused or clock - self.first_seen < BLINK_TIMEOUT):
            return None

        # The face is recognised in the same frame that completes the blink, so it cannot be swapped in between
        decision = access_rules.decide(self.engine.embed(frame, face), self.state.data, now(), config.MATCH_THRESHOLD)
        if decision.granted and not blinked:
            decision.granted, decision.reason = False, "No blink seen, please blink"
        self.finish(frame, face, decision)
        if blinked:
            self.blink.reset()
            self.first_seen = None
            self.pause_until = clock + PAUSE
        else:
            self.refused = True        # keep watching, the next blink still opens the door
        return decision

    def finish(self, frame, face, decision):
        when = now()
        door = "NOT_OPENED"
        if decision.granted:
            try:
                room_camera.start_session(decision.booking, when)
            except Exception as error:                 # a broken room camera must not lock students out
                print(f"Room photo failed: {error}")
            try:
                self.lock.open()
                door = "OPENED"
            except Exception as error:
                print(f"The door lock failed: {error}")
                door, decision.reason = "FAILED", "Door lock error"

        x, y, w, h = (int(v) for v in face[:4])
        mx, my = w // 4, h // 4
        crop = frame[max(y - my, 0):y + h + my, max(x - mx, 0):x + w + mx]
        row = log_scan(crop, "SUCCESS" if door == "OPENED" else "FAILED", decision.person,
                       decision.confidence, decision.reason, when=when)
        event_id = str(uuid.uuid4())
        outbox.add("scan", {
            "event_id": event_id,
            "scanned_at": when.isoformat(),
            "user_id": decision.user_id,
            "booking_id": decision.booking["id"] if decision.booking else None,
            "granted": decision.granted,
            "door": door,
            "reason": decision.reason,
            "confidence": decision.confidence,
        })
        conn = get_conn()
        image = conn.execute("SELECT image_file FROM scans WHERE id = ?", (row,)).fetchone()[0]
        conn.close()
        if image:
            outbox.add("snapshot", {"event_id": event_id}, config.SNAPSHOT_DIR / image)
        print(f"{when:%H:%M:%S}  {decision.person or 'Unknown'}  {door}  {decision.reason}  ({decision.confidence})")


def open_camera():
    source = config.DOOR_CAMERA
    cap = cv2.VideoCapture(int(source)) if source.isdigit() else cv2.VideoCapture(source)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    return cap


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--debug", action="store_true", help="print the eye values of every frame")
    args = parser.parse_args()
    if not config.DEVICE_KEY:
        raise SystemExit("DEVICE_KEY is empty. Run on the website: python manage.py register_pi " + config.ROOM_ID)
    outbox.init()
    room_camera.init()
    door = Door(FaceEngine(), State(), get_lock(), args.debug)

    repeat("sync", door.state.sync, SYNC_SECONDS)
    repeat("old bookings", door.state.forget_old, 5 * 60)
    repeat("sender", outbox.Sender().run_once, 2)
    repeat("room", lambda: room_camera.finish_sessions(now()), 15)
    repeat("cleanup", delete_old_snapshots, 60 * 60)

    print(f"Door service of {config.ROOM_ID} is running. Press Ctrl+C to stop.")
    cap = open_camera()
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                print("No picture from the door camera, trying again")
                cap.release()
                time.sleep(3)
                cap = open_camera()
                continue
            door.process(frame, time.monotonic())
    except KeyboardInterrupt:
        print("Stopped.")
    finally:
        cap.release()


if __name__ == "__main__":
    main()
