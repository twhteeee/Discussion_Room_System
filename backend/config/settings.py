from pathlib import Path
import os
import sys
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

SECRET_KEY = os.getenv("DJANGO_SECRET_KEY")
DEBUG = os.getenv("DJANGO_DEBUG", "False") == "True"


def env_list(name, default=""):
    return [v.strip() for v in os.getenv(name, default).split(",") if v.strip()]


# Add your laptop's IP address here when testing with a phone or the Pi
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")

# The Vite dev server (or your HTTPS proxy) tells Django when the browser used HTTPS.
# Set this to False if Django can be reached directly from the internet.
if os.getenv("DJANGO_BEHIND_PROXY", "True") == "True":
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
if not DEBUG:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # third-party
    "rest_framework",
    "corsheaders",
    # your apps
    "accounts",
    "rooms",
    "bookings",
    "payments",
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",   # must be near the top
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "accounts.sessions.IdleLogout",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
DJANGO_ADMIN_URL = os.getenv("DJANGO_ADMIN_URL", "admin/")   # the website has its own /admin page, so the real server uses another path
WSGI_APPLICATION = "config.wsgi.application"
AUTH_USER_MODEL = "accounts.User"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

if "test" in sys.argv:      # real password hashing is slow on purpose, tests do not need it
    PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.mysql",
        "NAME": os.getenv("DB_NAME"),
        "USER": os.getenv("DB_USER"),
        "PASSWORD": os.getenv("DB_PASSWORD"),
        "HOST": os.getenv("DB_HOST"),
        "PORT": os.getenv("DB_PORT"),
        # Seconds that a connection is reused. Keep 0 with runserver, the real server uses 60
        "CONN_MAX_AGE": int(os.getenv("DB_CONN_MAX_AGE", "0")),
        "CONN_HEALTH_CHECKS": True,
        "OPTIONS": {"charset": "utf8mb4"},
    }
}
if os.getenv("DB_ENGINE") == "sqlite":      # quick tests without MySQL
    DATABASES = {"default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": os.getenv("SQLITE_PATH", BASE_DIR / "test.sqlite3"),
        "OPTIONS": {"timeout": 20, "transaction_mode": "IMMEDIATE"},
    }}

LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Kuala_Lumpur"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "static_files"        # python manage.py collectstatic, only for the real server
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Allow the React dev server to call the API
CORS_ALLOWED_ORIGINS = ["http://localhost:5173"]
CORS_ALLOW_CREDENTIALS = True

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["accounts.sessions.LoginSession"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
}

# Sessions: the browser only holds a random session ID. JavaScript cannot read that cookie
SESSION_COOKIE_AGE = 60 * 60      # logged out after 1 hour without use, see accounts/sessions.py
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"   # not "Strict", or students are logged out when they return from GrabPay

# Most tries and the period in seconds, see accounts/limits.py
TRY_LIMITS = {"account": (10, 60), "address": (1200, 60), "face": (20, 60 * 60)}

# Face and room photos. Never served by URL: only logged-in admins get them through the API.
MEDIA_ROOT = Path(os.getenv("MEDIA_ROOT", BASE_DIR / "media"))
PHOTO_KEEP_DAYS = 30
MAX_PHOTO_BYTES = 5 * 1024 * 1024

# Emails are printed in the terminal until an SMTP server is set in .env
EMAIL_HOST = os.getenv("EMAIL_HOST", "")
EMAIL_BACKEND = f"django.core.mail.backends.{'smtp' if EMAIL_HOST else 'console'}.EmailBackend"
EMAIL_PORT = int(os.getenv("EMAIL_PORT", "587"))
EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = True
DEFAULT_FROM_EMAIL = os.getenv("DEFAULT_FROM_EMAIL", "noreply@localhost")

# Accounts
FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:5173")
ALLOWED_EMAIL_DOMAINS = env_list("ALLOWED_EMAIL_DOMAINS", "student.upm.edu.my,upm.edu.my")

# Booking rules
OPEN_HOUR = 8
CLOSE_HOUR = 22
MAX_BOOKING_HOURS = 3
MAX_DAYS_AHEAD = 14
PAYMENT_MINUTES = 10          # an unpaid booking expires after this
EARLY_ENTRY_MINUTES = 10      # the door opens this long before the start time
TIDY_SECONDS = 0 if "test" in sys.argv else 5    # opening a page closes old bookings at most this often
INSPECTION_TIMEOUT_MINUTES = 120   # no photo by then: an admin decides

# Payment: "stripe" (GrabPay) or "mock", the pretend payment page (see payments/gateways.py)
PAYMENT_GATEWAY = os.getenv("PAYMENT_GATEWAY", "mock")
STRIPE_SECRET = os.getenv("STRIPE_SECRET", "")
STRIPE_WEBHOOK_SECRET = os.getenv("STRIPE_WEBHOOK_SECRET", "")
if "test" in sys.argv:        # tests never talk to Stripe
    PAYMENT_GATEWAY, STRIPE_SECRET, STRIPE_WEBHOOK_SECRET = "mock", "", "whsec_test"

# Encrypts the face data in the database. If this key is lost, every student must scan again.
FACE_KEY = os.getenv("FACE_KEY", "")
if "test" in sys.argv:
    FACE_KEY = "dGVzdHMgb25seSwgbm90IGEgcmVhbCBrZXkhISEhISE="

# AI models. The face models are shared with the Pi so both produce the same numbers.
FACE_MODEL_DIR = BASE_DIR.parent / "iot" / "pi_admin" / "face_recognition"
RUBBISH_MODEL = os.getenv("RUBBISH_MODEL", "")      # path to a YOLO .onnx file; empty = an admin checks every room
RUBBISH_SURE = 0.5            # at or above: definitely rubbish
RUBBISH_MAYBE = 0.25          # between the two: ask an admin

# MQTT broker
MQTT_HOST = os.getenv("MQTT_HOST") or "localhost"
MQTT_PORT = int(os.getenv("MQTT_PORT", "8883"))
MQTT_USERNAME = os.getenv("MQTT_USERNAME") or "backend"
MQTT_PASSWORD = os.getenv("MQTT_PASSWORD", "")
MQTT_TLS = os.getenv("MQTT_TLS", "True") == "True"
MQTT_CA_CERT = os.getenv("MQTT_CA_CERT", "") or None
