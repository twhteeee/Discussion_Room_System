"""A waiting list on the SD card for everything the website must receive.
Items are only removed after the website or the broker confirmed them, so nothing is lost while offline."""
import json
import ssl
import time
from pathlib import Path

import certifi
import paho.mqtt.client as mqtt
import requests

import config
import remote_admin
import secure
from scan_logger import get_conn

SCHEMA = """
CREATE TABLE IF NOT EXISTS outbox (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    kind       TEXT NOT NULL,          -- "scan" goes by MQTT; "snapshot" and "room-photo" go by HTTPS
    payload    TEXT NOT NULL,          -- JSON
    file       TEXT,                   -- photo to upload
    created_at REAL NOT NULL
);
"""
KEEP_TRYING = 3 * 24 * 60 * 60         # seconds


def init():
    conn = get_conn()
    conn.executescript(SCHEMA)
    conn.close()


def add(kind, payload, file=None):
    conn = get_conn()
    try:
        conn.execute("INSERT INTO outbox (kind, payload, file, created_at) VALUES (?, ?, ?, ?)",
                     (kind, json.dumps(payload), str(file) if file else None, time.time()))
        conn.commit()
    finally:
        conn.close()


def auth_header():
    return {"Authorization": f"Device {config.ROOM_ID}:{config.DEVICE_KEY}"}


class Sender:
    def __init__(self):
        self.mqtt = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"pi-{config.ROOM_ID}")
        self.mqtt.username_pw_set(config.MQTT_USERNAME, config.MQTT_PASSWORD)
        if config.MQTT_TLS:
            self.mqtt.tls_set(ca_certs=config.MQTT_CA_CERT or certifi.where(), tls_version=ssl.PROTOCOL_TLS_CLIENT)
        self.mqtt.on_connect = self.on_connect
        self.mqtt.on_message = self.on_message
        self.mqtt.connect_async(config.MQTT_HOST, config.MQTT_PORT, keepalive=60)
        self.mqtt.loop_start()         # connects and reconnects in the background
        self.last_heartbeat = 0.0

    def on_connect(self, client, userdata, flags, reason, properties):
        if reason.is_failure:
            print(f"The MQTT broker refused this Pi ({reason}). Check MQTT_USERNAME and MQTT_PASSWORD in .env")
        else:
            print("Connected to the MQTT broker")
            client.subscribe(f"rooms/{config.ROOM_ID}/request", qos=1)

    def on_message(self, client, userdata, message):
        """The website asks for something to show on its Pi admin page."""
        try:
            result = remote_admin.answer(message.payload)
        except Exception as error:         # a bad request must not stop the door
            print(f"Pi admin page: {type(error).__name__}: {error}")
            return
        if result:
            client.publish(f"rooms/{config.ROOM_ID}/reply/{result[0]}", result[1], qos=1)

    def run_once(self):
        if self.mqtt.is_connected() and time.time() - self.last_heartbeat > 60:
            self.mqtt.publish(f"rooms/{config.ROOM_ID}/heartbeat", secure.encrypt("heartbeat", {}))
            self.last_heartbeat = time.time()
        conn = get_conn()
        try:
            for item in conn.execute("SELECT * FROM outbox ORDER BY id LIMIT 50").fetchall():
                # A photo that keeps failing must not block the items behind it
                if self._send(item) or time.time() - item["created_at"] > KEEP_TRYING:
                    conn.execute("DELETE FROM outbox WHERE id = ?", (item["id"],))
                    conn.commit()
                    if item["kind"] == "room-photo" and item["file"]:
                        Path(item["file"]).unlink(missing_ok=True)
        finally:
            conn.close()

    def _send(self, item):
        """True when the item is finished (delivered, or refused for good)."""
        if item["kind"] == "scan":
            if not self.mqtt.is_connected():
                return False
            info = self.mqtt.publish(f"rooms/{config.ROOM_ID}/scan",
                                     secure.encrypt("scan", json.loads(item["payload"])), qos=1)
            try:
                info.wait_for_publish(10)
            except (RuntimeError, ValueError):
                return False
            return info.is_published()

        file = Path(item["file"])
        if not file.exists():
            return True
        try:
            response = requests.post(f"{config.SERVER_URL}/api/device/{item['kind']}/", headers=auth_header(),
                                     data=json.loads(item["payload"]),
                                     files={"photo": ("photo.jpg", file.read_bytes(), "image/jpeg")}, timeout=30)
        except requests.RequestException:
            return False
        if response.ok:
            return True
        if response.status_code == 404 and item["kind"] == "snapshot":
            return False               # normal: the photo was faster than its scan
        print(f"The website answered {response.status_code} for a {item['kind']}: {response.text[:200]}")
        return response.status_code in (400, 404, 413)     # it will never accept this one; other errors: try again
