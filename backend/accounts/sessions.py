"""Ends a login after SESSION_COOKIE_AGE (1 hour) without use.

The website refreshes itself every few seconds. That is not use, so the browser adds the header "X-Active: 1" when the
person really clicked, typed or scrolled. Pages of Django admin do not refresh themselves, so there every request counts.
"""
import time

from django.conf import settings
from django.contrib.auth import SESSION_KEY, logout
from django.contrib.auth.signals import user_logged_in
from django.dispatch import receiver
from rest_framework.authentication import SessionAuthentication

SAVE_EVERY = 30        # seconds, so a busy user does not write to the database with every click


@receiver(user_logged_in)
def start_clock(request, **kwargs):
    request.session["last_used"] = int(time.time())


class IdleLogout:
    """Middleware, after AuthenticationMiddleware."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if SESSION_KEY in request.session:
            now = int(time.time())
            idle = now - request.session.get("last_used", 0)
            if idle >= settings.SESSION_COOKIE_AGE:
                logout(request)
            elif idle >= SAVE_EVERY and (request.headers.get("X-Active") == "1" or not request.path.startswith("/api/")):
                request.session["last_used"] = now
        return self.get_response(request)


class LoginSession(SessionAuthentication):
    """Answers 401 (not 403) when nobody is logged in, so the website knows that it must show the login page."""

    def authenticate_header(self, request):
        return "Session"
