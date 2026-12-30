"""Limits the number of tries (login, register, face scan). The counters are in the database, so all server
processes share them. Every minute or hour has its own counter, and the increase is one SQL statement, so many
requests at the same moment are all counted."""
import hashlib
import time

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import F
from rest_framework.throttling import BaseThrottle

from .models import TryCount


def client_address(request):
    """Our proxy (Caddy or Vite) runs on this machine and adds the real address at the end of X-Forwarded-For.
    Anything before it, or sent without our proxy, can be made up by the visitor."""
    address = request.META.get("REMOTE_ADDR", "")
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if address in ("127.0.0.1", "::1") and forwarded:
        address = forwarded.split(",")[-1].strip()
    return address


def count_try(name, who, seconds, now=None):
    """Count this try and return how many there were in the current period."""
    period = int((now or time.time()) // seconds)
    # Hashed, so the table holds no email or IP addresses
    key = hashlib.sha256(f"{name}|{who}|{period}".encode()).hexdigest()
    counter = TryCount.objects.filter(key=key)
    if not counter.update(count=F("count") + 1):
        try:
            with transaction.atomic():
                TryCount.objects.create(key=key, count=1, ends_at=(period + 1) * seconds)
        except IntegrityError:                 # another request created it just now
            counter.update(count=F("count") + 1)
    return counter.values_list("count", flat=True).get()


class Limit(BaseThrottle):
    """TRY_LIMITS[name] = (most tries, seconds)."""

    def __init__(self, name, who):
        self.name, self.who = name, who

    def allow_request(self, request, view):
        most, self.seconds = settings.TRY_LIMITS[self.name]
        return count_try(self.name, self.who, self.seconds) <= most

    def wait(self):
        return self.seconds - time.time() % self.seconds


def delete_old_tries():
    TryCount.objects.filter(ends_at__lt=time.time()).delete()
