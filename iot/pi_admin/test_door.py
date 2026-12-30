"""Tests without a camera, lock or network.  Run:  python -m unittest test_door"""
import base64
import json
import tempfile
import time
import unittest
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

import numpy as np

import config

TEMP = Path(tempfile.mkdtemp())
config.DATA_DIR = TEMP
config.SNAPSHOT_DIR = TEMP / "snapshots"
config.DB_PATH = TEMP / "scans.db"
config.STATE_FILE = TEMP / "state.json"

import access_rules  # noqa: E402
import door_service  # noqa: E402
import outbox  # noqa: E402
import remote_admin  # noqa: E402
import room_camera  # noqa: E402
import secure  # noqa: E402
from face_recognition.recognizer import BlinkCheck  # noqa: E402
from scan_logger import get_conn, log_scan  # noqa: E402

ALI, MEI = np.eye(128)[0], np.eye(128)[1]
FACE = np.array([200, 100, 150, 150] + [0] * 10 + [0.9], float)
FRAME = np.zeros((480, 640, 3), np.uint8)
OPEN, CLOSED = [0.9, 0.9], [0.1, 0.1]


def state(start=-5, end=55):
    at = lambda minutes: (door_service.now() + timedelta(minutes=minutes)).isoformat()
    return {"bookings": [{"id": 7, "user_id": 1, "name": "Ali", "matric_no": "A1", "access_from": at(start - 10),
                          "start": at(start), "end": at(end)}],
            "faces": {"1": [ALI.tolist()]}}


def rows(table):
    conn = get_conn()
    try:
        return [dict(r) for r in conn.execute(f"SELECT * FROM {table} ORDER BY 1")]
    finally:
        conn.close()


class FakeEngine:
    eyes = OPEN
    vector = ALI

    def largest_face(self, frame):
        return FACE

    def eyes_open(self, frame, face):
        return self.eyes

    def embed(self, frame, face):
        return self.vector


class FakeLock:
    opened = 0
    broken = False

    def open(self):
        if self.broken:
            raise OSError("no relay")
        self.opened += 1


class DoorTest(unittest.TestCase):
    def setUp(self):
        outbox.init()
        room_camera.init()
        conn = get_conn()
        for table in ("outbox", "sessions", "scans"):
            conn.execute(f"DELETE FROM {table}")
        conn.commit()
        conn.close()
        self.door = door_service.Door(FakeEngine(), door_service.State(), FakeLock())
        self.door.state.data = state()

    def blink(self):
        for i, eyes in enumerate([OPEN, CLOSED, OPEN]):
            self.door.engine.eyes = eyes
            decision = self.door.process(FRAME, 100 + i * 0.2)
        return decision

    def test_old_students_are_deleted_without_internet(self):
        for hours, kept in ((23.9, True), (24.1, False)):
            self.door.state.data = state(end=-hours * 60)
            log_scan(FRAME, "SUCCESS", "Ali", 0.9, "Booking confirmed")
            self.door.state.forget_old()
            self.assertEqual((bool(self.door.state.data["bookings"]), bool(self.door.state.data["faces"])), (kept, kept))
        self.assertNotIn("Ali", config.STATE_FILE.read_text())
        self.assertEqual(len(rows("scans")), 2)                      # the door scans stay
        config.STATE_FILE.write_text(json.dumps(state(end=-25 * 60)))
        self.assertEqual(door_service.State().data["faces"], {})     # also when a Pi was switched off

    def test_face_stays_for_the_next_booking(self):
        data = state(end=-25 * 60)
        data["bookings"] += state()["bookings"]
        self.door.state.data = data
        self.door.state.forget_old()
        self.assertEqual((len(self.door.state.data["bookings"]), list(self.door.state.data["faces"])), (1, ["1"]))

    def test_blink_and_booking_open_the_door(self):
        with patch("room_camera.capture", return_value=FRAME):
            self.assertTrue(self.blink().granted)
        self.assertEqual(self.door.lock.opened, 1)
        self.assertEqual([i["kind"] for i in rows("outbox")], ["room-photo", "scan", "snapshot"])
        scan = json.loads(rows("outbox")[1]["payload"])
        self.assertEqual((scan["booking_id"], scan["user_id"], scan["door"]), (7, 1, "OPENED"))
        self.assertIsNone(self.door.process(FRAME, 101))          # pause after a decision

    def test_photo_without_blink_is_refused(self):
        self.assertIsNone(self.door.process(FRAME, 100))
        decision = self.door.process(FRAME, 107)
        self.assertEqual((decision.granted, self.door.lock.opened), (False, 0))
        self.assertIn("blink", decision.reason)
        self.assertIsNone(self.door.process(FRAME, 120))          # logged only once
        self.assertEqual(len(rows("scans")), 1)

    def test_blinking_after_the_refusal_still_opens(self):
        self.door.process(FRAME, 90)
        self.assertFalse(self.door.process(FRAME, 97).granted)
        with patch("room_camera.capture", return_value=None):
            self.assertTrue(self.blink().granted)
        self.assertEqual(self.door.lock.opened, 1)

    def test_stranger_and_wrong_time(self):
        self.door.engine.vector = MEI
        self.assertEqual(self.blink().reason, "Face not recognised")
        for data in (state(30, 90), state(-90, -30)):
            self.assertEqual(access_rules.decide(ALI, data, door_service.now(), 0.45).reason, "No active booking")
        self.assertEqual(self.door.lock.opened, 0)

    def test_broken_lock_and_room_camera(self):
        self.door.lock.broken = True
        with patch("room_camera.capture", side_effect=OSError):
            self.assertTrue(self.blink().granted)
        self.assertEqual(json.loads(rows("outbox")[0]["payload"])["door"], "FAILED")
        self.assertEqual(rows("scans")[0]["status"], "FAILED")

    def test_room_photos(self):
        now = door_service.now()
        first = {"id": 1, "end": now.isoformat()}
        second = {"id": 2, "end": (now + timedelta(hours=1)).isoformat()}
        with patch("room_camera.capture", return_value=FRAME):
            room_camera.start_session(first, now - timedelta(hours=1))
            room_camera.start_session(first, now)                                  # second entry: no new photo
            room_camera.finish_sessions(now + timedelta(minutes=1))                # still walking out
            self.assertEqual(len(rows("outbox")), 1)
            room_camera.start_session(second, now + timedelta(minutes=1))          # next student is early
            room_camera.finish_sessions(now + timedelta(minutes=70))
        photos = [tuple(json.loads(i["payload"]).values()) for i in rows("outbox")]
        self.assertEqual(photos, [(1, "before"), (1, "after"), (2, "before"), (2, "after")])

    def test_after_photo_waits_for_a_working_camera(self):
        now = door_service.now()
        with patch("room_camera.capture", return_value=None):
            room_camera.start_session({"id": 1, "end": now.isoformat()}, now)
            room_camera.finish_sessions(now + timedelta(minutes=5))
        self.assertEqual(rows("sessions")[0]["after_done"], 0)


