"""Settings for the Pi admin page and the scan logger.
Values come from the .env file in this folder."""
import os
import secrets
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

# Which discussion room this Raspberry Pi is installed at
ROOM_ID = os.getenv("ROOM_ID", "ROOM-A")

# Where scan records and face snapshots are stored
DATA_DIR = BASE_DIR / "data"
SNAPSHOT_DIR = DATA_DIR / "snapshots"
DB_PATH = DATA_DIR / "scans.db"

# Admin page login
ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD_HASH = os.getenv("ADMIN_PASSWORD_HASH", "")
SECRET_KEY = os.getenv("FLASK_SECRET_KEY") or secrets.token_hex(32)   # random = log in again after a restart

# Web server
HOST = os.getenv("ADMIN_HOST", "0.0.0.0")   # 0.0.0.0 = reachable from other devices on the network
PORT = int(os.getenv("ADMIN_PORT", "5000"))

# Main website (Django). DEVICE_KEY is printed by: python manage.py register_pi <room code>
SERVER_URL = os.getenv("SERVER_URL", "http://localhost:8000").rstrip("/")
DEVICE_KEY = os.getenv("DEVICE_KEY", "")
STATE_FILE = DATA_DIR / "state.json"          # last copy of the bookings, used while offline

# MQTT broker (EMQX Cloud, or Mosquitto with the room ID as username)
MQTT_HOST = os.getenv("MQTT_HOST") or "localhost"
MQTT_PORT = int(os.getenv("MQTT_PORT", "8883"))
MQTT_USERNAME = os.getenv("MQTT_USERNAME") or ROOM_ID
MQTT_PASSWORD = os.getenv("MQTT_PASSWORD", "")
MQTT_TLS = os.getenv("MQTT_TLS", "True") == "True"
MQTT_CA_CERT = os.getenv("MQTT_CA_CERT", "") or None       # only needed for your own broker

# Cameras: a number (0 = /dev/video0) or a video/image file for testing. Empty = no camera.
DOOR_CAMERA = os.getenv("DOOR_CAMERA", "0")
ROOM_CAMERA = os.getenv("ROOM_CAMERA", "")

# Door lock
LOCK_DRIVER = os.getenv("LOCK_DRIVER", "mock")               # "gpio" on the Pi, "mock" only prints
LOCK_PIN = int(os.getenv("LOCK_PIN", "17"))                  # GPIO number, not the pin position
LOCK_ACTIVE_HIGH = os.getenv("LOCK_ACTIVE_HIGH", "True") == "True"   # many relay boards need False
UNLOCK_SECONDS = float(os.getenv("UNLOCK_SECONDS", "5"))

# Face recognition
MATCH_THRESHOLD = float(os.getenv("MATCH_THRESHOLD", "0.45"))   # OpenCV suggests 0.363; higher is stricter
PHOTO_KEEP_DAYS = 30
