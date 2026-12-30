"""Talk to the Raspberry Pis over MQTT.

Every message is encrypted with a key that only this website and that one Pi know. So the MQTT broker (EMQX is an
outside company) cannot read it, and a Pi cannot pretend to be another room. The Pi has the same code in secure.py.

    rooms/<code>/scan, heartbeat     Pi -> website, read by the mqtt_listener command
    rooms/<code>/request             website -> Pi, for the Pi admin page
    rooms/<code>/reply/<id>          Pi -> website, the answer
"""
import base64
import hmac
import json
import logging
import ssl
import threading
import uuid

import certifi
import paho.mqtt.client as mqtt
from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings

logger = logging.getLogger(__name__)
WAIT = 5            # seconds for the broker, and again for the Pi


class PiError(Exception):
    """The message is shown to the admin."""


def _box(key_hash, kind):
    # A different key for each kind of message, so a recorded scan cannot be sent again as something else
    return Fernet(base64.urlsafe_b64encode(hmac.digest(key_hash.encode(), kind.encode(), "sha256")))


def encrypt(key_hash, kind, data):
    return _box(key_hash, kind).encrypt(json.dumps(data).encode())


def decrypt(key_hash, kind, payload, max_age=None):
    """Return the data, or None if it was not made with this key or is older than max_age seconds."""
    try:
        return json.loads(_box(key_hash, kind).decrypt(payload, ttl=max_age))
    except (InvalidToken, ValueError):
        return None


def new_client(client_id, **options):
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=client_id, **options)
    if settings.MQTT_USERNAME:
        client.username_pw_set(settings.MQTT_USERNAME, settings.MQTT_PASSWORD)
    if settings.MQTT_TLS:
        client.tls_set(ca_certs=settings.MQTT_CA_CERT or certifi.where(), tls_version=ssl.PROTOCOL_TLS_CLIENT)
    return client


class Link:
    """One connection for all requests of this Django process. It opens with the first request."""

    def __init__(self):
        self.lock = threading.Lock()
        self.client = None
        self.ready = threading.Event()
        self.waiting = {}                   # request id -> [event, payload]

    def start(self):
        with self.lock:
            if self.client is None:
                client = new_client(f"web-{uuid.uuid4().hex[:12]}")
                client.on_connect = self.on_connect
                client.on_subscribe = lambda *args: self.ready.set()
                client.on_disconnect = lambda *args: self.ready.clear()
                client.on_message = self.on_message
                client.connect_async(settings.MQTT_HOST, settings.MQTT_PORT, keepalive=60)
                client.loop_start()
                self.client = client

    def on_connect(self, client, userdata, flags, reason, properties):
        if reason.is_failure:
            logger.error("The MQTT broker refused the connection: %s", reason)
        else:
            client.subscribe("rooms/+/reply/+", qos=1)

    def on_message(self, client, userdata, message):
        waiting = self.waiting.get(message.topic.rsplit("/", 1)[1])
        if waiting:
            waiting[1] = message.payload
            waiting[0].set()

    def ask(self, code, request_id, payload):
        self.start()
        if not self.ready.wait(WAIT):
            raise PiError("The website cannot reach the MQTT broker. Check the MQTT settings in backend/.env.")
        waiting = self.waiting[request_id] = [threading.Event(), None]
        try:
            self.client.publish(f"rooms/{code}/request", payload, qos=1)
            if not waiting[0].wait(WAIT):
                raise PiError("The Pi is offline. Check that door_service.py is running and has internet.")
            return waiting[1]
        finally:
            del self.waiting[request_id]


link = Link()


def ask(device, what, **options):
    """Ask a Pi for something and wait for the answer."""
    request_id = uuid.uuid4().hex
    request = encrypt(device.api_key_hash, "request", {"id": request_id, "what": what, **options})
    reply = decrypt(device.api_key_hash, "reply", link.ask(device.room.code, request_id, request))
    if reply is None or reply.get("id") != request_id:
        raise PiError("The answer of the Pi could not be read. Check its DEVICE_KEY.")
    return reply
