import base64
import tempfile
import threading
import time
import uuid
from datetime import datetime, timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import OperationalError, connection
from django.test import Client, TestCase, TransactionTestCase, override_settings, skipUnlessDBFeature
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import FaceEmbedding
from payments import services as payments
from payments.models import Payment
from rooms import pi
from rooms.models import Camera, Device, Room

from . import rubbish, services
from .management.commands.mqtt_listener import handle_message
from .models import AccessLog, Booking, Inspection

JPEG = b"\xff\xd8\xff photo"


class Helpers:
    def make_user(self, name, face=True, **extra):
        user = get_user_model().objects.create_user(name, f"{name}@student.upm.edu.my", "x", first_name=name,
                                                    matric_no=f"A{name}", **extra)
        if face:
            FaceEmbedding.objects.create(user=user, vector=[1.0] + [0.0] * 127, consent_given=True)
        return user

    def prepare(self):
        cache.clear()
        self.room = Room.objects.create(code="ROOM-A", name="Room A", location="Library", capacity=6)
        self.device = Device.objects.create(room=self.room, name="Pi")
        self.key = self.device.issue_key()
        Camera.objects.create(room=self.room, kind="DOOR", name="Door camera")
        self.user = self.make_user("ali")
        self.client = APIClient()
        self.client.force_authenticate(self.user)
        # Tomorrow 2pm to 3pm
        tomorrow = timezone.localdate() + timedelta(days=1)
        self.start = datetime(tomorrow.year, tomorrow.month, tomorrow.day, 14, tzinfo=timezone.get_default_timezone())
        self.end = self.start + timedelta(hours=1)


class BookingCase(Helpers, TestCase):
    def setUp(self):
        self.prepare()

    def book(self, user=None, hours=0):
        return services.create_booking(user or self.user, self.room.pk, self.start + timedelta(hours=hours),
                                       self.end + timedelta(hours=hours))

    def paid(self, user=None, hours=0):
        booking = self.book(user, hours)
        url = payments.start_payment(booking.pk)
        payments.record_result(url.removeprefix("/pay/"), paid=True)
        booking.refresh_from_db()
        return booking

    def age(self, booking, minutes):
        Booking.objects.filter(pk=booking.pk).update(created_at=timezone.now() - timedelta(minutes=minutes))

    def check(self, booking, status, deposit):
        booking.refresh_from_db()
        self.assertEqual((booking.status, booking.payments.get().status), (status, deposit))

    def scan(self, booking, at=None, **changes):
        data = {"event_id": str(uuid.uuid4()), "scanned_at": (at or self.start).isoformat(),
                "user_id": booking.user_id, "booking_id": booking.pk, "granted": True,
                "door": "OPENED", "reason": "Booking confirmed", "confidence": 0.8} | changes
        self.send(data)
        return data

    def send(self, data, kind="scan", topic="scan"):
        """Like the Pi of ROOM-A does."""
        handle_message(f"rooms/ROOM-A/{topic}", pi.encrypt(Device.hash_key(self.key), kind, data))

    def online_until(self, when):
        Device.objects.update(last_seen=when)