class BlinkTest(unittest.TestCase):
    def test_eyes_closed_too_long_or_face_swapped(self):
        blink = BlinkCheck()
        self.assertFalse(any([blink.update(FACE, OPEN, 0), blink.update(FACE, CLOSED, 1), blink.update(FACE, OPEN, 3.5)]))
        blink.update(FACE, CLOSED, 3.6)
        other = FACE.copy()
        other[0] += 100
        self.assertFalse(blink.update(other, OPEN, 3.7))


class RemoteAdminTests(unittest.TestCase):
    """The Pi admin page of the website."""

    def setUp(self):
        patcher = patch.object(config, "DEVICE_KEY", "secret")
        patcher.start()
        self.addCleanup(patcher.stop)
        outbox.init()
        conn = get_conn()
        conn.execute("DELETE FROM scans")
        conn.commit()
        conn.close()
        self.first = log_scan(FRAME, "SUCCESS", "Ali (A1)", 0.8, "Booking confirmed")
        log_scan(None, "FAILED", None, 0.2, "Face not recognised")

    def ask(self, request_id, **request):
        result = remote_admin.answer(secure.encrypt("request", {"id": request_id} | request))
        return secure.decrypt("reply", result[1]) if result else None

    def test_scans(self):
        reply = self.ask("a", what="scans")
        self.assertEqual((reply["total"], reply["stats"]), (2, {"total": 2, "success": 1, "failed": 1}))
        self.assertEqual({s["person"]: s["has_photo"] for s in reply["scans"]}, {"Ali (A1)": True, None: False})
        self.assertIn("waiting", reply["health"])
        self.assertEqual(self.ask("b", what="scans", status="FAILED")["total"], 1)
        self.assertEqual(self.ask("c", what="scans", date="2020-01-01")["total"], 0)

    def test_photo(self):
        self.assertTrue(base64.b64decode(self.ask("d", what="photo", scan=self.first)["photo"]).startswith(b"\xff\xd8"))
        self.assertIsNone(self.ask("e", what="photo", scan=9999)["photo"])

    def test_ignored_requests(self):
        request = secure.encrypt("request", {"id": "f", "what": "scans"})
        self.assertIsNotNone(remote_admin.answer(request))
        self.assertIsNone(remote_admin.answer(request))                                 # sent again
        self.assertIsNone(self.ask("g", what="open the door"))
        self.assertIsNone(remote_admin.answer(secure.encrypt("scan", {"id": "h", "what": "scans"})))
        old = secure._box("request").encrypt_at_time(b'{"id": "i", "what": "scans"}', int(time.time()) - 120)
        self.assertIsNone(remote_admin.answer(old))
        with patch.object(config, "DEVICE_KEY", "another Pi"):
            other = secure.encrypt("request", {"id": "j", "what": "scans"})
        self.assertIsNone(remote_admin.answer(other))


if __name__ == "__main__":
    unittest.main()
