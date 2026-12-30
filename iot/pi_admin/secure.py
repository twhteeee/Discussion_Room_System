"""Encrypts everything this Pi sends over MQTT with its own DEVICE_KEY, so the broker cannot read names or faces.
The website has the same code in backend/rooms/pi.py."""
import base64
import hashlib
import hmac
import json

from cryptography.fernet import Fernet, InvalidToken

import config


def _box(kind):
    key_hash = hashlib.sha256(config.DEVICE_KEY.encode()).hexdigest()
    return Fernet(base64.urlsafe_b64encode(hmac.digest(key_hash.encode(), kind.encode(), "sha256")))


def encrypt(kind, data):
    return _box(kind).encrypt(json.dumps(data).encode())


def decrypt(kind, payload, max_age=None):
    """Return the data, or None if it was not made with this key or is older than max_age seconds."""
    try:
        return json.loads(_box(kind).decrypt(payload, ttl=max_age))
    except (InvalidToken, ValueError):
        return None