class BookingRuleTests(BookingCase):
    def post(self, start, end):
        return self.client.post("/api/bookings/", {"room": self.room.pk, "start_time": start.isoformat(),
                                                   "end_time": end.isoformat()})

    def test_face_is_needed_first(self):
        self.client.force_authenticate(self.make_user("new", face=False))
        response = self.post(self.start, self.end)
        self.assertEqual((response.status_code, response.json()["detail"]),
                         (400, "Register your face before booking."))

    def test_book_with_a_real_login(self):
        self.client = APIClient()
        self.client.post("/api/auth/login/", {"email": self.user.email, "password": "x"})
        self.assertEqual(self.post(self.start, self.end).status_code, 201)

    def test_overlap(self):
        self.assertEqual(self.post(self.start, self.end + timedelta(hours=1)).status_code, 201)
        self.client.force_authenticate(self.make_user("mei"))
        self.assertEqual(self.post(self.start + timedelta(hours=1), self.end + timedelta(hours=1)).status_code, 400)
        self.assertEqual(self.post(self.start + timedelta(hours=2), self.end + timedelta(hours=2)).status_code, 201)

    def test_bad_times(self):
        hour = timedelta(hours=1)
        for start, end in [(self.start - timedelta(days=2), self.end - timedelta(days=2)),   # past
                           (self.end, self.start), (self.start, self.start + 4 * hour),
                           (self.start + timedelta(minutes=30), self.end + timedelta(minutes=30)),
                           (self.start - 7 * hour, self.end - 7 * hour),                      # 7am
                           (self.start + 7 * hour, self.end + 8 * hour),                      # until 11pm
                           (self.start + timedelta(days=20), self.end + timedelta(days=20))]:
            self.assertEqual(self.post(start, end).status_code, 400, (start, end))

    def test_unpaid_booking_expires_and_frees_the_slot(self):
        booking = self.book()
        url = f"/api/rooms/{self.room.pk}/slots/?date={self.start.date()}"
        self.assertFalse(self.client.get(url).json()[6]["available"])
        self.age(booking, 11)
        self.assertTrue(self.client.get(url).json()[6]["available"])

    def test_cancel_refunds(self):
        booking = self.paid()
        self.assertEqual(self.client.post(f"/api/bookings/{booking.pk}/cancel/").json()["status"], "CANCELLED")
        self.check(booking, "CANCELLED", "REFUND_PENDING")

    def test_cancel_one_minute_before_the_start(self):
        booking = self.paid()
        services.cancel_booking(booking.pk, now=self.start - timedelta(minutes=1))
        self.check(booking, "CANCELLED", "REFUND_PENDING")

    def test_cannot_cancel_after_start_or_for_others(self):
        booking = self.paid()
        with self.assertRaises(services.BookingError):
            services.cancel_booking(booking.pk, now=self.start)
        self.check(booking, "CONFIRMED", "SUCCESS")
        self.client.force_authenticate(self.make_user("mei"))
        self.assertEqual(self.client.post(f"/api/bookings/{booking.pk}/cancel/").status_code, 404)


@skipUnlessDBFeature("has_select_for_update")
class RaceTest(Helpers, TransactionTestCase):
    def test_two_students_at_the_same_moment(self):
        self.prepare()
        results = []
        barrier = threading.Barrier(2)

        def book(user):
            barrier.wait()
            try:
                services.create_booking(user, self.room.pk, self.start, self.end)
                results.append("ok")
            except services.BookingError:
                results.append("taken")
            finally:
                connection.close()

        threads = [threading.Thread(target=book, args=(u,)) for u in (self.user, self.make_user("mei"))]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual(sorted(results), ["ok", "taken"])

    def test_student_and_admin_at_the_same_moment(self):
        """The admin moves a booking to the slot that a student is booking."""
        self.prepare()
        boss = self.make_user("boss", is_staff=True, is_superuser=True)
        for i in range(5):
            Booking.objects.all().delete()
            moved = Booking.objects.create(user=self.make_user(f"mei{i}"), room=self.room, status="CONFIRMED",
                                           start_time=self.start + timedelta(hours=3), end_time=self.end + timedelta(hours=3))
            barrier = threading.Barrier(2)

            def student():
                barrier.wait()
                try:
                    services.create_booking(self.user, self.room.pk, self.start, self.end)
                except services.BookingError:
                    pass
                finally:
                    connection.close()

            def admin():
                client = Client()
                client.force_login(boss)
                start, end = timezone.localtime(self.start), timezone.localtime(self.end)
                barrier.wait()
                try:
                    client.post(f"/admin/bookings/booking/{moved.pk}/change/", {
                        "user": moved.user_id, "room": self.room.pk, "status": "CONFIRMED",
                        "start_time_0": f"{start:%Y-%m-%d}", "start_time_1": f"{start:%H:%M:%S}",
                        "end_time_0": f"{end:%Y-%m-%d}", "end_time_1": f"{end:%H:%M:%S}"})
                finally:
                    connection.close()

            threads = [threading.Thread(target=f) for f in (student, admin)]
            [t.start() for t in threads]
            [t.join() for t in threads]
            self.assertEqual(Booking.objects.filter(start_time=self.start).count(), 1)


class BusyTests(BookingCase):
    def test_deadlock_is_tried_again(self):
        calls = []

        @services.retry_deadlock
        def job():
            calls.append(1)
            if len(calls) < 3:
                raise OperationalError(1213, "Deadlock found")
            return "saved"

        with patch.object(services, "connection", in_atomic_block=False), patch.object(services, "sleep"):
            self.assertEqual(job(), "saved")

    @override_settings(TIDY_SECONDS=60)
    def test_many_page_views_tidy_once(self):
        with patch.dict(services._tidy, last=-1000.0), patch.object(services, "finish_bookings") as finish:
            [self.client.get("/api/bookings/") for _ in range(5)]
        self.assertEqual(finish.call_count, 1)


