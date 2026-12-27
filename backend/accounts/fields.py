"""A JSON column that is encrypted in the database. Used for face data."""
import json

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.db import models


def _fernet():
    try:
        return Fernet(settings.FACE_KEY)
    except (ValueError, TypeError):
        raise ImproperlyConfigured("FACE_KEY in backend/.env is missing or wrong. See .env.example to create one.")


def encrypt(value):
    return _fernet().encrypt(json.dumps(value).encode()).decode()


def decrypt(token):
    try:
        return json.loads(_fernet().decrypt(token.encode()))
    except InvalidToken:
        raise ImproperlyConfigured("The face data was encrypted with another FACE_KEY. Put the old key back in backend/.env.")


class EncryptedJSONField(models.TextField):
    def get_prep_value(self, value):
        return None if value is None else encrypt(value)

    def from_db_value(self, value, expression, connection):
        return None if value is None else decrypt(value)
