"""Settings for the Pi admin page and the scan logger.
Values come from the .env file in this folder."""
import os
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
SECRET_KEY = os.getenv("FLASK_SECRET_KEY", "change-me")

# Web server
HOST = os.getenv("ADMIN_HOST", "0.0.0.0")   # 0.0.0.0 = reachable from other devices on the network
PORT = int(os.getenv("ADMIN_PORT", "5000"))