class DoorTests(BookingCase):
    def sync(self, key=None):
        return APIClient().get("/api/device/sync/", headers={"Authorization": f"Device ROOM-A:{key or self.key}"})

    def test_sync_needs_the_key(self):
        self.assertEqual(self.sync("wrong").status_code, 403)
        self.assertEqual(APIClient().get("/api/device/sync/").status_code, 403)

    def test_sync_only_sends_paid_bookings(self):
        self.book()
        paid = self.paid(self.make_user("mei"), hours=1)
        with patch("django.utils.timezone.now", return_value=self.start):
            data = self.sync().json()
        self.assertEqual([b["id"] for b in data["bookings"]], [paid.pk])
        self.assertEqual(list(data["faces"]), [str(paid.user_id)])

    def test_early_entry_waits_for_the_previous_booking(self):
        first = self.paid()
        second = self.paid(self.make_user("mei"), hours=1)
        self.assertEqual(services.access_from(first), self.start - timedelta(minutes=10))
        self.assertEqual(services.access_from(second), self.end)

    def test_scan_checks_in_once(self):
        booking = self.paid()
        data = self.scan(booking)
        self.scan(booking, event_id=data["event_id"])
        log = AccessLog.objects.get()
        self.assertEqual((log.result, log.door, log.user, log.camera.name), ("GRANTED", "OPENED", self.user, "Door camera"))
        self.check(booking, "CHECKED_IN", "SUCCESS")

    def test_times_for_the_countdowns(self):
        waiting, paid = self.book(), self.paid(hours=2)
        data = {b["id"]: b for b in self.client.get("/api/bookings/").json()}
        parse = lambda value: value and datetime.fromisoformat(value)
        self.assertEqual(parse(data[waiting.pk]["pay_before"]), waiting.created_at + timedelta(minutes=10))
        self.assertIsNone(data[waiting.pk]["opens_at"])
        self.assertIsNone(data[paid.pk]["pay_before"])
        self.assertEqual(parse(data[paid.pk]["opens_at"]), paid.start_time - timedelta(minutes=10))

    def test_admin_summary(self):
        now = timezone.now()
        booking = self.paid()
        self.scan(booking, at=now)
        self.scan(booking, at=now, granted=False, door="NOT_OPENED")
        self.scan(booking, at=now - timedelta(days=2))
        Inspection.objects.create(booking=booking, result="UNSURE")
        self.assertEqual(self.client.get("/api/admin/summary/").status_code, 403)
        self.client.force_authenticate(self.make_user("boss", role="ADMIN"))
        self.assertEqual(self.client.get("/api/admin/summary/").json(),
                         {"scans": 2, "opened": 1, "failed": 0, "not_opened": 1, "to_review": 1, "failed_refunds": []})

    def test_unknown_face_and_bad_messages(self):
        booking = self.paid()
        self.scan(booking, user_id=None, booking_id=None, granted=False, door="NOT_OPENED", reason="Face not recognised")
        self.assertEqual(AccessLog.objects.get().result, "DENIED")
        for topic, payload in [("rooms/ROOM-A/scan", b"not encrypted"), ("rooms/NOPE/scan", b"{}"),
                               ("rooms/ROOM-A/scan", b"\xff")]:
            handle_message(topic, payload)
        self.send([])
        self.assertEqual(AccessLog.objects.count(), 1)

    def test_a_pi_cannot_check_in_another_room(self):
        booking = self.paid()
        room = Room.objects.create(code="ROOM-B", name="Room B", location="x", capacity=1)
        other = Device.hash_key(Device.objects.create(room=room, name="Pi B").issue_key())
        data = {"event_id": str(uuid.uuid4()), "scanned_at": self.start.isoformat(), "user_id": self.user.pk,
                "booking_id": booking.pk, "granted": True, "door": "OPENED", "reason": ""}
        for code in ("ROOM-B", "ROOM-A"):               # as itself, and pretending to be the Pi of room A
            handle_message(f"rooms/{code}/scan", pi.encrypt(other, "scan", data))
        self.check(booking, "CONFIRMED", "SUCCESS")

    def test_heartbeat(self):
        self.send({}, kind="scan", topic="heartbeat")   # made for something else
        old = pi._box(Device.hash_key(self.key), "heartbeat").encrypt_at_time(b"{}", int(time.time()) - 300)
        handle_message("rooms/ROOM-A/heartbeat", old)
        self.assertIsNone(Device.objects.get().last_seen)
        self.send({}, kind="heartbeat", topic="heartbeat")
        self.assertIsNotNone(Device.objects.get().last_seen)


