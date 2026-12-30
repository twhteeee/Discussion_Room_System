"""Many made-up students use the website at the same moment. Only works on a test database, see deploy/README.md."""
import asyncio
import json
import secrets
import ssl
import time
from collections import Counter
from datetime import datetime, timedelta
from importlib import import_module
from urllib.parse import urlsplit

from django.conf import settings
from django.contrib.auth import BACKEND_SESSION_KEY, HASH_SESSION_KEY, SESSION_KEY, get_user_model
from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.db.models import Count
from django.utils import timezone

from accounts.models import FaceEmbedding
from bookings.models import Booking
from rooms.models import Room

PASSWORD = "load-Test-Password-1"
CSRF = secrets.token_hex(16)


async def send(url, method, path, session="", data=None):
    """One HTTP request like a browser makes. Returns (status, seconds)."""
    start, site = time.perf_counter(), urlsplit(url)
    secure = site.scheme == "https"
    body = json.dumps(data).encode() if data is not None else b""
    head = (f"{method} {path} HTTP/1.1\r\nHost: {site.netloc}\r\nConnection: close\r\nOrigin: {url}\r\n"
            f"Referer: {url}/\r\nCookie: sessionid={session}; csrftoken={CSRF}\r\nX-CSRFToken: {CSRF}\r\nX-Active: 1\r\n"
            f"Content-Type: application/json\r\nContent-Length: {len(body)}\r\n\r\n")
    try:
        async with asyncio.timeout(120):
            for attempt in range(5):           # like a browser, try again if the computer's waiting line is full
                try:
                    reader, writer = await asyncio.open_connection(
                        site.hostname, site.port or (443 if secure else 80),
                        ssl=ssl.create_default_context() if secure else None)
                    break
                except ConnectionRefusedError:
                    if attempt == 4:
                        raise
                    await asyncio.sleep(0.2)
            writer.write(head.encode() + body)
            answer = await reader.read()
            writer.close()
        return int(answer.split(b" ", 2)[1]), time.perf_counter() - start
    except (OSError, TimeoutError, IndexError, ValueError) as error:
        return type(error).__name__, time.perf_counter() - start


class Command(BaseCommand):
    help = "Let many made-up students book at the same moment. Only on a database whose name starts with test_."

    def add_arguments(self, parser):
        parser.add_argument("--url", action="append", help="address of the server, repeat it for several processes")
        parser.add_argument("--users", type=int, default=1000)
        parser.add_argument("--logins", action="store_true", help="also log everybody in at the same moment (slow)")

    def handle(self, users, logins, **options):
        if not str(connection.settings_dict["NAME"]).startswith("test_"):
            raise CommandError("This fills the database with made-up students. Set DB_NAME to a database that starts with test_.")
        self.urls = [url.rstrip("/") for url in options["url"] or ["http://127.0.0.1:8000"]]
        students, sessions, rooms = self.prepare(users)
        tomorrow = timezone.localdate() + timedelta(days=1)
        first = datetime(tomorrow.year, tomorrow.month, tomorrow.day, settings.OPEN_HOUR,
                         tzinfo=timezone.get_default_timezone())

        def booking(room, day, hour):
            start = first + timedelta(days=day, hours=hour)
            return {"room": room.pk, "start_time": start.isoformat(), "end_time": (start + timedelta(hours=1)).isoformat()}

        hours = settings.CLOSE_HOUR - settings.OPEN_HOUR
        self.together("Everybody opens the slots of a room", [("GET", f"/api/rooms/{rooms[i % len(rooms)].pk}/slots/?date={tomorrow}", s)
                                                         for i, s in enumerate(sessions)])
        self.together("Everybody opens My bookings", [("GET", "/api/bookings/", s) for s in sessions])
        same = self.together("Everybody books the SAME slot", [("POST", "/api/bookings/", s, booking(rooms[0], 0, 0)) for s in sessions])
        Booking.objects.all().delete()
        slots = [booking(r, d, h) for r in rooms for d in range(settings.MAX_DAYS_AHEAD - 1) for h in range(hours)]
        other = self.together("Everybody books a DIFFERENT slot", [("POST", "/api/bookings/", s, slots[i]) for i, s in enumerate(sessions)])
        if logins:
            self.together("Everybody logs in", [("POST", "/api/auth/login/", "", {"email": u.email, "password": PASSWORD})
                                           for u in students])
        double = (Booking.objects.values("room", "start_time").annotate(n=Count("pk")).filter(n__gt=1).count())
        good = same == {201: 1, 400: users - 1} and other == {201: users} and not double
        self.stdout.write(f"Double bookings: {double}\n{'PASSED' if good else 'FAILED'}: the booking answers "
                          f"are {'as expected' if good else 'NOT as expected'}")

    def prepare(self, users):
        User, now = get_user_model(), int(time.time())
        User.objects.filter(username__startswith="load-").delete()
        Room.objects.filter(code__startswith="LOAD-").delete()
        password = make_password(PASSWORD)
        User.objects.bulk_create(User(username=f"load-{i}", email=f"load-{i}@student.upm.edu.my", matric_no=f"L{i}",
                                      password=password) for i in range(users))
        students = list(User.objects.filter(username__startswith="load-"))
        FaceEmbedding.objects.bulk_create(FaceEmbedding(user=u, vector=[1.0] + [0.0] * 127, consent_given=True)
                                          for u in students)
        Room.objects.bulk_create(Room(code=f"LOAD-{i}", name=f"Load {i}", location="Test", capacity=6) for i in range(10))
        store, sessions = import_module(settings.SESSION_ENGINE).SessionStore, []
        for user in students:
            session = store()
            session.update({SESSION_KEY: str(user.pk), BACKEND_SESSION_KEY: settings.AUTHENTICATION_BACKENDS[0],
                            HASH_SESSION_KEY: user.get_session_auth_hash(), "last_used": now})
            session.create()
            sessions.append(session.session_key)
        return students, sessions, list(Room.objects.filter(code__startswith="LOAD-"))

    def together(self, title, requests):
        async def send_all():
            return await asyncio.gather(*(send(self.urls[i % len(self.urls)], *r) for i, r in enumerate(requests)))
        start = time.perf_counter()
        results = asyncio.run(send_all())
        total, seconds = time.perf_counter() - start, sorted(s for _, s in results)
        statuses = Counter(status for status, _ in results)
        self.stdout.write(f"{title}: {dict(statuses)}\n    half within {seconds[len(seconds) // 2]:.2f} s, 95% within "
                          f"{seconds[int(len(seconds) * 0.95)]:.2f} s, all within {total:.2f} s")
        return statuses