class PiAdminTests(BookingCase):
    """The Pi admin page of the website, with a pretend Pi behind the MQTT broker."""

    def setUp(self):
        super().setUp()
        self.url = f"/api/admin/rooms/{self.room.pk}/pi/"
        self.client.force_authenticate(self.make_user("boss", role="ADMIN"))
        self.secret = Device.hash_key(self.key)

    def get(self, url="", key=None, **changes):
        def answer(link, code, request_id, payload):
            self.request = pi.decrypt(self.secret, "request", payload, 60)
            reply = {"id": request_id, "scans": [], "photo": base64.b64encode(JPEG).decode()} | changes
            return pi.encrypt(key or self.secret, "reply", reply)
        with patch.object(pi.Link, "ask", answer):
            return self.client.get(self.url + url)

    def test_scans_and_photo(self):
        response = self.get("?date=2026-12-30&status=FAILED&page=2")
        self.assertEqual((response.status_code, response.json()["code"]), (200, "ROOM-A"))
        self.assertEqual([self.request[k] for k in ("what", "date", "status", "page")],
                         ["scans", "2026-12-30", "FAILED", 2])
        photo = self.get("photo/5/")
        self.assertEqual((photo.content, photo["Cache-Control"]), (JPEG, "private, no-store"))
        self.assertEqual(self.get("photo/5/", photo=None).status_code, 404)
        self.assertEqual(self.get("?date=today").status_code, 400)

    def test_answer_with_the_wrong_key_or_for_another_request(self):
        self.assertEqual(self.get(key="other").status_code, 503)
        self.assertEqual(self.get(id="another").status_code, 503)

    def test_pi_offline(self):
        with patch.object(pi.Link, "ask", side_effect=pi.PiError("The Pi is offline.")):
            response = self.client.get(self.url)
        self.assertEqual((response.status_code, response.json()["detail"]), (503, "The Pi is offline."))

    def test_only_admins_and_only_registered_pis(self):
        self.client.force_authenticate(self.user)
        self.assertEqual([self.get().status_code, self.get("photo/5/").status_code], [403, 403])
        self.client.force_authenticate(get_user_model().objects.get(username="boss"))
        Device.objects.update(is_active=False)
        self.assertEqual(self.get().status_code, 404)


@override_settings(MEDIA_ROOT=tempfile.mkdtemp())
class DepositTests(BookingCase):
    def photo(self, booking, moment, now=None):
        with patch("django.utils.timezone.now", return_value=now or self.end + timedelta(minutes=2)):
            return APIClient().post("/api/device/room-photo/",
                                    {"booking_id": booking.pk, "moment": moment,
                                     "photo": SimpleUploadedFile("a.jpg", JPEG)},
                                    headers={"Authorization": f"Device ROOM-A:{self.key}"})

    def session(self, result):
        """Book, pay, enter, leave, and let the "AI" give this result."""
        booking = self.paid()
        self.scan(booking)
        services.finish_bookings(self.end)
        with patch("bookings.rubbish.check", return_value=rubbish._verdict(result, 0.9, "")):
            self.assertEqual(self.photo(booking, "after").status_code, 200)
        return booking

    def test_clean_room_refunds(self):
        booking = self.session("CLEAN")
        self.check(booking, "COMPLETED", "REFUND_PENDING")
        payments.process_refunds()
        self.check(booking, "COMPLETED", "REFUNDED")

    def test_dirty_room_forfeits_and_admin_can_overrule(self):
        booking = self.session("DIRTY")
        self.check(booking, "COMPLETED", "FORFEITED")
        url = f"/api/admin/inspections/{booking.inspection.pk}/review/"
        self.assertEqual(self.client.post(url, {"clean": True}, format="json").status_code, 403)
        self.client.force_authenticate(self.make_user("boss", role="ADMIN"))
        self.assertEqual(self.client.post(url, {"clean": True}, format="json").status_code, 200)
        self.check(booking, "COMPLETED", "REFUND_PENDING")
        self.assertEqual(self.client.post(url, {"clean": False}, format="json").status_code, 400)

    def test_unsure_waits_for_admin(self):
        self.check(self.session("UNSURE"), "COMPLETED", "SUCCESS")

    def test_after_photo_is_refused_during_the_session(self):
        booking = self.paid()
        self.assertEqual(self.photo(booking, "before", self.start).status_code, 200)
        self.assertEqual(self.photo(booking, "after", self.start).status_code, 400)

    def test_no_show_forfeits(self):
        booking = self.paid()
        self.online_until(self.end)
        services.finish_bookings(self.end)
        self.check(booking, "NO_SHOW", "FORFEITED")

    def test_late_scan_undoes_the_no_show(self):
        booking = self.paid()
        self.online_until(self.end)
        services.finish_bookings(self.end)
        with patch("bookings.rubbish.check", return_value=rubbish._verdict("CLEAN", 0, "")):
            self.photo(booking, "after")
        self.check(booking, "NO_SHOW", "FORFEITED")
        self.scan(booking)
        self.check(booking, "COMPLETED", "REFUND_PENDING")

    def test_no_show_only_after_the_end(self):
        booking = self.paid()
        services.finish_bookings(self.end - timedelta(seconds=1))
        self.check(booking, "CONFIRMED", "SUCCESS")

    def test_working_pi_does_not_ask_an_admin(self):
        self.paid()
        self.online_until(self.end - timedelta(seconds=40))     # its last contact was just before the end
        services.finish_bookings(self.end)
        self.assertFalse(Inspection.objects.exists())

    def test_pi_offline_keeps_the_deposit_but_an_admin_can_return_it(self):
        booking = self.paid()
        self.online_until(self.start)
        services.finish_bookings(self.end)
        self.check(booking, "NO_SHOW", "FORFEITED")
        inspection = Inspection.objects.get()
        self.assertEqual(inspection.result, "UNSURE")
        self.client.force_authenticate(self.make_user("boss", role="ADMIN"))
        self.client.post(f"/api/admin/inspections/{inspection.pk}/review/", {"clean": True}, format="json")
        self.check(booking, "NO_SHOW", "REFUND_PENDING")

    def test_offline_pi_sends_its_scan_later(self):
        booking = self.paid()
        services.finish_bookings(self.end)
        self.scan(booking)
        self.check(booking, "COMPLETED", "SUCCESS")

    def test_checked_in_student_is_not_a_no_show(self):
        booking = self.paid()
        self.scan(booking)
        services.finish_bookings(self.end)
        self.check(booking, "COMPLETED", "SUCCESS")

    def test_opening_my_bookings_applies_the_rule(self):
        booking = self.paid()
        past = timezone.now() - timedelta(hours=3)
        Booking.objects.filter(pk=booking.pk).update(start_time=past, end_time=past + timedelta(hours=1))
        [shown] = self.client.get("/api/bookings/").json()
        self.assertEqual((shown["status"], shown["deposit_status"]), ("NO_SHOW", "FORFEITED"))

    def test_missing_photo_asks_an_admin(self):
        booking = self.paid()
        self.scan(booking)
        services.finish_bookings(self.end + timedelta(hours=2))
        self.check(booking, "COMPLETED", "SUCCESS")
        self.assertEqual(Inspection.objects.get().result, "UNSURE")

    def test_snapshot_and_private_photo(self):
        event = self.scan(self.paid())["event_id"]
        device = {"Authorization": f"Device ROOM-A:{self.key}"}
        send = lambda e, data: APIClient().post("/api/device/snapshot/", {
            "event_id": e, "photo": SimpleUploadedFile("a.jpg", data)}, headers=device).status_code
        self.assertEqual([send(event, JPEG), send(str(uuid.uuid4()), JPEG), send(event, b"<html>")], [204, 404, 400])
        url = f"/api/admin/access-logs/{AccessLog.objects.get().pk}/photo/"
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_authenticate(self.make_user("boss", role="ADMIN"))
        self.assertEqual(b"".join(self.client.get(url).streaming_content), JPEG)
        row = self.client.get("/api/admin/access-logs/?door=OPENED").json()["results"][0]
        self.assertEqual(row["person"], {"name": "ali", "matric_no": "Aali"})
        services.delete_old_photos(timezone.now() + timedelta(days=31))
        self.assertEqual(AccessLog.objects.get().snapshot, "")


class RubbishDecisionTests(TestCase):
    def test_decide(self):
        item = lambda score: {"box": [0, 0, 1, 1], "score": score}
        for before, after, expected in [
            ([], [], "CLEAN"), (None, [], "CLEAN"), ([], [item(.3)], "UNSURE"), ([], [item(.8)], "DIRTY"),
            (None, [item(.8)], "UNSURE"), ([item(.8)], [item(.8)], "UNSURE"), ([item(.8)], [item(.8)] * 2, "DIRTY"),
        ]:
            self.assertEqual(rubbish.decide(before, after)["result"], expected)

    def test_without_a_model_an_admin_decides(self):
        with override_settings(RUBBISH_MODEL=""):
            self.assertEqual(rubbish.check(None, None)["result"], "UNSURE")
